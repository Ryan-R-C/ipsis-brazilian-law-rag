"""Modo Perguntar: geração, CONFERINDO (RN-606) e regeneração (RN-504).

O LLM é falso e devolve respostas roteirizadas. Base sintética de `test_validador` (frases
inventadas, sem texto de lei, RN-806).
"""

from collections.abc import Iterator, Sequence
from typing import Any

import pytest

from ipsis.config import Config
from ipsis.domain import EstadoCitacao
from ipsis.llm import Message
from ipsis.rag.assistant import (
    Assistant,
    Checking,
    Final,
    Regenerating,
    Result,
    TextDelta,
)
from ipsis.rag.search import HybridSearch, article_text
from ipsis.validator.indice import IndiceBase
from ipsis.validator.validador import Validador
from tests.conftest import ConsultaFalsa
from tests.test_validador import F_ART1, F_ART1_INC1, _repo

C = EstadoCitacao
CERTA = "Segundo o art. 1º do CC, vale a regra."
ERRADA = "Segundo o art. 99 do CC, vale a regra."
DUAS_ERRADAS = "O art. 98 do CC e o art. 99 do CC valem."


class ModeloFalso:
    def __init__(self, respostas: list[str], erro: Exception | None = None) -> None:
        self.respostas = respostas
        self.chamadas: list[tuple[str, list[Message]]] = []
        self.erro = erro

    def generate(self, sistema: str, mensagens: Sequence[Message]) -> Iterator[str]:
        self.chamadas.append((sistema, list(mensagens)))
        texto = self.respostas[len(self.chamadas) - 1]
        for i in range(0, len(texto), 7):  # pedaços pequenos, como no streaming
            yield texto[i : i + 7]
        if self.erro is not None:
            raise self.erro

    def generate_json(self, sistema: str, texto: str, esquema: dict[str, Any]) -> Any:
        raise AssertionError("não usado")


@pytest.fixture(scope="module")
def indice() -> IndiceBase:
    return IndiceBase(_repo())


def _assistente(
    indice: IndiceBase,
    modelo: ModeloFalso,
    *,
    max_regeneracoes: int = 1,
    disponivel: list[bool] | None = None,
) -> Assistant:
    config = Config(max_regeneracoes=max_regeneracoes)
    estado = disponivel if disponivel is not None else [True]
    return Assistant(
        Validador(indice, ConsultaFalsa(None), config),
        HybridSearch(indice),
        modelo,
        llm_available=lambda: estado[0],
    )


def _eventos(a: Assistant, pergunta: str = "o que diz a regra do gato azul?") -> list[object]:
    return list(a.answer(pergunta))


def test_rag_contexto_so_com_texto_da_base(indice: IndiceBase) -> None:
    modelo = ModeloFalso([CERTA])
    _eventos(_assistente(indice, modelo), "o gato azul pula o muro?")
    ((sistema, mensagens),) = modelo.chamadas
    ((papel, conteudo),) = mensagens
    assert papel == "user" and "o gato azul pula o muro?" in conteudo
    assert article_text(indice, "CC:art1") in conteudo
    assert F_ART1 in conteudo and F_ART1_INC1 in conteudo
    assert "art. 1º do CC" in conteudo  # como citar cada artigo do contexto
    assert F_ART1 not in sistema


def test_rn606_conferindo_durante_o_texto_e_resultado_so_depois(indice: IndiceBase) -> None:
    eventos = _eventos(_assistente(indice, ModeloFalso([CERTA])))
    tipos = [type(e) for e in eventos]
    assert tipos[0] is TextDelta
    primeiro_conferindo = tipos.index(Checking)
    depois = tipos[primeiro_conferindo + 1 :]
    assert TextDelta in depois or tipos.index(Result) > primeiro_conferindo
    conferindo = [e for e in eventos if isinstance(e, Checking)]
    inicio = CERTA.index("art. 1º do CC")
    assert conferindo[-1].spans == ((inicio, inicio + len("art. 1º do CC")),)
    assert "".join(e.delta for e in eventos if isinstance(e, TextDelta)) == CERTA
    assert tipos[-2:] == [Result, Final]


