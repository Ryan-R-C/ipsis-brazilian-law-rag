"""API do modo Perguntar e do teto de custo: RN-504, RN-606, RN-701, RN-704, RN-706.

LLM falso; base sintética de `test_validador` (frases inventadas, sem texto de lei, RN-806).
"""

import json
import logging
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from ipsis.api import textos
from ipsis.api.custo import ControleDeCusto
from ipsis.api.limites import LimitePorIP
from ipsis.api.main import Contexto, criar_app
from ipsis.api.reportes import Reportes
from ipsis.citations.extraction import LLMCitation
from ipsis.config import Config
from ipsis.environment import Environment
from ipsis.llm import Prices, Usage
from ipsis.rag.assistant import Assistant
from ipsis.rag.search import HybridSearch
from ipsis.validator.indice import IndiceBase
from ipsis.validator.validador import Validador
from tests.conftest import ConsultaFalsa
from tests.test_rag_assistente import CERTA, ERRADA, ModeloFalso
from tests.test_validador import _repo
from tests.test_validador_busca import ExtratorFalso

DIA = date(2026, 12, 2)
SENTINELA = "frase sentinela que nao pode aparecer em log"
PRECOS = {"m": Prices(input_usd_mtok=4.0, output_usd_mtok=20.0)}


def _contexto(
    tmp_path: Path,
    modelo: ModeloFalso,
    *,
    teto: float | None = 10.0,
    extrator: ExtratorFalso | None = None,
    **config: Any,
) -> Contexto:
    cfg = Config(**config)
    indice = IndiceBase(_repo())
    validador = Validador(indice, ConsultaFalsa(None), cfg)
    custo = ControleDeCusto(teto, tmp_path / "custo.sqlite", PRECOS, lambda: DIA)
    ambiente = Environment(
        "ProvedorDeTeste", reports_path=tmp_path / "r.sqlite", frontend_dir=tmp_path / "sem"
    )
    return Contexto(
        validador,
        ambiente,
        LimitePorIP(cfg.limite_requisicoes_por_ip_dia, lambda: DIA),
        Reportes(ambiente.reports_path),
        lambda: DIA,
        assistente=Assistant(
            validador, HybridSearch(indice), modelo, extrator, llm_available=custo.disponivel
        ),
        custo=custo,
        extrator=extrator,
    )


def _cliente(ctx: Contexto) -> TestClient:
    return TestClient(criar_app(ctx), raise_server_exceptions=True)


def _sse(corpo: str) -> list[tuple[str, Any]]:
    eventos = []
    for bloco in corpo.strip().split("\n\n"):
        linhas = dict(linha.split(": ", 1) for linha in bloco.split("\n"))
        eventos.append((linhas["event"], json.loads(linhas["data"])))
    return eventos


def _perguntar(cliente: TestClient, pergunta: str = "o gato azul pula?") -> list[tuple[str, Any]]:
    r = cliente.post("/api/perguntar", json={"pergunta": pergunta})
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/event-stream")
    return _sse(r.text)


def test_rn606_perguntar_em_sse(tmp_path: Path) -> None:
    eventos = _perguntar(_cliente(_contexto(tmp_path, ModeloFalso([CERTA]))))
    tipos = [t for t, _ in eventos]
    assert tipos[0] == "texto" and "conferindo" in tipos
    assert tipos.index("conferindo") < tipos.index("resultado")
    assert tipos[-2:] == ["resultado", "final"]
    assert "".join(d["delta"] for t, d in eventos if t == "texto") == CERTA
    (resultado,) = [d for t, d in eventos if t == "resultado"]
    assert resultado["versao"] == 1 and resultado["texto"] == CERTA
    assert resultado["resposta"]["resumo"]["CONFERIDA"] == 1
    assert resultado["resposta"]["citacoes"][0]["dispositivo"]["id"] == "CC:art1"
    assert eventos[-1] == ("final", {"versao": 1})


def test_rn504_perguntar_regenera_e_o_final_aponta_a_versao(tmp_path: Path) -> None:
    eventos = _perguntar(_cliente(_contexto(tmp_path, ModeloFalso([ERRADA, CERTA]))))
    tipos = [t for t, _ in eventos]
    assert ("regenerando", {"versao": 2}) in eventos
    assert [d["versao"] for t, d in eventos if t == "resultado"] == [1, 2]
    assert eventos[-1] == ("final", {"versao": 2}) and tipos.count("final") == 1


