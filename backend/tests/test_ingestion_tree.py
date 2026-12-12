"""Adapter for the normas.leg.br tree (RN-103 to RN-108, RN-303).

Expected texts, norms and dates are read from the source excerpt (RN-806), never typed.
Synthetic cases use markers ("texto sintético", "Norma sintética"), no law text.
The ingestion decisions of 30/11/2026 are described in the `ipsis.ingestion.normas_tree` module.
"""

import copy
import re
from datetime import date
from typing import Any

import pytest

from ipsis.domain import Provision, ProvisionLevel, ProvisionStatus, StatuteType
from ipsis.ingestion.catalog import CATALOG
from ipsis.ingestion.common import ConversionResult, DivergentMetadata
from ipsis.ingestion.normas_tree import check_metadata, convert_tree
from tests.conftest import source_node, versions

CC = CATALOG["CC"]


@pytest.fixture(scope="module")
def result(cc_excerpt: dict[str, Any]) -> ConversionResult:
    return convert_tree(cc_excerpt, CC)


@pytest.fixture(scope="module")
def by_id(result: ConversionResult) -> dict[str, Provision]:
    return {d.id: d for d in result.provisions}


def _in_force(tree: dict[str, Any], source_id: str) -> dict[str, Any]:
    vs = [
        v
        for v in versions(source_node(tree, source_id))
        if "Court_Decision" not in v["legislationType"]
    ]
    in_force = [v for v in vs if v.get("legislationLegalForce") != "NotInForce"]
    return in_force[0] if in_force else vs[-1]


def source_text_in_force(tree: dict[str, Any], source_id: str) -> str:
    return str(_in_force(tree, source_id)["text"])


def source_norm_in_force(tree: dict[str, Any], source_id: str) -> tuple[str, date]:
    """Norm (name, or URN when the source has no name) and date, read from the version in force."""
    consolidates = _in_force(tree, source_id)["legislationConsolidates"]
    m = re.search(r"(urn:lex:[^@!&]+)", consolidates["@id"])
    assert m
    data = re.search(r":(\d{4}-\d{2}-\d{2});", m.group(1))
    assert data
    return consolidates.get("name") or m.group(1), date.fromisoformat(data.group(1))


def _errors_of(result: ConversionResult, source_id: str) -> list[str]:
    return [e for e in result.report.errors if e.startswith(source_id + ":")]


# --- RN-103: metadata ---------------------------------------------------------------------


def test_rn103_metadata_match_the_catalog(result: ConversionResult) -> None:
    m = result.metadata
    assert (m.type, m.number, m.enacted_on, m.repealed) == (
        CC.type,
        CC.number,
        CC.enacted_on,
        CC.repealed,
    )
    assert m.type is StatuteType.LAW
    check_metadata(m, CC)  # does not raise


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("legislationIdentifier", "urn:lex:br:federal:lei:2002-01-10;10407"),
        ("legislationDate", "2002-01-11"),
        (
            "legislationType",
            {"@id": "https://normas.leg.br/x?urn=urn:lex:br:federal:tipo.norma:decreto.lei"},
        ),
        ("legislationLegalForce", "NotInForce"),
    ],
)
def test_rn103_mismatched_metadata_stops_ingestion(
    cc_excerpt: dict[str, Any], key: str, value: Any
) -> None:
    changed_tree = copy.deepcopy(cc_excerpt)
    changed_tree[key] = value
    with pytest.raises(DivergentMetadata):
        check_metadata(convert_tree(changed_tree, CC).metadata, CC)


def test_rn103_urn_comes_from_the_source(
    cc_excerpt: dict[str, Any], result: ConversionResult
) -> None:
    assert result.metadata.urn == cc_excerpt["legislationIdentifier"]
    changed_tree = copy.deepcopy(cc_excerpt)
    changed_tree["legislationIdentifier"] += "@marcador-de-teste"
    assert convert_tree(changed_tree, CC).metadata.urn.endswith("@marcador-de-teste")


# --- RN-105 and RN-303: structure and IDs -------------------------------------------------


