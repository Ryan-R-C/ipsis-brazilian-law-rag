"""Ask mode API and the cost cap: RN-504, RN-606, RN-701, RN-704, RN-706.

Fake LLM; synthetic base from `test_validator` (made-up sentences, no law text, RN-806).
"""

import json
import logging
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from ipsis.api import texts
from ipsis.api.cost import CostControl
from ipsis.api.limits import PerIPLimit
from ipsis.api.main import ApiContext, create_app
from ipsis.api.report_store import ReportStore
from ipsis.citations.extraction import LLMCitation
from ipsis.config import Config
from ipsis.environment import Environment
from ipsis.llm import Prices, Usage
from ipsis.rag.assistant import Assistant
from ipsis.rag.search import HybridSearch
from ipsis.validator.index import BaseIndex
from ipsis.validator.validation import Validator
from tests.conftest import FakeLookup
from tests.test_rag_assistant import RIGHT, WRONG, FakeModel
from tests.test_validator import _repo
from tests.test_validator_search import FakeExtractorLLM

DAY = date(2026, 12, 2)
SENTINEL = "frase sentinela que nao pode aparecer em log"
PRICES = {"m": Prices(input_usd_mtok=4.0, output_usd_mtok=20.0)}


def _context(
    tmp_path: Path,
    model: FakeModel,
    *,
    cap: float | None = 10.0,
    extractor: FakeExtractorLLM | None = None,
    **config: Any,
) -> ApiContext:
    cfg = Config(**config)
    index = BaseIndex(_repo())
    validator = Validator(index, FakeLookup(None), cfg)
    cost = CostControl(cap, tmp_path / "custo.sqlite", PRICES, lambda: DAY)
    environment = Environment(
        "ProvedorDeTeste", reports_path=tmp_path / "r.sqlite", frontend_dir=tmp_path / "sem"
    )
    return ApiContext(
        validator,
        environment,
        PerIPLimit(cfg.max_requests_per_ip_per_day, lambda: DAY),
        ReportStore(environment.reports_path),
        lambda: DAY,
        assistant=Assistant(
            validator, HybridSearch(index), model, extractor, llm_available=cost.available
        ),
        cost=cost,
        extractor=extractor,
    )


def _client(ctx: ApiContext) -> TestClient:
    return TestClient(create_app(ctx), raise_server_exceptions=True)


def _sse(body: str) -> list[tuple[str, Any]]:
    events = []
    for block in body.strip().split("\n\n"):
        rows = dict(row.split(": ", 1) for row in block.split("\n"))
        events.append((rows["event"], json.loads(rows["data"])))
    return events


def _ask(client: TestClient, question: str = "o gato azul pula?") -> list[tuple[str, Any]]:
    r = client.post("/api/perguntar", json={"pergunta": question})
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/event-stream")
    return _sse(r.text)


def test_rn606_ask_over_sse(tmp_path: Path) -> None:
    events = _ask(_client(_context(tmp_path, FakeModel([RIGHT]))))
    types = [t for t, _ in events]
    assert types[0] == "texto" and "conferindo" in types
    assert types.index("conferindo") < types.index("resultado")
    assert types[-2:] == ["resultado", "final"]
    assert "".join(d["delta"] for t, d in events if t == "texto") == RIGHT
    (result,) = [d for t, d in events if t == "resultado"]
    assert result["versao"] == 1 and result["texto"] == RIGHT
    assert result["resposta"]["resumo"]["CONFERIDA"] == 1
    assert result["resposta"]["citacoes"][0]["dispositivo"]["id"] == "CC:art1"
    assert events[-1] == ("final", {"versao": 1})


def test_rn504_ask_regenerates_and_the_final_event_points_to_the_version(tmp_path: Path) -> None:
    events = _ask(_client(_context(tmp_path, FakeModel([WRONG, RIGHT]))))
    types = [t for t, _ in events]
    assert ("regenerando", {"versao": 2}) in events
    assert [d["versao"] for t, d in events if t == "resultado"] == [1, 2]
    assert events[-1] == ("final", {"versao": 2}) and types.count("final") == 1


