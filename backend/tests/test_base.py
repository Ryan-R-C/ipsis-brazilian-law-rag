"""Base versionada, repositório SQLite e pipeline de ingestão (RN-104, RN-109, RN-303)."""

import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from ipsis.base.files import read_amendment_blocks, read_provisions, read_statutes, write_statute
from ipsis.base.ids import canonical_id
from ipsis.base.repository import SqliteRepository, date_of_base
from ipsis.domain import (
    AmendmentBlock,
    Provision,
    ProvisionLevel,
    ProvisionStatus,
    Statute,
    StatuteType,
)
from ipsis.ingestion.catalog import CATALOG
from ipsis.ingestion.collection import (
    FetchedSource,
    InvalidCache,
    cache_metadata_path,
    download,
)
from ipsis.ingestion.common import DivergentMetadata
from ipsis.ingestion.pipeline import IngestionWithErrors, ingest
from ipsis.official_sources import UnofficialSource, require_official_source

FIXTURES = Path(__file__).parent / "fixtures"


def _diploma(id_: str, coleta: date) -> Statute:
    return Statute(
        id=id_,
        name=f"diploma sintético {id_}",
        type=StatuteType.LAW,
        number=1,
        enacted_on=date(2000, 1, 1),
        urn=f"urn:sintetica:{id_}",
        repealed=False,
        source="sintética",
        url="https://normas.leg.br/sintetica",
        collected_on=coleta,
        source_hash="0" * 64,
    )


def _disp(id_: str, pai: str | None, ordem: int, nivel: ProvisionLevel) -> Provision:
    return Provision(
        id=id_,
        statute_id=id_.split(":")[0],
        parent_id=pai,
        order=ordem,
        label=f"rótulo {ordem}",
        text=f"texto sintético {ordem}",
        status=ProvisionStatus.IN_FORCE,
        level=nivel,
        source_id=f"fonte{ordem}",
        last_amended_on=date(2020, 1, 2) if ordem == 2 else None,
    )


DISPOSITIVOS_X = [
    _disp("X:art1", None, 1, ProvisionLevel.ARTICLE),
    _disp("X:art1.inc1", "X:art1", 2, ProvisionLevel.CLAUSE),
    _disp("X:art1.par1", "X:art1", 3, ProvisionLevel.PARAGRAPH),
    _disp("X:art2", None, 4, ProvisionLevel.ARTICLE),
]


BLOCOS_X = [AmendmentBlock("X", "X:art2", "art2_cpt_alt1", "texto sintético de outra norma")]


@pytest.fixture
def dir_base(tmp_path: Path) -> Path:
    write_statute(
        tmp_path, _diploma("X", date(2026, 11, 30)), DISPOSITIVOS_X, {"total": 4}, BLOCOS_X
    )
    write_statute(tmp_path, _diploma("Y", date(2026, 11, 20)), [], {"total": 0})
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
    assert [d.id for d in read_statutes(dir_base)] == ["X", "Y"]
    assert read_provisions(dir_base, "X") == DISPOSITIVOS_X


def test_arquivos_estaveis_para_diff(dir_base: Path) -> None:
    antes = {p.name: p.read_bytes() for p in dir_base.iterdir()}
    write_statute(
        dir_base, _diploma("X", date(2026, 11, 30)), DISPOSITIVOS_X, {"total": 4}, BLOCOS_X
    )
    assert {p.name: p.read_bytes() for p in dir_base.iterdir()} == antes
    linhas = (dir_base / "X.jsonl").read_text(encoding="utf-8").splitlines()
    for linha in linhas:
        chaves = list(json.loads(linha))
        assert chaves == sorted(chaves)
    assert [json.loads(linha)["ordem"] for linha in linhas] == [1, 2, 3, 4]


def test_reescrever_um_diploma_preserva_os_outros(dir_base: Path) -> None:
    write_statute(dir_base, _diploma("Y", date(2026, 11, 29)), [], {"total": 0})
    assert {d.id: d.collected_on for d in read_statutes(dir_base)} == {
        "X": date(2026, 11, 30),
        "Y": date(2026, 11, 29),
    }
    relatorio = json.loads((dir_base / "relatorio_ingestao.json").read_text(encoding="utf-8"))
    assert sorted(relatorio) == ["X", "Y"]


def test_rn105_blocos_de_alteracao_ida_e_volta_e_sem_arquivo_quando_vazio(
    dir_base: Path,
) -> None:
    assert read_amendment_blocks(dir_base, "X") == BLOCOS_X
    assert read_amendment_blocks(dir_base, "Y") == []
    assert not (dir_base / "Y.blocos.jsonl").exists()
    # Reingestão sem blocos apaga o arquivo antigo.
    write_statute(dir_base, _diploma("X", date(2026, 11, 30)), DISPOSITIVOS_X, {"total": 4})
    assert read_amendment_blocks(dir_base, "X") == []
    assert not (dir_base / "X.blocos.jsonl").exists()


# --- Repositório ---------------------------------------------------------------------------


def test_rn109_data_da_base_e_menor_data_coleta(dir_base: Path) -> None:
    repo = SqliteRepository.build(dir_base)
    assert repo.base_date() == date(2026, 11, 20)
    assert date_of_base([]) is None