def test_rn105_hierarchy_order_and_unique_ids(result: ConversionResult) -> None:
    ids = [d.id for d in result.provisions]
    assert len(ids) == len(set(ids))
    assert [d.order for d in result.provisions] == list(range(1, len(ids) + 1))
    seen: set[str] = set()
    for d in result.provisions:
        assert d.statute_id == "CC" and d.id.startswith("CC:")
        if d.level is ProvisionLevel.ARTICLE:
            assert d.parent_id is None
        else:
            assert d.parent_id in seen  # the parent comes first, in document order
            assert d.id.startswith(d.parent_id + ".")
        seen.add(d.id)


def test_rn303_caput_without_own_node_and_clauses_on_the_article(
    cc_excerpt: dict[str, Any], by_id: dict[str, Provision]
) -> None:
    assert not any(".cpt" in i for i in by_id)
    assert by_id["CC:art3"].text == source_text_in_force(cc_excerpt, "art3_cpt")
    assert by_id["CC:art3.inc1"].parent_id == "CC:art3"
    assert by_id["CC:art3.inc1"].level is ProvisionLevel.CLAUSE


def test_rn303_in_force_label_defines_id_on_renumbering(by_id: dict[str, Provision]) -> None:
    # In the source, the "art44_par1u" node has a renumbering version to § 1º.
    assert by_id["CC:art44.par1"].source_id == "art44_par1u"
    assert "CC:art44.parunico" not in by_id


def test_rn303_label_different_from_source_id_without_renumbering_becomes_error() -> None:
    inc = {
        "legislationIdentifier": "x!art1_cpt_inc2",
        "legislationType": _type("inciso"),
        "workExample": [_version("Original_Version", "texto sintético", name="III –")],
    }
    caput = _caput("art1_cpt", [_version("Original_Version", "texto sintético")], children=[inc])
    r = convert_tree(_synthetic_tree(_article("art1", [caput])), CC)
    assert [d.id for d in r.provisions] == ["CC:art1"]
    assert _errors_of(r, "art1_cpt_inc2")


def test_rn303_added_article_gets_a_letter(by_id: dict[str, Provision]) -> None:
    assert by_id["CC:art48A"].source_id.startswith("art48-1")
    assert by_id["CC:art48A"].level is ProvisionLevel.ARTICLE


def test_rn303_sole_paragraph(by_id: dict[str, Provision]) -> None:
    assert by_id["CC:art227.parunico"].level is ProvisionLevel.PARAGRAPH


def test_rn303_missing_label_uses_the_last_source_label_and_is_counted() -> None:
    inc = {
        "legislationIdentifier": "x!art1_cpt_inc2",
        "legislationType": _type("inciso"),
        "workExample": [
            _version("Original_Version", "texto sintético", name="II –", in_force=False),
            _version("Reinsertion_Version", "texto sintético novo", norm="Norma sintética"),
        ],
    }
    caput = _caput("art1_cpt", [_version("Original_Version", "texto sintético")], children=[inc])
    r = convert_tree(_synthetic_tree(_article("art1", [caput])), CC)
    d = {x.id: x for x in r.provisions}["CC:art1.inc2"]
    assert d.label == "II –"
    assert d.text == "texto sintético novo"
    assert r.report.missing_labels == ["art1_cpt_inc2"]


# --- Effective version --------------------------------------------------------------------


def test_rn108_ambiguous_effective_version_becomes_error() -> None:
    two_in_force = [
        _version("Original_Version", "texto sintético"),
        _version("Text_Change_Version", "outro"),
    ]
    r = convert_tree(_synthetic_tree(_article("art1", [_caput("art1_cpt", two_in_force)])), CC)
    assert r.provisions == [] and _errors_of(r, "art1_cpt")

    none_ = [_version("Original_Version", "texto sintético", in_force=False)]
    r = convert_tree(_synthetic_tree(_article("art1", [_caput("art1_cpt", none_)])), CC)
    assert r.provisions == [] and _errors_of(r, "art1_cpt")


def test_rn108_only_in_force_text(cc_excerpt: dict[str, Any], by_id: dict[str, Provision]) -> None:
    vs = versions(source_node(cc_excerpt, "art3_cpt"))
    assert by_id["CC:art3"].text == source_text_in_force(cc_excerpt, "art3_cpt")
    assert by_id["CC:art3"].text != vs[0]["text"]


# --- RN-106: status --------------------------------------------------------------------------


def test_rn106_repealed_with_repealed_by(
    cc_excerpt: dict[str, Any], by_id: dict[str, Provision]
) -> None:
    inc = by_id["CC:art3.inc1"]
    assert inc.status is ProvisionStatus.REPEALED
    assert inc.repealed_by == source_norm_in_force(cc_excerpt, "art3_cpt_inc1")[0]
    assert inc.amended_by is None