def test_rn606_so_conclui_depois_da_validacao_e_da_regeneracao(indice: IndiceBase) -> None:
    eventos = _eventos(_assistente(indice, ModeloFalso([ERRADA, CERTA])))
    tipos = [type(e) for e in eventos]
    assert tipos.count(Final) == 1 and tipos[-1] is Final
    assert tipos.index(Regenerating) < tipos.index(Final)
    resultados = [e for e in eventos if isinstance(e, Result)]
    assert [r.version for r in resultados] == [1, 2]


def test_rn504_regenera_quando_ha_divergente(indice: IndiceBase) -> None:
    modelo = ModeloFalso([ERRADA, CERTA])
    eventos = _eventos(_assistente(indice, modelo))
    assert len(modelo.chamadas) == 2
    final = eventos[-1]
    assert isinstance(final, Final) and final.version == 2
    assert [r.estado for r in final.result.checked.resultados] == [C.CONFERIDA]


def test_rn504_sem_divergente_nao_regenera(indice: IndiceBase) -> None:
    modelo = ModeloFalso([CERTA])
    eventos = _eventos(_assistente(indice, modelo))
    assert len(modelo.chamadas) == 1 and not any(isinstance(e, Regenerating) for e in eventos)


def test_rn504_fica_a_versao_com_menos_divergentes(indice: IndiceBase) -> None:
    eventos = _eventos(_assistente(indice, ModeloFalso([ERRADA, DUAS_ERRADAS])))
    final = eventos[-1]
    assert isinstance(final, Final) and final.version == 1
    assert final.result.text == ERRADA


def test_rn504_empate_fica_a_regenerada(indice: IndiceBase) -> None:
    outra = "Segundo o art. 98 do CC, vale a regra."
    final = _eventos(_assistente(indice, ModeloFalso([ERRADA, outra])))[-1]
    assert isinstance(final, Final) and (final.version, final.result.text) == (2, outra)


@pytest.mark.parametrize("maximo", [0, 1, 2])
def test_rn504_respeita_max_regeneracoes(indice: IndiceBase, maximo: int) -> None:
    modelo = ModeloFalso([ERRADA] * 5)
    eventos = _eventos(_assistente(indice, modelo, max_regeneracoes=maximo))
    assert len(modelo.chamadas) == 1 + maximo
    assert sum(isinstance(e, Regenerating) for e in eventos) == maximo


def test_rn504_regeneracao_recebe_explicacoes_e_textos_oficiais(indice: IndiceBase) -> None:
    modelo = ModeloFalso([ERRADA, CERTA])
    eventos = _eventos(_assistente(indice, modelo))
    (r1,) = [e for e in eventos if isinstance(e, Result) and e.version == 1]
    (divergente,) = r1.checked.resultados
    assert divergente.estado is C.DIVERGENTE and divergente.candidatos
    _, mensagens = modelo.chamadas[1]
    assert mensagens[:2] == [modelo.chamadas[0][1][0], ("assistant", ERRADA)]
    papel, retorno = mensagens[2]
    assert papel == "user"
    assert "art. 99 do CC" in retorno and divergente.explicacao in retorno
    for candidato in divergente.candidatos:
        assert indice.texto_integral(candidato).split()[0] in retorno


def test_rn706_teto_atingido_nao_regenera(indice: IndiceBase) -> None:
    disponivel = [True]
    modelo = ModeloFalso([ERRADA, CERTA])
    a = _assistente(indice, modelo, disponivel=disponivel)
    gerador = a.answer("pergunta")
    eventos = []
    for e in gerador:
        eventos.append(e)
        if isinstance(e, TextDelta):
            disponivel[0] = False  # o teto foi atingido durante a primeira resposta
    assert len(modelo.chamadas) == 1
    final = eventos[-1]
    assert isinstance(final, Final) and final.version == 1


def test_rn504_falha_na_regeneracao_fica_a_primeira(indice: IndiceBase) -> None:
    modelo = ModeloFalso([ERRADA, CERTA])
    a = _assistente(indice, modelo)
    original = modelo.generate

    def generate(sistema: str, mensagens: Sequence[Message]) -> Iterator[str]:
        if modelo.chamadas:
            modelo.chamadas.append((sistema, list(mensagens)))
            raise RuntimeError("provedor fora")
        yield from original(sistema, mensagens)

    modelo.generate = generate  # type: ignore[method-assign]
    eventos = _eventos(a)
    final = eventos[-1]
    assert isinstance(final, Final) and final.version == 1 and final.result.text == ERRADA
