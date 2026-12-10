"""RN-109: the files of `dados/base/` keep the RN section 4 keys while the code's fields are in
English. Every line of the versioned base must survive a read and a write unchanged."""

import json
from dataclasses import dataclass
from pathlib import Path

import pytest

from ipsis.base.files import (
    STATUTES_FILE,
    block_from_dict,
    block_to_dict,
    provision_from_dict,
    provision_to_dict,
    statute_from_dict,
    statute_to_dict,
    to_json,
)
from ipsis.domain import AmendmentBlock

BASE_DIR = Path(__file__).resolve().parents[2] / "dados" / "base"


def _lines(pattern: str) -> list[dict[str, object]]:
    out = []
    for path in sorted(BASE_DIR.glob(pattern)):
        out += [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    return out


def test_rn109_statutes_round_trip_with_the_rn_keys() -> None:
    statutes = json.loads((BASE_DIR / STATUTES_FILE).read_text(encoding="utf-8"))["diplomas"]
    assert statutes
    for d in statutes:
        assert to_json(statute_to_dict(statute_from_dict(d))) == d


def test_rn109_provisions_round_trip_with_the_rn_keys() -> None:
    rows = [d for d in _lines("*.jsonl") if "ordem" in d]
    assert rows
    for d in rows:
        assert to_json(provision_to_dict(provision_from_dict(d))) == d


def test_rn109_amendment_blocks_round_trip_with_the_rn_keys() -> None:
    rows = _lines("*.blocos.jsonl")
    assert rows
    for d in rows:
        assert to_json(block_to_dict(block_from_dict(d))) == d


@dataclass(frozen=True, slots=True)
class _BlockWithNewField(AmendmentBlock):
    extra: int = 0


def test_rn109_a_field_without_a_key_is_refused() -> None:
    block = _BlockWithNewField("CC", "CC:art1", "x", "y", extra=1)
    with pytest.raises(ValueError):
        block_to_dict(block)
