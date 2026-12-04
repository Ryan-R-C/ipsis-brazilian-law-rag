"""Base versionada, repositório SQLite e pipeline de ingestão (RN-104, RN-109, RN-303)."""

import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from ipsis.base.arquivos import escrever_diploma, ler_blocos, ler_diplomas, ler_dispositivos
from ipsis.base.ids import canonizar_id
from ipsis.base.repositorio import SqliteRepositorio, data_da_base
from ipsis.domain import (
    BlocoAlteracao,
    Diploma,
    Dispositivo,
    NivelDispositivo,
    StatusDispositivo,
    TipoDiploma,
)
from ipsis.ingestion.catalogo import CATALOGO
from ipsis.ingestion.coleta import (
    CacheInvalido,
    Coleta,
    baixar,
    metadados_do_cache,
)
from ipsis.ingestion.common import MetadadosDivergentes
from ipsis.ingestion.pipeline import IngestaoComErros, ingerir
from ipsis.official_sources import UnofficialSource, require_official_source

FIXTURES = Path(__file__).parent / "fixtures"


def _diploma(id_: str, coleta: date) -> Diploma:
    return Diploma(
        id=id_,
        nome=f"diploma sintético {id_}",
        tipo=TipoDiploma.LEI,
        numero=1,
        data=date(2000, 1, 1),
        urn=f"urn:sintetica:{id_}",
        revogado=False,
        fonte="sintética",
        url="https://normas.leg.br/sintetica",
        data_coleta=coleta,
        hash_fonte="0" * 64,
    )


def _disp(id_: str, pai: str | None, ordem: int, nivel: NivelDispositivo) -> Dispositivo:
    return Dispositivo(
        id=id_,
        diploma_id=id_.split(":")[0],
        pai_id=pai,
        ordem=ordem,
        rotulo=f"rótulo {ordem}",
        texto=f"texto sintético {ordem}",
        status=StatusDispositivo.VIGENTE,
        nivel=nivel,
        id_fonte=f"fonte{ordem}",
        data_ultima_alteracao=date(2020, 1, 2) if ordem == 2 else None,
    )


DISPOSITIVOS_X = [
    _disp("X:art1", None, 1, NivelDispositivo.ARTIGO),
    _disp("X:art1.inc1", "X:art1", 2, NivelDispositivo.INCISO),
    _disp("X:art1.par1", "X:art1", 3, NivelDispositivo.PARAGRAFO),
    _disp("X:art2", None, 4, NivelDispositivo.ARTIGO),
]


BLOCOS_X = [BlocoAlteracao("X", "X:art2", "art2_cpt_alt1", "texto sintético de outra norma")]


@pytest.fixture
def dir_base(tmp_path: Path) -> Path:
    escrever_diploma(
        tmp_path, _diploma("X", date(2026, 11, 30)), DISPOSITIVOS_X, {"total": 4}, BLOCOS_X
    )
    escrever_diploma(tmp_path, _diploma("Y", date(2026, 11, 20)), [], {"total": 0})
    return tmp_path


# --- RN-104 --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "https://normas.leg.br/api/public/normas?urn=x",
        "https://www.planalto.gov.br/ccivil_03/leis/2002/l10406compilada.htm",
        "https://legis.senado.leg.br/dadosabertos/legislacao/lista",
        "https://www.camara.leg.br/x",
        "https://www.lexml.gov.br/urn/x",
    ],
)
def test_rn104_aceita_fontes_oficiais(url: str) -> None:
    require_official_source(url)


@pytest.mark.parametrize(
    "url",
    [
        "https://www.jusbrasil.com.br/legislacao/x",
        "https://normas.leg.br.exemplo.com/x",
        "http://normas.leg.br/api",  # sem https
        "https://falsonormas.leg.br/x",
    ],
)
def test_rn104_rejeita_fonte_nao_oficial(url: str) -> None:
    with pytest.raises(UnofficialSource):
        require_official_source(url)


# --- Arquivos versionados ------------------------------------------------------------------


def test_arquivos_ida_e_volta(dir_base: Path) -> None:
    assert [d.id for d in ler_diplomas(dir_base)] == ["X", "Y"]
    assert ler_dispositivos(dir_base, "X") == DISPOSITIVOS_X