def test_rn106_vetoed(by_id: dict[str, Provision]) -> None:
    assert by_id["CC:art62.parunico.inc10"].status is ProvisionStatus.VETOED


def test_rn106_amendment_veto_keeps_in_force(by_id: dict[str, Provision]) -> None:
    art = by_id["CC:art981"]
    assert art.status is ProvisionStatus.IN_FORCE
    assert art.amended_by is None


def test_rn106_repealed_caput_with_in_force_paragraph_is_reported(
    result: ConversionResult, by_id: dict[str, Provision]
) -> None:
    assert by_id["CC:art227"].status is ProvisionStatus.REPEALED
    assert by_id["CC:art227.parunico"].status is ProvisionStatus.IN_FORCE
    assert "CC:art227" in result.report.repealed_with_children_in_force


def test_rn106_in_force_caput_status_prevails_over_the_article(
    cc_excerpt: dict[str, Any], result: ConversionResult, by_id: dict[str, Provision]
) -> None:
    # In the source, the node of article 1.768 is repealed and the caput's is re-added and in force.
    # Decision of 01/12/2026: the status of the caput in force always wins.
    art = by_id["CC:art1768"]
    assert art.status is ProvisionStatus.IN_FORCE
    assert art.repealed_by is None
    assert art.text == source_text_in_force(cc_excerpt, "art1768_cpt")
    assert (art.amended_by, art.last_amended_on) == source_norm_in_force(cc_excerpt, "art1768_cpt")
    note = _in_force(cc_excerpt, "art1768_cpt").get("publisherNote")
    assert note and note in art.annotations
    assert not _errors_of(result, "art1768")
    assert "CC:art1768" in result.report.article_caput_conflicts


def test_rn106_caput_status_also_prevails_between_repealed_and_vetoed() -> None:
    article = _article(
        "art1",
        [_caput("art1_cpt", [_version("Repeal_Version", "(Revogado)", norm="Norma sintética")])],
        article_versions=[_version("Vetoed_Insertion_Version", "", name="Art. 1º")],
    )
    r = convert_tree(_synthetic_tree(article), CC)
    (d,) = r.provisions
    assert d.status is ProvisionStatus.REPEALED
    assert d.repealed_by == "Norma sintética"
    assert r.report.article_caput_conflicts == ["CC:art1"]


def test_rn106_court_decision_ignored(
    cc_excerpt: dict[str, Any], result: ConversionResult, by_id: dict[str, Provision]
) -> None:
    art = by_id["CC:art186"]
    assert art.text == source_text_in_force(cc_excerpt, "art186_cpt")
    assert art.status is ProvisionStatus.IN_FORCE
    assert art.amended_by is None
    assert art.annotations == ()  # the court decision note is not stored
    assert result.report.ignored_judicial_versions >= 1


def test_rn106_node_only_with_court_decision_becomes_report_error() -> None:
    tree = _synthetic_tree(
        _article(
            "art1", [_caput("art1_cpt", [_version("Court_Decision_Version", "texto sintético")])]
        )
    )
    r = convert_tree(tree, CC)
    assert r.provisions == []
    assert _errors_of(r, "art1_cpt")


# --- RN-107: last amendment ---------------------------------------------------------------


def test_rn107_given_wording_fills_amended_by_and_date(
    cc_excerpt: dict[str, Any], by_id: dict[str, Provision]
) -> None:
    art = by_id["CC:art3"]
    assert (art.amended_by, art.last_amended_on) == source_norm_in_force(cc_excerpt, "art3_cpt")


def test_rn107_added_fills_amended_by(
    cc_excerpt: dict[str, Any], by_id: dict[str, Provision]
) -> None:
    inc = by_id["CC:art44.inc5"]  # in the source, only the addition version
    expected = source_norm_in_force(cc_excerpt, "art44_cpt_inc5,lei-10825-2003-12-22")
    assert (inc.amended_by, inc.last_amended_on) == expected


