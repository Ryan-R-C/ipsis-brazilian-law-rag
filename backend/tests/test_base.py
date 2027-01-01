"""Versioned base, SQLite repository and ingestion pipeline (RN-104, RN-109, RN-303)."""

import hashlib
import json
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

import httpx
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
from ipsis.ingestion import __main__ as ingestion_cli
from ipsis.ingestion.catalog import CATALOG, CatalogEntry
from ipsis.ingestion.collection import (
    FetchedSource,
    InvalidCache,
    InvalidLocalSource,
    cache_metadata_path,
    download,
)
from ipsis.ingestion.common import DivergentMetadata, IngestionReport
from ipsis.ingestion.pipeline import IngestionWithErrors, ingest
from ipsis.official_sources import UnofficialSource, require_official_source

FIXTURES = Path(__file__).parent / "fixtures"


def _statute(id_: str, collection: date) -> Statute:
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
        collected_on=collection,
        source_hash="0" * 64,
    )


def _prov(id_: str, parent: str | None, order: int, level: ProvisionLevel) -> Provision:
    return Provision(
        id=id_,
        statute_id=id_.split(":")[0],
        parent_id=parent,
        order=order,
        label=f"rótulo {order}",
        text=f"texto sintético {order}",
        status=ProvisionStatus.IN_FORCE,
        level=level,
        source_id=f"fonte{order}",
        last_amended_on=date(2020, 1, 2) if order == 2 else None,
    )


X_PROVISIONS = [
    _prov("X:art1", None, 1, ProvisionLevel.ARTICLE),
    _prov("X:art1.inc1", "X:art1", 2, ProvisionLevel.CLAUSE),
    _prov("X:art1.par1", "X:art1", 3, ProvisionLevel.PARAGRAPH),
    _prov("X:art2", None, 4, ProvisionLevel.ARTICLE),
]


X_BLOCKS = [AmendmentBlock("X", "X:art2", "art2_cpt_alt1", "texto sintético de outra norma")]


@pytest.fixture
def dir_base(tmp_path: Path) -> Path:
    write_statute(tmp_path, _statute("X", date(2026, 11, 30)), X_PROVISIONS, {"total": 4}, X_BLOCKS)
    write_statute(tmp_path, _statute("Y", date(2026, 11, 20)), [], {"total": 0})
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
def test_rn104_accepts_official_sources(url: str) -> None:
    require_official_source(url)


@pytest.mark.parametrize(
    "url",
    [
        "https://www.jusbrasil.com.br/legislacao/x",
        "https://normas.leg.br.exemplo.com/x",
        "http://normas.leg.br/api",  # no https
        "https://falsonormas.leg.br/x",
    ],
)
def test_rn104_rejects_unofficial_source(url: str) -> None:
    with pytest.raises(UnofficialSource):
        require_official_source(url)


# --- Versioned files ----------------------------------------------------------------------


def test_files_round_trip(dir_base: Path) -> None:
    assert [d.id for d in read_statutes(dir_base)] == ["X", "Y"]
    assert read_provisions(dir_base, "X") == X_PROVISIONS


def test_files_stable_for_diff(dir_base: Path) -> None:
    before = {p.name: p.read_bytes() for p in dir_base.iterdir()}
    write_statute(dir_base, _statute("X", date(2026, 11, 30)), X_PROVISIONS, {"total": 4}, X_BLOCKS)
    assert {p.name: p.read_bytes() for p in dir_base.iterdir()} == before
    rows = (dir_base / "X.jsonl").read_text(encoding="utf-8").splitlines()
    for row in rows:
        keys = list(json.loads(row))
        assert keys == sorted(keys)
    assert [json.loads(row)["ordem"] for row in rows] == [1, 2, 3, 4]


def test_rewriting_one_statute_keeps_the_others(dir_base: Path) -> None:
    write_statute(dir_base, _statute("Y", date(2026, 11, 29)), [], {"total": 0})
    assert {d.id: d.collected_on for d in read_statutes(dir_base)} == {
        "X": date(2026, 11, 30),
        "Y": date(2026, 11, 29),
    }
    report = json.loads((dir_base / "relatorio_ingestao.json").read_text(encoding="utf-8"))
    assert sorted(report) == ["X", "Y"]


