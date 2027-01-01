"""Adapter for the compiled Planalto HTML (stage 2b).

The behavior cases use synthetic HTML with generic text ("Texto A"), never law text
(RN-806). The rebuild of the 8 statutes uses the versioned files in `dados/fontes/`.
"""

import hashlib
import json
import re
import shutil
import socket
from dataclasses import replace
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

import pytest

from ipsis.base.files import (
    REPORT_FILE,
    STATUTES_FILE,
    read_provisions,
    read_statutes,
)
from ipsis.base.lexml import StoredDates
from ipsis.domain import ProvisionLevel, ProvisionStatus, StatuteType
from ipsis.ingestion import __main__ as ingestion_cli
from ipsis.ingestion.catalog import CATALOG, Adapter, CatalogEntry
from ipsis.ingestion.collection import InvalidLocalSource, read_local_source
from ipsis.ingestion.common import DivergentMetadata, SourceMetadata, roman_to_int
from ipsis.ingestion.pipeline import ingest
from ipsis.ingestion.planalto_html import (
    UNLABELED,
    convert_planalto,
    decode,
    normas_metadata,
    page_lines,
    read_label,
)
from ipsis.ingestion.planalto_html.tables import CHECKED_OUT, LABEL_CORRECTIONS
from ipsis.official_sources import UnofficialSource

from .conftest import BASE_DIR, ROOT

SOURCES_DIR = ROOT / "dados" / "fontes" / "planalto"
LEXML_DATES = ROOT / "dados" / "fontes" / "lexml" / "datas_normas.json"
PLANALTO = sorted(i for i, e in CATALOG.items() if e.adapter is Adapter.PLANALTO_HTML)

INPUT = CatalogEntry(
    id="TESTE",
    name="Lei de teste",
    type=StatuteType.LAW,
    number=1234,
    enacted_on=date(2000, 1, 2),
    repealed=False,
    query_urn="urn:lex:br:federal:lei:2000-01-02;1234",
    adapter=Adapter.PLANALTO_HTML,
    planalto_url="https://www.planalto.gov.br/ccivil_03/leis/l1234.htm",
)
META = SourceMetadata(
    urn=INPUT.query_urn,
    type=StatuteType.LAW,
    number=1234,
    enacted_on=date(2000, 1, 2),
    repealed=False,
    name="",
)


def _page(*body: str, input_: CatalogEntry = INPUT) -> bytes:
    """Page in the Planalto format: heading, articles and signature."""
    paragraphs = "".join(f"<p>{c}</p>\n" for c in body)
    html = (
        "<html><head><title>x</title></head><body>"
        "<p>LEI Nº 1.234, DE 2 DE JANEIRO DE 2000.</p>\n"
        f"<p>Preâmbulo.</p>\n{paragraphs}"
        "<p>Brasília, 2 de janeiro de 2000; 179º da Independência.</p></body></html>"
    )
    return html.encode("cp1252")


def _convert(*body: str, input_: CatalogEntry = INPUT):  # type: ignore[no-untyped-def]
    return convert_planalto(_page(*body, input_=input_), input_, META)


def _by_id(result) -> dict:  # type: ignore[no-untyped-def]
    return {d.id: d for d in result.provisions}


# --- Page reading ------------------------------------------------------------------------


def test_planalto_decodes_strict_cp1252() -> None:
    assert decode("ção".encode("cp1252")) == "ção"
    with pytest.raises(UnicodeDecodeError):
        decode(b"\x81")  # byte with no cp1252 character


def test_planalto_reads_after_closed_html() -> None:
    """Some pages have `</html>` in the middle; what follows is articles and must not vanish."""
    html = "<html><body><p>Art. 1º Texto A.</p></body></html>\n<p>Art. 2º Texto B.</p>"
    assert [ln.completo for ln in page_lines(html)] == [
        "Art. 1º Texto A.",
        "Art. 2º Texto B.",
    ]


def test_planalto_strikethrough_by_tag_and_by_style() -> None:
    html = (
        "<p><strike>Art. 1º Antigo.</strike></p>"
        '<p><span style="text-decoration: line-through">Art. 1º Velho.</span></p>'
        "<p>Art. 1º Novo.</p>"
    )
    rows = page_lines(html)
    assert [ln.live for ln in rows] == ["", "", "Art. 1º Novo."]
    assert rows[0].struck == "Art. 1º Antigo."


@pytest.mark.parametrize(
    ("text", "segment"),
    [
        ("Art. 1º Texto.", "art1"),
        ("Art. 1.000. Texto.", "art1000"),
        ("Art. 5º-A. Texto.", "art5A"),
        ("Art. 557 - O relator.", "art557"),  # "O" is the first word, not a suffix
        ("Art. . 189 - Texto.", "art189"),
        ("Art. 6 o Texto.", "art6"),  # ordinal in a <sup> split by the formatting
        ("§ 1º-A. Texto.", "par1A"),
        ("§ 1 o -A Texto.", "par1A"),
        ("§ 1º - Na mesma.", "par1"),  # "Na" is not a suffix
        ("Parágrafo Único. Texto.", "parunico"),
        ("IV - texto;", "inc4"),
        ("X. texto;", "inc10"),
        ("b) texto;", "alib"),
    ],
)
def test_rn303_planalto_labels(text: str, segment: str) -> None:
    lab = read_label(text)
    assert lab is not None and lab.segment == segment


# --- Conversion --------------------------------------------------------------------------


def test_rn106_planalto_struck_text_ignored_last_occurrence_wins() -> None:
    r = _convert(
        "Art. 1º Texto A:",
        "<strike>I - versão antiga;</strike>",
        "I - versão nova; (Redação dada pela Lei nº 9.999, de 3.4.2010)",
        "Art. 2º Texto B.",
    )
    d = _by_id(r)
    assert d["TESTE:art1.inc1"].text == "versão nova;"
    assert not r.report.errors


def test_rn107_planalto_most_recent_given_wording() -> None:
    r = _convert(
        "Art. 1º Texto A. (Incluído pela Lei nº 1.111, de 5.6.2001) "
        "(Redação dada pela Lei nº 2.222, de 7.8.2015)",
        "Art. 2º Texto B. (Incluído pela Lei nº 3.333, de 2020)",
    )
    d = _by_id(r)
    assert d["TESTE:art1"].amended_by == "Lei nº 2.222, de 7.8.2015"
    assert d["TESTE:art1"].last_amended_on == date(2015, 8, 7)
    assert d["TESTE:art1"].text == "Texto A."
    # Year only: the date stays empty and the case is counted (RN-107).
    assert d["TESTE:art2"].last_amended_on is None
    assert r.report.no_amendment_date == ["TESTE:art2"]


def _convert_with_dates(dates, *body: str):  # type: ignore[no-untyped-def]
    return convert_planalto(_page(*body), INPUT, META, lexml_dates=dates)


@pytest.mark.parametrize(
    ("norm", "expected_value"),
    [
        ("Lei nº 1.111, de 1º.10.1973", date(1973, 10, 1)),  # ordinal on the first day
        ("Decreto-lei nº 1.111, 11.10.1945", date(1945, 10, 11)),  # without the "de"
    ],
)
def test_rn107_planalto_full_date_in_the_source(norm: str, expected_value: date) -> None:
    """The source has the full date: it wins, without querying LexML."""
    r = _convert_with_dates(lambda *_: None, f"Art. 1º Texto A. (Redação dada pela {norm})")
    assert _by_id(r)["TESTE:art1"].last_amended_on == expected_value
    assert not r.report.no_amendment_date and not r.report.dates_from_lexml


def test_rn107_planalto_year_only_date_comes_from_lexml() -> None:
    """RN-107: without a full date in the source, the date comes from the LexML metadata."""
    requested: list[tuple[str, str, int]] = []

    def dates(type_: str, number: str, year: int) -> date | None:
        requested.append((type_, number, year))
        return date(2020, 3, 4)

    r = _convert_with_dates(
        dates,
        "Art. 1º Texto A. (Redação dada pela Lei nº 3.333, de 2020)",
        "Art. 2º Texto B. (Incluído pela Lei Complementar nº 44, de 2020)",
        "Art. 3º Texto C. (Incluído pelo Decreto-lei nº 5.555, de 2020)",
        "Art. 4º Texto D. (Incluído pela Medida Provisória nº 2.180-35, de 2020)",
        "Art. 5º Texto E. (Redação dada pela Lei nº 6.666, de 7.8.2015)",
    )
    d = _by_id(r)
    assert {d[f"TESTE:art{i}"].last_amended_on for i in range(1, 5)} == {date(2020, 3, 4)}
    assert d["TESTE:art1"].amended_by == "Lei nº 3.333, de 2020"  # as in the source
    assert requested == [  # the full date from the source is not queried
        ("lei", "3333", 2020),
        ("lei.complementar", "44", 2020),
        ("decreto.lei", "5555", 2020),
        ("medida.provisoria", "2180-35", 2020),
    ]
    assert not r.report.no_amendment_date
    assert r.report.dates_from_lexml["Lei nº 3.333, de 2020"] == "2020-03-04"


