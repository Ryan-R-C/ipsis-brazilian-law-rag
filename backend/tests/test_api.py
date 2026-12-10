"""API do modo Verificar texto: RN-502, RN-505, RN-601 a RN-607, RN-701 a RN-704.

Base sintética de `test_validador` (frases inventadas, sem texto de lei, RN-806).
"""

import logging
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from ipsis.api import textos
from ipsis.api.limites import LimitePorIP
from ipsis.api.main import Contexto, criar_app
from ipsis.api.reportes import Acao, Reportes
from ipsis.api.serialization import VerificationSerializer
from ipsis.config import Config
from ipsis.domain import CitationState
from ipsis.environment import Environment, InvalidConfiguration, load_environment
from ipsis.validator.explanations import NOMES_DE_AVISO, NOMES_DE_ERRO
from ipsis.validator.index import IndiceBase
from ipsis.validator.validation import Validador
from tests.conftest import ConsultaFalsa
from tests.test_validador import BASE, F_ART1, F_ART2, _repo

PROVEDOR = "ProvedorDeTeste"
SENTINELA = "frase sentinela que nao pode aparecer em log"


class Relogio:
    def __init__(self) -> None:
        self.dia = date(2026, 12, 2)

    def __call__(self) -> date:
        return self.dia


@pytest.fixture
def relogio() -> Relogio:
    return Relogio()


def _contexto(tmp_path: Path, relogio: Relogio, **config: Any) -> Contexto:
    cfg = Config(**config)
    ambiente = Environment(
        PROVEDOR, reports_path=tmp_path / "r.sqlite", frontend_dir=tmp_path / "sem"
    )
    return Contexto(
        Validador(IndiceBase(_repo()), ConsultaFalsa(None), cfg),
        ambiente,
        LimitePorIP(cfg.limite_requisicoes_por_ip_dia, relogio),
        Reportes(ambiente.reports_path),
        relogio,
    )


@pytest.fixture
def ctx(tmp_path: Path, relogio: Relogio) -> Contexto:
    return _contexto(tmp_path, relogio)


@pytest.fixture
def cliente(ctx: Contexto) -> TestClient:
    return TestClient(criar_app(ctx), raise_server_exceptions=False)


def _verificar(cliente: TestClient, texto: str, **kw: Any) -> Any:
    r = cliente.post("/api/verificar", json={"texto": texto}, **kw)
    assert r.status_code == 200, r.text
    return r.json()


def test_rn603_rn604_rn702_base(cliente: TestClient) -> None:
    b = cliente.get("/api/base").json()
    assert b["data_base"] == BASE.isoformat()
    assert b["aviso_resultados"] == (
        "Conferida significa que o dispositivo existe, está vigente na data da base e, quando há "
        "trecho entre aspas, que ele confere com o texto oficial. Não significa que o argumento "
        "esteja correto. A responsabilidade pela peça é de quem a assina."
    )
    assert b["aviso_privacidade"] == (
        "Não cole dados pessoais de clientes. O texto pode ser enviado ao provedor de LLM "
        f"{PROVEDOR}."
    )
    assert [x["rotulo"] for x in b["estados"]] == [
        "Conferida",
        "Corrigida",
        "Divergente",
        "Fora da base",
        "Referência genérica",
    ]
    assert b["limite_caracteres"] == 10_000


def test_rn702_api_nao_sobe_sem_provedor() -> None:
    with pytest.raises(InvalidConfiguration):
        load_environment({})
    with pytest.raises(InvalidConfiguration):
        load_environment({"IPSIS_LLM_PROVEDOR": "  "})
    assert load_environment({"IPSIS_LLM_PROVEDOR": "anthropic"}).llm_provider == "Anthropic"


