"""Verify-text mode API: RN-502, RN-505, RN-601 to RN-607, RN-701 to RN-704.

Synthetic base from `test_validator` (made-up sentences, no law text, RN-806).
"""

import asyncio
import json
import logging
import re
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from ipsis.api import texts
from ipsis.api.limits import PerIPLimit
from ipsis.api.main import BODY_SLACK_BYTES, ApiContext, create_app
from ipsis.api.middleware import ErrorsWithoutText
from ipsis.api.report_store import Action, ReportStore
from ipsis.api.serialization import VerificationSerializer
from ipsis.config import Config
from ipsis.domain import CitationState
from ipsis.environment import Environment, InvalidConfiguration, load_environment
from ipsis.validator.explanations import ERROR_NAMES, WARNING_NAMES
from ipsis.validator.index import BaseIndex
from ipsis.validator.validation import Validator
from tests.conftest import FakeLookup
from tests.test_validator import BASE, F_ART1, F_ART2, F_REPEATED, _repo

PROVIDER = "ProvedorDeTeste"
SENTINEL = "frase sentinela que nao pode aparecer em log"


class Clock:
    def __init__(self) -> None:
        self.day = date(2026, 12, 2)

    def __call__(self) -> date:
        return self.day


@pytest.fixture
def clock() -> Clock:
    return Clock()


def _context(tmp_path: Path, clock: Clock, **config: Any) -> ApiContext:
    cfg = Config(**config)
    environment = Environment(
        PROVIDER, reports_path=tmp_path / "r.sqlite", frontend_dir=tmp_path / "sem"
    )
    return ApiContext(
        Validator(BaseIndex(_repo()), FakeLookup(None), cfg),
        environment,
        PerIPLimit(cfg.max_requests_per_ip_per_day, clock),
        ReportStore(environment.reports_path),
        clock,
    )


@pytest.fixture
def ctx(tmp_path: Path, clock: Clock) -> ApiContext:
    return _context(tmp_path, clock)


@pytest.fixture
def client(ctx: ApiContext) -> TestClient:
    return TestClient(create_app(ctx), raise_server_exceptions=False)


def _verify(client: TestClient, text: str, **kw: Any) -> Any:
    r = client.post("/api/verificar", json={"texto": text}, **kw)
    assert r.status_code == 200, r.text
    return r.json()


def test_rn603_rn604_rn702_base(client: TestClient) -> None:
    b = client.get("/api/base").json()
    assert b["data_base"] == BASE.isoformat()
    assert b["aviso_resultados"] == (
        "Conferida significa que o dispositivo existe, está vigente na data da base e, quando há "
        "trecho entre aspas, que ele confere com o texto oficial. Não significa que o argumento "
        "esteja correto. A responsabilidade pela peça é de quem a assina."
    )
    assert b["aviso_privacidade"] == (
        "Não cole dados pessoais de clientes. O texto pode ser enviado ao provedor de LLM "
        f"{PROVIDER}."
    )
    assert [x["rotulo"] for x in b["estados"]] == [
        "Conferida",
        "Corrigida",
        "Divergente",
        "Fora da base",
        "Referência genérica",
    ]
    assert b["limite_caracteres"] == 10_000


def test_rn702_api_does_not_start_without_provider() -> None:
    with pytest.raises(InvalidConfiguration):
        load_environment({})
    with pytest.raises(InvalidConfiguration):
        load_environment({"IPSIS_LLM_PROVEDOR": "  "})
    assert load_environment({"IPSIS_LLM_PROVEDOR": "anthropic"}).llm_provider == "Anthropic"


def test_rn607_summary_counts_by_state(client: TestClient) -> None:
    text = f"O art. 1º do CC, o art. 99 do CC e o art. 1º do CC, “{F_ART2}”. Veja o CC."
    v = _verify(client, text)
    assert v["data_base"] == BASE.isoformat()
    count = dict.fromkeys(CitationState, 0)
    for c in v["citacoes"]:
        count[CitationState(c["estado"])] += 1
    assert v["resumo"] == {k.value: n for k, n in count.items()}
    assert set(v["resumo"]) == {e.value for e in CitationState}
    assert v["resumo"]["CORRIGIDA"] == 1 and v["resumo"]["REFERENCIA_GENERICA"] == 1


