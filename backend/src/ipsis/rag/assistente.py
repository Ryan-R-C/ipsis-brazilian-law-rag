"""Modo Perguntar: recupera os artigos, gera a resposta em streaming, valida e regenera.

RN-606: o texto sai em pedaços; as citações reconhecidas pelas regras saem como CONFERINDO
enquanto o texto chega, e a resposta só é dada como concluída (`Final`) depois da validação e da
eventual regeneração.

RN-504: com ao menos uma citação DIVERGENTE, o LLM recebe as divergentes, com as explicações e
os textos oficiais, e responde de novo, até `MAX_REGENERACOES` vezes. Fica a versão com menos
DIVERGENTE; no empate, a mais recente.

O LLM só gera texto; o estado de cada citação vem do validador (RN-401).
"""

import logging
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Protocol

from ipsis.citacoes.escrita import escrever_id
from ipsis.citacoes.extracao import ExtratorLLM, extrair_por_regra
from ipsis.dominio import EstadoCitacao, ResultadoValidacao, TipoCitacao
from ipsis.llm import Mensagem, ModeloDeTexto
from ipsis.rag.busca import texto_do_artigo
from ipsis.validador.aplicacao import TextoVerificado
from ipsis.validador.indice import IndiceBase
from ipsis.validador.validador import Validador

log = logging.getLogger(__name__)

K_ARTIGOS = 8  # artigos recuperados por pergunta
MAX_CARACTERES_POR_ARTIGO = 8_000  # artigos muito longos (ex.: com dezenas de incisos) são cortados
PASSO_CONFERINDO = 40  # caracteres novos entre duas leituras das citações durante o streaming

SISTEMA = """\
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

PEDIDO = """\
Contexto: artigos da base oficial.

{contexto}

Pergunta: {pergunta}"""

RETORNO = """\
Algumas citações da sua resposta não conferem com a base oficial. Reescreva a resposta inteira, \
com as mesmas regras, corrigindo ou retirando essas citações.