def test_rn706_without_cap_ask_stays_off(tmp_path: Path) -> None:
    model = FakeModel([RIGHT])
    client = _client(_context(tmp_path, model, cap=None))
    b = client.get("/api/base").json()
    assert b["perguntar_disponivel"] is False and b["extracao_llm"] is False
    assert b["aviso_llm"] == texts.ASK_DISABLED
    r = client.post("/api/perguntar", json={"pergunta": "x"})
    assert r.status_code == 503 and r.json() == {"detalhe": texts.ASK_DISABLED}
    assert model.calls == []


def test_rn706_cap_reached_turns_off_and_verify_keeps_only_rules(tmp_path: Path) -> None:
    text = "Conforme o primeiro artigo do CC, vale a regra."
    extractor = FakeExtractorLLM([LLMCitation("primeiro artigo do CC", "CC", "art. 1", None)])
    ctx = _context(tmp_path, FakeModel([RIGHT]), extractor=extractor)
    client = _client(ctx)
    b = client.get("/api/base").json()
    assert (
        b["perguntar_disponivel"] is True and b["extracao_llm"] is True and b["aviso_llm"] is None
    )
    v = client.post("/api/verificar", json={"texto": text}).json()
    assert [c["metodo_extracao"] for c in v["citacoes"]] == ["LLM"]
    assert ctx.cost is not None
    ctx.cost.record("m", Usage(10_000_000, 0))  # 40 dollars: above the cap
    v = client.post("/api/verificar", json={"texto": text}).json()
    assert [c["estado"] for c in v["citacoes"]] == ["REFERENCIA_GENERICA"]  # rules only
    assert len(extractor.spans) == 1
    assert client.get("/api/base").json()["perguntar_disponivel"] is False
    assert client.post("/api/perguntar", json={"pergunta": "x"}).status_code == 503


def test_rn704_ask_counts_toward_the_limit_and_the_size(tmp_path: Path) -> None:
    model = FakeModel([RIGHT] * 5)
    client = _client(_context(tmp_path, model, max_requests_per_ip_per_day=2))
    assert client.post("/api/verificar", json={"texto": "a"}).status_code == 200
    _ask(client)
    r = client.post("/api/perguntar", json={"pergunta": "x"})
    assert r.status_code == 429
    client = _client(_context(tmp_path, model, max_input_characters=5))
    assert client.post("/api/perguntar", json={"pergunta": "123456"}).status_code == 413


def test_rn701_question_and_answer_out_of_the_log(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    response = f"{WRONG} {SENTINEL}"
    model = FakeModel([response, response])
    with caplog.at_level(logging.DEBUG):
        _ask(_client(_context(tmp_path, model)), f"pergunta {SENTINEL}?")
    assert SENTINEL not in caplog.text


def test_rn701_llm_failure_becomes_error_event_without_text(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    model = FakeModel([f"{RIGHT} {SENTINEL}"], error=RuntimeError(SENTINEL))
    with caplog.at_level(logging.DEBUG):
        events = _ask(_client(_context(tmp_path, model)), f"pergunta {SENTINEL}?")
    assert events[-1] == ("erro", {"detalhe": texts.ASK_ERROR})
    assert "final" not in [t for t, _ in events]
    assert SENTINEL not in caplog.text
    assert "RuntimeError" in caplog.text


def test_rn605_new_texts_without_forbidden_vocabulary() -> None:
    for t in (texts.ASK_DISABLED, texts.ASK_ERROR):
        assert not any(p in t.lower() for p in texts.FORBIDDEN_WORDS)


# --- Surviving mutants of RN-7xx -----------------------------------------------------------------


def test_rn704_ask_input_limit_counts_characters_not_bytes(tmp_path: Path) -> None:
    """RN-704: "cada entrada tem até `LIMITE_CARACTERES_ENTRADA` caracteres"."""
    client = _client(_context(tmp_path, FakeModel([RIGHT]), max_input_characters=5))
    assert client.post("/api/perguntar", json={"pergunta": "é" * 5}).status_code == 200
