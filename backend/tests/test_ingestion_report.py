"""The ingestion report keeps the Portuguese keys of `relatorio_ingestao.json`.

RN-105, RN-106 and RN-107 list their cases in that report.
"""

import dataclasses
import json
from pathlib import Path

import pytest

from ipsis.ingestion.catalog import CATALOG, Adapter
from ipsis.ingestion.common import REPORT_KEYS, IngestionReport, report_to_dict

REPORT_FILE = Path(__file__).resolve().parents[2] / "dados" / "base" / "relatorio_ingestao.json"


def test_rn105_report_keys_cover_every_field_in_order() -> None:
    names = [f.name for f in dataclasses.fields(IngestionReport)]
    assert list(REPORT_KEYS) == names


# Written by the pipeline next to the report fields (RN-104).
SOURCE_KEYS = {"data_coleta", "hash_fonte"}


def test_rn105_versioned_report_has_no_key_outside_report_keys() -> None:
    reports = json.loads(REPORT_FILE.read_text(encoding="utf-8"))
    known = set(REPORT_KEYS.values()) | SOURCE_KEYS
    for statute_id, report in reports.items():
        assert set(report) <= known, statute_id


def test_rn105_planalto_reports_have_every_key() -> None:
    """The 4 normas.leg.br reports predate the newer keys; the 8 Planalto ones have them all."""
    reports = json.loads(REPORT_FILE.read_text(encoding="utf-8"))
    planalto = [i for i, e in CATALOG.items() if e.adapter is Adapter.PLANALTO_HTML]
    assert planalto
    for statute_id in planalto:
        assert set(reports[statute_id]) == set(REPORT_KEYS.values()) | SOURCE_KEYS, statute_id


def test_rn105_report_to_dict_copies_lists_and_dicts() -> None:
    report = IngestionReport(statute_id="X")
    report.errors.append("e")
    data = report_to_dict(report)
    assert data["diploma_id"] == "X"
    assert data["erros"] == ["e"]
    data["erros"].append("f")
    assert report.errors == ["e"]


def test_rn105_report_to_dict_refuses_a_field_without_a_key() -> None:
    @dataclasses.dataclass
    class Extended(IngestionReport):
        new_field: int = 0

    with pytest.raises(ValueError):
        report_to_dict(Extended(statute_id="X"))