def test_rn502_rn505_correction_with_position_and_corrected_text(client: TestClient) -> None:
    text = f"Segundo o art. 1º do CC, “{F_ART2}”."
    v = _verify(client, text)
    (c,) = v["citacoes"]
    assert c["estado"] == "CORRIGIDA" and c["rotulo"] == "Corrigida"
    corr = c["correcao"]
    assert text[corr["inicio"] : corr["fim"]] == corr["original"]
    assert v["texto_corrigido"] == text[: corr["inicio"]] + corr["novo"] + text[corr["fim"] :]
    assert [e["codigo"] for e in c["erros"]] == ["T3"]
    assert c["erros"][0]["nome"] == "Número trocado"


def test_rn505_t5_position_is_the_text_between_quotes(client: TestClient) -> None:
    words = F_ART1.split()
    changed_tree = " ".join(words[:5] + words[6:])
    text = f"O art. 1º do CC diz “{changed_tree}”."
    v = _verify(client, text)
    corr = v["citacoes"][0]["correcao"]
    assert corr["motivo"] == "T5"
    assert text[corr["inicio"] : corr["fim"]] == changed_tree


def test_rn602_detail_has_official_text_link_and_candidates(client: TestClient) -> None:
    v = _verify(client, f"Segundo o art. 1º do CC, “{F_ART2}”.")
    d = v["citacoes"][0]["dispositivo"]
    assert d["id"] == "CC:art2" and d["url_fonte"] == "u" and d["status"] == "VIGENTE"
    assert d["linhas"][0]["texto"] == F_ART2
    assert [x["id"] for x in d["linhas"]] == ["CC:art2", "CC:art2.par1"]
    assert [x["nivel"] for x in d["linhas"]] == [0, 1]
    # DIVERGENTE with candidates (T2: missing article, neighbor candidates).
    v = _verify(client, "Veja o art. 99 do CC.")
    (c,) = v["citacoes"]
    assert c["estado"] == "DIVERGENTE" and c["dispositivo"] is None
    assert c["candidatos"] and all(x["linhas"] for x in c["candidatos"])
    assert len(c["candidatos"]) <= Config().max_candidates