@pytest.mark.parametrize(
    ("first", "second", "from_lexml", "chosen", "chosen_date"),
    [
        # Neither has the full date in the source.
        (
            "Lei nº 1.111, de 2020",
            "Lei nº 2.222, de 2020",
            {"1111": date(2020, 9, 8), "2222": date(2020, 3, 4)},
            "Lei nº 1.111, de 2020",
            date(2020, 9, 8),
        ),
        # Only one lacks it, and LexML shows it is the more recent.
        (
            "Lei nº 1.111, de 2020",
            "Lei nº 2.222, de 5.6.2020",
            {"1111": date(2020, 9, 8)},
            "Lei nº 1.111, de 2020",
            date(2020, 9, 8),
        ),
        # Only one lacks it, and LexML shows it is the older.
        (
            "Lei nº 1.111, de 2020",
            "Lei nº 2.222, de 5.6.2020",
            {"1111": date(2020, 3, 4)},
            "Lei nº 2.222, de 5.6.2020",
            date(2020, 6, 5),
        ),
    ],
)
def test_rn107_planalto_same_year_tie_is_settled_by_lexml(
    first: str, second: str, from_lexml: dict[str, date], chosen: str, chosen_date: date
) -> None:
    """RN-107: "Havendo mais de uma, vale a mais recente. Se a fonte não trouxer a data completa
    da norma, ela é buscada nos metadados do LexML"."""
    requested: list[str] = []

    def dates(type_: str, number: str, year: int) -> date | None:
        requested.append(number)
        return from_lexml.get(number)

    r = _convert_with_dates(
        dates, f"Art. 1º Zorbo. (Incluído pela {first}) (Redação dada pela {second})"
    )
    assert not r.report.errors
    d = _by_id(r)["TESTE:art1"]
    assert (d.amended_by, d.last_amended_on) == (chosen, chosen_date)
    assert requested == list(from_lexml)  # each missing date once; the source's own never
    assert sorted(r.report.dates_from_lexml.values()) == sorted(
        v.isoformat() for v in from_lexml.values()
    )
    assert r.report.no_amendment_date == []


@pytest.mark.parametrize("from_lexml", [{}, {"1111": date(2020, 9, 8)}])
def test_rn107_planalto_same_year_tie_without_lexml_date_is_refused(
    from_lexml: dict[str, date],
) -> None:
    """RN-107: "Havendo mais de uma, vale a mais recente". With a date still missing after
    LexML, the most recent cannot be known, and the adapter refuses rather than guess, as it
    did before LexML was asked. Which norm and date the fields would hold then is not written
    in the RN."""
    r = _convert_with_dates(
        lambda _type, number, _year: from_lexml.get(number),
        "Art. 1º Zorbo. (Incluído pela Lei nº 1.111, de 2020) "
        "(Redação dada pela Lei nº 2.222, de 2020)",
    )
    assert any("mesmo ano sem data completa (RN-107)" in e for e in r.report.errors)


@pytest.mark.parametrize(
    ("response", "annotation"),
    [
        (None, "(Redação dada pela Lei nº 3.333, de 2020)"),  # LexML without a conclusive answer
        (date(2019, 3, 4), "(Redação dada pela Lei nº 3.333, de 2020)"),  # different year
        (
            date(2020, 3, 4),
            "(Redação dada pelo Ato Complementar nº 7, de 2020)",
        ),  # type without a URN
        (date(2020, 3, 4), "(Redação dada pelo Decreto nº 7, de 2020)"),  # decree: out
        (date(2020, 3, 4), "(Redação dada pela Lei nº 3.333, de 15 de 2020)"),  # malformed
        (date(2020, 3, 4), "(Redação dada pela Lei nº 3.333, de 20200)"),
        (date(2020, 3, 4), "(Redação dada pela Lei nº 3.333 e pela Lei nº 4.444, de 2020)"),
    ],
)
def test_rn107_planalto_inconclusive_lexml_leaves_the_date_empty(
    response: date | None, annotation: str
) -> None:
    r = _convert_with_dates(lambda *_: response, f"Art. 1º Texto A. {annotation}")
    assert _by_id(r)["TESTE:art1"].last_amended_on is None
    assert r.report.no_amendment_date == ["TESTE:art1"]
    assert not r.report.dates_from_lexml


@pytest.mark.parametrize(
    ("annotation", "key"),
    [
        ("(Incluído pela Leinº 3.333, de 2020)", ("lei", "3333", 2020)),
        ("(Incluído pela Lei 3.333. de 2020)", ("lei", "3333", 2020)),
        ("(Incluído pela Lcp nº 44, de 2020)", ("lei.complementar", "44", 2020)),
        ("(Incluído pelo Decreto Lei nº 5.555, de 2020)", ("decreto.lei", "5555", 2020)),
    ],
)
def test_rn107_planalto_norm_spellings_queried_on_lexml(
    annotation: str, key: tuple[str, str, int]
) -> None:
    """Irregular spellings in the source; the LexML title checks type, number and year."""
    requested: list[tuple[str, str, int]] = []

    def dates(*c: object) -> date:
        requested.append(c)  # type: ignore[arg-type]
        return date(2020, 3, 4)

    r = _convert_with_dates(dates, f"Art. 1º Texto A. {annotation}")
    assert requested == [key]
    assert _by_id(r)["TESTE:art1"].last_amended_on == date(2020, 3, 4)


TEST_CLT = replace(INPUT, id="CLT")
_RESTORED = "(Redação restabelecida pelo Decreto-lei nº 8.987-A, de 1946)"


def test_rn107_planalto_restored_by_dl_8987a_is_original_wording() -> None:
    """Outside the DL 8.080/1945 list, the restored wording is the original: empty fields, no gap in
    the report, only the informative count."""
    r = _convert(f"Art. 1º Texto A. {_RESTORED}", input_=TEST_CLT)
    d = _by_id(r)["CLT:art1"]
    assert d.amended_by is None and d.last_amended_on is None
    assert r.report.restored_original_wording == 1
    assert not r.report.no_amendment_date and not r.report.errors


def test_rn107_planalto_restored_in_the_dl_8080_list_dl_8080_wins() -> None:
    """Art. 532 (and its §§) is in the list of DL 8.080, of 11/10/1945."""
    r = _convert(
        "Art. 1º Texto A.",
        f"Art. 532. Texto B. {_RESTORED}",
        f"§ 1º Texto C. {_RESTORED}",
        input_=TEST_CLT,
    )
    for id_ in ("CLT:art532", "CLT:art532.par1"):
        d = _by_id(r)[id_]
        assert d.amended_by == "Decreto-lei nº 8.080, de 11.10.1945", id_
        assert d.last_amended_on == date(1945, 10, 11), id_
    assert r.report.restored_original_wording == 0 and not r.report.errors


def test_rn107_planalto_restored_with_later_amendment_most_recent_wins() -> None:
    r = _convert(
        f"Art. 1º Texto A. {_RESTORED} (Redação dada pela Lei nº 2.222, de 7.8.2015)",
        input_=TEST_CLT,
    )
    d = _by_id(r)["CLT:art1"]
    assert d.amended_by == "Lei nº 2.222, de 7.8.2015"
    assert d.last_amended_on == date(2015, 8, 7)
    assert r.report.restored_original_wording == 0


def test_rn107_planalto_restored_without_rule_becomes_error() -> None:
    r = _convert("Art. 1º Texto A. (Redação restabelecida pelo Decreto-lei nº 4, de 1946)")
    assert any("restabelecida" in e for e in r.report.errors)


def test_rn107_clt_the_20_restored_by_dl_8987a_have_the_original_wording() -> None:
    """The 20 CLT provisions with the annotation: none is in the DL 8.080 list, so all of them keep
    the original wording (empty fields)."""
    restored = [
        d
        for d in read_provisions(BASE_DIR, "CLT")
        if any("restabelecida" in a and "8.987-A" in a for a in d.annotations)
    ]
    assert [d.id.split(":")[1] for d in restored] == [
        "art511", "art511.par1", "art511.par2", "art511.par3", "art511.par4",
        "art513", "art513.alia", "art513.alib", "art513.alic", "art513.alid", "art513.alie",
        "art513.parunico",
        "art514", "art514.alia", "art514.alib", "art514.alic", "art514.parunico",
        "art514.parunico.alia", "art514.parunico.alib",
        "art515.parunico",
    ]  # fmt: skip
    for d in restored:
        assert d.status is ProvisionStatus.IN_FORCE, d.id
        assert d.amended_by is None and d.last_amended_on is None, d.id
    report = json.loads((BASE_DIR / "relatorio_ingestao.json").read_text())["CLT"]
    assert report["redacao_original_restaurada"] == 20
    assert not set(report["sem_data_alteracao"]) & {d.id for d in restored}


