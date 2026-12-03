"""RN-807: linhas de base (LLM sozinho, RAG sem validador, RAG com validador) e amostra do T8.

O LLM é falso. Base sintética de `test_validador` (frases inventadas, sem texto de lei,
RN-806).
"""

import json
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

import pytest

from avaliacao.linhas_de_base import (
    PERGUNTAS,
    SISTEMA_SOZINHO,
    MedidorDeRodada,
    Pergunta,
    Rodada,
    Versao,
    amostra_t8,
    ler_perguntas,
    relatorio_md,
    resumir,
)
from avaliacao.t8 import avaliar_t8
from ipsis.config import Config
from ipsis.llm import Mensagem, Precos, Uso
from ipsis.rag.assistente import Assistente
from ipsis.rag.busca import BuscaHibrida
from ipsis.validador.indice import IndiceBase
from ipsis.validador.validador import Validador
from tests.test_validador import F_ART1, ConsultaFalsa, _repo

CERTA = "Segundo o art. 1º do CC, vale a regra."
ERRADA = "Segundo o art. 99 do CC, vale a regra."
PERGUNTAS_TESTE = [Pergunta("p1", "CC", "o gato pula o muro?"), Pergunta("p2", "CC", "e a raposa?")]


class ModeloFalso:
    """Sozinho: ERRADA. RAG: `rag[0]` na primeira geração, `rag[1]` na regeneração."""

    def __init__(
        self,
        medidor: MedidorDeRodada,
        rag: tuple[str, str] = (ERRADA, CERTA),
        falhar_em: str | None = None,
    ) -> None:
        self.medidor = medidor
        self.rag = rag
        self.falhar_em = falhar_em
        self.chamadas: list[tuple[str, list[Mensagem]]] = []

    def gerar(self, sistema: str, mensagens: Sequence[Mensagem]) -> Iterator[str]:
        self.chamadas.append((sistema, list(mensagens)))
        self.medidor.registrar("m", Uso(1_000_000, 0))
        if self.falhar_em is not None and self.falhar_em in mensagens[0][1]:
            raise RuntimeError("falhou")
        if sistema == SISTEMA_SOZINHO:
            yield ERRADA
        else:
            yield self.rag[0] if len(mensagens) == 1 else self.rag[1]

    def gerar_json(self, sistema: str, texto: str, esquema: dict[str, Any]) -> Any:
        raise AssertionError("não usado")


@pytest.fixture(scope="module")
def indice() -> IndiceBase:
    return IndiceBase(_repo())


def _rodada(indice: IndiceBase, **kw: Any) -> tuple[Rodada, ModeloFalso]:
    medidor = MedidorDeRodada({"m": Precos(2.0, 0.0)})
    modelo = ModeloFalso(medidor, **kw)
    validador = Validador(indice, ConsultaFalsa(None), Config())
    assistente = Assistente(validador, BuscaHibrida(indice), modelo)
    tempos = iter(float(i) for i in range(1000))
    return Rodada(assistente, medidor, relogio=lambda: next(tempos)), modelo


def _por(medidas: list[Any], versao: Versao) -> list[Any]:
    return [m for m in medidas if m.versao is versao]


def test_rn807_tres_versoes_mesmas_perguntas(indice: IndiceBase) -> None:
    rodada, _ = _rodada(indice)
    medidas = rodada.rodar(PERGUNTAS_TESTE)
    for v in Versao:
        assert [m.pergunta_id for m in _por(medidas, v)] == ["p1", "p2"]


def test_rn807_llm_sozinho_sem_contexto_da_base(indice: IndiceBase) -> None:
    rodada, modelo = _rodada(indice)
    rodada.rodar(PERGUNTAS_TESTE[:1], versoes=(Versao.LLM_SOZINHO,))
    [(sistema, mensagens)] = modelo.chamadas
    assert sistema == SISTEMA_SOZINHO
    assert mensagens == [("user", "o gato pula o muro?")]
    assert F_ART1 not in sistema + mensagens[0][1]


def test_rn807_rag_sem_validador_nao_valida_nem_regenera(indice: IndiceBase) -> None:
    rodada, modelo = _rodada(indice)
    [m] = rodada.rodar(PERGUNTAS_TESTE[:1], versoes=(Versao.RAG_SEM_VALIDADOR,))
    [(_, mensagens)] = modelo.chamadas
    assert "Contexto" in mensagens[0][1]
    assert m.texto_exibido == ERRADA
    assert m.problemas == 1 and m.sem_aviso == 1


def test_rn807_rag_com_validador_mede_o_texto_exibido(indice: IndiceBase) -> None:
    rodada, modelo = _rodada(indice)
    [m] = rodada.rodar(PERGUNTAS_TESTE[:1], versoes=(Versao.RAG_COM_VALIDADOR,))
    assert len(modelo.chamadas) == 2  # a resposta e a regeneração (RN-504)
    assert m.texto_exibido == CERTA
    assert m.estados == {"CONFERIDA": 1}
    assert m.problemas == 0 and m.sem_aviso == 0