def test_rn607_resumo_conta_por_estado(cliente: TestClient) -> None:
    texto = f"O art. 1º do CC, o art. 99 do CC e o art. 1º do CC, “{F_ART2}”. Veja o CC."
    v = _verificar(cliente, texto)
    assert v["data_base"] == BASE.isoformat()
    contagem = dict.fromkeys(CitationState, 0)
    for c in v["citacoes"]:
        contagem[CitationState(c["estado"])] += 1
    assert v["resumo"] == {k.value: n for k, n in contagem.items()}
    assert set(v["resumo"]) == {e.value for e in CitationState}
    assert v["resumo"]["CORRIGIDA"] == 1 and v["resumo"]["REFERENCIA_GENERICA"] == 1


def test_rn502_rn505_correcao_com_posicao_e_texto_corrigido(cliente: TestClient) -> None:
    texto = f"Segundo o art. 1º do CC, “{F_ART2}”."
    v = _verificar(cliente, texto)
    (c,) = v["citacoes"]
    assert c["estado"] == "CORRIGIDA" and c["rotulo"] == "Corrigida"
    corr = c["correcao"]
    assert texto[corr["inicio"] : corr["fim"]] == corr["original"]
    assert v["texto_corrigido"] == texto[: corr["inicio"]] + corr["novo"] + texto[corr["fim"] :]
    assert [e["codigo"] for e in c["erros"]] == ["T3"]
    assert c["erros"][0]["nome"] == "Número trocado"


def test_rn505_t5_posicao_e_o_texto_entre_aspas(cliente: TestClient) -> None:
    palavras = F_ART1.split()
    alterado = " ".join(palavras[:5] + palavras[6:])
    texto = f"O art. 1º do CC diz “{alterado}”."
    v = _verificar(cliente, texto)
    corr = v["citacoes"][0]["correcao"]
    assert corr["motivo"] == "T5"
    assert texto[corr["inicio"] : corr["fim"]] == alterado


def test_rn602_detalhe_traz_texto_oficial_link_e_candidatos(cliente: TestClient) -> None:
    v = _verificar(cliente, f"Segundo o art. 1º do CC, “{F_ART2}”.")
    d = v["citacoes"][0]["dispositivo"]
    assert d["id"] == "CC:art2" and d["url_fonte"] == "u" and d["status"] == "VIGENTE"
    assert d["linhas"][0]["texto"] == F_ART2
    assert [x["id"] for x in d["linhas"]] == ["CC:art2", "CC:art2.par1"]
    assert [x["nivel"] for x in d["linhas"]] == [0, 1]
    # DIVERGENTE com candidatos (T2: artigo inexistente, candidatos vizinhos).
    v = _verificar(cliente, "Veja o art. 99 do CC.")
    (c,) = v["citacoes"]
    assert c["estado"] == "DIVERGENTE" and c["dispositivo"] is None
    assert c["candidatos"] and all(x["linhas"] for x in c["candidatos"])
    assert len(c["candidatos"]) <= Config().max_candidatos


