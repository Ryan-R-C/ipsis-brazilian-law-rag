"""The Perguntar mode: retrieves the articles, streams the answer, validates and regenerates.

RN-606: the text goes out in pieces; the citations recognized by the rules go out as CONFERINDO
while the text arrives, and the answer is only done (`Final`) after the validation and any
regeneration.

RN-504: with at least one DIVERGENTE citation, the LLM receives the divergent ones, with the
explanations and the official texts, and answers again, up to `max_regeneracoes` times. The
version with the fewest DIVERGENTE wins; on a tie, the most recent one.

The LLM only generates text; each citation's state comes from the validator (RN-401).
"""

import logging
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Protocol

from ipsis.citations.extraction import LLMCitationExtractor, extract_by_rule
from ipsis.citations.writing import write_id
from ipsis.domain import CitationState, CitationType
from ipsis.llm import Message, TextModel
from ipsis.privacy import log_failure
from ipsis.rag.search import article_text
from ipsis.validator.aplicacao import TextoVerificado
from ipsis.validator.indice import IndiceBase
from ipsis.validator.validador import Validador

log = logging.getLogger(__name__)

K_ARTICLES = 8  # articles retrieved per question
MAX_CHARS_PER_ARTICLE = 8_000  # very long articles (e.g. with dozens of clauses) are cut
CHECKING_STEP = 40  # new characters between two readings of the citations while streaming

# The prompts go to the LLM in Portuguese, the language of the answer.
SYSTEM = """\
Você é o Ipsis, um assistente de pesquisa sobre legislação federal brasileira. Responda à \
pergunta usando só os artigos do contexto, que vêm da base oficial (data da base: {data_base}).

Regras:
- Cite cada dispositivo na forma usada no contexto, como "art. N do SIGLA", "§ 1º do art. N do \
SIGLA" ou "inciso II do art. N do SIGLA".
- Ao transcrever texto de lei, copie entre aspas exatamente como está no contexto, sem mudar \
nenhuma palavra.
- Não cite dispositivos que não estão no contexto nem outras normas. Se o contexto não basta \
para responder, diga isso.
- Não use as expressões "garantido", "100%", "validado juridicamente" ou "sem erros".
- Responda em português, em texto corrido, sem títulos nem marcação."""

REQUEST = """\
Contexto: artigos da base oficial.

{contexto}

Pergunta: {pergunta}"""

FEEDBACK = """\
Algumas citações da sua resposta não conferem com a base oficial. Reescreva a resposta inteira, \
com as mesmas regras, corrigindo ou retirando essas citações.

{itens}"""


class Retriever(Protocol):
    def retrieve(self, query: str, k: int, statute_id: str | None = None) -> list[str]: ...


# --- Events (RN-606) ----------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class TextDelta:
    version: int
    delta: str


@dataclass(frozen=True, slots=True)
class Checking:
    """Citations already recognized in the partial text, still without a result (positions in
    code points)."""

    version: int
    spans: tuple[tuple[int, int], ...]


@dataclass(frozen=True, slots=True)
class Result:
    version: int
    text: str
    checked: TextoVerificado

    @property
    def divergent(self) -> int:
        return sum(r.estado is CitationState.DIVERGENTE for r in self.checked.resultados)


@dataclass(frozen=True, slots=True)
class Regenerating:
    version: int  # the new version


@dataclass(frozen=True, slots=True)
class Final:
    version: int
    result: Result


Event = TextDelta | Checking | Result | Regenerating | Final


# --- Assistant ----------------------------------------------------------------------------------


def _cap(text: str) -> str:
    if len(text) <= MAX_CHARS_PER_ARTICLE:
        return text
    return text[:MAX_CHARS_PER_ARTICLE] + "\n[… restante do artigo omitido]"