def test_rn303_cpt_e_sinonimo_do_artigo(dir_base: Path) -> None:
    repo = SqliteRepository.build(dir_base)
    assert canonical_id("CF:art5.cpt") == "CF:art5"
    assert canonical_id("CF:art5.cpt.inc78") == "CF:art5.inc78"
    assert canonical_id("CF:art5.inc78") == "CF:art5.inc78"
    d = repo.get_provision("X:art1.cpt")
    assert d is not None and d.id == "X:art1"


def test_repositorio_busca_exata_por_id(dir_base: Path) -> None:
    repo = SqliteRepository.build(dir_base)
    assert repo.get_provision("X:art1.inc1") == DISPOSITIVOS_X[1]
    assert repo.get_provision("X:art9") is None
    assert repo.get_statute("Y") is not None
    assert repo.get_statute("Z") is None


def test_repositorio_filhos_e_listagem_em_ordem(dir_base: Path) -> None:
    repo = SqliteRepository.build(dir_base)
    assert [d.id for d in repo.children("X:art1")] == ["X:art1.inc1", "X:art1.par1"]
    assert repo.list_provisions("X") == DISPOSITIVOS_X


def test_rn105_repositorio_lista_blocos_de_alteracao(dir_base: Path) -> None:
    repo = SqliteRepository.build(dir_base)
    assert repo.amendment_blocks() == BLOCOS_X


def test_repositorio_em_arquivo_reabre(dir_base: Path, tmp_path: Path) -> None:
    caminho = tmp_path / "base.sqlite"
    SqliteRepository.build(dir_base, caminho)
    assert SqliteRepository.open(caminho).get_provision("X:art2") == DISPOSITIVOS_X[3]


# --- Pipeline (sem rede: o "download" devolve o recorte) ------------------------------------


def _baixador_falso(conteudo: bytes) -> Any:
    def download(url: str, cache: Path, *, use_cache: bool = False) -> FetchedSource:
        require_official_source(url)
        return FetchedSource(url, conteudo, date(2026, 11, 30), "a" * 64)

    return download


def _recorte() -> bytes:
    return (FIXTURES / "recorte_CC.json").read_bytes()


def test_rn104_rn109_ingestao_grava_diploma_com_fonte(tmp_path: Path) -> None:
    conteudo = _recorte()
    relatorio = ingest(CATALOG["CC"], tmp_path, tmp_path / "cache", _baixador_falso(conteudo))
    (diploma,) = read_statutes(tmp_path)
    assert diploma.id == "CC"
    assert diploma.source and diploma.url == CATALOG["CC"].url
    assert diploma.collected_on == date(2026, 11, 30)
    assert diploma.source_hash == "a" * 64
    assert diploma.urn == json.loads(conteudo)["legislationIdentifier"]
    assert diploma.name == "Código Civil"
    assert relatorio.total_provisions == len(read_provisions(tmp_path, "CC")) > 0


def test_rn103_ingestao_com_metadados_divergentes_nao_grava(tmp_path: Path) -> None:
    bruto = json.loads(_recorte())
    bruto["legislationDate"] = "1999-01-01"
    conteudo = json.dumps(bruto).encode()
    with pytest.raises(DivergentMetadata):
        ingest(CATALOG["CC"], tmp_path, tmp_path / "cache", _baixador_falso(conteudo))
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
    with pytest.raises(IngestionWithErrors) as exc:
        ingest(
            CATALOG["CC"],
            tmp_path,
            tmp_path / "cache",
            _baixador_falso(json.dumps(bruto).encode()),
        )
    assert exc.value.report.errors
    assert not (tmp_path / "CC.jsonl").exists()
    assert not (tmp_path / "diplomas.json").exists()
    relatorio = json.loads((tmp_path / "relatorio_ingestao.json").read_text(encoding="utf-8"))
    assert relatorio["CC"]["erros"] == exc.value.report.errors
    assert relatorio["CC"]["hash_fonte"] == "a" * 64  # identifica a coleta do relatório
    assert relatorio["CC"]["data_coleta"] == "2026-11-30"


# --- Coleta: cache com arquivo lateral de metadados ----------------------------------------


def test_rn104_coleta_grava_cache_com_data_e_url(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class _Resposta:
        content = b"conteudo sintetico"

        def raise_for_status(self) -> None: ...

    monkeypatch.setattr("ipsis.ingestion.collection.httpx.get", lambda *a, **k: _Resposta())
    url = "https://normas.leg.br/api/x"
    cache = tmp_path / "X.json"
    c = download(url, cache, today=date(2026, 11, 30))
    assert cache.read_bytes() == b"conteudo sintetico"
    reaproveitada = download(url, cache, use_cache=True)
    assert reaproveitada == c
    cache.touch()  # mexer no arquivo não muda a data da coleta
    assert download(url, cache, use_cache=True).collected_on == date(2026, 11, 30)


def test_rn104_cache_sem_metadados_ou_de_outra_url_falha(tmp_path: Path) -> None:
    cache = tmp_path / "X.json"
    cache.write_bytes(b"conteudo sintetico")
    with pytest.raises(InvalidCache):
        download("https://normas.leg.br/api/x", cache, use_cache=True)
    cache_metadata_path(cache).write_text(
        json.dumps(
            {
                "url": "https://normas.leg.br/api/outra",
                "data_coleta": "2026-11-30",
                "hash_sha256": "x",
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(InvalidCache):
        download("https://normas.leg.br/api/x", cache, use_cache=True)