def test_rn602_detail_built_once_per_response(
    cliente: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two citations of the same missing article share candidates: each detail is built once
    per response, and the output repeats it unchanged."""
    built: list[str] = []
    original = VerificationSerializer._build_detail

    def counting(self: VerificationSerializer, provision_id: str) -> Any:
        built.append(provision_id)
        return original(self, provision_id)

    monkeypatch.setattr(VerificationSerializer, "_build_detail", counting)
    v = _verificar(cliente, "Veja o art. 99 do CC. De novo, o art. 99 do CC.")
    first, second = v["citacoes"]
    assert first["candidatos"] and first["candidatos"] == second["candidatos"]
    assert len(built) == len(set(built)) == len(first["candidatos"])
    _verificar(cliente, "Veja o art. 99 do CC.")  # a new response builds them again
    assert len(built) == 2 * len(first["candidatos"])


def test_rn704_limite_por_ip_por_dia(tmp_path: Path, relogio: Relogio) -> None:
    ctx = _contexto(tmp_path, relogio, limite_requisicoes_por_ip_dia=2)
    cliente = TestClient(criar_app(ctx))
    for _ in range(2):
        assert cliente.post("/api/verificar", json={"texto": "nada"}).status_code == 200
    r = cliente.post("/api/verificar", json={"texto": "nada"})
    assert r.status_code == 429 and "2" in r.json()["detalhe"]
    relogio.dia += timedelta(days=1)
    assert cliente.post("/api/verificar", json={"texto": "nada"}).status_code == 200


def test_rn704_x_forwarded_for_so_com_proxy_confiavel(tmp_path: Path, relogio: Relogio) -> None:
    ctx = _contexto(tmp_path, relogio, limite_requisicoes_por_ip_dia=1)
    cliente = TestClient(criar_app(ctx))
    falso = {"X-Forwarded-For": "1.1.1.1"}
    assert cliente.post("/api/verificar", json={"texto": "a"}, headers=falso).status_code == 200
    outro = {"X-Forwarded-For": "2.2.2.2"}
    # Sem proxy confiável, o cabeçalho é ignorado: é o mesmo IP.
    assert cliente.post("/api/verificar", json={"texto": "a"}, headers=outro).status_code == 429

    ctx = _contexto(tmp_path, relogio, limite_requisicoes_por_ip_dia=1)
    ctx.ambiente = Environment(PROVEDOR, trust_proxy=True, frontend_dir=tmp_path / "sem")
    cliente = TestClient(criar_app(ctx))
    um = {"X-Forwarded-For": "9.9.9.9, 1.1.1.1"}
    dois = {"X-Forwarded-For": "9.9.9.9, 2.2.2.2"}
    assert cliente.post("/api/verificar", json={"texto": "a"}, headers=um).status_code == 200
    assert cliente.post("/api/verificar", json={"texto": "a"}, headers=dois).status_code == 200
    assert cliente.post("/api/verificar", json={"texto": "a"}, headers=um).status_code == 429


def test_rn704_entrada_longa_nao_gasta_a_cota(tmp_path: Path, relogio: Relogio) -> None:
    ctx = _contexto(
        tmp_path, relogio, limite_caracteres_entrada=20, limite_requisicoes_por_ip_dia=1
    )
    cliente = TestClient(criar_app(ctx))
    assert cliente.post("/api/verificar", json={"texto": "x" * 21}).status_code == 413
    assert cliente.post("/api/verificar", json={"texto": "x"}).status_code == 200
    assert cliente.post("/api/verificar", json={"texto": "x"}).status_code == 429


def test_rn704_entrada_acima_do_limite(tmp_path: Path, relogio: Relogio) -> None:
    ctx = _contexto(tmp_path, relogio, limite_caracteres_entrada=20)
    cliente = TestClient(criar_app(ctx))
    assert cliente.post("/api/verificar", json={"texto": "x" * 20}).status_code == 200
    r = cliente.post("/api/verificar", json={"texto": "x" * 21})
    assert r.status_code == 413 and "20" in r.json()["detalhe"]
    # Corpo muito maior que o limite é recusado antes de ler o JSON.
    r = cliente.post(
        "/api/verificar", content=b"{" + b"x" * 2000, headers={"content-type": "application/json"}
    )
    assert r.status_code == 413  # sem o limite de corpo, seria 422 (JSON inválido)


def test_rn701_texto_nao_vai_para_log(
    cliente: TestClient, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    caplog.set_level(logging.DEBUG)
    _verificar(cliente, f"O art. 1º do CC diz “{SENTINELA}”.")

    def falhar(*_: object, **__: object) -> None:
        raise ValueError(SENTINELA)

    monkeypatch.setattr(Validador, "verificar_texto", falhar)
    # Cliente que relança o que escapar da aplicação, como o servidor (uvicorn) registraria.
    cliente = TestClient(cliente.app, raise_server_exceptions=True)
    r = cliente.post("/api/verificar", json={"texto": SENTINELA})
    assert r.status_code == 500 and SENTINELA not in r.text
    assert caplog.records, "o erro deve ser registrado (só o tipo)"
    for rec in caplog.records:
        assert SENTINELA not in rec.getMessage()
        assert rec.exc_info is None or SENTINELA not in str(rec.exc_info[1])


def test_rn701_erro_de_entrada_nao_ecoa_texto(cliente: TestClient) -> None:
    for corpo in (
        {"texto": 123, "outro": SENTINELA},
        {"texto": SENTINELA, "extra": 1},
        {"txt": SENTINELA},
    ):
        r = cliente.post("/api/verificar", json=corpo)
        assert r.status_code == 422 and SENTINELA not in r.text


def test_rn703_reporte_guarda_so_campos_permitidos(cliente: TestClient, ctx: Contexto) -> None:
    pedido = {
        "dispositivo_id": "CC:art2",
        "estado": "CORRIGIDA",
        "erros": ["T3"],
        "acao": "ACEITAR",
    }
    assert cliente.post("/api/reportes", json=pedido).status_code == 204
    (r,) = ctx.reportes.listar()
    assert (r.dispositivo_id, r.estado, r.erros, r.acao, r.data) == (
        "CC:art2",
        CitationState.CORRIGIDA,
        ("T3",),
        Acao.ACEITAR,
        date(2026, 12, 2),
    )
    # Nenhum texto entra: campo a mais, dispositivo inexistente ou ID com texto são recusados.
    for ruim in (
        {**pedido, "texto": SENTINELA},
        {**pedido, "dispositivo_id": "CC:art999"},
        {**pedido, "dispositivo_id": SENTINELA},
        {**pedido, "acao": "OUTRA"},
    ):
        resp = cliente.post("/api/reportes", json=ruim)
        assert resp.status_code == 422 and SENTINELA not in resp.text
    assert len(ctx.reportes.listar()) == 1


def test_rn605_textos_da_api_sem_vocabulario_proibido() -> None:
    fixos = [v for k, v in vars(textos).items() if k.isupper() and isinstance(v, str)]
    fixos += [*textos.ROTULOS_DE_ESTADO.values(), *NOMES_DE_ERRO.values()]
    fixos += list(NOMES_DE_AVISO.values())
    for t in fixos:
        for proibido in textos.VOCABULARIO_PROIBIDO:
            assert proibido not in t.lower(), t


def test_rn704_corpo_chunked_tambem_tem_limite(tmp_path: Path, relogio: Relogio) -> None:
    ctx = _contexto(tmp_path, relogio, limite_caracteres_entrada=20)
    cliente = TestClient(criar_app(ctx))

    def pedacos() -> Any:
        yield b'{"texto": "'
        for _ in range(100):
            yield b"x" * 50
        yield b'"}'

    r = cliente.post(
        "/api/verificar", content=pedacos(), headers={"content-type": "application/json"}
    )
    assert r.status_code == 413


def test_rn704_ipv6_conta_por_bloco_64(tmp_path: Path, relogio: Relogio) -> None:
    ctx = _contexto(tmp_path, relogio, limite_requisicoes_por_ip_dia=1)
    ctx.ambiente = Environment(PROVEDOR, trust_proxy=True, frontend_dir=tmp_path / "sem")
    cliente = TestClient(criar_app(ctx))

    def post(ip: str) -> int:
        h = {"X-Forwarded-For": ip}
        return cliente.post("/api/verificar", json={"texto": "a"}, headers=h).status_code

    assert post("2001:db8:1:2::1") == 200
    assert post("2001:db8:1:2::ffff") == 429  # mesmo /64
    assert post("2001:db8:1:3::1") == 200


def test_rn703_reportes_tem_limite_por_ip(tmp_path: Path, relogio: Relogio) -> None:
    ctx = _contexto(tmp_path, relogio)
    ctx.limite_reportes = LimitePorIP(1, relogio)
    cliente = TestClient(criar_app(ctx))
    pedido = {
        "dispositivo_id": "CC:art2",
        "estado": "CORRIGIDA",
        "erros": ["T3"],
        "acao": "ACEITAR",
    }
    assert cliente.post("/api/reportes", json=pedido).status_code == 204
    assert cliente.post("/api/reportes", json=pedido).status_code == 429
    assert len(ctx.reportes.listar()) == 1