def test_rn602_detail_built_once_per_response(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two citations of the same missing article share candidates: each detail is built once
    per response, and the output repeats it unchanged."""
    built: list[str] = []
    original = VerificationSerializer._build_detail

    def counting(self: VerificationSerializer, provision_id: str) -> Any:
        built.append(provision_id)
        return original(self, provision_id)

    monkeypatch.setattr(VerificationSerializer, "_build_detail", counting)
    v = _verify(client, "Veja o art. 99 do CC. De novo, o art. 99 do CC.")
    first, second = v["citacoes"]
    assert first["candidatos"] and first["candidatos"] == second["candidatos"]
    assert len(built) == len(set(built)) == len(first["candidatos"])
    _verify(client, "Veja o art. 99 do CC.")  # a new response builds them again
    assert len(built) == 2 * len(first["candidatos"])


def test_rn704_limit_per_ip_per_day(tmp_path: Path, clock: Clock) -> None:
    ctx = _context(tmp_path, clock, max_requests_per_ip_per_day=2)
    client = TestClient(create_app(ctx))
    for _ in range(2):
        assert client.post("/api/verificar", json={"texto": "nada"}).status_code == 200
    r = client.post("/api/verificar", json={"texto": "nada"})
    assert r.status_code == 429 and "2" in r.json()["detalhe"]
    clock.day += timedelta(days=1)
    assert client.post("/api/verificar", json={"texto": "nada"}).status_code == 200


def test_rn704_x_forwarded_for_only_with_trusted_proxy(tmp_path: Path, clock: Clock) -> None:
    ctx = _context(tmp_path, clock, max_requests_per_ip_per_day=1)
    client = TestClient(create_app(ctx))
    fake = {"X-Forwarded-For": "1.1.1.1"}
    assert client.post("/api/verificar", json={"texto": "a"}, headers=fake).status_code == 200
    other = {"X-Forwarded-For": "2.2.2.2"}
    # Without a trusted proxy the header is ignored: it is the same IP.
    assert client.post("/api/verificar", json={"texto": "a"}, headers=other).status_code == 429

    ctx = _context(tmp_path, clock, max_requests_per_ip_per_day=1)
    ctx.environment = Environment(PROVIDER, trust_proxy=True, frontend_dir=tmp_path / "sem")
    client = TestClient(create_app(ctx))
    one = {"X-Forwarded-For": "9.9.9.9, 1.1.1.1"}
    two = {"X-Forwarded-For": "9.9.9.9, 2.2.2.2"}
    assert client.post("/api/verificar", json={"texto": "a"}, headers=one).status_code == 200
    assert client.post("/api/verificar", json={"texto": "a"}, headers=two).status_code == 200
    assert client.post("/api/verificar", json={"texto": "a"}, headers=one).status_code == 429


def test_rn704_long_input_does_not_spend_the_quota(tmp_path: Path, clock: Clock) -> None:
    ctx = _context(tmp_path, clock, max_input_characters=20, max_requests_per_ip_per_day=1)
    client = TestClient(create_app(ctx))
    assert client.post("/api/verificar", json={"texto": "x" * 21}).status_code == 413
    assert client.post("/api/verificar", json={"texto": "x"}).status_code == 200
    assert client.post("/api/verificar", json={"texto": "x"}).status_code == 429


def test_rn704_input_above_the_limit(tmp_path: Path, clock: Clock) -> None:
    ctx = _context(tmp_path, clock, max_input_characters=20)
    client = TestClient(create_app(ctx))
    assert client.post("/api/verificar", json={"texto": "x" * 20}).status_code == 200
    r = client.post("/api/verificar", json={"texto": "x" * 21})
    assert r.status_code == 413 and "20" in r.json()["detalhe"]
    # A body much larger than the limit is refused before the JSON is read.
    r = client.post(
        "/api/verificar", content=b"{" + b"x" * 2000, headers={"content-type": "application/json"}
    )
    assert r.status_code == 413  # without the body limit it would be 422 (invalid JSON)


def test_rn701_text_does_not_go_to_the_log(
    client: TestClient, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    caplog.set_level(logging.DEBUG)
    _verify(client, f"O art. 1º do CC diz “{SENTINEL}”.")

    def fail(*_: object, **__: object) -> None:
        raise ValueError(SENTINEL)

    monkeypatch.setattr(Validator, "check_text", fail)
    # Client that re-raises whatever escapes the app, as the server (uvicorn) would log it.
    client = TestClient(client.app, raise_server_exceptions=True)
    r = client.post("/api/verificar", json={"texto": SENTINEL})
    assert r.status_code == 500 and SENTINEL not in r.text
    assert caplog.records, "o erro deve ser registrado (só o tipo)"
    for rec in caplog.records:
        assert SENTINEL not in rec.getMessage()
        assert rec.exc_info is None or SENTINEL not in str(rec.exc_info[1])


def test_rn701_input_error_does_not_echo_text(client: TestClient) -> None:
    for body in (
        {"texto": 123, "outro": SENTINEL},
        {"texto": SENTINEL, "extra": 1},
        {"txt": SENTINEL},
    ):
        r = client.post("/api/verificar", json=body)
        assert r.status_code == 422 and SENTINEL not in r.text


def test_rn703_report_stores_only_allowed_fields(client: TestClient, ctx: ApiContext) -> None:
    request = {
        "dispositivo_id": "CC:art2",
        "estado": "CORRIGIDA",
        "erros": ["T3"],
        "acao": "ACEITAR",
    }
    assert client.post("/api/reportes", json=request).status_code == 204
    (r,) = ctx.reports.list_all()
    assert (r.provision_id, r.state, r.errors, r.action, r.reported_on) == (
        "CC:art2",
        CitationState.CORRIGIDA,
        ("T3",),
        Action.ACCEPT,
        date(2026, 12, 2),
    )
    # No text gets in: an extra field, a missing provision or an ID with text is refused.
    for bad_value in (
        {**request, "texto": SENTINEL},
        {**request, "dispositivo_id": "CC:art999"},
        {**request, "dispositivo_id": SENTINEL},
        {**request, "acao": "OUTRA"},
    ):
        resp = client.post("/api/reportes", json=bad_value)
        assert resp.status_code == 422 and SENTINEL not in resp.text
    assert len(ctx.reports.list_all()) == 1


def test_rn605_api_texts_without_forbidden_vocabulary() -> None:
    fixed = [v for k, v in vars(texts).items() if k.isupper() and isinstance(v, str)]
    fixed += [*texts.STATE_LABELS.values(), *ERROR_NAMES.values()]
    fixed += list(WARNING_NAMES.values())
    for t in fixed:
        for forbidden_word in texts.FORBIDDEN_WORDS:
            assert forbidden_word not in t.lower(), t


def test_rn704_chunked_body_also_has_a_limit(tmp_path: Path, clock: Clock) -> None:
    ctx = _context(tmp_path, clock, max_input_characters=20)
    client = TestClient(create_app(ctx))

    def pieces() -> Any:
        yield b'{"texto": "'
        for _ in range(100):
            yield b"x" * 50
        yield b'"}'

    r = client.post(
        "/api/verificar", content=pieces(), headers={"content-type": "application/json"}
    )
    assert r.status_code == 413


def test_rn704_ipv6_counts_per_64_block(tmp_path: Path, clock: Clock) -> None:
    ctx = _context(tmp_path, clock, max_requests_per_ip_per_day=1)
    ctx.environment = Environment(PROVIDER, trust_proxy=True, frontend_dir=tmp_path / "sem")
    client = TestClient(create_app(ctx))

    def post(ip: str) -> int:
        h = {"X-Forwarded-For": ip}
        return client.post("/api/verificar", json={"texto": "a"}, headers=h).status_code

    assert post("2001:db8:1:2::1") == 200
    assert post("2001:db8:1:2::ffff") == 429  # same /64
    assert post("2001:db8:1:3::1") == 200


def test_rn704_ipv4_mapped_ipv6_counts_per_ipv4_address(tmp_path: Path, clock: Clock) -> None:
    """A dual-stack socket reports IPv4 clients as ::ffff:a.b.c.d; all of them sit in one /64,
    so they must count by their IPv4 address, not as a single IPv6 block."""
    ctx = _context(tmp_path, clock, max_requests_per_ip_per_day=1)
    ctx.environment = Environment(PROVIDER, trust_proxy=True, frontend_dir=tmp_path / "sem")
    client = TestClient(create_app(ctx))

    def post(ip: str) -> int:
        h = {"X-Forwarded-For": ip}
        return client.post("/api/verificar", json={"texto": "a"}, headers=h).status_code

    assert post("::ffff:1.1.1.1") == 200
    assert post("::ffff:2.2.2.2") == 200  # another client, not the same /64
    assert post("1.1.1.1") == 429  # the same client, written as plain IPv4


def test_rn703_reports_have_a_per_ip_limit(tmp_path: Path, clock: Clock) -> None:
    ctx = _context(tmp_path, clock)
    ctx.report_limit = PerIPLimit(1, clock)
    client = TestClient(create_app(ctx))
    request = {
        "dispositivo_id": "CC:art2",
        "estado": "CORRIGIDA",
        "erros": ["T3"],
        "acao": "ACEITAR",
    }
    assert client.post("/api/reportes", json=request).status_code == 204
    assert client.post("/api/reportes", json=request).status_code == 429
    assert len(ctx.reports.list_all()) == 1


# --- Surviving mutants of RN-5xx/RN-6xx ---------------------------------------------------------


def test_rn407_rn607_fora_da_base_is_not_counted_as_divergente(client: TestClient) -> None:
    """RN-407: "Esse estado não conta como divergência na interface". RN-607: the top of the
    result shows the count of citations by state."""
    v = _verify(client, "Veja o art. 1º da Lei nº 9.999/1999.")
    (c,) = v["citacoes"]
    assert (c["estado"], c["rotulo"]) == ("FORA_DA_BASE", "Fora da base")
    assert v["resumo"]["FORA_DA_BASE"] == 1 and v["resumo"]["DIVERGENTE"] == 0


def test_rn502_rn602_t5_response_has_original_new_errors_and_warning(client: TestClient) -> None:
    """RN-502: the correction keeps `original` and `novo`. RN-602: the user sees the errors and
    the correction. RN-402, step 5c: with `alterado_por`, "entram também T6 e o aviso
    REDACAO_ALTERADA". RN-602 does not list the warnings: that they reach the response is the
    API contract (the `avisos` field of section 4, shown by the frontend's detail)."""
    words = F_ART2.split()
    light = " ".join(words[:3] + words[4:])  # one inner word removed; CC:art2 has amended_by
    text = f"O art. 2º do CC diz “{light}”."
    v = _verify(client, text)
    (c,) = v["citacoes"]
    corr = c["correcao"]
    assert (corr["original"], corr["novo"], corr["dispositivo_id"]) == (light, F_ART2, "CC:art2")
    assert v["texto_corrigido"] == f"O art. 2º do CC diz “{F_ART2}”."
    assert [e["codigo"] for e in c["erros"]] == ["T5", "T6"]
    assert [w["codigo"] for w in c["avisos"]] == ["REDACAO_ALTERADA"]


def test_rn602_error_names_are_the_ones_of_the_types_of_error_table() -> None:
    """RN-602: "erros em linguagem simples"; section 2 of the RN names each code. The table is
    read from the RN itself, so the test follows the document."""
    rn = (Path(__file__).parents[2] / "docs" / "regras-de-negocio.md").read_text()
    section = rn.split("## 2. Tipos de erro", 1)[1].split("\n## ", 1)[0]
    table = dict(re.findall(r"^\| (T[1-9]) \| ([^|]+?) \|", section, flags=re.M))
    assert len(table) == 9, "precondition: the section 2 table was not read"
    assert table == ERROR_NAMES


def test_rn406_rn602_response_shows_every_provision_that_matches(client: TestClient) -> None:
    """RN-406: "Se dois ou mais atenderem, o resultado é DIVERGENTE, com esses dispositivos como
    candidatos." RN-602: the user sees the candidates. F_REPEATED is in CC:art3 and CC:art5;
    RN-406 fixes no order between them."""
    v = _verify(client, f"Veja o art. 99 do CC, “{F_REPEATED}”.")
    (c,) = v["citacoes"]
    assert c["estado"] == "DIVERGENTE"
    assert set([x["id"] for x in c["candidatos"]][:2]) == {"CC:art3", "CC:art5"}


def test_rn602_official_text_keeps_the_order_of_the_source(client: TestClient) -> None:
    """RN-602: the official text of the provision; RN-105 keeps each child's order. In CC:art8
    of the synthetic base the sole paragraph comes before clause I, so the source order is not
    the order of the IDs."""
    v = _verify(client, "Veja o art. 8º do CC.")
    lines = v["citacoes"][0]["dispositivo"]["linhas"]
    assert [x["id"] for x in lines] == ["CC:art8", "CC:art8.parunico", "CC:art8.inc1"]


# --- Surviving mutants of RN-7xx -----------------------------------------------------------------


def test_rn701_failure_after_the_response_starts_keeps_the_text_out_of_the_log(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """RN-701: "Textos enviados e respostas geradas NÃO DEVEM ser persistidos, nem em log". An
    exception that escapes the app is logged by the server with its message, so none may escape,
    even when the response has already started."""

    async def app(scope: Any, receive: Any, send: Any) -> None:
        await send({"type": "http.response.start", "status": 200, "headers": []})
        raise ValueError(SENTINEL)

    async def receive() -> Any:
        return {"type": "http.disconnect"}

    sent: list[Any] = []

    async def send(message: Any) -> None:
        sent.append(message)

    with caplog.at_level(logging.DEBUG):
        asyncio.run(ErrorsWithoutText(app)({"type": "http"}, receive, send))  # nothing escapes
    assert "ValueError" in caplog.text and SENTINEL not in caplog.text
    assert [m["type"] for m in sent] == ["http.response.start"]  # no second start


def test_rn703_report_keeps_every_error_type(client: TestClient, ctx: ApiContext) -> None:
    """RN-703: "o sistema guarda só `dispositivo_id`, estado, tipos de erro, ação e data"."""
    request = {
        "dispositivo_id": "CC:art2",
        "estado": "CORRIGIDA",
        "erros": ["T3", "T5"],
        "acao": "REPORTAR",
    }
    assert client.post("/api/reportes", json=request).status_code == 204
    (r,) = ctx.reports.list_all()
    assert r.errors == ("T3", "T5")


def test_rn704_the_proxy_address_is_the_same_ip_with_or_without_earlier_ones(
    tmp_path: Path, clock: Clock
) -> None:
    """RN-704: "Cada IP pode fazer até `LIMITE_REQUISICOES_POR_IP_DIA` requisições por dia". The
    proxy appends ", <address>" to what the client sent, and that space is not part of the IP."""
    ctx = _context(tmp_path, clock, max_requests_per_ip_per_day=1)
    ctx.environment = Environment(PROVIDER, trust_proxy=True, frontend_dir=tmp_path / "sem")
    client = TestClient(create_app(ctx))

    def post(forwarded: str) -> int:
        h = {"X-Forwarded-For": forwarded}
        return client.post("/api/verificar", json={"texto": "a"}, headers=h).status_code

    assert post("1.1.1.1") == 200
    assert post("9.9.9.9, 2.2.2.2") == 200, "precondition: the header is not read"
    assert post("9.9.9.9, 1.1.1.1") == 429


def test_rn704_the_input_limit_counts_characters_not_bytes(tmp_path: Path, clock: Clock) -> None:
    """RN-704: "cada entrada tem até `LIMITE_CARACTERES_ENTRADA` caracteres"."""
    ctx = _context(tmp_path, clock, max_input_characters=20)
    client = TestClient(create_app(ctx))
    assert client.post("/api/verificar", json={"texto": "é" * 20}).status_code == 200


def test_rn704_surrounding_spaces_are_characters_of_the_input(tmp_path: Path, clock: Clock) -> None:
    """RN-704: "cada entrada tem até `LIMITE_CARACTERES_ENTRADA` caracteres"."""
    ctx = _context(tmp_path, clock, max_input_characters=20)
    client = TestClient(create_app(ctx))
    text = " " + "x" * 19 + " "
    assert client.post("/api/verificar", json={"texto": text}).status_code == 413


def test_rn704_input_at_the_limit_is_accepted_however_the_json_escapes_it(
    tmp_path: Path, clock: Clock
) -> None:
    """RN-704: "cada entrada tem até `LIMITE_CARACTERES_ENTRADA` caracteres". A character outside
    the basic plane takes 12 bytes in escaped JSON; the body limit must leave room for it. The
    limit is large enough that the body's fixed slack cannot make up for fewer bytes per
    character."""
    limit = 2000
    ctx = _context(tmp_path, clock, max_input_characters=limit)
    client = TestClient(create_app(ctx))
    body = json.dumps({"texto": "\U0001f600" * limit}, ensure_ascii=True).encode()
    assert len(body) > limit * 11 + BODY_SLACK_BYTES, "precondition: 11 bytes would be enough"
    r = client.post("/api/verificar", content=body, headers={"content-type": "application/json"})
    assert r.status_code == 200, r.text


def test_rn704_the_interface_gets_the_configured_input_limit(tmp_path: Path, clock: Clock) -> None:
    """RN-704: the limit is the parameter `LIMITE_CARACTERES_ENTRADA`, not its initial value."""
    ctx = _context(tmp_path, clock, max_input_characters=20)
    client = TestClient(create_app(ctx))
    assert client.get("/api/base").json()["limite_caracteres"] == 20
