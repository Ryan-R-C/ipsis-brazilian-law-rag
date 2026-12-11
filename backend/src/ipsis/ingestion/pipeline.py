"""Ingestion of one statute: fetch, conversion, checks and writing (RN-103, RN-104, RN-109)."""

import json
from pathlib import Path
from typing import Any, Protocol

from ipsis.base.files import write_report, write_statute
from ipsis.domain import Statute
from ipsis.ingestion.catalog import Adapter, CatalogEntry
from ipsis.ingestion.collection import FetchedSource, download, read_local_source
from ipsis.ingestion.common import IngestionReport, report_to_dict
from ipsis.ingestion.normas_tree import check_metadata, convert_tree
from ipsis.ingestion.planalto_html import LexmlDates, convert_planalto, normas_metadata


class IngestionWithErrors(RuntimeError):
    """The report has errors: only the report is written; the statute's base stays as it was."""

    def __init__(self, report: IngestionReport) -> None:
        super().__init__(f"{report.statute_id}: {len(report.errors)} erro(s) na ingestão")
        self.report = report


def _report_record(report: IngestionReport, fetched: FetchedSource) -> dict[str, Any]:
    """The report with the fetch's identification, to know which raw source it refers to."""
    return {
        **report_to_dict(report),
        "data_coleta": fetched.collected_on.isoformat(),
        "hash_fonte": fetched.hash_sha256,
    }


class Downloader(Protocol):
    def __call__(self, url: str, cache: Path, *, use_cache: bool = False) -> FetchedSource: ...


def ingest(
    entry: CatalogEntry,
    base_dir: Path,
    cache_dir: Path,
    downloader: Downloader = download,
    *,
    use_cache: bool = False,
    sources_dir: Path | None = None,
    lexml_dates: LexmlDates | None = None,
) -> IngestionReport:
    """Rebuilds one statute in the base.

    Divergent metadata (RN-103) or errors in the report stop before the base is written. The
    Planalto statutes (stage 2b) come from `sources_dir`, without network; `lexml_dates` fills in
    the date of the amending norm when the page only has the year (RN-107).
    """
    if entry.adapter is Adapter.PLANALTO_HTML:
        if sources_dir is None:
            raise ValueError(f"{entry.id}: fonte local exigida (dados/fontes/planalto)")
        source = read_local_source(sources_dir, entry.id, entry.url)
        fetched = source.text
        source_meta = normas_metadata(json.loads(source.metadata.content))
        check_metadata(source_meta, entry)
        result = convert_planalto(fetched.content, entry, source_meta, lexml_dates)
    else:
        fetched = downloader(entry.url, cache_dir / f"{entry.id}.json", use_cache=use_cache)
        result = convert_tree(json.loads(fetched.content), entry)
        check_metadata(result.metadata, entry)
    if result.report.errors:
        # A missing provision in force would open the way to a wrongful correction (RN-402, 3b).
        write_report(base_dir, entry.id, _report_record(result.report, fetched))
        raise IngestionWithErrors(result.report)

    meta = result.metadata
    assert meta.type is not None  # guaranteed by the check
    statute = Statute(
        id=entry.id,
        name=entry.name,
        type=meta.type,
        number=meta.number,
        enacted_on=meta.enacted_on,
        urn=meta.urn,
        repealed=meta.repealed,
        source=entry.source,
        url=fetched.url,
        collected_on=fetched.collected_on,
        source_hash=fetched.hash_sha256,
    )
    write_statute(
        base_dir,
        statute,
        result.provisions,
        _report_record(result.report, fetched),
        result.blocks,
    )
    return result.report
