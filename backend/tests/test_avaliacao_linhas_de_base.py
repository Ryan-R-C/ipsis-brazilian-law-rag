"""RN-807: linhas de base (LLM sozinho, RAG sem validador, RAG com validador) e amostra do T8.

O LLM é falso. Base sintética de `test_validador` (frases inventadas, sem texto de lei,
RN-806).
"""

import json
import re
from collections import Counter
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

import pytest

from evaluation.baselines import (
    ALONE_SYSTEM_PROMPT,
    QUESTIONS,
    BaselineRun,
    Question,
    RunMeter,
    Version,
    read_questions,
    report_md,
    summarize,
    t8_sample,
)
from evaluation.t8 import evaluate_t8
from ipsis.config import Config
from ipsis.llm import Message, Prices, Usage
from ipsis.rag.assistant import Assistant
from ipsis.rag.search import HybridSearch
from ipsis.validator.index import BaseIndex
from ipsis.validator.validation import Validator
from tests.conftest import ConsultaFalsa
from tests.test_validador import F_ART1, _repo

CERTA = "Segundo o art. 1º do CC, vale a regra."
ERRADA = "Segundo o art. 99 do CC, vale a regra."
PERGUNTAS_TESTE = [Question("p1", "CC", "o gato pula o muro?"), Question("p2", "CC", "e a raposa?")]


class ModeloFalso:
    """Sozinho: ERRADA. RAG: `rag[0]` na primeira geração, `rag[1]` na regeneração."""

    def __init__(
        self,
        medidor: RunMeter,
        rag: tuple[str, str] = (ERRADA, CERTA),
        falhar_em: str | None = None,
    ) -> None:
        self.meter = medidor
        self.rag = rag
        self.falhar_em = falhar_em
        self.chamadas: list[tuple[str, list[Message]]] = []

    def generate(self, sistema: str, mensagens: Sequence[Message]) -> Iterator[str]:
        self.chamadas.append((sistema, list(mensagens)))
        self.meter.record("m", Usage(1_000_000, 0))
        if self.falhar_em is not None and self.falhar_em in mensagens[0][1]:
            raise RuntimeError("falhou")
        if sistema == ALONE_SYSTEM_PROMPT:
            yield ERRADA
        else:
            yield self.rag[0] if len(mensagens) == 1 else self.rag[1]

    def generate_json(self, sistema: str, texto: str, esquema: dict[str, Any]) -> Any:
        raise AssertionError("não usado")


@pytest.fixture(scope="module")
def indice() -> BaseIndex:
    return BaseIndex(_repo())


def _rodada(indice: BaseIndex, **kw: Any) -> tuple[BaselineRun, ModeloFalso]:
    medidor = RunMeter({"m": Prices(2.0, 0.0)})
    modelo = ModeloFalso(medidor, **kw)
    validador = Validator(indice, ConsultaFalsa(None), Config())
    assistente = Assistant(validador, HybridSearch(indice), modelo)
    tempos = iter(float(i) for i in range(1000))
    return BaselineRun(assistente, medidor, clock=lambda: next(tempos)), modelo


def _por(medidas: list[Any], versao: Version) -> list[Any]:
    return [m for m in medidas if m.version is versao]


def test_rn807_tres_versoes_mesmas_perguntas(indice: BaseIndex) -> None:
    rodada, _ = _rodada(indice)
    medidas = rodada.run(PERGUNTAS_TESTE)
    for v in Version:
        assert [m.question_id for m in _por(medidas, v)] == ["p1", "p2"]


def test_rn807_llm_sozinho_sem_contexto_da_base(indice: BaseIndex) -> None:
    rodada, modelo = _rodada(indice)
    rodada.run(PERGUNTAS_TESTE[:1], versions=(Version.LLM_ALONE,))
    [(sistema, mensagens)] = modelo.chamadas
    assert sistema == ALONE_SYSTEM_PROMPT
    assert mensagens == [("user", "o gato pula o muro?")]
    assert F_ART1 not in sistema + mensagens[0][1]


def test_rn807_rag_sem_validador_nao_valida_nem_regenera(indice: BaseIndex) -> None:
    rodada, modelo = _rodada(indice)
    [m] = rodada.run(PERGUNTAS_TESTE[:1], versions=(Version.RAG_WITHOUT_VALIDATOR,))
    [(_, mensagens)] = modelo.chamadas
    assert "Contexto" in mensagens[0][1]
    assert m.shown_text == ERRADA
    assert m.problems == 1 and m.unwarned == 1