def test_rn107_added_article_with_amended_caput_most_recent_wins(
    cc_excerpt: dict[str, Any], by_id: dict[str, Provision]
) -> None:
    art = by_id["CC:art48A"]
    inclusion = source_norm_in_force(cc_excerpt, "art48-1,lei-14195-2021-08-26")
    caput = source_norm_in_force(cc_excerpt, "art48-1_cpt,lei-14195-2021-08-26")
    assert caput[1] > inclusion[1]
    assert (art.amended_by, art.last_amended_on) == caput


def test_rn107_norm_only_with_urn_in_the_source(
    cc_excerpt: dict[str, Any], result: ConversionResult
) -> None:
    # The version in force of the caput of art. 50 has only the norm's URN, without a name.
    art = {d.id: d for d in result.provisions}["CC:art50"]
    expected = source_norm_in_force(cc_excerpt, "art50_cpt")
    assert expected[0].startswith("urn:lex:")
    assert (art.amended_by, art.last_amended_on) == expected
    assert "CC:art50" not in result.report.no_amendment_date


def _restored_wording_norm(tree: dict[str, Any], source_id: str) -> tuple[str, date] | None:
    """Reads from the excerpt the latest previous version with the same text as the restored one."""
    vs = versions(source_node(tree, source_id))
    in_force = _in_force(tree, source_id)
    assert in_force["legislationType"] == "Text_Restoration_Version"
    i = vs.index(in_force)
    # The restoration undoes the MP versions right before it.
    while i > 0 and "Medida Provisória" in str(vs[i - 1].get("legislationConsolidates")):
        i -= 1
    origin = vs[i - 1]
    assert origin.get("text") == in_force["text"]
    if origin["legislationType"] == "Original_Version":
        return None
    consolidates = origin["legislationConsolidates"]
    m = re.search(r":(\d{4}-\d{2}-\d{2});", consolidates["@id"])
    assert m
    return consolidates["name"], date.fromisoformat(m.group(1))


def test_rn107_restored_wording_keeps_the_norm_that_gave_the_wording(
    cc_excerpt: dict[str, Any], by_id: dict[str, Provision]
) -> None:
    source_id = "art206-1_cpt,lei-14195-2021-08-26"
    expected = _restored_wording_norm(cc_excerpt, source_id)
    assert expected is not None
    # The norm of the restoration version is not the one that gave the wording.
    assert expected[0] != source_norm_in_force(cc_excerpt, source_id)[0]
    art = by_id["CC:art206A"]
    assert (art.amended_by, art.last_amended_on) == expected


def test_rn107_restored_wording_does_not_keep_the_lapsed_mp(
    cc_excerpt: dict[str, Any], by_id: dict[str, Provision]
) -> None:
    # In the source, the MP version has the same text as the previous law's version.
    source_id = "art1142_par1,lei-14195-2021-08-26"
    expected = _restored_wording_norm(cc_excerpt, source_id)
    assert expected is not None and "Medida Provisória" not in expected[0]
    par = by_id["CC:art1142.par1"]
    assert (par.amended_by, par.last_amended_on) == expected


def test_rn107_restoration_without_mp_right_before_becomes_error() -> None:
    vs = [
        _version(
            "Insertion_Version", "texto sintético", norm="Lei nº 1 de 02/01/2020", in_force=False
        ),
        _version("Text_Restoration_Version", "texto sintético", norm="Norma sintética"),
    ]
    r = convert_tree(_synthetic_tree(_article("art1", [_caput("art1_cpt", vs)])), CC)
    assert r.provisions == [] and _errors_of(r, "art1_cpt")


def test_rn107_restored_original_wording_stays_empty(
    cc_excerpt: dict[str, Any], by_id: dict[str, Provision]
) -> None:
    assert _restored_wording_norm(cc_excerpt, "art423_cpt") is None
    art = by_id["CC:art423"]
    assert (art.amended_by, art.last_amended_on) == (None, None)


def test_rn107_restoration_without_equal_previous_wording_becomes_error() -> None:
    vs = [
        _version("Original_Version", "texto sintético A", in_force=False),
        _version(
            "Text_Change_Version",
            "texto sintético B",
            norm="Medida Provisória nº 1 de 02/01/2020",
            in_force=False,
        ),
        _version("Text_Restoration_Version", "texto sintético C", norm="Norma sintética"),
    ]
    r = convert_tree(_synthetic_tree(_article("art1", [_caput("art1_cpt", vs)])), CC)
    assert r.provisions == [] and _errors_of(r, "art1_cpt")