{itens}"""


class Recuperador(Protocol):
    def recuperar(self, consulta: str, k: int, diploma_id: str | None = None) -> list[str]: ...


# --- Eventos (RN-606) ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Texto:
    versao: int
    delta: str


@dataclass(frozen=True, slots=True)
class Conferindo:
    """Citações já reconhecidas no texto parcial, ainda sem resultado (posições em code points)."""

    versao: int
    trechos: tuple[tuple[int, int], ...]


@dataclass(frozen=True, slots=True)
class Resultado:
    versao: int
    texto: str
    verificado: TextoVerificado

    @property
    def divergentes(self) -> int:
        return sum(r.estado is EstadoCitacao.DIVERGENTE for r in self.verificado.resultados)


@dataclass(frozen=True, slots=True)
class Regenerando:
    versao: int  # a nova versão


@dataclass(frozen=True, slots=True)
class Final:
    versao: int
    resultado: Resultado


Evento = Texto | Conferindo | Resultado | Regenerando | Final


# --- Assistente ---------------------------------------------------------------------------------


def _limitar(texto: str) -> str:
    if len(texto) <= MAX_CARACTERES_POR_ARTIGO:
        return texto
    return texto[:MAX_CARACTERES_POR_ARTIGO] + "\n[… restante do artigo omitido]"


@dataclass(slots=True)
class Assistente:
    validador: Validador
    recuperador: Recuperador
    modelo: ModeloDeTexto
    extrator: ExtratorLLM | None = None
    llm_disponivel: Callable[[], bool] = lambda: True  # RN-706

    @property
    def _indice(self) -> IndiceBase:
        return self.validador.indice

    def _contexto(self, artigos: list[str]) -> str:
        partes = []
        for a in artigos:
            diploma = self._indice.diplomas[self._indice.dispositivos[a].diploma_id]
            partes.append(
                f"### {escrever_id(a)} ({diploma.nome})\n"
                f"{_limitar(texto_do_artigo(self._indice, a))}"
            )
        return "\n\n".join(partes)

    def _retorno(self, resultado: Resultado) -> str:
        """RN-504: as divergentes, com as explicações e os textos oficiais recuperados."""
        itens = []
        for r in resultado.verificado.resultados:
            if r.estado is not EstadoCitacao.DIVERGENTE:
                continue
            linhas = [f'- "{r.citacao.trecho}": {r.explicacao}']
            oficiais = [x for x in (r.dispositivo_id, *r.candidatos) if x is not None]
            if oficiais:
                linhas.append("  Textos oficiais recuperados:")
                for x in dict.fromkeys(oficiais):
                    texto = _limitar(texto_do_artigo(self._indice, x))
                    linhas.append(f"  ### {escrever_id(x)}\n{texto}")
            itens.append("\n".join(linhas))
        return RETORNO.format(itens="\n\n".join(itens))

    def _gerar(self, versao: int, mensagens: list[Mensagem]) -> Iterator[Texto | Conferindo | str]:
        """Texto em pedaços e CONFERINDO para as citações reconhecidas por regra. O último item
        é o texto completo."""
        sistema = SISTEMA.format(data_base=self._indice.data_base)
        texto = ""
        lido = 0
        trechos: tuple[tuple[int, int], ...] = ()
        for delta in self.modelo.gerar(sistema, mensagens):
            if not delta:
                continue
            texto += delta
            yield Texto(versao, delta)
            if len(texto) - lido >= PASSO_CONFERINDO:
                lido = len(texto)
                novos = self._trechos(texto)
                if novos != trechos:
                    trechos = novos
                    yield Conferindo(versao, trechos)
        novos = self._trechos(texto)
        if novos != trechos:
            yield Conferindo(versao, novos)
        yield texto

    def _trechos(self, texto: str) -> tuple[tuple[int, int], ...]:
        citacoes = extrair_por_regra(texto, max_intervalo=self.validador.config.max_intervalo)
        return tuple(
            dict.fromkeys((c.inicio, c.fim) for c in citacoes if c.tipo is TipoCitacao.ESPECIFICA)
        )

    def _validar(self, versao: int, texto: str) -> Resultado:
        extrator = self.extrator if self.llm_disponivel() else None  # RN-706
        return Resultado(
            versao, texto, self.validador.verificar_texto(texto, extrator_llm=extrator)
        )

    def _pedido(self, pergunta: str) -> list[Mensagem]:
        artigos = self.recuperador.recuperar(pergunta, K_ARTIGOS)
        return [("user", PEDIDO.format(contexto=self._contexto(artigos), pergunta=pergunta))]

    def rascunho(self, pergunta: str) -> str:
        """RN-807, versão "RAG sem validador": a mesma recuperação e o mesmo pedido de
        `responder`, sem validação nem regeneração."""
        return "".join(
            self.modelo.gerar(
                SISTEMA.format(data_base=self._indice.data_base), self._pedido(pergunta)
            )
        )

    def responder(self, pergunta: str) -> Iterator[Evento]:
        mensagens = self._pedido(pergunta)
        texto = ""
        for item in self._gerar(1, mensagens):
            if isinstance(item, str):
                texto = item
            else:
                yield item
        atual = self._validar(1, texto)
        yield atual
        melhor = atual
        for versao in range(2, self.validador.config.max_regeneracoes + 2):
            if atual.divergentes == 0 or not self.llm_disponivel():
                break
            yield Regenerando(versao)
            mensagens = [*mensagens, ("assistant", atual.texto), ("user", self._retorno(atual))]
            try:
                for item in self._gerar(versao, mensagens):
                    if isinstance(item, str):
                        texto = item
                    else:
                        yield item
            except Exception as e:  # a regeneração falhou: fica a melhor versão até aqui
                log.warning("regeneração falhou: %s", type(e).__name__)  # sem texto (RN-701)
                break
            atual = self._validar(versao, texto)
            yield atual
            if atual.divergentes <= melhor.divergentes:  # empate: a regenerada
                melhor = atual
        yield Final(melhor.versao, melhor)


def contar(resultados: tuple[ResultadoValidacao, ...]) -> dict[EstadoCitacao, int]:
    """RN-607: contagem por estado."""
    resumo = dict.fromkeys(EstadoCitacao, 0)
    for r in resultados:
        resumo[r.estado] += 1
    return resumo