def test_rn105_amendment_blocks_round_trip_and_no_file_when_empty(
    dir_base: Path,
) -> None:
    assert read_amendment_blocks(dir_base, "X") == X_BLOCKS
    assert read_amendment_blocks(dir_base, "Y") == []
    assert not (dir_base / "Y.blocos.jsonl").exists()
    # Re-ingesting without blocks deletes the old file.
    write_statute(dir_base, _statute("X", date(2026, 11, 30)), X_PROVISIONS, {"total": 4})
    assert read_amendment_blocks(dir_base, "X") == []
    assert not (dir_base / "X.blocos.jsonl").exists()


# --- Repository ---------------------------------------------------------------------------


def test_rn109_base_date_is_the_earliest_collection_date(dir_base: Path) -> None:
    repo = SqliteRepository.build(dir_base)
    assert repo.base_date() == date(2026, 11, 20)
    assert date_of_base([]) is None


def test_rn303_cpt_is_a_synonym_of_the_article(dir_base: Path) -> None:
    repo = SqliteRepository.build(dir_base)
    assert canonical_id("CF:art5.cpt") == "CF:art5"
    assert canonical_id("CF:art5.cpt.inc78") == "CF:art5.inc78"
    assert canonical_id("CF:art5.inc78") == "CF:art5.inc78"
    d = repo.get_provision("X:art1.cpt")
    assert d is not None and d.id == "X:art1"


def test_repository_exact_lookup_by_id(dir_base: Path) -> None:
    repo = SqliteRepository.build(dir_base)
    assert repo.get_provision("X:art1.inc1") == X_PROVISIONS[1]
    assert repo.get_provision("X:art9") is None
    assert repo.get_statute("Y") is not None
    assert repo.get_statute("Z") is None


def test_repository_children_and_listing_in_order(dir_base: Path) -> None:
    repo = SqliteRepository.build(dir_base)
    assert [d.id for d in repo.children("X:art1")] == ["X:art1.inc1", "X:art1.par1"]
    assert repo.list_provisions("X") == X_PROVISIONS


def test_rn105_repository_lists_amendment_blocks(dir_base: Path) -> None:
    repo = SqliteRepository.build(dir_base)
    assert repo.amendment_blocks() == X_BLOCKS


def test_repository_on_file_reopens(dir_base: Path, tmp_path: Path) -> None:
    path = tmp_path / "base.sqlite"
    SqliteRepository.build(dir_base, path)
    assert SqliteRepository.open(path).get_provision("X:art2") == X_PROVISIONS[3]


# --- Pipeline (offline: the "download" returns the excerpt) ---------------------------------


def _fake_downloader(content: bytes) -> Any:
    def download(url: str, cache: Path, *, use_cache: bool = False) -> FetchedSource:
        require_official_source(url)
        return FetchedSource(url, content, date(2026, 11, 30), "a" * 64)

    return download


def _excerpt() -> bytes:
    return (FIXTURES / "recorte_CC.json").read_bytes()


def test_rn104_rn109_ingestion_writes_statute_with_source(tmp_path: Path) -> None:
    content = _excerpt()
    report = ingest(CATALOG["CC"], tmp_path, tmp_path / "cache", _fake_downloader(content))
    (statute,) = read_statutes(tmp_path)
    assert statute.id == "CC"
    assert statute.source and statute.url == CATALOG["CC"].url
    assert statute.collected_on == date(2026, 11, 30)
    assert statute.source_hash == "a" * 64
    assert statute.urn == json.loads(content)["legislationIdentifier"]
    assert statute.name == "Código Civil"
    assert report.total_provisions == len(read_provisions(tmp_path, "CC")) > 0


def test_rn103_ingestion_with_mismatched_metadata_does_not_write(tmp_path: Path) -> None:
    raw = json.loads(_excerpt())
    raw["legislationDate"] = "1999-01-01"
    content = json.dumps(raw).encode()
    with pytest.raises(DivergentMetadata):
        ingest(CATALOG["CC"], tmp_path, tmp_path / "cache", _fake_downloader(content))
    assert not (tmp_path / "diplomas.json").exists()