def test_rn107_missing_date_is_counted_in_the_report() -> None:
    version = _version("Text_Change_Version", "texto sintético", norm="Norma sem data")
    r = convert_tree(_synthetic_tree(_article("art1", [_caput("art1_cpt", [version])])), CC)
    assert r.provisions[0].amended_by == "Norma sem data"
    assert r.provisions[0].last_amended_on is None
    assert r.report.no_amendment_date == ["CC:art1"]


def test_rn107_undecidable_most_recent_becomes_error() -> None:
    article = _article(
        "art1",
        [],
        article_versions=[_version("Insertion_Version", "", norm="Norma sem data", name="Art. 1º")],
    )
    caput = _caput(
        "art1_cpt",
        [_version("Insertion_Version", "texto sintético", norm="Lei nº 1 de 02/01/2020")],
    )
    article["hasPart"] = [caput]
    r = convert_tree(_synthetic_tree(article), CC)
    assert r.provisions == [] and _errors_of(r, "art1")


def test_rn107_several_amendments_one_without_norm_becomes_error() -> None:
    article = _article(
        "art1",
        [_caput("art1_cpt", [_version("Text_Change_Version", "texto sintético")])],
        article_versions=[
            _version("Insertion_Version", "", name="Art. 1º", norm="Lei nº 1 de 02/01/2020")
        ],
    )
    r = convert_tree(_synthetic_tree(article), CC)
    assert r.provisions == [] and _errors_of(r, "art1")


def test_rn106_conflict_uses_only_the_caput_norm_and_annotations() -> None:
    article_note = _version("Repeal_Version", "", name="Art. 1º", norm="Lei nº 2 de 02/01/2021")
    article_note["publisherNote"] = "nota sintética do artigo"
    caput_in_force = _version(
        "Reinsertion_Version", "texto sintético", norm="Lei nº 3 de 02/01/2022"
    )
    caput_in_force["publisherNote"] = "nota sintética do caput"
    article = _article(
        "art1",
        [_caput("art1_cpt", [caput_in_force])],
        article_versions=[
            _version(
                "Insertion_Version",
                "",
                name="Art. 1º",
                norm="Lei nº 1 de 02/01/2020",
                in_force=False,
            ),
            article_note,
        ],
    )
    r = convert_tree(_synthetic_tree(article), CC)
    (d,) = r.provisions
    assert d.status is ProvisionStatus.IN_FORCE
    assert (d.amended_by, d.last_amended_on) == ("Lei nº 3 de 02/01/2022", date(2022, 1, 2))
    assert d.annotations == ("nota sintética do caput",)
    assert r.report.article_caput_conflicts == ["CC:art1"]


# --- Source annotations -------------------------------------------------------------------


def test_rn106_source_annotation_stays_out_of_the_text() -> None:
    version = _version("Reinsertion_Version", "texto sintético", norm="Norma sintética")
    version["publisherNote"] = "nota sintética"
    r = convert_tree(_synthetic_tree(_article("art1", [_caput("art1_cpt", [version])])), CC)
    (d,) = r.provisions
    assert d.annotations == ("nota sintética",)
    assert "nota" not in d.text


# --- Nodes of a lapsed or converted MP (decision of 30/11/2026) ----------------------------


def test_lapsed_or_converted_mp_excluded_and_counted(
    result: ConversionResult, by_id: dict[str, Provision]
) -> None:
    excluded = result.report.excluded_mp
    assert "art50_par1,mpv-881-2019-04-30" in excluded
    assert "art206-1,mpv-1040-2021-03-29" in excluded
    assert all(",mpv-" in e for e in excluded)
    assert by_id["CC:art50.par1"].source_id == "art50_par1,lei-13874-2019-09-20"
    assert not any(",mpv-" in d.source_id for d in by_id.values())


def test_mp_exclusion_only_hits_suppressed_nodes(
    cc_excerpt: dict[str, Any], result: ConversionResult
) -> None:
    """Every excluded node (and every descendant) has, in the source, a suppression version in force
    with the text marked as suppressed, or is an article node without its own text."""
    for excluded_id in result.report.excluded_mp:
        in_force = _in_force(cc_excerpt, excluded_id)
        assert in_force["legislationType"] == "Suppression_Version", excluded_id
        text = str(in_force.get("text") or "")
        assert text.startswith("(Suprimid") or (text == "" and "_" not in excluded_id.split(",")[0])