def test_rn706_sem_teto_o_perguntar_fica_desligado(tmp_path: Path) -> None:
    modelo = ModeloFalso([CERTA])
    cliente = _cliente(_contexto(tmp_path, modelo, teto=None))
    b = cliente.get("/api/base").json()
    assert b["perguntar_disponivel"] is False and b["extracao_llm"] is False
    assert b["aviso_llm"] == textos.PERGUNTAR_DESLIGADO
    r = cliente.post("/api/perguntar", json={"pergunta": "x"})
    assert r.status_code == 503 and r.json() == {"detalhe": textos.PERGUNTAR_DESLIGADO}
    assert modelo.chamadas == []


def test_rn706_teto_atingido_desliga_e_verificar_fica_so_com_regras(tmp_path: Path) -> None:
    texto = "Conforme o primeiro artigo do CC, vale a regra."
    extrator = ExtratorFalso([LLMCitation("primeiro artigo do CC", "CC", "art. 1", None)])
    ctx = _contexto(tmp_path, ModeloFalso([CERTA]), extrator=extrator)
    cliente = _cliente(ctx)
    b = cliente.get("/api/base").json()
    assert (
        b["perguntar_disponivel"] is True and b["extracao_llm"] is True and b["aviso_llm"] is None
    )
    v = cliente.post("/api/verificar", json={"texto": texto}).json()
    assert [c["metodo_extracao"] for c in v["citacoes"]] == ["LLM"]
    assert ctx.custo is not None
    ctx.custo.registrar("m", Usage(10_000_000, 0))  # 40 dólares: passa do teto
    v = cliente.post("/api/verificar", json={"texto": texto}).json()
    assert [c["estado"] for c in v["citacoes"]] == ["REFERENCIA_GENERICA"]  # só regras
    assert len(extrator.trechos) == 1
    assert cliente.get("/api/base").json()["perguntar_disponivel"] is False
    assert cliente.post("/api/perguntar", json={"pergunta": "x"}).status_code == 503


def test_rn704_perguntar_conta_no_limite_e_no_tamanho(tmp_path: Path) -> None:
    modelo = ModeloFalso([CERTA] * 5)
    cliente = _cliente(_contexto(tmp_path, modelo, limite_requisicoes_por_ip_dia=2))
    assert cliente.post("/api/verificar", json={"texto": "a"}).status_code == 200
    _perguntar(cliente)
    r = cliente.post("/api/perguntar", json={"pergunta": "x"})
    assert r.status_code == 429
    cliente = _cliente(_contexto(tmp_path, modelo, limite_caracteres_entrada=5))
    assert cliente.post("/api/perguntar", json={"pergunta": "123456"}).status_code == 413


def test_rn701_pergunta_e_resposta_fora_do_log(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    resposta = f"{ERRADA} {SENTINELA}"
    modelo = ModeloFalso([resposta, resposta])
    with caplog.at_level(logging.DEBUG):
        _perguntar(_cliente(_contexto(tmp_path, modelo)), f"pergunta {SENTINELA}?")
    assert SENTINELA not in caplog.text


def test_rn701_falha_do_llm_vira_evento_de_erro_sem_texto(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    modelo = ModeloFalso([f"{CERTA} {SENTINELA}"], erro=RuntimeError(SENTINELA))
    with caplog.at_level(logging.DEBUG):
        eventos = _perguntar(_cliente(_contexto(tmp_path, modelo)), f"pergunta {SENTINELA}?")
    assert eventos[-1] == ("erro", {"detalhe": textos.ERRO_PERGUNTAR})
    assert "final" not in [t for t, _ in eventos]
    assert SENTINELA not in caplog.text
    assert "RuntimeError" in caplog.text


def test_rn605_textos_novos_sem_vocabulario_proibido() -> None:
    for t in (textos.PERGUNTAR_DESLIGADO, textos.ERRO_PERGUNTAR):
        assert not any(p in t.lower() for p in textos.VOCABULARIO_PROIBIDO)