def test_rn106_planalto_repealed_and_vetoed() -> None:
    r = _convert(
        "Art. 1º Texto A:",
        "I - (revogado); (Redação dada pela Lei nº 5.555, de 2.3.2017)",
        "II - (VETADO).",
        "Art. 2º Revogado o prazo, vale o seguinte.",  # law text, not a mark
        "<strike>Art. 3º Texto antigo.</strike> (Revogado pela Lei nº 6.666, de 1.2.2003)",
    )
    d = _by_id(r)
    assert d["TESTE:art1.inc1"].status is ProvisionStatus.REPEALED
    assert d["TESTE:art1.inc1"].repealed_by == "Lei nº 5.555, de 2.3.2017"
    assert d["TESTE:art1.inc2"].status is ProvisionStatus.VETOED
    assert d["TESTE:art2"].status is ProvisionStatus.IN_FORCE
    assert d["TESTE:art3"].status is ProvisionStatus.REPEALED
    assert d["TESTE:art3"].repealed_by == "Lei nº 6.666, de 1.2.2003"


def test_rn106_planalto_collective_label_repealed() -> None:
    r = _convert(
        "Art. 1º Texto A.",
        "§§ 1º e 2º (Revogados pela Lei nº 7.777, de 1.1.2001)",
        "Art. 2º a Art. 4º (Revogado pela Lei nº 7.777, de 1.1.2001)",
        "Art. 5º Texto B.",
    )
    d = _by_id(r)
    repealed_ones = ["TESTE:art1.par1", "TESTE:art1.par2", "TESTE:art2", "TESTE:art3", "TESTE:art4"]
    assert all(d[i].status is ProvisionStatus.REPEALED for i in repealed_ones)
    assert not r.report.errors and not r.report.missing_articles


def test_planalto_penalty_completes_the_provision_and_heading_stays_out() -> None:
    r = _convert(
        "Epígrafe do artigo",
        "Art. 1º Texto A.",
        "Pena - sanção X. (Redação dada pela Lei nº 1.111, de 5.6.2001)",
        "Pena de tentativa",  # heading, not a penalty
        "Art. 2º Texto B.",
    )
    d = _by_id(r)
    assert d["TESTE:art1"].text == "Texto A. Pena - sanção X."
    assert d["TESTE:art1"].amended_by == "Lei nº 1.111, de 5.6.2001"
    assert d["TESTE:art2"].text == "Texto B."


def test_rn105_planalto_amendment_block_stays_out() -> None:
    r = _convert(
        "Art. 1º A Lei nº 1, de 1990, passa a vigorar com a seguinte redação:",
        "“Art. 9º Texto de outra norma.",
        "Parágrafo único. Mais texto de outra norma.” (NR)",
        "Art. 2º Texto B.",
    )
    assert set(_by_id(r)) == {"TESTE:art1", "TESTE:art2"}
    (block,) = r.blocks
    assert block.provision_id == "TESTE:art1"
    assert "Texto de outra norma" in block.text and "(NR)" not in block.text


def test_rn105_planalto_block_without_quotes_only_with_named_norm() -> None:
    r = _convert(
        "Art. 1º O Decreto-Lei nº 1, de 1940, passa a vigorar com as seguintes alterações:",
        "1) Art. 9º ......",
        "§ 4º Texto de outra norma.",
        "Art. 2º Será formulado quesito com a seguinte redação:",
        "Pergunta genérica?",
        "§ 1º Texto C.",
        "Art. 3º Texto B.",
    )
    d = _by_id(r)
    assert "TESTE:art1.par4" not in d and len(r.blocks) == 1
    # Without a named norm the line opens no block: § 1º of art. 2º stays in the base.
    assert "TESTE:art2.par1" in d


def test_planalto_out_of_order_article_and_unreadable_label_become_errors() -> None:
    r = _convert("Art. 1º Texto A.", "Art. 3º Texto C.", "Art. 2º Texto B.")
    assert any("fora de ordem" in e for e in r.report.errors)
    r = _convert("Art. 1º Texto A.", "Artigo segundo, texto B.")
    assert any("rótulo não reconhecido" in e for e in r.report.errors)


def test_planalto_missing_article_and_in_force_without_text_go_to_the_report() -> None:
    r = _convert("Art. 1º Texto A.", "§ 1º (Vide ADIN nº 1)", "Art. 3º Texto C.")
    assert r.report.missing_articles == [2]
    assert r.report.in_force_without_text == ["TESTE:art1.par1"]


def test_rn102_planalto_last_wording_of_the_repealed() -> None:
    """In a repealed statute everything is struck through: the strikethrough is ignored and the last
    occurrence wins."""
    input_ = replace(INPUT, repealed=True)
    r = _convert(
        "<strike>Art. 1º Texto A:</strike>",
        "<strike>I - versão antiga;</strike>",
        "<strike>II - versão antiga;</strike>",
        "<strike>I - versão nova;</strike>",
        "<strike>Art. 2º Texto B.</strike>",
        input_=input_,
    )
    d = _by_id(r)
    assert d["TESTE:art1.inc1"].text == "versão nova;"
    assert "TESTE:art1.inc2" not in d  # the list started over: the previous version leaves whole
    assert not r.report.errors


def test_rn103_planalto_heading_matches_catalog() -> None:
    wrong = replace(INPUT, number=4321)
    with pytest.raises(DivergentMetadata):
        convert_planalto(_page("Art. 1º Texto A."), wrong, META)


def test_rn103_planalto_metadata_type_comes_from_the_urn() -> None:
    meta = normas_metadata(
        {
            "legislationIdentifier": "urn:lex:br:federal:lei:1973-01-11;5869",
            "legislationType": "Lei Ordinária",
            "legislationDate": "1973-01-11",
            "legislationLegalForce": "NotInForce",
        }
    )
    assert meta.type is StatuteType.LAW and meta.number == 5869 and meta.repealed


# --- Local source (RN-104, RN-109) -------------------------------------------------------------


def test_rn104_planalto_different_sha_refuses(tmp_path: Path) -> None:
    e = CATALOG["CDC"]
    copy_ = tmp_path / "planalto"
    shutil.copytree(SOURCES_DIR, copy_)
    assert read_local_source(copy_, "CDC", e.url).text.collected_on == date(2026, 12, 3)
    file_path = (
        copy_ / json.loads((copy_ / "manifesto.json").read_text())["diplomas"]["CDC"]["arquivo"]
    )
    file_path.write_bytes(file_path.read_bytes() + b" ")
    with pytest.raises(InvalidLocalSource, match="SHA-256"):
        read_local_source(copy_, "CDC", e.url)
    with pytest.raises(InvalidLocalSource, match="URL"):
        read_local_source(SOURCES_DIR, "CDC", "https://www.planalto.gov.br/outra.htm")


def _seed_base_without(statute_id: str, base: Path) -> None:
    """The pipeline replaces one statute's entry in the statutes file and in the report and keeps
    the others. The seed leaves this statute's entry out, so a byte comparison fails if the
    pipeline does not write it back."""
    base.mkdir(parents=True, exist_ok=True)
    statutes = json.loads((BASE_DIR / STATUTES_FILE).read_text(encoding="utf-8"))
    statutes["diplomas"] = [d for d in statutes["diplomas"] if d["id"] != statute_id]
    (base / STATUTES_FILE).write_text(json.dumps(statutes), encoding="utf-8")
    report = json.loads((BASE_DIR / REPORT_FILE).read_text(encoding="utf-8"))
    assert report.pop(statute_id, None) is not None, f"{statute_id} missing from the report"
    (base / REPORT_FILE).write_text(json.dumps(report), encoding="utf-8")


@pytest.mark.parametrize("statute_id", PLANALTO)
def test_rn109_planalto_base_rebuilt_from_the_files_is_identical(
    statute_id: str, tmp_path: Path
) -> None:
    _seed_base_without(statute_id, tmp_path)

    ingest(
        CATALOG[statute_id],
        tmp_path,
        tmp_path / "cache",
        sources_dir=SOURCES_DIR,
        lexml_dates=StoredDates(LEXML_DATES, None),
    )

    for name in (f"{statute_id}.jsonl", STATUTES_FILE, REPORT_FILE):
        assert (tmp_path / name).read_bytes() == (BASE_DIR / name).read_bytes(), f"{name} differs"
    blocks = f"{statute_id}.blocos.jsonl"
    rebuilt, stored = tmp_path / blocks, BASE_DIR / blocks
    assert rebuilt.exists() == stored.exists(), f"{blocks} exists on one side only"
    if stored.exists():
        assert rebuilt.read_bytes() == stored.read_bytes(), f"{blocks} differs"