def test_rn807_rag_com_validador_mede_o_texto_exibido(indice: BaseIndex) -> None:
    rodada, modelo = _rodada(indice)
    [m] = rodada.run(PERGUNTAS_TESTE[:1], versions=(Version.RAG_WITH_VALIDATOR,))
    assert len(modelo.chamadas) == 2  # a resposta e a regeneração (RN-504)
    assert m.shown_text == CERTA
    assert m.states == {"CONFERIDA": 1}
    assert m.problems == 0 and m.unwarned == 0


def test_rn807_divergente_marcada_nao_conta_como_sem_aviso(indice: BaseIndex) -> None:
    rodada, _ = _rodada(indice, rag=(ERRADA, ERRADA))
    [m] = rodada.run(PERGUNTAS_TESTE[:1], versions=(Version.RAG_WITH_VALIDATOR,))
    assert m.problems == 1 and m.unwarned == 0


def test_rn807_custo_e_latencia_por_resposta(indice: BaseIndex) -> None:
    rodada, _ = _rodada(indice)
    medidas = rodada.run(PERGUNTAS_TESTE[:1])
    custo = {m.version: m.cost_usd for m in medidas}
    # Cada geração custa US$ 2 no medidor falso; o RAG com validador gera duas vezes.
    assert custo == {
        Version.LLM_ALONE: 2.0,
        Version.RAG_WITHOUT_VALIDATOR: 2.0,
        Version.RAG_WITH_VALIDATOR: 4.0,
    }
    assert all(m.latency_ms == 1000.0 for m in medidas)  # relógio falso: 1 s por resposta


def test_rn807_custo_sem_preco_fica_desconhecido(indice: BaseIndex) -> None:
    rodada, modelo = _rodada(indice)
    rodada.meter = modelo.meter = RunMeter({})
    [m] = rodada.run(PERGUNTAS_TESTE[:1], versions=(Version.LLM_ALONE,))
    assert m.cost_usd is None


def test_rn807_teto_para_a_rodada_quando_o_gasto_fica_sem_medida(indice: BaseIndex) -> None:
    rodada, modelo = _rodada(indice)
    rodada.meter = modelo.meter = RunMeter({})
    medidas = rodada.run(PERGUNTAS_TESTE, cap_usd=100.0)
    assert len(medidas) == 1  # o primeiro uso sem preço já impede a próxima resposta


def test_rn807_amostra_t8_sem_repeticao(indice: BaseIndex) -> None:
    rodada, _ = _rodada(indice, rag=(CERTA, CERTA))
    medidas = rodada.run(PERGUNTAS_TESTE[:1])
    # As duas versões de RAG exibem a mesma afirmação no mesmo dispositivo: entra uma vez.
    assert len(t8_sample(medidas, indice)) == 1


def test_rn807_falha_de_uma_resposta_nao_para_a_rodada(indice: BaseIndex) -> None:
    rodada, _ = _rodada(indice, falhar_em="raposa")
    medidas = rodada.run(PERGUNTAS_TESTE, versions=(Version.LLM_ALONE,))
    assert [m.failure for m in medidas] == [None, "RuntimeError"]
    r = summarize(medidas)[Version.LLM_ALONE]
    assert r["respostas"] == 1 and r["falhas"] == 1


def test_rn807_teto_da_rodada_para_antes_de_estourar(indice: BaseIndex) -> None:
    rodada, _ = _rodada(indice)
    medidas = rodada.run(PERGUNTAS_TESTE, cap_usd=3.0)
    assert len(medidas) == 2  # US$ 2 + US$ 2: a terceira resposta não começa


def test_rn807_resumo_e_relatorio(indice: BaseIndex) -> None:
    rodada, _ = _rodada(indice)
    medidas = rodada.run(PERGUNTAS_TESTE)
    r = summarize(medidas)
    assert r[Version.LLM_ALONE]["sem_aviso"] == 2
    assert r[Version.RAG_WITH_VALIDATOR]["sem_aviso"] == 0
    assert r[Version.RAG_WITH_VALIDATOR]["citacoes"] == 2
    md = report_md(r, "2026-12-03", len(PERGUNTAS_TESTE))
    for v in Version:
        assert v.value in md
    assert "RN-802" in md  # o aviso de que a medida vem do próprio validador
    assert ERRADA not in md and CERTA not in md


def test_rn807_amostra_t8_so_conferidas_sem_rotulo(indice: BaseIndex) -> None:
    rodada, _ = _rodada(indice)
    medidas = rodada.run(PERGUNTAS_TESTE[:1])
    linhas = t8_sample(medidas, indice)
    assert [linha["versao"] for linha in linhas] == [Version.RAG_WITH_VALIDATOR.value]
    [linha] = linhas
    assert linha["dispositivo_id"] == "CC:art1"
    assert linha["texto_oficial"] == indice.full_text("CC:art1")
    assert "art. 1º" not in linha["afirmacao"]
    assert linha["rotulo"] is None