def test_mp_with_applicability_suppression_is_not_excluded() -> None:
    mp_node = _article(
        "art2,mpv-1-2020-01-01",
        [
            _caput(
                "art2_cpt,mpv-1-2020-01-01",
                [_version("Insertion_Version", "texto sintético", norm="Norma sintética")],
            )
        ],
        name="Art. 2º",
        article_versions=[
            _version(
                "Applicability_Suppression_Version", "", name="Art. 2º", norm="Norma sintética"
            )
        ],
    )
    r = convert_tree(_synthetic_tree(mp_node), CC)
    assert [d.id for d in r.provisions] == ["CC:art2"]
    assert r.report.excluded_mp == []


def test_mp_without_suppression_is_not_excluded() -> None:
    mp_node = _article(
        "art2,mpv-1-2020-01-01",
        [_caput("art2_cpt,mpv-1-2020-01-01", [_version("Insertion_Version", "texto sintético")])],
        name="Art. 2º",
    )
    r = convert_tree(_synthetic_tree(mp_node), CC)
    assert [d.id for d in r.provisions] == ["CC:art2"]
    assert r.report.excluded_mp == []


def test_suppressed_mp_with_unsuppressed_descendant_becomes_error() -> None:
    child = {
        "legislationIdentifier": "x!art2_par1,lei-2-2020-01-01",
        "legislationType": _type("paragrafo"),
        "workExample": [
            _version("Insertion_Version", "texto sintético", name="§ 1º", norm="Norma sintética")
        ],
    }
    mp_node = _article(
        "art2,mpv-1-2020-01-01",
        [
            _caput("art2_cpt,mpv-1-2020-01-01", [_version("Suppression_Version", "(Suprimido)")]),
            child,
        ],
        name="Art. 2º",
        article_versions=[
            _version("Insertion_Version", "", name="Art. 2º", in_force=False),
            _version("Suppression_Version", "", name="Art. 2º"),
        ],
    )
    r = convert_tree(_synthetic_tree(mp_node), CC)
    assert r.report.excluded_mp == []
    assert _errors_of(r, "art2,mpv-1-2020-01-01")


# --- Report -------------------------------------------------------------------------------


def test_report_counts_by_level_and_status(result: ConversionResult) -> None:
    report = result.report
    assert report.total_provisions == len(result.provisions)
    assert sum(report.by_level.values()) == report.total_provisions
    assert sum(report.by_status.values()) == report.total_provisions


# --- Synthetic trees (no law text) --------------------------------------------------------


def _version(
    type_: str,
    text: str,
    *,
    norm: str | None = None,
    name: str | None = None,
    in_force: bool = True,
) -> dict[str, Any]:
    v: dict[str, Any] = {"legislationType": type_, "text": text}
    if norm:
        v["legislationConsolidates"] = {"name": norm}
    if name:
        v["name"] = name
    if not in_force:
        v["legislationLegalForce"] = "NotInForce"
    return v


def _type(t: str) -> dict[str, str]:
    return {"@id": f"https://normas.leg.br/x?urn=urn:lex:br:federal:tipo.dispositivo:{t}"}


def _caput(
    source_id: str, vs: list[dict[str, Any]], children: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    node: dict[str, Any] = {
        "legislationIdentifier": f"x!{source_id}",
        "legislationType": _type("caput"),
        "workExample": vs,
    }
    if children:
        node["hasPart"] = children
    return node


def _article(
    source_id: str,
    children: list[dict[str, Any]],
    name: str = "Art. 1º",
    article_versions: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "legislationIdentifier": f"x!{source_id}",
        "legislationType": _type("artigo"),
        "workExample": article_versions or [_version("Original_Version", "", name=name)],
        "hasPart": children,
    }


def _synthetic_tree(*articles: dict[str, Any]) -> dict[str, Any]:
    return {
        "legislationIdentifier": "urn:lex:br:federal:lei:2002-01-10;10406",
        "legislationDate": "2002-01-10",
        "legislationType": {"@id": "https://normas.leg.br/x?urn=urn:lex:br:federal:tipo.norma:lei"},
        "headline": "sintético",
        "hasPart": {
            "legislationIdentifier": "x!articulacao",
            "legislationType": _type("articulacao"),
            "hasPart": list(articles),
        },
    }