def test_arquivos_estaveis_para_diff(dir_base: Path) -> None:
    antes = {p.name: p.read_bytes() for p in dir_base.iterdir()}
    escrever_diploma(
        dir_base, _diploma("X", date(2026, 11, 30)), DISPOSITIVOS_X, {"total": 4}, BLOCOS_X
    )
    assert {p.name: p.read_bytes() for p in dir_base.iterdir()} == antes
    linhas = (dir_base / "X.jsonl").read_text(encoding="utf-8").splitlines()
    for linha in linhas:
        chaves = list(json.loads(linha))
        assert chaves == sorted(chaves)
    assert [json.loads(linha)["ordem"] for linha in linhas] == [1, 2, 3, 4]


def test_reescrever_um_diploma_preserva_os_outros(dir_base: Path) -> None:
    escrever_diploma(dir_base, _diploma("Y", date(2026, 11, 29)), [], {"total": 0})
    assert {d.id: d.data_coleta for d in ler_diplomas(dir_base)} == {
        "X": date(2026, 11, 30),
        "Y": date(2026, 11, 29),
    }
    relatorio = json.loads((dir_base / "relatorio_ingestao.json").read_text(encoding="utf-8"))
    assert sorted(relatorio) == ["X", "Y"]


def test_rn105_blocos_de_alteracao_ida_e_volta_e_sem_arquivo_quando_vazio(
    dir_base: Path,
) -> None:
    assert ler_blocos(dir_base, "X") == BLOCOS_X
    assert ler_blocos(dir_base, "Y") == []
    assert not (dir_base / "Y.blocos.jsonl").exists()
    # Reingestão sem blocos apaga o arquivo antigo.
    escrever_diploma(dir_base, _diploma("X", date(2026, 11, 30)), DISPOSITIVOS_X, {"total": 4})
    assert ler_blocos(dir_base, "X") == []
    assert not (dir_base / "X.blocos.jsonl").exists()


# --- Repositório ---------------------------------------------------------------------------


def test_rn109_data_da_base_e_menor_data_coleta(dir_base: Path) -> None:
    repo = SqliteRepositorio.construir(dir_base)
    assert repo.data_base() == date(2026, 11, 20)
    assert data_da_base([]) is None


def test_rn303_cpt_e_sinonimo_do_artigo(dir_base: Path) -> None:
    repo = SqliteRepositorio.construir(dir_base)
    assert canonizar_id("CF:art5.cpt") == "CF:art5"
    assert canonizar_id("CF:art5.cpt.inc78") == "CF:art5.inc78"
    assert canonizar_id("CF:art5.inc78") == "CF:art5.inc78"
    d = repo.obter_dispositivo("X:art1.cpt")
    assert d is not None and d.id == "X:art1"


def test_repositorio_busca_exata_por_id(dir_base: Path) -> None:
    repo = SqliteRepositorio.construir(dir_base)
    assert repo.obter_dispositivo("X:art1.inc1") == DISPOSITIVOS_X[1]
    assert repo.obter_dispositivo("X:art9") is None
    assert repo.obter_diploma("Y") is not None
    assert repo.obter_diploma("Z") is None


def test_repositorio_filhos_e_listagem_em_ordem(dir_base: Path) -> None:
    repo = SqliteRepositorio.construir(dir_base)
    assert [d.id for d in repo.filhos("X:art1")] == ["X:art1.inc1", "X:art1.par1"]
    assert repo.listar_dispositivos("X") == DISPOSITIVOS_X


def test_rn105_repositorio_lista_blocos_de_alteracao(dir_base: Path) -> None:
    repo = SqliteRepositorio.construir(dir_base)
    assert repo.blocos_alteracao() == BLOCOS_X


def test_repositorio_em_arquivo_reabre(dir_base: Path, tmp_path: Path) -> None:
    caminho = tmp_path / "base.sqlite"
    SqliteRepositorio.construir(dir_base, caminho)
    assert SqliteRepositorio.abrir(caminho).obter_dispositivo("X:art2") == DISPOSITIVOS_X[3]


# --- Pipeline (sem rede: o "download" devolve o recorte) ------------------------------------


def _baixador_falso(conteudo: bytes) -> Any:
    def baixar(url: str, cache: Path, *, usar_cache: bool = False) -> Coleta:
        require_official_source(url)
        return Coleta(url, conteudo, date(2026, 11, 30), "a" * 64)

    return baixar


def _recorte() -> bytes:
    return (FIXTURES / "recorte_CC.json").read_bytes()