def test_rn807_perguntas_versionadas() -> None:
    perguntas = read_questions(QUESTIONS)
    assert len(perguntas) >= 40
    assert len({p.id for p in perguntas}) == len(perguntas)
    base = Path(__file__).resolve().parents[2] / "dados" / "base" / "diplomas.json"
    diplomas = {d["id"] for d in json.loads(base.read_text())["diplomas"]}
    assert {p.statute for p in perguntas} <= diplomas
    for p in perguntas:  # sem número de dispositivo: a pergunta não pode trazer a resposta
        assert "art." not in p.question.lower() and "artigo" not in p.question.lower()


def test_rn807_perguntas_cobrem_os_diplomas_vigentes() -> None:
    """RN-807 com a RN-102: as perguntas cobrem cada diploma não revogado da base (o RAG só
    busca neles); os revogados servem só ao diagnóstico e ficam de fora."""
    base = Path(__file__).resolve().parents[2] / "dados" / "base" / "diplomas.json"
    vigentes = {d["id"] for d in json.loads(base.read_text())["diplomas"] if not d["revogado"]}
    por_diploma = Counter(p.statute for p in read_questions(QUESTIONS))
    assert set(por_diploma) == vigentes
    assert min(por_diploma.values()) >= 10


def _palavras(texto: str) -> list[str]:
    return re.findall(r"\w+", texto.lower())


def test_rn806_perguntas_sem_texto_de_lei() -> None:
    """Nenhuma sequência de MIN_PALAVRAS_TEXTO_CITADO + 1 palavras das perguntas está na base."""
    n = Config().min_quoted_text_words + 1
    base = Path(__file__).resolve().parents[2] / "dados" / "base"
    gramas: set[tuple[str, ...]] = set()
    for arquivo in base.glob("*.jsonl"):
        if arquivo.name.endswith(".blocos.jsonl"):
            continue
        for linha in arquivo.read_text(encoding="utf-8").splitlines():
            ws = _palavras(json.loads(linha).get("texto") or "")
            gramas.update(tuple(ws[i : i + n]) for i in range(len(ws) - n + 1))
    for p in read_questions(QUESTIONS):
        ws = _palavras(p.question)
        copiados = [ws[i : i + n] for i in range(len(ws) - n + 1) if tuple(ws[i : i + n]) in gramas]
        assert not copiados, (p.id, copiados)


class JuizFalso:
    def judge(self, claim: str, provision_id: str, official_text: str) -> dict[str, Any]:
        veredito = {"a": "NAO_SUSTENTA", "b": "SUSTENTA", "c": "NAO_SUSTENTA", "d": "INCERTO"}
        if claim == "e":
            raise RuntimeError("x")
        return {"veredito": veredito[claim], "justificativa": "j"}


def test_rn408_avaliacao_t8_so_nas_linhas_rotuladas() -> None:
    def linha(afirmacao: str, rotulo: str | None) -> dict[str, Any]:
        return {
            "afirmacao": afirmacao,
            "dispositivo_id": "CC:art1",
            "texto_oficial": "t",
            "rotulo": rotulo,
        }

    linhas = [
        linha("a", "NAO_SUSTENTA"),  # vp
        linha("b", "NAO_SUSTENTA"),  # fn
        linha("c", "SUSTENTA"),  # fp
        linha("d", "NAO_SUSTENTA"),  # incerto
        linha("e", "SUSTENTA"),  # falha
        linha("a", None),  # sem rótulo: fica de fora
    ]
    r = evaluate_t8(linhas, JuizFalso(), Config(t8_experimental=True))
    assert r["rotuladas"] == 5
    # INCERTO ou falha sobre uma NAO_SUSTENTA conta como falso negativo: o erro passou.
    assert (r["vp"], r["fp"], r["fn"], r["vn"]) == (1, 1, 2, 0)
    assert r["incertos"] == 1 and r["falhas"] == 1
    assert r["precisao"] == 0.5 and r["recall"] == pytest.approx(1 / 3)
    assert r["cobertura"] == 3 / 5  # linhas com veredito SUSTENTA ou NAO_SUSTENTA
    assert r["latencia_p50_ms"] is not None


def test_rn408_avaliacao_t8_exige_parametro_ligado() -> None:
    with pytest.raises(RuntimeError, match="T8_EXPERIMENTAL"):
        evaluate_t8([], JuizFalso(), Config())