@dataclass(slots=True)
class Assistant:
    validator: Validador
    retriever: Retriever
    model: TextModel
    extractor: LLMCitationExtractor | None = None
    llm_available: Callable[[], bool] = lambda: True  # RN-706

    @property
    def _index(self) -> IndiceBase:
        return self.validator.indice

    def _context(self, articles: list[str]) -> str:
        parts = []
        for a in articles:
            statute = self._index.diplomas[self._index.dispositivos[a].diploma_id]
            parts.append(
                f"### {write_id(a)} ({statute.nome})\n{_cap(article_text(self._index, a))}"
            )
        return "\n\n".join(parts)

    def _feedback(self, result: Result) -> str:
        """RN-504: the divergent citations, with the explanations and the official texts
        retrieved."""
        items = []
        for r in result.checked.resultados:
            if r.estado is not CitationState.DIVERGENTE:
                continue
            lines = [f'- "{r.citacao.trecho}": {r.explicacao}']
            official = [x for x in (r.dispositivo_id, *r.candidatos) if x is not None]
            if official:
                lines.append("  Textos oficiais recuperados:")
                for x in dict.fromkeys(official):
                    text = _cap(article_text(self._index, x))
                    lines.append(f"  ### {write_id(x)}\n{text}")
            items.append("\n".join(lines))
        return FEEDBACK.format(itens="\n\n".join(items))

    def _generate(
        self, version: int, messages: list[Message]
    ) -> Iterator[TextDelta | Checking | str]:
        """Text in pieces, and CONFERINDO for the citations recognized by the rules. The last
        item is the whole text."""
        system = SYSTEM.format(data_base=self._index.data_base)
        text = ""
        read = 0
        spans: tuple[tuple[int, int], ...] = ()
        for delta in self.model.generate(system, messages):
            if not delta:
                continue
            text += delta
            yield TextDelta(version, delta)
            if len(text) - read >= CHECKING_STEP:
                read = len(text)
                new = self._spans(text)
                if new != spans:
                    spans = new
                    yield Checking(version, spans)
        new = self._spans(text)
        if new != spans:
            yield Checking(version, new)
        yield text

    def _spans(self, text: str) -> tuple[tuple[int, int], ...]:
        citations = extract_by_rule(text, max_intervalo=self.validator.config.max_intervalo)
        return tuple(
            dict.fromkeys((c.inicio, c.fim) for c in citations if c.tipo is CitationType.SPECIFIC)
        )

    def _validate(self, version: int, text: str) -> Result:
        extractor = self.extractor if self.llm_available() else None  # RN-706
        return Result(version, text, self.validator.verificar_texto(text, extrator_llm=extractor))

    def _request(self, question: str) -> list[Message]:
        articles = self.retriever.retrieve(question, K_ARTICLES)
        return [("user", REQUEST.format(contexto=self._context(articles), pergunta=question))]

    def draft(self, question: str) -> str:
        """RN-807, the "RAG without validator" version: the same retrieval and the same request
        as `answer`, without validation or regeneration."""
        return "".join(
            self.model.generate(
                SYSTEM.format(data_base=self._index.data_base), self._request(question)
            )
        )

    def answer(self, question: str) -> Iterator[Event]:
        messages = self._request(question)
        text = ""
        for item in self._generate(1, messages):
            if isinstance(item, str):
                text = item
            else:
                yield item
        current = self._validate(1, text)
        yield current
        best = current
        for version in range(2, self.validator.config.max_regeneracoes + 2):
            if current.divergent == 0 or not self.llm_available():
                break
            yield Regenerating(version)
            messages = [*messages, ("assistant", current.text), ("user", self._feedback(current))]
            try:
                for item in self._generate(version, messages):
                    if isinstance(item, str):
                        text = item
                    else:
                        yield item
            except Exception as e:  # the regeneration failed: the best version so far stays
                log_failure(log, "regeneração falhou", e)  # RN-701
                break
            current = self._validate(version, text)
            yield current
            if current.divergent <= best.divergent:  # tie: the regenerated one
                best = current
        yield Final(best.version, best)
