"""The versioned base matches the source structure (RN-101 to RN-109, RN-303).

Applies to every statute in the catalog. The tests marked `source` compare with the cached raw
source (`dados/cache/<ID>.json`) and are skipped when the cache does not exist (for example, in
CI before the ingestion).
"""

import hashlib
import json
import re
from typing import Any

import pytest

from ipsis.base.files import read_amendment_blocks, read_provisions, read_statutes
from ipsis.domain import Provision, ProvisionLevel, ProvisionStatus
from ipsis.ingestion.catalog import CATALOG
from ipsis.ingestion.normas_tree import LEVELS, clean_text, convert_tree
from tests.conftest import BASE_DIR, CACHE_DIR, source_id, source_nodes, versions

STATUTES = sorted(CATALOG)


@pytest.fixture(scope="module", params=STATUTES)
def statute_id(request: pytest.FixtureRequest) -> str:
    return str(request.param)


@pytest.fixture(scope="module")
def base(statute_id: str) -> list[Provision]:
    provisions = read_provisions(BASE_DIR, statute_id)
    assert provisions, f"dados/base/{statute_id}.jsonl ausente: rode a ingestão"
    return provisions


@pytest.fixture(scope="module")
def raw(statute_id: str) -> dict[str, Any]:
    cache = CACHE_DIR / f"{statute_id}.json"
    if not cache.exists():
        pytest.skip(f"source cache missing (run the ingestion of {statute_id})")
    data: dict[str, Any] = json.loads(cache.read_text(encoding="utf-8"))
    return data


@pytest.fixture(scope="module")
def report(statute_id: str) -> dict[str, Any]:
    all_ = json.loads((BASE_DIR / "relatorio_ingestao.json").read_text(encoding="utf-8"))
    data: dict[str, Any] = all_[statute_id]
    return data


def _article_number(d: Provision) -> int:
    m = re.match(rf"^{d.statute_id}:art(\d+)[A-Z]*$", d.id)
    assert m, d.id
    return int(m.group(1))


def test_rn101_rn104_statute_registered_with_official_source(statute_id: str) -> None:
    (statute,) = [d for d in read_statutes(BASE_DIR) if d.id == statute_id]
    e = CATALOG[statute_id]
    assert (statute.type, statute.number, statute.enacted_on, statute.repealed) == (
        e.type,
        e.number,
        e.enacted_on,
        e.repealed,
    )
    assert statute.name == e.name
    assert statute.url == e.url and statute.source == e.source
    assert statute.urn.startswith("urn:lex:br:federal:")
    assert len(statute.source_hash) == 64


def test_rn101_base_has_exactly_the_catalog_statutes() -> None:
    assert sorted(d.id for d in read_statutes(BASE_DIR)) == STATUTES


def test_rn105_base_articles_without_gaps(base: list[Provision]) -> None:
    """A gap only if the source lacks the article even as repealed, and the report records it."""
    numbers = {_article_number(d) for d in base if d.level is ProvisionLevel.ARTICLE}
    report = json.loads((BASE_DIR / "relatorio_ingestao.json").read_text(encoding="utf-8"))
    missing = set(report[base[0].statute_id].get("artigos_ausentes", []))
    assert numbers | missing == set(range(1, max(numbers) + 1))
    assert not numbers & missing


def test_rn105_base_hierarchy_order_and_ids(base: list[Provision]) -> None:
    ids = {d.id for d in base}
    assert len(ids) == len(base)
    assert [d.order for d in base] == list(range(1, len(base) + 1))
    pattern = re.compile(
        rf"^{base[0].statute_id}:art\d+[A-Z]*(\.(par\d+[A-Z]*|parunico|inc\d+[A-Z]*|ali[a-z][A-Z]*|item\d+[A-Z]*))*$"
    )
    for d in base:
        assert pattern.match(d.id), d.id
        assert (d.parent_id is None) == (d.level is ProvisionLevel.ARTICLE)
        if d.parent_id:
            assert d.parent_id in ids and d.id.startswith(d.parent_id + ".")


def test_rn106_base_status_consistent_with_markings(base: list[Provision]) -> None:
    for d in base:
        if re.match(r"^\(\s*revogad[oa]", d.text, re.IGNORECASE):
            assert d.status is ProvisionStatus.REPEALED, d.id
        if re.match(r"^\(\s*vetad[oa]\s*\)", d.text, re.IGNORECASE):
            assert d.status is ProvisionStatus.VETOED, d.id
        if d.status is ProvisionStatus.REPEALED:
            assert d.repealed_by, d.id
        if d.status is not ProvisionStatus.IN_FORCE:
            assert d.amended_by is None, d.id