def test_rn807_divergente_marcada_nao_conta_como_sem_aviso(indice: IndiceBase) -> None:
    rodada, _ = _rodada(indice, rag=(ERRADA, ERRADA))
    [m] = rodada.rodar(PERGUNTAS_TESTE[:1], versoes=(Versao.RAG_COM_VALIDADOR,))
    assert m.problemas == 1 and m.sem_aviso == 0


def test_rn807_custo_e_latencia_por_resposta(indice: IndiceBase) -> None:
    rodada, _ = _rodada(indice)
    medidas = rodada.rodar(PERGUNTAS_TESTE[:1])
    custo = {m.versao: m.custo_usd for m in medidas}
    # Cada geração custa US$ 2 no medidor falso; o RAG com validador gera duas vezes.
    assert custo == {
        Versao.LLM_SOZINHO: 2.0,
        Versao.RAG_SEM_VALIDADOR: 2.0,
        Versao.RAG_COM_VALIDADOR: 4.0,
    }
    assert all(m.latencia_ms == 1000.0 for m in medidas)  # relógio falso: 1 s por resposta


def test_rn807_custo_sem_preco_fica_desconhecido(indice: IndiceBase) -> None:
    rodada, modelo = _rodada(indice)
    rodada.medidor = modelo.medidor = MedidorDeRodada({})
    [m] = rodada.rodar(PERGUNTAS_TESTE[:1], versoes=(Versao.LLM_SOZINHO,))
    assert m.custo_usd is None


def test_rn807_falha_de_uma_resposta_nao_para_a_rodada(indice: IndiceBase) -> None:
    rodada, _ = _rodada(indice, falhar_em="raposa")
    medidas = rodada.rodar(PERGUNTAS_TESTE, versoes=(Versao.LLM_SOZINHO,))
    assert [m.falha for m in medidas] == [None, "RuntimeError"]
    r = resumir(medidas)[Versao.LLM_SOZINHO]
    assert r["respostas"] == 1 and r["falhas"] == 1


def test_rn807_teto_da_rodada_para_antes_de_estourar(indice: IndiceBase) -> None:
    rodada, _ = _rodada(indice)
    medidas = rodada.rodar(PERGUNTAS_TESTE, teto_usd=3.0)
    assert len(medidas) == 2  # US$ 2 + US$ 2: a terceira resposta não começa


def test_rn807_resumo_e_relatorio(indice: IndiceBase) -> None:
    rodada, _ = _rodada(indice)
    medidas = rodada.rodar(PERGUNTAS_TESTE)
    r = resumir(medidas)
    assert r[Versao.LLM_SOZINHO]["sem_aviso"] == 2
    assert r[Versao.RAG_COM_VALIDADOR]["sem_aviso"] == 0
    assert r[Versao.RAG_COM_VALIDADOR]["citacoes"] == 2
    md = relatorio_md(r, "2026-12-03", len(PERGUNTAS_TESTE))
    for v in Versao:
        assert v.value in md
    assert "RN-802" in md  # o aviso de que a medida vem do próprio validador
    assert ERRADA not in md and CERTA not in md


def test_rn807_amostra_t8_so_conferidas_sem_rotulo(indice: IndiceBase) -> None:
    rodada, _ = _rodada(indice)
    medidas = rodada.rodar(PERGUNTAS_TESTE[:1])
    linhas = amostra_t8(medidas, indice)
    assert [linha["versao"] for linha in linhas] == [Versao.RAG_COM_VALIDADOR.value]
    [linha] = linhas
    assert linha["dispositivo_id"] == "CC:art1"
    assert linha["texto_oficial"] == indice.texto_integral("CC:art1")
    assert "art. 1º" not in linha["afirmacao"]
    assert linha["rotulo"] is None


def test_rn807_perguntas_versionadas() -> None:
    perguntas = ler_perguntas(PERGUNTAS)
    assert len(perguntas) >= 40
    assert len({p.id for p in perguntas}) == len(perguntas)
    base = Path(__file__).resolve().parents[2] / "dados" / "base" / "diplomas.json"
    diplomas = {d["id"] for d in json.loads(base.read_text())["diplomas"]}
    assert {p.diploma for p in perguntas} <= diplomas
    for p in perguntas:  # sem número de dispositivo: a pergunta não pode trazer a resposta
        assert "art." not in p.pergunta.lower() and "artigo" not in p.pergunta.lower()


class JuizFalso:
    def julgar(self, afirmacao: str, dispositivo_id: str, texto_oficial: str) -> dict[str, Any]:
        veredito = {"a": "NAO_SUSTENTA", "b": "SUSTENTA", "c": "NAO_SUSTENTA", "d": "INCERTO"}
        if afirmacao == "e":
            raise RuntimeError("x")
        return {"veredito": veredito[afirmacao], "justificativa": "j"}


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
    r = avaliar_t8(linhas, JuizFalso(), Config(t8_experimental=True))
    assert r["rotuladas"] == 5
    assert (r["vp"], r["fp"], r["fn"], r["vn"]) == (1, 1, 1, 0)
    assert r["incertos"] == 1 and r["falhas"] == 1
    assert r["precisao"] == 0.5 and r["recall"] == 0.5


def test_rn408_avaliacao_t8_exige_parametro_ligado() -> None:
    with pytest.raises(RuntimeError, match="T8_EXPERIMENTAL"):
        avaliar_t8([], JuizFalso(), Config())