def test_rn104_rn109_ingestao_grava_diploma_com_fonte(tmp_path: Path) -> None:
    conteudo = _recorte()
    relatorio = ingerir(CATALOGO["CC"], tmp_path, tmp_path / "cache", _baixador_falso(conteudo))
    (diploma,) = ler_diplomas(tmp_path)
    assert diploma.id == "CC"
    assert diploma.fonte and diploma.url == CATALOGO["CC"].url
    assert diploma.data_coleta == date(2026, 11, 30)
    assert diploma.hash_fonte == "a" * 64
    assert diploma.urn == json.loads(conteudo)["legislationIdentifier"]
    assert diploma.nome == "Código Civil"
    assert relatorio.total_dispositivos == len(ler_dispositivos(tmp_path, "CC")) > 0


def test_rn103_ingestao_com_metadados_divergentes_nao_grava(tmp_path: Path) -> None:
    bruto = json.loads(_recorte())
    bruto["legislationDate"] = "1999-01-01"
    conteudo = json.dumps(bruto).encode()
    with pytest.raises(MetadadosDivergentes):
        ingerir(CATALOGO["CC"], tmp_path, tmp_path / "cache", _baixador_falso(conteudo))
    assert not (tmp_path / "diplomas.json").exists()


def test_rn105_ingestao_com_erros_no_relatorio_nao_grava_base(tmp_path: Path) -> None:
    bruto = json.loads(_recorte())
    # Erro sintético: um artigo cujo caput só tem versão por decisão judicial (RN-106).
    tipo = "https://normas.leg.br/x?urn=urn:lex:br:federal:tipo.dispositivo:"
    bruto["hasPart"]["hasPart"].append(
        {
            "legislationIdentifier": "x!art9999",
            "legislationType": {"@id": tipo + "artigo"},
            "workExample": [{"legislationType": "Original_Version", "name": "Art. 9.999."}],
            "hasPart": [
                {
                    "legislationIdentifier": "x!art9999_cpt",
                    "legislationType": {"@id": tipo + "caput"},
                    "workExample": [
                        {"legislationType": "Court_Decision_Version", "text": "texto sintético"}
                    ],
                }
            ],
        }
    )
    with pytest.raises(IngestaoComErros) as exc:
        ingerir(
            CATALOGO["CC"],
            tmp_path,
            tmp_path / "cache",
            _baixador_falso(json.dumps(bruto).encode()),
        )
    assert exc.value.relatorio.erros
    assert not (tmp_path / "CC.jsonl").exists()
    assert not (tmp_path / "diplomas.json").exists()
    relatorio = json.loads((tmp_path / "relatorio_ingestao.json").read_text(encoding="utf-8"))
    assert relatorio["CC"]["erros"] == exc.value.relatorio.erros
    assert relatorio["CC"]["hash_fonte"] == "a" * 64  # identifica a coleta do relatório
    assert relatorio["CC"]["data_coleta"] == "2026-11-30"


# --- Coleta: cache com arquivo lateral de metadados ----------------------------------------


def test_rn104_coleta_grava_cache_com_data_e_url(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class _Resposta:
        content = b"conteudo sintetico"

        def raise_for_status(self) -> None: ...

    monkeypatch.setattr("ipsis.ingestion.coleta.httpx.get", lambda *a, **k: _Resposta())
    url = "https://normas.leg.br/api/x"
    cache = tmp_path / "X.json"
    c = baixar(url, cache, hoje=date(2026, 11, 30))
    assert cache.read_bytes() == b"conteudo sintetico"
    reaproveitada = baixar(url, cache, usar_cache=True)
    assert reaproveitada == c
    cache.touch()  # mexer no arquivo não muda a data da coleta
    assert baixar(url, cache, usar_cache=True).data_coleta == date(2026, 11, 30)


def test_rn104_cache_sem_metadados_ou_de_outra_url_falha(tmp_path: Path) -> None:
    cache = tmp_path / "X.json"
    cache.write_bytes(b"conteudo sintetico")
    with pytest.raises(CacheInvalido):
        baixar("https://normas.leg.br/api/x", cache, usar_cache=True)
    metadados_do_cache(cache).write_text(
        json.dumps(
            {
                "url": "https://normas.leg.br/api/outra",
                "data_coleta": "2026-11-30",
                "hash_sha256": "x",
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(CacheInvalido):
        baixar("https://normas.leg.br/api/x", cache, usar_cache=True)