class _RecordingResolver:
    """Stands in for the LexML resolver: records each lookup and answers none."""

    def __init__(self) -> None:
        self.urns: list[str] = []

    def title(self, urn: str) -> None:
        self.urns.append(urn)


def _assert_has_dates_missing_from_the_stored_answers(statute_id: str, base: Path) -> None:
    """Precondition of the single-command test: without --sem-rede-lexml, the command would
    look up at least one date on LexML, so the network block proves that the flag turns it off."""
    resolver = _RecordingResolver()
    _seed_base_without(statute_id, base)
    ingest(
        CATALOG[statute_id],
        base,
        base / "cache",
        sources_dir=SOURCES_DIR,
        lexml_dates=StoredDates(LEXML_DATES, resolver),  # type: ignore[arg-type]
    )
    assert resolver.urns, f"precondition: every {statute_id} date is now in the stored answers"


def test_rn109_single_command_rebuilds_a_planalto_statute(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # ECA: fast, has amendment blocks, and one of its amending-norm dates is not in the stored
    # LexML answers, so the command would reach for the network without --sem-rede-lexml.
    statute_id = "ECA"
    _assert_has_dates_missing_from_the_stored_answers(statute_id, tmp_path / "probe")
    # The command writes to dados/base/ and reads the stored dates the tests compare.
    assert (ingestion_cli.BASE_DIR, ingestion_cli.LEXML_DATES) == (BASE_DIR, LEXML_DATES)
    base = tmp_path / "base"
    _seed_base_without(statute_id, base)
    monkeypatch.setattr(ingestion_cli, "BASE_DIR", base)
    monkeypatch.setattr(ingestion_cli, "CACHE_DIR", tmp_path / "cache")

    # Not an OSError: the resolver would take that for an unanswered lookup, retry and carry on.
    def no_network(*args: object, **kwargs: object) -> None:
        raise AssertionError("the command tried to use the network")

    monkeypatch.setattr(socket, "getaddrinfo", no_network)
    monkeypatch.setattr(socket.socket, "connect", no_network)
    dates_before = LEXML_DATES.read_bytes()

    assert ingestion_cli.main(["--diploma", statute_id, "--sem-rede-lexml"]) == 0

    for name in (f"{statute_id}.jsonl", f"{statute_id}.blocos.jsonl", STATUTES_FILE, REPORT_FILE):
        assert (base / name).read_bytes() == (BASE_DIR / name).read_bytes(), f"{name} differs"
    assert LEXML_DATES.read_bytes() == dates_before


def test_rn102_planalto_diagnostic_statutes_repealed() -> None:
    repealed_ones = {d.id for d in read_statutes(BASE_DIR) if d.repealed}
    assert repealed_ones == {"CPC_1973", "CC_1916"}


def test_planalto_clt_and_cc_1916_start_at_the_right_articles() -> None:
    """CLT: arts. 1º and 2º of the approving decree-law stay out; CC/1916: the Introduction too."""
    for statute_id in ("CLT", "CC_1916"):
        articles = [
            d for d in read_provisions(BASE_DIR, statute_id) if d.level is ProvisionLevel.ARTICLE
        ]
        numbers = [
            int(d.id.split(":art")[1].rstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ")) for d in articles
        ]
        assert numbers.count(1) == 1, statute_id


# --- Review findings (revisor-rn, 03/12/2026) ----------------------------------------------


def test_rn303_planalto_roman_with_lowercase_l_becomes_i_and_goes_to_the_report() -> None:
    r = _convert("Art. 1º Texto A:", "I - a;", "Il - b;", "lII - c;", "IV - d;", "V - e;",
                   "Vl - f;", "Vll - g;", "VlIl - h;")  # fmt: skip
    ids = [d.id for d in r.provisions]
    assert ids == ["TESTE:art1"] + [f"TESTE:art1.inc{n}" for n in range(1, 9)]
    assert _by_id(r)["TESTE:art1.inc2"].text == "b;"
    assert len(r.report.corrected_labels) == 5 and not r.report.errors


def test_rn105_planalto_unread_label_like_line_becomes_error() -> None:
    r = _convert("Art. 1º Texto A:", "I - a;", "II - b;", "III c;")
    assert any("rótulo não reconhecido" in e for e in r.report.errors)


def test_rn106_planalto_live_label_repeated_in_statute_in_force_becomes_error() -> None:
    r = _convert("Art. 1º Texto A.", "Art. 1º Texto B.")
    assert any("repetido" in e for e in r.report.errors)


def test_rn303_planalto_suffix_without_hyphen() -> None:
    lab = read_label("Art. 401A. (VETADO)")
    assert lab is not None and lab.segment == "art401A"


def test_rn303_planalto_double_suffix_stays_out_and_goes_to_the_report() -> None:
    """ "Art. 2-A-B." has no ID in RN-303: the provision and its children stay out, listed."""
    r = _convert(
        "Art. 1º Texto A.",
        "Art. 2º Texto B.",
        "Art. 2º-A. Texto C.",
        "Art. 2º-A-B. Texto D:",
        "I - texto E;",
        "Art. 3º Texto F.",
    )
    d = _by_id(r)
    assert list(d) == ["TESTE:art1", "TESTE:art2", "TESTE:art2A", "TESTE:art3"]
    assert d["TESTE:art2A"].text == "Texto C."
    assert r.report.labels_outside_rn303 == ["Art. 2º-A-B."]
    assert not r.report.errors and not r.report.repeated_labels


def test_rn105_planalto_penalty_after_clause_goes_to_the_list_provision() -> None:
    r = _convert(
        "Art. 1º Texto A.",
        "§ 1º Texto B:",
        "I - texto C;",
        "II - texto D.",
        "Pena - sanção X.",
        "Art. 2º Texto E.",
    )
    d = _by_id(r)
    assert d["TESTE:art1.par1"].text == "Texto B: Pena - sanção X."
    assert d["TESTE:art1.par1.inc2"].text == "texto D."


def test_rn105_planalto_unlabeled_line_after_colon_becomes_error() -> None:
    r = _convert("Art. 1º Texto A:", "Linha sem rótulo.", "Art. 2º Texto B.")
    assert any("sem rótulo" in e for e in r.report.errors)


def test_rn105_planalto_unlabeled_passages_checked(monkeypatch: pytest.MonkeyPatch) -> None:
    from ipsis.ingestion.planalto_html import tables  # where the tables live (setitem)

    monkeypatch.setitem(
        tables.UNLABELED,
        "TESTE",
        {
            "TESTE:art1": "continuacao",
            "TESTE:art2": "tabela",
            "TESTE:art3.par1": "tabela",
            "TESTE:art4": "epigrafe",
        },
    )
    r = _convert(
        "Art. 1º Texto A:",
        "Linha B;",
        "Linha C.",
        "Art. 2º Texto D:",
        "Coluna",
        "a) célula",
        "Parágrafo único. Texto E.",
        "Art. 3º Texto F.",
        "§ 1º Texto G:",
        "Coluna",
        "a) célula",
        "§ 2º Texto H.",
        "Art. 4º Texto I:",
        "Epígrafe",
        "I - texto J.",
    )
    d = _by_id(r)
    assert d["TESTE:art1"].text == "Texto A: Linha B; Linha C."
    assert "TESTE:art2.alia" not in d and d["TESTE:art2.parunico"].text == "Texto E."
    assert "TESTE:art3.par1.alia" not in d and d["TESTE:art3.par2"].text == "Texto H."
    assert d["TESTE:art4.inc1"].text == "texto J."
    assert r.report.tables_left_out == ["TESTE:art2", "TESTE:art3.par1"]
    assert not r.report.errors


def test_rn105_planalto_continuation_paragraph_checked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Unlabeled line after a provision that ends in a period: only the closed table `UNLABELED`
    joins it to the text; outside it, it stays a heading (out of the base)."""
    from ipsis.ingestion.planalto_html import tables  # where the tables live (setitem)

    monkeypatch.setitem(
        tables.UNLABELED,
        "TESTE",
        {
            "TESTE:art1": "continuacao",
            "TESTE:art2.par1": "continuacao",
            "TESTE:art3": "retificacao",
            "TESTE:art4.inc1": "sem_dono",
            "TESTE:art7": "continuacao",
        },
    )
    r = _convert(
        "Art. 1º Texto A.",
        "Linha B.",
        "Linha C:",
        "I - texto D.",
        "Art. 2º Texto E.",
        "§ 1º Texto F.",
        "Linha G. (Redação dada pela Lei nº 1.111, de 5.6.2001)",
        "CAPÍTULO II",
        "Epígrafe H",
        "Art. 3º Texto I.",
        "Diga-se J em vez de K.",
        "Art. 4º Texto L:",
        "I - texto M;",
        "Linha N.",
        "II - texto O.",
        "Art. 5º Texto P.",
        "Epígrafe Q",
        "Art. 6º Texto R.",
        "Art. 7º Texto S.",
        "Linha T.",
        "Epígrafe U",
        "Art. 8º Texto V.",
    )
    d = _by_id(r)
    assert d["TESTE:art1"].text == "Texto A. Linha B. Linha C:"
    assert d["TESTE:art1.inc1"].text == "texto D."
    assert d["TESTE:art2.par1"].text == "Texto F. Linha G."
    assert d["TESTE:art2.par1"].amended_by == "Lei nº 1.111, de 5.6.2001"
    assert d["TESTE:art3"].text == "Texto I."
    assert d["TESTE:art4.inc1"].text == "texto M;"
    assert d["TESTE:art4"].text == "Texto L:"
    assert d["TESTE:art5"].text == "Texto P."
    assert d["TESTE:art7"].text == "Texto S. Linha T."  # the next heading stays out
    outside = r.report.lines_outside_provisions
    assert outside["nota_de_retificacao"] == 1 and outside["continuacao_sem_dono"] == 1
    assert not r.report.errors


def test_rn105_planalto_continuation_paragraphs_in_the_base() -> None:
    """CC/1916 and CPC/1973: the continuation lines checked on the page are in the text (cases of
    the `UNLABELED` table, no law text)."""
    report = json.loads((BASE_DIR / "relatorio_ingestao.json").read_text())
    assert report["CC_1916"]["linhas_fora_de_dispositivo"]["nota_de_retificacao"] == 3
    assert report["CC_1916"]["linhas_fora_de_dispositivo"]["continuacao_sem_dono"] == 2
    cc = {d.id: d for d in read_provisions(BASE_DIR, "CC_1916")}
    assert cc["CC_1916:art233"].text.endswith(":") and "CC_1916:art233.inc1" in cc
    cpc = {d.id: d for d in read_provisions(BASE_DIR, "CPC_1973")}
    # Art. 690, § 1º, is also in the table, but the old wording (with the line) is replaced.
    for i in ("CPC_1973:art13", "CPC_1973:art99.parunico"):
        assert cpc[i].text.endswith(":") and f"{i}.inc1" in cpc, i


class _Paragraphs(HTMLParser):
    """The text of each <p> of a page, whitespace collapsed. Independent of the adapter: it only
    splits the page, so the tests below check the adapter against the page itself."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.paragraphs: list[str] = []
        self._current: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "p":
            self._current = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "p" and self._current is not None:
            text = re.sub(r"\s+", " ", "".join(self._current)).strip()
            if text:
                self.paragraphs.append(text)
            self._current = None

    def handle_data(self, data: str) -> None:
        if self._current is not None:
            self._current.append(data)


def _page_paragraphs(statute_id: str) -> list[str]:
    manifest = json.loads((SOURCES_DIR / "manifesto.json").read_text(encoding="utf-8"))
    page = SOURCES_DIR / manifest["diplomas"][statute_id]["arquivo"]
    parser = _Paragraphs()
    parser.feed(page.read_text(encoding="cp1252"))
    return parser.paragraphs


# A labeled line (article, paragraph, clause, subclause) or a hierarchy heading ends the run of
# unlabeled lines after an article. Headings are written in capitals on these pages. Known limit:
# a continuation line that began with a Roman numeral followed by "-", "–" or "." would end the
# run early without failing the test; none of the checked articles has one.
_PAGE_LABEL = re.compile(r"(Art\.+\s*\d|§|Parágrafo único|[IVXLC]+\s*[-–.]|[a-z]\))")
_PAGE_HEADING = re.compile(r"(PARTE|LIVRO|TÍTULO|CAPÍTULO|SEÇÃO|SUBSEÇÃO)\b")
# The page's annotations ("(Redação dada pela …)"), which the base keeps out of the text (RN-106).
_PAGE_ANNOTATION = re.compile(
    r"\s*\((?:Redação|Incluíd|Acrescentad|Renumerad|Revogad|Vetad|Vide)[^()]*\)", re.IGNORECASE
)


def _article_on_page(paragraphs: list[str], number: str) -> tuple[list[str], str | None]:
    """The unlabeled lines right after "Art. <number>." on the page, and the first line after
    them (None at the end of the page). Like the adapter, the last occurrence of the label wins:
    an older wording struck through before the one in force is skipped."""
    # The page writes the thousands with or without the dot ("1.586" and "1586").
    pattern = re.escape(number).replace(r"\.", r"\.?")
    start = re.compile(r"Art\.+\s*" + pattern + r"\.")
    i = next((k for k in reversed(range(len(paragraphs))) if start.match(paragraphs[k])), None)
    assert i is not None, f"Art. {number} is not on the page"
    lines: list[str] = []
    for p in paragraphs[i + 1 :]:
        if _PAGE_LABEL.match(p) or _PAGE_HEADING.match(p) or p.isupper():
            return lines, p
        lines.append(_PAGE_ANNOTATION.sub("", p).strip())
    return lines, None


def _page_number(article_id: str) -> str:
    """'CC_1916:art1230' → '1.230', as the page writes it."""
    n = int(article_id.split(":art")[1])
    return f"{n:,}".replace(",", ".")


# Issue #1 (revisor-rn, RN-105): the continuation of two lines, and the stop before a heading.
_CONTINUATION_STOPS_AT_HEADING = ("art412", "art848", "art927", "art994", "art1720", "art1779")


@pytest.mark.parametrize("statute_id", ["CC_1916", "CPC_1973"])
def test_rn105_planalto_continuation_lines_of_the_page_are_in_the_text(statute_id: str) -> None:
    """Every article in the `UNLABELED` table as "continuacao": each unlabeled line after it on
    the page is in the provision's text in the base, and the line that ends the run (a label or
    a heading) is not. The lines come from the versioned page, never typed (RN-806)."""
    paragraphs = _page_paragraphs(statute_id)
    base = {d.id: d for d in read_provisions(BASE_DIR, statute_id)}
    articles = [
        i
        for i, treatment in UNLABELED[statute_id].items()
        if treatment == "continuacao" and re.fullmatch(r"[A-Z_0-9]+:art\d+", i)
    ]
    assert articles
    for article_id in articles:
        lines, after = _article_on_page(paragraphs, _page_number(article_id))
        text = base[article_id].text
        assert lines, article_id
        for line in lines:
            assert line in text, article_id
        if after is not None and not _PAGE_LABEL.match(after):
            assert after not in text, article_id


def test_rn105_planalto_two_line_continuation_and_stop_before_heading() -> None:
    """CC/1916, art. 1.230: two unlabeled lines continue the article. The six articles whose
    continuation is followed by a heading stop before it, and the heading stays out."""
    paragraphs = _page_paragraphs("CC_1916")
    base = {d.id: d for d in read_provisions(BASE_DIR, "CC_1916")}
    lines, _ = _article_on_page(paragraphs, "1.230")
    assert len(lines) == 2 and all(line in base["CC_1916:art1230"].text for line in lines)
    for article in _CONTINUATION_STOPS_AT_HEADING:
        article_id = f"CC_1916:{article}"
        lines, after = _article_on_page(paragraphs, _page_number(article_id))
        assert len(lines) == 1, article_id
        assert after is not None and _PAGE_HEADING.match(after), article_id
        assert after not in base[article_id].text, article_id
        assert base[article_id].text.endswith(lines[0]), article_id


@pytest.mark.parametrize("statute_id", ["CC_1916", "CPC_1973"])
def test_rn105_planalto_report_counts_follow_the_unlabeled_table(statute_id: str) -> None:
    """The lines the `UNLABELED` table keeps out are counted in the report, one per entry, under
    the counter of their treatment; a statute without such entries has no such counter."""
    report = json.loads((BASE_DIR / "relatorio_ingestao.json").read_text(encoding="utf-8"))
    outside = report[statute_id]["linhas_fora_de_dispositivo"]
    treatments = list(UNLABELED[statute_id].values())
    for treatment, counter in CHECKED_OUT.items():
        assert outside.get(counter, 0) == treatments.count(treatment), counter
    assert outside["sem_rotulo"] > 0


def test_rn106_planalto_renumbered_sole_paragraph_stays_only_in_par1() -> None:
    """The page has the old "Parágrafo único" right before the "§ 1º" that renumbered it (not
    struck through): the provision stays only in the new position, and the case goes to the
    report."""
    r = _convert(
        "Art. 1º Texto A.",
        "Parágrafo único. Texto B.",
        "§ 1º Texto B. (Renumerado pela Lei nº 1.111, de 5.6.2001)",
        "§ 2º Texto C. (Incluído pela Lei nº 1.111, de 5.6.2001)",
        "Art. 2º Texto D.",
        "Parágrafo único. Texto E.",
        "Art. 3º Texto F.",
        "Parágrafo único. Texto G.",
        "§ 1º (VETADO). (Redação dada pela Lei nº 1.111, de 5.6.2001)",
    )
    d = _by_id(r)
    assert "TESTE:art1.parunico" not in d
    # § 1º vetoed: the renumbering fell with the veto, and the sole paragraph stays.
    assert d["TESTE:art3.parunico"].text == "Texto G."
    assert d["TESTE:art3.par1"].status is ProvisionStatus.VETOED
    assert d["TESTE:art1.par1"].text == "Texto B." and "TESTE:art1.par2" in d
    assert d["TESTE:art2.parunico"].text == "Texto E."
    assert r.report.renumbered_sole_paragraphs == ["TESTE:art1.parunico"]
    assert not r.report.errors


def test_rn106_planalto_sole_paragraph_without_renumbering_proof_stays() -> None:
    """Statute in force: without "Renumerado" and with another text in § 1º, nothing shows the sole
    paragraph was renumbered; and a repealed sole paragraph coexists with § 1º (decision of
    04/12/2026)."""
    r = _convert(
        "Art. 1º Texto A.",
        "Parágrafo único. Texto B.",
        "§ 1º Texto C. (Redação dada pela Lei nº 1.111, de 5.6.2001)",
        "Art. 2º Texto D.",
        "Parágrafo único. (Revogado pela Lei nº 1.111, de 5.6.2001)",
        "§ 1º Texto E. (Renumerado pela Lei nº 1.111, de 5.6.2001)",
    )
    d = _by_id(r)
    assert "TESTE:art1.parunico" in d and "TESTE:art1.par1" in d
    assert d["TESTE:art2.parunico"].status is ProvisionStatus.REPEALED
    assert not r.report.renumbered_sole_paragraphs


def test_rn106_planalto_renumbered_paragraph_takes_the_history() -> None:
    """RN-106/107: § 1º takes the history of the sole paragraph; the renumbering is not an
    amendment, but "com nova redação" is."""
    r = _convert(
        "Art. 1º Texto A.",
        "Parágrafo único. Texto B. (Incluído pela Lei nº 1.111, de 5.6.2001)",
        "§ 1º Texto B. (Renumerado pela Lei nº 2.222, de 7.8.2015)",
        "Art. 2º Texto C.",
        "Parágrafo único. Texto D. (Incluído pela Lei nº 1.111, de 5.6.2001)",
        "§ 1º Texto E. (Renumerado do parágrafo único com nova redação, pela Lei nº 2.222, de "
        "7.8.2015)",
        "Art. 3º Texto F.",
        "Parágrafo único. Texto G. (Incluído pela Lei nº 1.111, de 5.6.2001)",
        "§ 1º Texto H. (Renumerado pela Lei nº 2.222, de 7.8.2015)",
    )
    d = _by_id(r)
    # Another text: the page does not say where § 1º came from, and the history does not carry over.
    assert "TESTE:art3.parunico" not in d and d["TESTE:art3.par1"].amended_by is None
    assert d["TESTE:art1.par1"].amended_by == "Lei nº 1.111, de 5.6.2001"
    assert d["TESTE:art2.par1"].amended_by == "Lei nº 2.222, de 7.8.2015"
    assert r.report.renumbered_sole_paragraphs == [
        "TESTE:art1.parunico",
        "TESTE:art2.parunico",
        "TESTE:art3.parunico",
    ]


def test_rn107_planalto_wrong_year_in_annotation_fixed_by_the_table(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from ipsis.ingestion.planalto_html import tables  # where the tables live (setitem)

    monkeypatch.setitem(
        tables.ANNOTATION_CORRECTIONS,
        "TESTE",
        {"Lei nº 2.222, de 20150)": "Lei nº 2.222, de 2015)"},
    )
    r = _convert("Art. 1º Texto A. (Redação dada pela Lei nº 2.222, de 20150)")
    assert _by_id(r)["TESTE:art1"].amended_by == "Lei nº 2.222, de 2015"
    assert r.report.corrected_annotations == [
        "'Lei nº 2.222, de 20150)' → 'Lei nº 2.222, de 2015)'"
    ]


def test_rn106_planalto_no_sole_paragraph_next_to_par1_in_the_base() -> None:
    """A sole paragraph and a § 1º of the same owner, both in force, do not exist together."""
    for statute_id in PLANALTO:
        ds = {d.id: d for d in read_provisions(BASE_DIR, statute_id)}
        together = [
            i
            for i, d in ds.items()
            if i.endswith(".parunico")
            and (par1 := ds.get(i.removesuffix(".parunico") + ".par1")) is not None
            and d.status is par1.status is ProvisionStatus.IN_FORCE
        ]
        assert together == [], statute_id


def test_rn106_planalto_repealed_with_loose_dot_keeps_the_mark() -> None:
    r = _convert("Art. 1º Texto A.", "Art. 2º (Revogado pela Lei nº 1.111, de 5.6.2001).")
    d = _by_id(r)["TESTE:art2"]
    assert d.status is ProvisionStatus.REPEALED and d.text.strip(".") != ""


def test_rn105_planalto_no_gap_in_the_sibling_sequence() -> None:
    """Clauses, paragraphs and subclauses of each parent come in sequence, without a hole: a hole is
    a provision lost by the reader (or missing from the source, listed in the report)."""
    report = json.loads((BASE_DIR / "relatorio_ingestao.json").read_text())
    for statute_id in PLANALTO:
        assert report[statute_id]["lacunas_de_sequencia"] == KNOWN_GAPS.get(statute_id, []), (
            statute_id
        )


# CLT, art. 682: the page starts the list at clause II (clause I does not appear, even struck).
KNOWN_GAPS: dict[str, list[str]] = {"CLT": ["CLT:art682.inc1"]}


def test_rn105_planalto_base_without_the_review_defects() -> None:
    """Concrete cases from the 03/12/2026 review, checked on the base (no law text)."""
    cpp = {d.id: d for d in read_provisions(BASE_DIR, "CPP")}
    # "Il -" read as clause II; the subclauses are its own, not clause I's.
    assert "CPP:art78.inc2.alia" in cpp and "CPP:art78.inc1.alia" not in cpp
    cp = {d.id: d for d in read_provisions(BASE_DIR, "CP")}
    # "Art. 359-M-A." does not overwrite 359-M (label with a broken suffix).
    assert cp["CP:art359M"].label.rstrip(".") == "Art. 359-M"
    clt = {d.id: d for d in read_provisions(BASE_DIR, "CLT")}
    assert "CLT:art401A" in clt and "CLT:art401B" in clt
    assert clt["CLT:art401"].status is ProvisionStatus.IN_FORCE
    assert clt["CLT:art401"].label.startswith("Art. 401 ")
    for statute_id in PLANALTO:
        for d in read_provisions(BASE_DIR, statute_id):
            assert not re.search(r"\d-$|-[A-Z]-$", d.label), d.id
            assert d.text.strip(" .;,:") or d.status is ProvisionStatus.IN_FORCE, d.id
            # Penalty on a clause only where the list has a penalty per clause (CP, art. 197).
            if d.level in (ProvisionLevel.CLAUSE, ProvisionLevel.SUBCLAUSE) and re.search(
                r"(?:^|\. )Pena\s*[-–—]", d.text
            ):
                assert d.id in {"CP:art197.inc1", "CP:art197.inc2"}, d.id


# --- Second review (03/12/2026) -------------------------------------------------------------


def test_rn303_planalto_subclause_continues_the_list_after_clauses() -> None:
    """CLT, art. 652 case: "a) …:", clauses, "b) …" — subclause b goes back to the article."""
    r = _convert("Art. 1º Texto A:", "a) texto B:", "I - texto C;", "II - texto D;",
                   "b) texto E.", "Art. 2º Texto F.")  # fmt: skip
    d = _by_id(r)
    assert d["TESTE:art1.alib"].text == "texto E." and not r.report.errors
    # RN-105 v1.6: the clauses of subclause a stay on the article and go to the report list.
    # RN-105 v1.7: with the source position of each one.
    assert r.report.nonstandard_structure == {
        "TESTE:art1.inc1": "TESTE:art1.alia.inc1",
        "TESTE:art1.inc2": "TESTE:art1.alia.inc2",
    }


def test_rn105_planalto_nonstandard_structure_in_the_base() -> None:
    """CLT, art. 652: the five clauses of subclause a stay on the article and are listed."""
    report = json.loads((BASE_DIR / "relatorio_ingestao.json").read_text("utf-8"))
    assert report["CLT"]["estrutura_fora_do_padrao"] == {
        f"CLT:art652.inc{i}": f"CLT:art652.alia.inc{i}" for i in range(1, 6)
    }
    for statute_id in PLANALTO:
        if statute_id != "CLT":
            assert report[statute_id]["estrutura_fora_do_padrao"] == {}, statute_id


def test_rn303_planalto_subclause_that_would_skip_another_parent_becomes_error() -> None:
    r = _convert("Art. 1º Texto A:", "a) texto B.", "§ 1º Texto C:", "<s>a) texto D;</s>",
                   "b) texto E.", "Art. 2º Texto F.")  # fmt: skip
    assert "TESTE:art1.alib" not in _by_id(r)
    assert any("alínea" in e for e in r.report.errors)


def test_rn106_planalto_repealed_with_loose_colons_keeps_the_mark() -> None:
    r = _convert("Art. 1º Texto A.", "Art. 2º (Revogado pela Lei nº 1.111, de 5.6.2001):")
    assert _by_id(r)["TESTE:art2"].text == "(Revogado)"


def test_rn105_planalto_penalty_per_clause_only_when_the_clause_ends_in_colon() -> None:
    positive = _convert("Art. 1º Texto A:", "I - texto B:", "Pena - sanção X;",
                          "II - texto C:", "Pena - sanção Y.", "Art. 2º Texto D.")  # fmt: skip
    d = _by_id(positive)
    assert d["TESTE:art1.inc1"].text == "texto B: Pena - sanção X;"
    assert d["TESTE:art1.inc2"].text == "texto C: Pena - sanção Y."
    assert d["TESTE:art1"].text == "Texto A:"
    negative = _convert("Art. 1º Texto A:", "I - texto B;", "II - texto C.",
                          "Pena - sanção X.", "III - texto D.", "Art. 2º Texto E.")  # fmt: skip
    d = _by_id(negative)
    assert d["TESTE:art1"].text == "Texto A: Pena - sanção X."
    assert d["TESTE:art1.inc2"].text == "texto C."


def test_planalto_annex_ends_the_articles() -> None:
    r = _convert("Art. 1º Texto A.", "ANEXO", "1º GRUPO - Coluna", "Art. 2º Linha de quadro.")
    assert list(_by_id(r)) == ["TESTE:art1"] and not r.report.errors


def test_planalto_administrative_measure_completes_the_provision() -> None:
    r = _convert("Art. 1º Texto A.", "Medida Administrativa - sanção X.", "Art. 2º Texto B.")
    assert _by_id(r)["TESTE:art1"].text == "Texto A. Medida Administrativa - sanção X."


def test_rn303_planalto_double_suffix_ends_at_the_next_heading() -> None:
    r = _convert("Art. 1º Texto A.", "Art. 1º-A-B. Texto B.", "CAPÍTULO II",
                   "(Incluído pela Lei nº 1.111, de 5.6.2001)", "Art. 2º Texto C.")  # fmt: skip
    d = _by_id(r)
    assert list(d) == ["TESTE:art1", "TESTE:art2"]
    assert d["TESTE:art2"].amended_by is None and not r.report.errors


# --- Surviving mutants of RN-1xx ---------------------------------------------------------------
# Synthetic pages with invented words (RN-806); the norm numbers are made up.


def _local_sources(
    folder: Path, *, legal_force: str | None = None, metadata_url: str | None = None
) -> Path:
    """A synthetic `dados/fontes/planalto/` for INPUT: page, metadata and manifest."""
    folder.mkdir()
    metadata: dict[str, str] = {"legislationIdentifier": META.urn, "legislationDate": "2000-01-02"}
    if legal_force:
        metadata["legislationLegalForce"] = legal_force
    files = {
        "teste.htm": _page("Art. 1º Zorbo blimpo."),
        "teste.json": json.dumps(metadata).encode(),
    }
    for name, content in files.items():
        (folder / name).write_bytes(content)

    def record(name: str, url: str) -> dict[str, str]:
        return {
            "arquivo": name,
            "url": url,
            "data_coleta": "2026-12-03",
            "sha256": hashlib.sha256(files[name]).hexdigest(),
        }

    statute = record("teste.htm", INPUT.url)
    manifest = {
        "diplomas": {
            "TESTE": {
                **statute,
                "metadados": record("teste.json", metadata_url or INPUT.metadata_url),
            }
        }
    }
    (folder / "manifesto.json").write_text(json.dumps(manifest), encoding="utf-8")
    return folder


def test_rn103_planalto_page_without_the_heading_stops() -> None:
    """RN-103: "o tipo, o número e a data de cada diploma DEVEM ser conferidos". The Planalto
    adapter checks them in the page heading too, so a page without it cannot be accepted."""
    page = "<html><body><p>Art. 1º Zorbo blimpo.</p></body></html>".encode("cp1252")
    with pytest.raises(DivergentMetadata, match="epígrafe não encontrada"):
        convert_planalto(page, INPUT, META)


def test_rn103_planalto_ingestion_with_mismatched_metadata_does_not_write(tmp_path: Path) -> None:
    """RN-103: "se houver divergência, a ingestão daquele diploma é interrompida". The heading
    matches the catalog here; only the status in the metadata diverges."""
    sources = _local_sources(tmp_path / "planalto", legal_force="NotInForce")
    base = tmp_path / "base"
    with pytest.raises(DivergentMetadata, match="revogado"):
        ingest(INPUT, base, tmp_path / "cache", sources_dir=sources)
    assert not base.exists()


def test_rn103_planalto_urn_written_to_the_base_comes_from_the_source(tmp_path: Path) -> None:
    """RN-103: "A URN LexML do diploma DEVE vir da fonte, nunca montada à mão". The catalog's
    `query_urn` is only the lookup key; here it is written differently from the source's."""
    entry = replace(INPUT, query_urn="chave-de-consulta-zorbo")
    sources = _local_sources(tmp_path / "planalto")
    ingest(entry, tmp_path / "base", tmp_path / "cache", sources_dir=sources)
    (statute,) = read_statutes(tmp_path / "base")
    assert statute.urn == META.urn


def test_rn104_local_source_of_the_metadata_must_be_official(tmp_path: Path) -> None:
    """RN-104: "Só valem fontes oficiais". The metadata file has its own URL in the manifest,
    which no catalog comparison covers."""
    sources = _local_sources(tmp_path / "planalto", metadata_url="https://exemplo.invalid/x")
    with pytest.raises(UnofficialSource):
        read_local_source(sources, "TESTE", INPUT.url)


def test_rn105_planalto_amendment_block_links_to_the_provision_that_amends() -> None:
    """RN-105: the text of another norm "fica guardado à parte, ligado ao dispositivo que
    contém a alteração"; the source's annotation is not part of that norm's text."""
    r = _convert(
        "Art. 1º Zorbo blimpo:",
        "I - a Lei nº 1, de 1990, passa a vigorar com a seguinte redação:",
        "“Art. 9º Quaxo. (Incluído pela Lei nº 9.999, de 3.4.2010)",
        "Parágrafo único. Quaxo blimpo.” (NR)",
        "Art. 2º Zorbo.",
    )
    (block,) = r.blocks
    assert block.provision_id == "TESTE:art1.inc1"
    assert "Quaxo blimpo" in block.text and "Incluído" not in block.text
    assert not r.report.errors


@pytest.mark.parametrize(
    ("body", "message"),
    [
        (
            ("Art. 1º Zorbo:", "“Art. 9º Quaxo.", "Art. 2º Blimpo."),
            "bloco de alteração sem aspas de fechamento",
        ),
        # Unquoted block that no later article of the statute ends.
        (
            (
                "Art. 1º O Decreto-Lei nº 1, de 1940, passa a vigorar com as seguintes alterações:",
                "1) Art. 9º Quaxo.",
                "§ 4º Blimpo.",
            ),
            "bloco de alteração sem aspas não terminou",
        ),
    ],
)
def test_rn105_planalto_amendment_block_that_never_ends_becomes_error(
    body: tuple[str, ...], message: str
) -> None:
    """RN-105: "Cada dispositivo DEVE ser armazenado separadamente". A block left open takes
    in the lines that follow it, so the base must not be written."""
    r = _convert(*body)
    assert any(message in e for e in r.report.errors)


def test_rn303_planalto_suffixed_clause_subclause_and_item_keep_the_letter() -> None:
    """RN-105 and RN-303: each provision is stored separately, with its own canonical ID; an
    added one ("I-A") is not the same provision as "I"."""
    r = _convert(
        "Art. 1º Zorbo:",
        "I - blimpo;",
        "I-A - quaxo:",
        "a) zorbo;",
        "a-A) blimpo:",
        "1. quaxo;",
        "1-A. zorbo.",
        "Art. 2º Blimpo.",
    )
    assert r.report.errors == []
    art1, inc1, inc1a, alia, alia_a, item1, item1a, art2 = r.provisions
    ids = [d.id for d in r.provisions]
    assert len(set(ids)) == len(ids)
    # RN-303 writes the suffix only on articles; the base's convention for clauses is this one.
    assert inc1a.id == "TESTE:art1.inc1A"
    # The suffixed subclause and item keep their own IDs and parents (their format is not in
    # RN-303, see #60).
    assert [d.parent_id for d in (inc1, inc1a, alia, alia_a, item1, item1a)] == [
        art1.id,
        art1.id,
        inc1a.id,
        inc1a.id,
        alia_a.id,
        alia_a.id,
    ]
    assert art2.parent_id is None


def test_rn105_planalto_gap_in_the_clauses_is_listed() -> None:
    """RN-105: a missing sibling is a provision not stored. Only subclause letters skip k, w
    and y; clause 11 is listed like any other."""
    romans = ("I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XII")
    clauses = [f"{n} - zorbo;" for n in romans]
    r = _convert("Art. 1º Blimpo:", *clauses)
    assert r.report.sequence_gaps == ["TESTE:art1.inc11"]


def test_rn105_planalto_unlabeled_line_after_item_ending_in_colon_becomes_error() -> None:
    """RN-105, closed table `UNLABELED`: "Outside this table, the line after "…:" becomes an
    error" (so the text is not truncated), at every level."""
    r = _convert(
        "Art. 1º Zorbo:", "I - blimpo:", "a) quaxo:", "1. zorbo:", "Quaxo blimpo sem rótulo."
    )
    assert any("linha sem rótulo" in e for e in r.report.errors)


def test_rn107_planalto_unread_annotation_line_becomes_error() -> None:
    """RN-107: the source's note that another norm touched the wording must be read; a verb
    the adapter does not know is an error, not an epigraph."""
    r = _convert("Art. 1º Zorbo.", "(Blimpado pela Lei nº 9.999, de 3.4.2010)", "Art. 2º Quaxo.")
    assert any("anotação não reconhecida" in e for e in r.report.errors)


def test_rn106_planalto_plural_vetoed_mark_of_a_collective_label() -> None:
    """RN-106: "A ingestão DEVE reconhecer as marcações do texto oficial, como ... (VETADO)"."""
    r = _convert("Art. 1º Zorbo.", "§§ 1º e 2º (VETADOS)", "Art. 2º Blimpo.")
    d = _by_id(r)
    assert [d[f"TESTE:art1.par{n}"].status for n in (1, 2)] == [ProvisionStatus.VETOED] * 2
    assert not r.report.errors


def test_rn106_planalto_repeal_written_without_parentheses_names_the_norm() -> None:
    """RN-106: "Quando a fonte indicar a norma revogadora, ela vai em revogado_por"."""
    r = _convert("Art. 1º Zorbo.", "Art. 2º Revogado pela Lei nº 9.999, de 3.4.2010.")
    d = _by_id(r)["TESTE:art2"]
    assert d.status is ProvisionStatus.REPEALED
    assert d.repealed_by is not None and d.repealed_by.startswith("Lei nº 9.999, de 3.4.2010")


def test_rn105_planalto_collective_range_with_suffix_is_not_expanded() -> None:
    """RN-105: each provision is stored. What lies between "2-A" and "4" cannot be listed, so
    the adapter refuses the label instead of keeping only its ends."""
    r = _convert("Art. 1º Zorbo.", "Arts. 2-A a 4 (Revogados pela Lei nº 9.999, de 3.4.2010)")
    assert any("rótulo não reconhecido" in e for e in r.report.errors)
    assert list(_by_id(r)) == ["TESTE:art1"]


def test_rn106_planalto_vetoed_par1_does_not_take_the_place_of_the_sole_paragraph() -> None:
    """RN-106, decision of 04/12/2026: the sole paragraph is the previous position of § 1 only
    when § 1 is neither vetoed nor repealed."""
    r = _convert(
        "Art. 1º Zorbo.",
        "Parágrafo único. Blimpo.",
        "§ 1º (VETADO) (Renumerado do parágrafo único pela Lei nº 9.999, de 3.4.2010)",
    )
    d = _by_id(r)
    assert d["TESTE:art1.parunico"].status is ProvisionStatus.IN_FORCE
    assert d["TESTE:art1.par1"].status is ProvisionStatus.VETOED
    assert r.report.renumbered_sole_paragraphs == []


@pytest.mark.parametrize(
    "annotations",
    [
        # One of the two norms has no year.
        "(Incluído pela Lei nº 1.111, de 5.6.2001) (Redação dada pela Lei nº 2.222)",
        # Same year, one without the day and month.
        "(Incluído pela Lei nº 1.111, de 2001) (Redação dada pela Lei nº 2.222, de 5.6.2001)",
        # Rectified wording without saying which norm was rectified.
        "(Retificado)",
    ],
)
def test_rn107_planalto_undecidable_last_amendment_becomes_error(annotations: str) -> None:
    """RN-107: "Havendo mais de uma, vale a mais recente", and a rectified wording counts as
    given by the rectified norm. When the page does not settle it, the adapter does not pick."""
    r = _convert(f"Art. 1º Zorbo. {annotations}")
    assert any("RN-107" in e for e in r.report.errors)


def test_rn107_planalto_restoration_rule_of_an_article_does_not_cover_the_added_one() -> None:
    """RN-107, closed table `RESTORATIONS`: an entry is an ID prefix "which covers the
    children". Art. 532-A is not a child of art. 532."""
    r = _convert("Art. 1º Zorbo.", f"Art. 532-A. Blimpo. {_RESTORED}", input_=TEST_CLT)
    d = _by_id(r)["CLT:art532A"]
    assert (d.amended_by, d.last_amended_on) == (None, None)


def test_rn107_planalto_amendment_of_the_year_of_the_restoration_becomes_error() -> None:
    """RN-107: the restoration is of 1946 and the amendment gives only the year 1946, so which
    one is the most recent cannot be known."""
    r = _convert(
        f"Art. 1º Zorbo. {_RESTORED} (Redação dada pela Lei nº 2.222, de 1946)",
        input_=TEST_CLT,
    )
    assert any("restauração" in e for e in r.report.errors)


def test_rn107_planalto_two_digit_year_of_the_1940s() -> None:
    """RN-107: "a data dela em data_ultima_alteracao"; "46" on a page is 1946."""
    r = _convert("Art. 1º Zorbo. (Redação dada pela Lei nº 1.111, de 3.4.46)")
    assert _by_id(r)["TESTE:art1"].last_amended_on == date(1946, 4, 3)


def test_rn107_planalto_impossible_date_leaves_the_field_empty_and_counts() -> None:
    """RN-107: "se ainda assim faltar, o campo fica vazio e o caso é contado no relatório"."""
    r = _convert("Art. 1º Zorbo. (Redação dada pela Lei nº 1.111, de 31.2.2010)")
    d = _by_id(r)["TESTE:art1"]
    assert d.amended_by is not None and d.last_amended_on is None
    assert r.report.no_amendment_date == ["TESTE:art1"]


def test_rn105_planalto_label_correction_only_applies_to_the_label() -> None:
    """RN-105, closed table `LABEL_CORRECTIONS`: "Only the label is corrected; the provision
    text stays as in the source". The wrong spelling in the middle of a line is not a label."""
    wrong = next(iter(LABEL_CORRECTIONS["CP"]))
    r = _convert(f"Art. 1º Zorbo {wrong} blimpo.", input_=replace(INPUT, id="CP"))
    assert _by_id(r)["CP:art1"].text == f"Zorbo {wrong} blimpo."
    assert r.report.corrected_labels == []


def test_rn304_rn303_planalto_invalid_roman_label_is_not_read_as_a_clause() -> None:
    """RN-304: "Um romano inválido torna a normalização impossível". In the ingestion there is
    no canonical ID for it (RN-303), so the line is not stored as a clause and is reported
    (RN-105)."""
    assert roman_to_int("IIII") is None
    r = _convert("Art. 1º Zorbo:", "IIII - blimpo;")
    assert any("rótulo não reconhecido" in e for e in r.report.errors)