def test_rn105_ingestion_with_report_errors_does_not_write_base(tmp_path: Path) -> None:
    raw = json.loads(_excerpt())
    # Synthetic error: an article whose caput only has a version by court decision (RN-106).
    type_ = "https://normas.leg.br/x?urn=urn:lex:br:federal:tipo.dispositivo:"
    raw["hasPart"]["hasPart"].append(
        {
            "legislationIdentifier": "x!art9999",
            "legislationType": {"@id": type_ + "artigo"},
            "workExample": [{"legislationType": "Original_Version", "name": "Art. 9.999."}],
            "hasPart": [
                {
                    "legislationIdentifier": "x!art9999_cpt",
                    "legislationType": {"@id": type_ + "caput"},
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
            _fake_downloader(json.dumps(raw).encode()),
        )
    assert exc.value.report.errors
    assert not (tmp_path / "CC.jsonl").exists()
    assert not (tmp_path / "diplomas.json").exists()
    report = json.loads((tmp_path / "relatorio_ingestao.json").read_text(encoding="utf-8"))
    assert report["CC"]["erros"] == exc.value.report.errors
    assert report["CC"]["hash_fonte"] == "a" * 64  # identifies the collection in the report
    assert report["CC"]["data_coleta"] == "2026-11-30"


# --- Collection: cache with a metadata side file ------------------------------------------


def test_rn104_collection_writes_cache_with_date_and_url(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class _Response:
        content = b"conteudo sintetico"

        def raise_for_status(self) -> None: ...

    monkeypatch.setattr("ipsis.ingestion.collection.httpx.get", lambda *a, **k: _Response())
    url = "https://normas.leg.br/api/x"
    cache = tmp_path / "X.json"
    c = download(url, cache, today=date(2026, 11, 30))
    assert cache.read_bytes() == b"conteudo sintetico"
    reused = download(url, cache, use_cache=True)
    assert reused == c
    cache.touch()  # touching the file does not change the collection date
    assert download(url, cache, use_cache=True).collected_on == date(2026, 11, 30)


def test_rn104_cache_without_metadata_or_from_another_url_fails(tmp_path: Path) -> None:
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


# --- Surviving mutants of RN-1xx ---------------------------------------------------------------


def test_rn104_download_does_not_follow_a_redirect_off_the_official_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """RN-104: "Só valem fontes oficiais ... NÃO DEVE usar sites privados". The URL is checked
    before the request, so a redirect to another site must not be followed."""

    def answer(request: httpx.Request) -> httpx.Response:
        if request.url.host == "normas.leg.br":
            return httpx.Response(302, headers={"location": "https://exemplo.invalid/x"})
        return httpx.Response(200, content=b"conteudo de outro site")

    def get(url: str, *, timeout: float, follow_redirects: bool) -> httpx.Response:
        with httpx.Client(transport=httpx.MockTransport(answer)) as client:
            return client.get(url, follow_redirects=follow_redirects)

    monkeypatch.setattr("ipsis.ingestion.collection.httpx.get", get)
    with pytest.raises((httpx.HTTPStatusError, UnofficialSource)):
        download("https://normas.leg.br/api/x", tmp_path / "X.json")
    assert list(tmp_path.iterdir()) == []


def test_rn104_cache_of_another_url_is_refused_even_with_the_right_hash(tmp_path: Path) -> None:
    """RN-104: the registered `url` is the source of the content; a cache fetched from another
    URL cannot be recorded under this one."""
    cache = tmp_path / "X.json"
    cache.write_bytes(b"conteudo sintetico")
    sidecar = {
        "url": "https://normas.leg.br/api/x",
        "data_coleta": "2026-11-30",
        "hash_sha256": hashlib.sha256(b"conteudo sintetico").hexdigest(),
    }
    cache_metadata_path(cache).write_text(json.dumps(sidecar), encoding="utf-8")
    # Control: the same cache under its own URL is accepted, so only the URL differs below.
    download("https://normas.leg.br/api/x", cache, use_cache=True)
    sidecar["url"] = "https://normas.leg.br/api/outra"
    cache_metadata_path(cache).write_text(json.dumps(sidecar), encoding="utf-8")
    with pytest.raises(InvalidCache):
        download("https://normas.leg.br/api/x", cache, use_cache=True)


def test_rn109_single_command_for_every_statute(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """RN-109 ("reconstruível por um único comando") and RN-101: `--todos` runs every statute of
    the catalog, even after one with errors, which makes the command fail (exit code 2).
    `--usar-cache` reaches the ingestion, and the dates looked up on LexML (RN-107) are stored, so
    the next rebuild gives the same base."""
    calls: list[tuple[str, bool]] = []

    def fake_ingest(
        entry: CatalogEntry, *args: Any, use_cache: bool, lexml_dates: Any, **kwargs: Any
    ) -> IngestionReport:
        calls.append((entry.id, use_cache))
        lexml_dates("lei", "3333", 2020)
        report = IngestionReport(statute_id=entry.id)
        if len(calls) == 1:
            report.errors.append("zorbo")
            raise IngestionWithErrors(report)
        return report

    class _Resolver:
        def __init__(self, **kwargs: Any) -> None: ...

        def title(self, urn: str) -> str:
            return "Lei nº 3.333 de 04/03/2020 - x"

    dates_file = tmp_path / "datas_normas.json"
    monkeypatch.setattr(ingestion_cli, "ingest", fake_ingest)
    monkeypatch.setattr(ingestion_cli, "LexmlResolver", _Resolver)
    monkeypatch.setattr(ingestion_cli, "LEXML_DATES", dates_file)

    assert ingestion_cli.main(["--todos", "--usar-cache"]) == 2
    assert calls == [(statute_id, True) for statute_id in sorted(CATALOG)]
    assert list(json.loads(dates_file.read_text(encoding="utf-8"))) == [
        "urn:lex:br:federal:lei:2020;3333"
    ]


_STATUTE_STOPS = (DivergentMetadata, InvalidCache, InvalidLocalSource, UnofficialSource)


def _ingest_stopping_at_the_first(
    calls: list[str], stop: type[Exception]
) -> Callable[..., IngestionReport]:
    """Fake `ingest`: the first statute raises `stop`, the others succeed."""

    def fake_ingest(entry: CatalogEntry, *args: Any, **kwargs: Any) -> IngestionReport:
        calls.append(entry.id)
        if len(calls) == 1:
            raise stop("quaxo")
        return IngestionReport(statute_id=entry.id)

    return fake_ingest


@pytest.mark.parametrize("stop", _STATUTE_STOPS)
def test_rn103_todos_goes_on_after_a_statute_that_stops(
    stop: type[Exception],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-103 ("a ingestão daquele diploma é interrompida") and RN-109 ("reconstruível por um
    único comando"): with `--todos`, a stop concerns its statute only. The others are rebuilt, the
    command fails (exit code 2) and reports the statute and the type of the failure."""
    calls: list[str] = []
    monkeypatch.setattr(ingestion_cli, "ingest", _ingest_stopping_at_the_first(calls, stop))
    monkeypatch.setattr(ingestion_cli, "LEXML_DATES", tmp_path / "datas_normas.json")

    assert ingestion_cli.main(["--todos"]) == 2
    assert calls == sorted(CATALOG)
    err = capsys.readouterr().err
    assert f"{calls[0]}: base NOT updated ({stop.__name__})" in err
    assert "quaxo" not in err


@pytest.mark.parametrize(
    ("argv", "stop"),
    [
        # A single statute keeps the exception, with its detail.
        *[(["--diploma", "CC"], stop) for stop in _STATUTE_STOPS],
        # Anything else is a programming error: it stops the whole command.
        (["--todos"], KeyError),
    ],
)
def test_rn103_other_stops_still_end_the_command(
    argv: list[str], stop: type[Exception], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """RN-103: "a ingestão daquele diploma é interrompida"."""
    calls: list[str] = []
    monkeypatch.setattr(ingestion_cli, "ingest", _ingest_stopping_at_the_first(calls, stop))
    monkeypatch.setattr(ingestion_cli, "LEXML_DATES", tmp_path / "datas_normas.json")

    with pytest.raises(stop):
        ingestion_cli.main(argv)
    assert len(calls) == 1
