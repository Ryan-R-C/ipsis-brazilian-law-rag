"""CPC, CF and LGPD cases in the tree adapter (RN-103, RN-106 and RN-107 v1.3).

Expected texts, norms and dates are read from the source excerpts (RN-806), never typed.
Synthetic cases use markers ("texto sintético", "Norma sintética"), no law text.
"""

import json
import re
from datetime import date
from typing import Any

import pytest

from ipsis.domain import AmendmentBlock, Provision, ProvisionStatus
from ipsis.ingestion.catalog import CATALOG
from ipsis.ingestion.common import ConversionResult
from ipsis.ingestion.normas_tree import check_metadata, clean_text, convert_tree
from tests.conftest import FIXTURES, source_node, versions
from tests.test_ingestion_tree import (
    _article,
    _caput,
    _errors_of,
    _synthetic_tree,
    _type,
    _version,
)

CC = CATALOG["CC"]


def _excerpt(statute_id: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(
        (FIXTURES / f"recorte_{statute_id}.json").read_text(encoding="utf-8")
    )
    return data


@pytest.fixture(scope="module")
def excerpts() -> dict[str, dict[str, Any]]:
    return {d: _excerpt(d) for d in ("CPC", "CF", "LGPD")}


@pytest.fixture(scope="module")
def results(excerpts: dict[str, dict[str, Any]]) -> dict[str, ConversionResult]:
    return {d: convert_tree(r, CATALOG[d]) for d, r in excerpts.items()}


@pytest.fixture(scope="module")
def by_id(results: dict[str, ConversionResult]) -> dict[str, Provision]:
    return {d.id: d for r in results.values() for d in r.provisions}


def _version_of_type(tree: dict[str, Any], source_id: str, type_: str) -> dict[str, Any]:
    (v,) = [v for v in versions(source_node(tree, source_id)) if type_ in v["legislationType"]]
    return v


def _norm_and_date(version: dict[str, Any]) -> tuple[str, date]:
    """Name and date of a version's norm, read from the URN the source has."""
    consolidates = version["legislationConsolidates"]
    m = re.search(r"urn:lex:[^@!&]*?:(\d{4}-\d{2}-\d{2});", consolidates["@id"])
    assert m
    return consolidates["name"], date.fromisoformat(m.group(1))


# --- RN-103 ----------------------------------------------------------------------------------


@pytest.mark.parametrize("statute_id", ["CPC", "CF", "LGPD"])
def test_rn103_cpc_cf_lgpd_metadata_match(
    statute_id: str, excerpts: dict[str, dict[str, Any]], results: dict[str, ConversionResult]
) -> None:
    meta = results[statute_id].metadata
    check_metadata(meta, CATALOG[statute_id])
    assert meta.urn == excerpts[statute_id]["legislationIdentifier"]


@pytest.mark.parametrize("statute_id", ["CPC", "CF", "LGPD"])
def test_rn105_excerpts_without_errors(
    statute_id: str, results: dict[str, ConversionResult]
) -> None:
    assert results[statute_id].report.errors == []


# --- Version types --------------------------------------------------------------------------


def test_rn503_ingestion_refuses_unknown_version_type() -> None:
    caput = _caput(
        "art1_cpt",
        [
            _version("Original_Version", "texto sintético", in_force=False),
            _version("Tipo_Sintetico_Version", "texto sintético novo", norm="Norma sintética"),
        ],
    )
    r = convert_tree(_synthetic_tree(_article("art1", [caput])), CC)
    assert r.provisions == []
    assert _errors_of(r, "art1_cpt")


def test_rn107_history_with_version_that_gives_no_wording_becomes_error() -> None:
    """Walking back from the version in force, a repeal before the wording is found."""
    caput = _caput(
        "art1_cpt",
        [
            _version("Original_Version", "texto sintético", in_force=False),
            _version("Repeal_Version", "(Revogado)", norm="Norma sintética", in_force=False),
            _version("Renumbering_Version", "texto sintético", norm="Norma sintética"),
        ],
    )
    r = convert_tree(_synthetic_tree(_article("art1", [caput])), CC)
    assert r.provisions == [] and _errors_of(r, "art1_cpt")


# --- RN-106: suppression ----------------------------------------------------------------------


def test_rn106_suppression_by_amendment_is_repealed_with_the_norm(
    excerpts: dict[str, dict[str, Any]],
    results: dict[str, ConversionResult],
    by_id: dict[str, Provision],
) -> None:
    d = by_id["CF:art40.inc1"]
    suppression = _version_of_type(excerpts["CF"], "art40_cpt_inc1", "Suppression_Version")
    assert d.status is ProvisionStatus.REPEALED
    assert d.repealed_by == suppression["legislationConsolidates"]["name"]
    assert "art40_cpt_inc1" in results["CF"].report.suppressions_outside_mp


def test_rn106_suppression_by_law_is_repealed_with_the_norm(
    excerpts: dict[str, dict[str, Any]], by_id: dict[str, Provision]
) -> None:
    d = by_id["CPC:art1042.par1.inc2.alia"]
    suppression = _version_of_type(excerpts["CPC"], d.source_id, "Suppression_Version")
    assert d.status is ProvisionStatus.REPEALED
    assert d.repealed_by == suppression["legislationConsolidates"]["name"]


def test_rn106_applicability_suppression_keeps_in_force(
    excerpts: dict[str, dict[str, Any]], by_id: dict[str, Provision]
) -> None:
    d = by_id["CPC:art833.inc10"]
    in_force = _version_of_type(excerpts["CPC"], d.source_id, "Applicability_Suppression_Version")
    assert d.status is ProvisionStatus.IN_FORCE
    assert d.text == clean_text(in_force["text"])
    assert d.amended_by is None  # the applicability suppression gives no wording


# --- RN-106 and RN-107: move ------------------------------------------------------------------


def test_rn106_moved_stays_only_in_the_new_position_and_is_counted(
    results: dict[str, ConversionResult], by_id: dict[str, Provision]
) -> None:
    report = results["CF"].report
    assert by_id["CF:art134"].source_id == "art134,emc-80-2014-06-04"
    assert by_id["CF:art135"].source_id == "art135,emc-80-2014-06-04"
    assert {"art134", "art134_par1u", "art135"} <= set(report.moved)
    assert all("," not in i or ",emc-80" not in i for i in report.moved)
    source_ids = {d.source_id for d in results["CF"].provisions}
    assert not source_ids & set(report.moved)


def test_rn107_move_does_not_count_as_amendment_and_keeps_history(
    excerpts: dict[str, dict[str, Any]], by_id: dict[str, Provision]
) -> None:
    cf = excerpts["CF"]
    # § 2º was added by an amendment before the move: the addition wins, not the move.
    norm, data = _norm_and_date(
        _version_of_type(cf, "art134_par2,emc-45-2004-12-08", "Insertion_Version")
    )
    par2 = by_id["CF:art134.par2"]
    assert (par2.amended_by, par2.last_amended_on) == (norm, data)
    # § 1º: original renumbered before the move; neither gives wording.
    par1 = by_id["CF:art134.par1"]
    assert par1.amended_by is None and par1.last_amended_on is None
    # Caput of art. 135: wording given before the move, kept in the old node.
    norm, data = _norm_and_date(_version_of_type(cf, "art135_cpt", "Text_Change_Version"))
    art135 = by_id["CF:art135"]
    assert (art135.amended_by, art135.last_amended_on) == (norm, data)


def _synthetic_displacement(new_text: str) -> dict[str, Any]:
    old = _article(
        "art2",
        [
            _caput(
                "art2_cpt",
                [
                    _version("Original_Version", "texto sintético", in_force=False),
                    _version(
                        "Suppression_By_Moviment_Version",
                        "(Reposicionado)",
                        norm="Norma sintética",
                    ),
                ],
            )
        ],
        article_versions=[
            _version("Original_Version", "", name="Art. 2º", in_force=False),
            _version("Suppression_By_Moviment_Version", "", name="Art. 2º", norm="Norma sintética"),
        ],
    )
    new = _article(
        "art2,emc-1-2020-01-01",
        [
            _caput(
                "art2_cpt,emc-1-2020-01-01",
                [_version("Insertion_By_Moviment_Version", new_text, norm="Norma sintética")],
            )
        ],
        article_versions=[
            _version("Insertion_By_Moviment_Version", "", name="Art. 2º", norm="Norma sintética")
        ],
    )
    return _synthetic_tree(old, new)


def test_rn106_synthetic_move_without_amendment() -> None:
    r = convert_tree(_synthetic_displacement("texto sintético"), CC)
    assert r.report.errors == []
    (d,) = r.provisions
    assert (d.id, d.source_id, d.amended_by) == ("CC:art2", "art2,emc-1-2020-01-01", None)
    assert r.report.moved == ["art2"]


def test_rn106_move_with_different_text_becomes_error() -> None:
    r = convert_tree(_synthetic_displacement("texto sintético diferente"), CC)
    assert r.provisions == []
    assert _errors_of(r, "art2_cpt,emc-1-2020-01-01")


def test_rn106_move_without_previous_position_becomes_error() -> None:
    tree = _synthetic_displacement("texto sintético")
    del tree["hasPart"]["hasPart"][0]  # the old node goes away
    r = convert_tree(tree, CC)
    assert r.provisions == [] and r.report.errors


def test_rn106_old_position_with_unmoved_descendant_becomes_error() -> None:
    tree = _synthetic_displacement("texto sintético")
    old = tree["hasPart"]["hasPart"][0]
    old["hasPart"].append(
        {
            "legislationIdentifier": "x!art2_par1",
            "legislationType": _type("paragrafo"),
            "workExample": [_version("Original_Version", "texto sintético", name="§ 1º")],
        }
    )
    r = convert_tree(tree, CC)
    assert _errors_of(r, "art2")
    assert r.report.moved == []


# --- RN-106: MP repeated by the conversion law -------------------------------------------------


def test_rn106_mp_repeated_by_the_conversion_law_stays_once(
    excerpts: dict[str, dict[str, Any]],
    results: dict[str, ConversionResult],
    by_id: dict[str, Provision],
) -> None:
    d = by_id["LGPD:art55C.inc5B"]
    assert ",lei-" in d.source_id
    repeated_quotes = results["LGPD"].report.mp_repeated_by_law
    assert len(repeated_quotes) == 1 and ",mpv-" in repeated_quotes[0]
    assert repeated_quotes[0].split(",")[0] == d.source_id.split(",")[0]
    norm, data = _norm_and_date(
        _version_of_type(excerpts["LGPD"], d.source_id, "Insertion_Version")
    )
    assert (d.amended_by, d.last_amended_on) == (norm, data)


def _mp_and_law(mp_text: str) -> dict[str, Any]:
    caput = _caput(
        "art1_cpt",
        [_version("Original_Version", "texto sintético")],
        children=[
            {
                "legislationIdentifier": "x!art1_cpt_inc1-1,mpv-1-2020-01-01",
                "legislationType": _type("inciso"),
                "workExample": [
                    _version("Insertion_Version", mp_text, name="I-A –", norm="MP sintética")
                ],
            },
            {
                "legislationIdentifier": "x!art1_cpt_inc1-1,lei-2-2020-06-01",
                "legislationType": _type("inciso"),
                "workExample": [
                    _version(
                        "Insertion_Version", "texto sintético", name="I-A –", norm="Lei sintética"
                    )
                ],
            },
        ],
    )
    return _synthetic_tree(_article("art1", [caput]))


def test_rn106_synthetic_repeated_mp_keeps_the_law() -> None:
    r = convert_tree(_mp_and_law("texto sintético"), CC)
    assert r.report.errors == []
    inc = {d.id: d for d in r.provisions}["CC:art1.inc1A"]
    assert inc.source_id == "art1_cpt_inc1-1,lei-2-2020-06-01"
    assert inc.amended_by == "Lei sintética"
    assert r.report.mp_repeated_by_law == ["art1_cpt_inc1-1,mpv-1-2020-01-01"]


def test_rn106_repeated_mp_with_different_text_becomes_error() -> None:
    r = convert_tree(_mp_and_law("texto sintético da MP"), CC)
    assert _errors_of(r, "art1_cpt_inc1-1,mpv-1-2020-01-01")
    assert r.report.mp_repeated_by_law == []


# --- RN-107: overridden veto and rectification -------------------------------------------------


def test_rn107_overridden_veto_the_vetoed_law_wins(
    excerpts: dict[str, dict[str, Any]], by_id: dict[str, Provision]
) -> None:
    lgpd = excerpts["LGPD"]
    id_inc10 = "art52_cpt_inc10,lei-13853-2019-07-08"
    norm, data = _norm_and_date(_version_of_type(lgpd, id_inc10, "Insertion_Version"))
    rejected = _version_of_type(lgpd, id_inc10, "Rejected_Veto_Version")
    for id_ in ("LGPD:art52.inc10", "LGPD:art52.par3"):
        d = by_id[id_]
        assert d.status is ProvisionStatus.IN_FORCE, id_
        assert (d.amended_by, d.last_amended_on) == (norm, data), id_
    assert by_id["LGPD:art52.inc10"].text == clean_text(rejected["text"])


def test_rn107_overridden_veto_without_identifiable_law_becomes_error() -> None:
    caput = _caput(
        "art1_cpt",
        [
            _version("Original_Version", "texto sintético", in_force=False),
            _version("Rejected_Veto_Version", "texto sintético novo", norm="Norma sintética"),
        ],
    )
    r = convert_tree(_synthetic_tree(_article("art1", [caput])), CC)
    assert r.provisions == [] and _errors_of(r, "art1_cpt")


def test_rn107_rectification_the_rectified_norm_wins(
    excerpts: dict[str, dict[str, Any]], by_id: dict[str, Provision]
) -> None:
    cf = excerpts["CF"]
    norm, data = _norm_and_date(_version_of_type(cf, "art7_cpt_inc29", "Text_Change_Version"))
    rectified = _version_of_type(cf, "art7_cpt_inc29", "Text_Rectification_Version")
    d = by_id["CF:art7.inc29"]
    assert d.text == clean_text(rectified["text"])
    assert (d.amended_by, d.last_amended_on) == (norm, data)


def test_rn107_rectification_without_identifiable_norm_becomes_error() -> None:
    caput = _caput(
        "art1_cpt",
        [
            _version("Original_Version", "texto sintético", in_force=False),
            _version("Text_Rectification_Version", "texto sintético novo", norm="Norma sintética"),
        ],
    )
    r = convert_tree(_synthetic_tree(_article("art1", [caput])), CC)
    assert r.provisions == [] and _errors_of(r, "art1_cpt")


# --- RN-105 v1.4: text of another norm in an amendment block ---------------------------------


def _synthetic_block(clause_versions: list[dict[str, Any]]) -> dict[str, Any]:
    clause = {
        "legislationIdentifier": "x!art2_cpt_alt1_art7_cpt_inc1",
        "legislationType": _type("inciso"),
        "workExample": clause_versions,
    }
    block = {
        "legislationIdentifier": "x!art2_cpt_alt1",
        "legislationType": _type("bloco.de.alteracao"),
        "hasPart": [
            _article(
                "art2_cpt_alt1_art7",
                [
                    _caput(
                        "art2_cpt_alt1_art7_cpt",
                        [_version("Original_Version", "texto sintético do caput")],
                        children=[clause],
                    )
                ],
                name="Art. 7º",
            )
        ],
    }
    caput = _caput("art2_cpt", [_version("Original_Version", "texto sintético")], children=[block])
    return _synthetic_tree(_article("art2", [caput], name="Art. 2º"))


def test_rn105_amendment_block_stays_out_and_is_stored_apart() -> None:
    r = convert_tree(
        _synthetic_block([_version("Original_Version", "texto sintético do inciso", name="I –")]),
        CC,
    )
    assert [d.id for d in r.provisions] == ["CC:art2"]
    assert r.provisions[0].text == "texto sintético"
    assert r.report.in_amendment_blocks == [
        "art2_cpt_alt1_art7",
        "art2_cpt_alt1_art7_cpt_inc1",
    ]
    assert r.report.errors == []
    assert r.blocks == [
        AmendmentBlock(
            statute_id="CC",
            provision_id="CC:art2",
            source_id="art2_cpt_alt1",
            text="texto sintético do caput texto sintético do inciso",
        )
    ]


def test_rn105_amendment_block_with_undefined_version_becomes_error() -> None:
    two_in_force = [
        _version("Original_Version", "texto sintético", name="I –"),
        _version("Text_Change_Version", "outro texto sintético", name="I –"),
    ]
    r = convert_tree(_synthetic_block(two_in_force), CC)
    assert _errors_of(r, "art2_cpt_alt1_art7_cpt_inc1")
    assert r.blocks == []


def test_rn105_block_with_unknown_node_type_becomes_error() -> None:
    tree = _synthetic_block([_version("Original_Version", "texto sintético", name="I –")])
    block = tree["hasPart"]["hasPart"][0]["hasPart"][0]["hasPart"][0]
    block["hasPart"].append(
        {
            "legislationIdentifier": "x!art2_cpt_alt1_tipo1",
            "legislationType": _type("tipo.sintetico"),
            "workExample": [_version("Original_Version", "texto sintético")],
        }
    )
    r = convert_tree(tree, CC)
    assert r.blocks == [] and _errors_of(r, "art2_cpt_alt1_tipo1")


def test_rn105_omissis_in_block_is_ignored_and_empty_block_becomes_error() -> None:
    tree = _synthetic_block([_version("Original_Version", "texto sintético", name="I –")])
    block = tree["hasPart"]["hasPart"][0]["hasPart"][0]["hasPart"][0]
    omissis = {"legislationIdentifier": "x!art2_cpt_alt1_omi1", "legislationType": _type("omissis")}
    block["hasPart"].append(omissis)
    r = convert_tree(tree, CC)
    assert r.report.errors == [] and len(r.blocks) == 1

    block["hasPart"] = [omissis]
    r = convert_tree(tree, CC)
    assert r.blocks == [] and _errors_of(r, "art2_cpt_alt1")


# --- Review adjustments (01/12/2026) ----------------------------------------------------------


def test_rn106_old_position_without_new_position_becomes_error() -> None:
    """The old node leaves the base only if exactly one moved new node sits at the same position."""
    tree = _synthetic_displacement("texto sintético")
    del tree["hasPart"]["hasPart"][1]  # the new node goes away
    r = convert_tree(tree, CC)
    assert _errors_of(r, "art2")
    assert r.report.moved == []


def test_rn107_indirect_amendment_counts_as_amendment(cc_excerpt: dict[str, Any]) -> None:
    r = convert_tree(cc_excerpt, CC)
    d = {x.id: x for x in r.provisions}["CC:art44.inc3"]
    norm, data = _norm_and_date(
        _version_of_type(cc_excerpt, "art44_cpt_inc3", "Text_Indirect_Change_Version")
    )
    assert (d.amended_by, d.last_amended_on) == (norm, data)


@pytest.mark.parametrize("type_", ["Text_Rectification_Version", "Rejected_Veto_Version"])
def test_rn107_amending_norm_equal_to_the_statute_itself_becomes_error(type_: str) -> None:
    """Rectification or overridden veto of the statute itself: RN-107 does not say what to do."""
    own = f"Lei nº 10.406 de {CC.enacted_on:%d/%m/%Y}"
    name = (
        f"Retificação à {own}"
        if "Rectification" in type_
        else f"Publicação de Veto Rejeitado da {own}"
    )
    caput = _caput(
        "art1_cpt",
        [
            _version("Original_Version", "texto sintético", in_force=False),
            _version(type_, "texto sintético novo", norm=name),
        ],
    )
    r = convert_tree(_synthetic_tree(_article("art1", [caput])), CC)
    assert r.provisions == [] and _errors_of(r, "art1_cpt")


def test_rn101_more_than_one_article_body_becomes_error() -> None:
    """The CF comes in only with the main articles; the ADCT is out (section 13)."""
    tree = _synthetic_tree(
        _article("art1", [_caput("art1_cpt", [_version("Original_Version", "texto sintético")])])
    )
    articulation = tree["hasPart"]
    tree["hasPart"] = [
        {
            "legislationIdentifier": f"x!componente{i}",
            "legislationType": _type("componente.autonomo.articulado"),
            "hasPart": [articulation],
        }
        for i in (1, 2)
    ]
    r = convert_tree(tree, CC)
    assert any("articulado" in e for e in r.report.errors)


# --- Surviving mutants of RN-1xx ---------------------------------------------------------------


def test_rn105_amendment_block_outside_a_provision_becomes_error() -> None:
    """RN-105: the block is "ligado ao dispositivo que contém a alteração"; without one, it
    cannot be stored."""
    block = _synthetic_block([_version("Original_Version", "texto sintético", name="I –")])
    loose = block["hasPart"]["hasPart"][0]["hasPart"][0]["hasPart"][0]
    r = convert_tree(_synthetic_tree(loose), CC)
    assert _errors_of(r, "art2_cpt_alt1")
    assert r.blocks == []


def test_rn303_two_source_nodes_with_the_same_canonical_id_become_error() -> None:
    """RN-303 and RN-105: each provision is stored separately, under its own ID."""
    articles = [
        _article(
            source_id,
            [_caput(f"art1_cpt{suffix}", [_version("Original_Version", "texto sintético")])],
        )
        for source_id, suffix in (("art1", ""), ("art1,lei-2-2020-01-01", ",lei-2-2020-01-01"))
    ]
    r = convert_tree(_synthetic_tree(*articles), CC)
    assert _errors_of(r, "art1,lei-2-2020-01-01")


def test_rn106_suppressed_mark_in_the_text_is_a_repeal() -> None:
    """RN-106: "Supressão de dispositivo por norma posterior equivale a revogação, e essa norma
    vai em revogado_por"; here only the text says it was suppressed."""
    version = _version("Text_Change_Version", "(Suprimido)", norm="Norma sintética")
    r = convert_tree(_synthetic_tree(_article("art1", [_caput("art1_cpt", [version])])), CC)
    (d,) = r.provisions
    assert (d.status, d.repealed_by) == (ProvisionStatus.REPEALED, "Norma sintética")


def test_rn106_vetoed_provision_has_no_repealing_norm() -> None:
    """RN-106: `revogado_por` holds "a norma revogadora"; a veto is not a repeal."""
    version = _version("Vetoed_Insertion_Version", "(VETADO)", norm="Norma sintética")
    r = convert_tree(_synthetic_tree(_article("art1", [_caput("art1_cpt", [version])])), CC)
    (d,) = r.provisions
    assert (d.status, d.repealed_by) == (ProvisionStatus.VETOED, None)


def test_rn106_repeated_mp_with_descendants_becomes_error() -> None:
    """RN-106: the provision stays once, as included by the law. The MP node's children have no
    counterpart under the law's node, so dropping it would lose them (RN-105)."""
    tree = _mp_and_law("texto sintético")
    caput = tree["hasPart"]["hasPart"][0]["hasPart"][0]
    mp_clause = caput["hasPart"][0]
    mp_clause["hasPart"] = [
        {
            "legislationIdentifier": "x!art1_cpt_inc1-1_ali1,mpv-1-2020-01-01",
            "legislationType": _type("alinea"),
            "workExample": [_version("Insertion_Version", "texto sintético", name="a)")],
        }
    ]
    r = convert_tree(tree, CC)
    assert _errors_of(r, "art1_cpt_inc1-1,mpv-1-2020-01-01")
    assert r.report.mp_repeated_by_law == []


def test_rn105_excluded_mp_descendants_are_counted_in_the_report() -> None:
    """RN-105: a source provision that does not go to the base is accounted for in the report,
    its descendants included."""
    suppressed = _version("Suppression_Version", "(Suprimido)")
    child = {
        "legislationIdentifier": "x!art2_par1,mpv-1-2020-01-01",
        "legislationType": _type("paragrafo"),
        "workExample": [_version("Suppression_Version", "(Suprimido)", name="§ 1º")],
    }
    mp_node = _article(
        "art2,mpv-1-2020-01-01",
        [_caput("art2_cpt,mpv-1-2020-01-01", [suppressed], children=[child])],
        article_versions=[_version("Suppression_Version", "", name="Art. 2º")],
    )
    r = convert_tree(_synthetic_tree(mp_node), CC)
    assert r.report.errors == [] and r.provisions == []
    assert r.report.excluded_mp == ["art2,mpv-1-2020-01-01", "art2_par1,mpv-1-2020-01-01"]