def test_rn107_base_date_only_with_norm(base: list[Provision]) -> None:
    for d in base:
        if d.last_amended_on is not None:
            assert d.amended_by, d.id


@pytest.mark.source
def test_rn109_base_rebuilt_from_the_source_is_identical(
    raw: dict[str, Any], base: list[Provision]
) -> None:
    statute_id = base[0].statute_id
    (statute,) = [d for d in read_statutes(BASE_DIR) if d.id == statute_id]
    cache = CACHE_DIR / f"{statute_id}.json"
    if hashlib.sha256(cache.read_bytes()).hexdigest() != statute.source_hash:
        pytest.skip("cache newer than the versioned base")
    assert convert_tree(raw, CATALOG[statute_id]).provisions == base


@pytest.mark.source
def test_rn105_every_source_provision_is_in_the_base_or_the_report(
    raw: dict[str, Any], base: list[Provision], report: dict[str, Any]
) -> None:
    excluded = {
        *report["excluidos_mp"],
        *report["deslocados"],
        *report["mp_repetidas_pela_lei"],
        *report["em_blocos_de_alteracao"],
    }
    in_base = {d.source_id: d for d in base}
    seen = 0
    for node in source_nodes(raw):
        type_ = str((node.get("legislationType") or {}).get("@id", "")).rsplit(":", 1)[-1]
        if type_ not in LEVELS:
            continue
        seen += 1
        assert (source_id(node) in in_base) != (source_id(node) in excluded), source_id(node)
    assert seen == len(in_base) + len(excluded)


@pytest.mark.source
def test_rn105_mp_exclusion_in_the_base_does_not_remove_in_force_provision(
    raw: dict[str, Any], base: list[Provision], report: dict[str, Any]
) -> None:
    """Every excluded MP node was suppressed in the source and, if the text does not say
    "(Suprimido)", the base has an equivalent node from the conversion law."""
    excluded = set(report["excluidos_mp"])
    bases_in_base = {d.source_id.split(",")[0] for d in base}
    for node in source_nodes(raw):
        if source_id(node) not in excluded:
            continue
        in_force = [v for v in versions(node) if v.get("legislationLegalForce") != "NotInForce"]
        assert ",mpv-" in source_id(node)
        assert "Suppression" in in_force[-1]["legislationType"], source_id(node)
        text = clean_text(str(in_force[-1].get("text") or ""))
        assert (
            text.startswith("(Suprimid")
            or not text
            or source_id(node).split(",")[0] in bases_in_base
        )


def _key(source_id_: str) -> str:
    return re.sub(r",[^_]*", "", source_id_)


@pytest.mark.source
def test_rn106_moved_and_repeated_mp_have_in_force_equivalent_in_the_base(
    raw: dict[str, Any], base: list[Provision], report: dict[str, Any]
) -> None:
    """RN-106 v1.3: what leaves the base because it moved or because the conversion law repeats the
    MP has, in the base, a provision at the same source position."""
    by_key = {_key(d.source_id): d for d in base}
    for id_ in [*report["deslocados"], *report["mp_repetidas_pela_lei"]]:
        equivalent = by_key.get(_key(id_))
        assert equivalent is not None, id_
        assert equivalent.source_id != id_
        assert equivalent.status is ProvisionStatus.IN_FORCE, id_
    for node in source_nodes(raw):
        if source_id(node) in report["mp_repetidas_pela_lei"]:
            (in_force,) = [
                v for v in versions(node) if v.get("legislationLegalForce") != "NotInForce"
            ]
            text = clean_text(str(in_force.get("text") or ""))
            assert by_key[_key(source_id(node))].text == text


def test_rn105_amendment_blocks_linked_to_a_base_provision(
    statute_id: str, base: list[Provision], report: dict[str, Any]
) -> None:
    ids = {d.id for d in base}
    blocks = read_amendment_blocks(BASE_DIR, statute_id)
    for b in blocks:
        assert b.statute_id == statute_id
        assert b.provision_id in ids, b.source_id
        assert b.text, b.source_id
    # There is a block file exactly when the report counts provisions in blocks.
    assert bool(blocks) == bool(report["em_blocos_de_alteracao"])


def test_rn105_cpc_block_reproduces_in_force_cc_text() -> None:
    """Case behind the RN-402 block (v1.4): CPC art. 1.068 reproduces the new wording of CC
    articles. The texts come from the base; they are not typed."""
    cc = {d.id: d for d in read_provisions(BASE_DIR, "CC")}
    (block,) = [
        b for b in read_amendment_blocks(BASE_DIR, "CPC") if b.provision_id == "CPC:art1068"
    ]
    for id_cc in ("CC:art274", "CC:art2027"):
        assert cc[id_cc].text in block.text
        assert cc[id_cc].status is ProvisionStatus.IN_FORCE
