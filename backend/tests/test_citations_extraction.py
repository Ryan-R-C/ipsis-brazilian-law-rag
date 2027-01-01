"""RN-201 to RN-208: citation extraction by rule (and by the LLM, with a fake extractor).

The texts use only the form of the citations (RN-202 table) and neutral sentences; no law text.
"""

import re
from collections.abc import Sequence
from datetime import date

import pytest

from ipsis.base.aliases import statute_expressions
from ipsis.citations.extraction import LLMCitation, extract_by_rule, extract_citations
from ipsis.citations.normalization import normalize_citation
from ipsis.domain import Citation, CitationType, ExtractionMethod
from ipsis.validator.index import BaseIndex

TODAY = date(2026, 12, 1)


def ids(text: str, **kw: int) -> list[str | None]:
    return [normalize_citation(c, today=TODAY).provision_id for c in extract_by_rule(text, **kw)]


def single(text: str) -> Citation:
    (c,) = extract_by_rule(text)
    return c


# RN-202: at least one case per row of the table.


@pytest.mark.parametrize(
    ("text", "span", "expected"),
    [
        ("Aplica-se o art. 186 do CC ao caso.", "art. 186 do CC", "CC:art186"),
        ("Vale o artigo 186 do Código Civil.", "artigo 186 do Código Civil", "CC:art186"),
        ("Vale o art. 186 do código civil.", "art. 186 do código civil", "CC:art186"),
    ],
)
def test_rn202_article_plus_statute(text: str, span: str, expected: str) -> None:
    c = single(text)
    assert (c.span, c.type, c.extraction_method) == (
        span,
        CitationType.SPECIFIC,
        ExtractionMethod.RULE,
    )
    assert text[c.start : c.end] == span
    assert ids(text) == [expected]


def test_rn202_statute_plus_article() -> None:
    c = single("Segundo a CF/88, art. 5º, o tema é outro.")
    assert (c.span, c.written_statute, c.written_provision) == (
        "CF/88, art. 5º",
        "CF/88",
        "art. 5º",
    )
    assert ids("Nos termos do NCPC, art. 972, § 4º, há regra.") == ["CPC:art972.par4"]


def test_rn202_roman_clause_without_the_word() -> None:
    assert ids("Veja o art. 5º, LXXVIII, da CF.") == ["CF:art5.inc78"]
    assert ids("Veja o art. 5º, I, a, da CF.") == ["CF:art5.inc1.alia"]


@pytest.mark.parametrize(
    "text",
    [
        'Veja o art. 5º, XXVIII, "a", da CF.',
        "Veja o art. 5º, XXVIII, “a”, da CF.",
        "Veja o art. 5º, XXVIII, 'a', da CF.",
    ],
)
def test_rn202_subclause_letter_in_quotes(text: str) -> None:
    """A subclause letter written in quotes is the subclause, not quoted text (RN-206), and the
    statute after it is kept (before, the chain stopped at the quote and got T9)."""
    (c,) = extract_by_rule(text)
    assert normalize_citation(c, today=TODAY).provision_id == "CF:art5.inc28.alia"
    assert c.quoted_text is None


def test_rn206_quotes_around_a_subclause_letter_go_to_no_citation() -> None:
    """The quotes the subclause consumed are not quoted text of the next citation, and do not
    count as other quotes in between (RN-206)."""
    cits = extract_by_rule("Veja o art. 5º, XXVIII, “a”, da CF e o art. 186 do CC.")
    assert [c.quoted_text for c in cits] == [None, None]
    cits = extract_by_rule('Veja o art. 5º, XXVIII, "a", e o art. 5º, XXXIV, "b", da CF.')
    assert [c.quoted_text for c in cits] == [None, None]
    cits = extract_by_rule(
        "Veja o art. 5º, XXVIII, “a”, da CF, e também o art. 186 do CC: “frase qualquer”."
    )
    assert [c.quoted_text for c in cits] == [None, "frase qualquer"]


def test_rn202_subclause_letter_in_mismatched_quotes_is_not_read() -> None:
    ids_read = ids('Veja o art. 5º, XXVIII, "a’, da CF.')
    assert "CF:art5.inc28.alia" not in ids_read


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Veja o inciso II do art. 1º do CC.", "CC:art1.inc2"),
        ("Veja o § 1º do art. 5º da CF.", "CF:art5.par1"),
        ("Veja a alínea a do inciso I do art. 3º do CC.", "CC:art3.inc1.alia"),
        ("Veja o inciso II do § 1º do art. 5º da CF.", "CF:art5.par1.inc2"),
        ("Veja o item 2 da alínea b do inciso I do art. 3º do CC.", "CC:art3.inc1.alib.item2"),
    ],
)
def test_rn202_lower_level_before_the_article(text: str, expected: str) -> None:
    assert ids(text) == [expected]


@pytest.mark.parametrize(
    "text",
    ["Veja o parágrafo único do art. 927 do CC.", "Veja o art. 927, parágrafo único, do CC."],
)
def test_rn202_sole_paragraph(text: str) -> None:
    assert ids(text) == ["CC:art927.parunico"]


@pytest.mark.parametrize(
    "text", ["Veja o caput do art. 5º da CF.", "Veja o art. 5º, caput, da CF."]
)
def test_rn202_caput(text: str) -> None:
    assert ids(text) == ["CF:art5.cpt"]


def test_rn202_number_with_thousands_separator() -> None:
    assert ids("Cabe o art. 1.015 do CPC.") == ["CPC:art1015"]


def test_rn202_added_article() -> None:
    assert ids("Veja o art. 1.071-A do CC.") == ["CC:art1071A"]
    assert ids("Veja o art. 5º-A da CF.") == ["CF:art5A"]
    assert ids("Veja o § 1º-A do art. 7º da CF.") == ["CF:art7.par1A"]


def test_rn202_rn203_list_becomes_one_citation_per_provision() -> None:
    text = "Veja os arts. 186 e 187 do CC."
    cits = extract_by_rule(text)
    assert [c.span for c in cits] == ["arts. 186 e 187 do CC"] * 2
    assert ids(text) == ["CC:art186", "CC:art187"]
    assert ids("Veja os arts. 186, 187 e 188 do CC.") == ["CC:art186", "CC:art187", "CC:art188"]
    assert ids("Veja o art. 5º, incisos I e II, da CF.") == ["CF:art5.inc1", "CF:art5.inc2"]
    assert ids("Veja os §§ 1º e 2º do art. 5º da CF.") == ["CF:art5.par1", "CF:art5.par2"]
    # The statute after a list applies to every item (user decision, 2026-12-23).
    assert ids("Veja o art. 186 e o art. 187 do CC.") == ["CC:art186", "CC:art187"]
    assert ids("Veja o art. 186 e art. 187 do CC.") == ["CC:art186", "CC:art187"]


def test_rn202_rn203_range() -> None:
    assert ids("Veja os arts. 186 a 188 do CC.") == ["CC:art186", "CC:art187", "CC:art188"]
    assert ids("Veja o art. 5º, incisos I a III, da CF.") == [
        "CF:art5.inc1",
        "CF:art5.inc2",
        "CF:art5.inc3",
    ]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "Veja os arts. 186 a 188 e 190 do CC.",
            ["CC:art186", "CC:art187", "CC:art188", "CC:art190"],
        ),
        (
            "Veja os arts. 186, 187 a 189 do CC.",
            ["CC:art186", "CC:art187", "CC:art188", "CC:art189"],
        ),
        (
            "Veja o art. 5º, I a III e V, da CF.",
            ["CF:art5.inc1", "CF:art5.inc2", "CF:art5.inc3", "CF:art5.inc5"],
        ),
        (
            "Veja os §§ 1º a 2º e 4º do art. 5º da CF.",
            ["CF:art5.par1", "CF:art5.par2", "CF:art5.par4"],
        ),
    ],
)
def test_rn203_list_with_a_range_expands_every_item(text: str, expected: list[str]) -> None:
    """RN-203: a list whose items include a range is still one citation per provision, and the
    statute after it is not lost (before, the chain stopped at the range and got T9)."""
    assert ids(text) == expected


def test_rn203_list_with_ranges_above_maximum_and_two_ranges() -> None:
    assert ids("Veja os arts. 1º a 30 e 40 do CC.", max_range=20) == [
        "CC:art1",
        "CC:art30",
        "CC:art40",
    ]
    assert ids("Veja os arts. 186 a 187 e 189 a 190 do CC.") == [
        "CC:art186",
        "CC:art187",
        "CC:art189",
        "CC:art190",
    ]


def test_rn203_statute_after_a_list_is_not_read_as_a_range_end() -> None:
    """A Roman-looking statute name after "a" is not the end of a range of clauses."""
    spans = [c.span for c in extract_by_rule("Veja o art. 5º, I e III a CDC.")]
    assert spans[0] == "art. 5º, I e III"


def test_rn203_range_above_maximum_only_ends() -> None:
    assert ids("Veja os arts. 1º a 30 do CC.", max_range=20) == ["CC:art1", "CC:art30"]
    assert len(ids("Veja os arts. 1º a 20 do CC.", max_range=20)) == 20
    assert ids("Veja os arts. 1.071-A a 1.071-C do CC.") == ["CC:art1071A", "CC:art1071C"]


@pytest.mark.parametrize(
    ("text", "statute"),
    [
        ("A Lei 8.078/90 trata do tema.", "Lei 8.078/90"),
        (
            "A Lei nº 8.078, de 11 de setembro de 1990, trata.",
            "Lei nº 8.078, de 11 de setembro de 1990",
        ),
        ("O DL 5.452/43 trata do tema.", "DL 5.452/43"),
    ],
)
def test_rn202_law_by_number(text: str, statute: str) -> None:
    c = single(text)
    assert (c.type, c.written_statute, c.written_provision) == (
        CitationType.GENERIC,
        statute,
        None,
    )


def test_rn202_article_of_law_by_number() -> None:
    assert ids("Veja o art. 6º da Lei nº 8.078, de 11 de setembro de 1990.") == ["CDC:art6"]
    assert ids("Veja o art. 2º do DL 5.452/43.") == ["CLT:art2"]
    assert ids("Veja a Lei 13.709/2018, art. 7º.") == ["LGPD:art7"]


# RN-204: statute inheritance.


def test_rn204_inherits_the_last_statute_of_the_paragraph() -> None:
    assert ids("O CC trata do tema. O art. 186 é claro.") == [None, "CC:art186"]
    assert ids("O art. 5º da CF vale. O art. 186 do CC também. E o art. 187.") == [
        "CF:art5",
        "CC:art186",
        "CC:art187",
    ]


def test_rn204_no_statute_in_the_paragraph_stays_without_statute() -> None:
    c = single("A questão está no art. 1.832.")
    assert c.written_statute is None
    n = normalize_citation(c, today=TODAY)
    assert (n.statute_id, n.path) == (None, "art1832")


def test_rn204_paragraph_ends_at_the_line_break() -> None:
    assert ids("O art. 186 do CC vale.\nO art. 187 também.") == ["CC:art186", None]


def test_rn204_loose_lowercase_constituicao_does_not_count() -> None:
    assert ids("A constituição da sociedade segue o art. 997.") == [None]
    assert ids("Veja o art. 5º da constituição.") == ["CF:art5"]
    assert ids("A Constituição protege. O art. 5º é claro.") == [None, "CF:art5"]


def test_rn204_statute_outside_the_dictionary_is_also_inherited() -> None:
    cits = extract_by_rule("Veja o art. 5º do Decreto nº 9.580/2018. O art. 6º também.")
    norms = [normalize_citation(c, today=TODAY) for c in cits]
    assert [n.unknown_alias for n in norms] == [True, True]
    assert [n.path for n in norms] == ["art5", "art6"]


def test_rn204_anaphora_inherits() -> None:
    text = "O art. 186 do CC vale, e o art. 187 do mesmo Código também."
    assert ids(text) == ["CC:art186", "CC:art187"]
    assert ids("Veja o art. 5º desta Lei.") == [None]


# RN-206: quoted text.


def test_rn206_quotes_after_and_before() -> None:
    c = single("Conforme o art. 186 do CC, “frase qualquer entre aspas”.")
    assert c.quoted_text == "frase qualquer entre aspas"
    c = single("“frase qualquer entre aspas” (art. 186 do CC).")
    assert c.quoted_text == "frase qualquer entre aspas"
    c = single('Segundo o art. 186 do CC: "frase com aspas retas".')
    assert c.quoted_text == "frase com aspas retas"


def test_rn206_quotes_in_another_sentence_do_not_count() -> None:
    c = single("O art. 186 do CC vale. Ele diz “frase qualquer”.")
    assert c.quoted_text is None


def test_rn206_quotes_between_two_citations_have_no_owner() -> None:
    cits = extract_by_rule("O art. 186 do CC diz “frase qualquer” e o art. 187 do CC também.")
    assert [c.quoted_text for c in cits] == [None, None]


def test_rn206_list_gets_no_quoted_text() -> None:
    cits = extract_by_rule("Os arts. 186 e 187 do CC dizem “frase qualquer”.")
    assert [c.quoted_text for c in cits] == [None, None]


def test_rn206_citation_inside_quotes_is_not_extracted() -> None:
    c = single("Conforme o art. 186 do CC, “frase que remete ao art. 5º da CF”.")
    assert c.span == "art. 186 do CC"


# RN-207: generic reference.


def test_rn207_generic_reference() -> None:
    c = single("Conforme o Código Civil, o tema é privado.")
    assert (c.type, c.written_statute, c.written_provision) == (
        CitationType.GENERIC,
        "Código Civil",
        None,
    )
    assert extract_by_rule("conforme o código civil, nada.") == []


# RN-201 and RN-208: LLM only on what the rules did not recognize; a failure does not block.


class FakeExtractor:
    def __init__(self, response: object = None, error: bool = False) -> None:
        self.spans: list[str] = []
        self.response = response
        self.error = error

    def extract(self, span: str) -> Sequence[LLMCitation]:
        self.spans.append(span)
        if self.error:
            raise RuntimeError("provider failure")
        return self.response  # type: ignore[return-value]


def test_rn201_llm_only_gets_sentence_with_unrecognized_hint() -> None:
    llm = FakeExtractor(response=[])
    text = "Aplica-se o art. 186 do CC. Veja a lei de licitações. Nada mais."
    r = extract_citations(text, llm_extractor=llm)
    assert llm.spans == ["Veja a lei de licitações."]
    assert [c.span for c in r.citations] == ["art. 186 do CC"]


def test_rn201_llm_citation_records_method() -> None:
    llm = FakeExtractor(
        response=[LLMCitation("artigo quinto da CF", "CF", "art. 5º", None)],
    )
    r = extract_citations("O artigo quinto da CF diz isso.", llm_extractor=llm)
    (c,) = r.citations
    assert (c.span, c.extraction_method, c.start) == (
        "artigo quinto da CF",
        ExtractionMethod.LLM,
        2,
    )
    assert normalize_citation(c, today=TODAY).provision_id == "CF:art5"


@pytest.mark.parametrize(
    "llm",
    [
        FakeExtractor(error=True),
        FakeExtractor(response="não é lista"),
        FakeExtractor(response=[LLMCitation("trecho ausente", "CF", "art. 5º", None)]),
        FakeExtractor(response=[LLMCitation("artigo quinto da CF", "CF", "quinto", None)]),
    ],
)
def test_rn208_llm_failure_does_not_block_the_rules(llm: FakeExtractor) -> None:
    text = "O art. 186 do CC vale. O artigo quinto da CF diz isso."
    r = extract_citations(text, llm_extractor=llm)
    # The generic "CF" is found by rule; the "artigo quinto" would be left to the LLM.
    assert [c.span for c in r.citations] == ["art. 186 do CC", "CF"]
    assert r.llm_failures == 1


def test_rn208_without_llm_extractor_only_rules() -> None:
    r = extract_citations("O artigo quinto da CF diz isso.")
    assert [c.type for c in r.citations] == [CitationType.GENERIC]
    assert (r.llm_failures, r.spans_without_llm) == (0, 1)


# Review findings (revisor-rn): each would take the citation to the wrong statute or text.


def test_rn110_lowercase_cf_abbreviation_is_not_the_cf() -> None:
    assert ids("Ver art. 186, cf. art. 187 do CC.") == [None, "CC:art187"]


@pytest.mark.parametrize(
    "text",
    [
        "Veja o art. 5º do Código Civil antigo.",
        "Veja o art. 7º do CPC antigo.",
        "Veja o art. 1.228 do Código Civil francês.",
        "Veja o art. 6º do Código Penal militar.",
        "Veja o art. 5º da constituição estadual.",
        "Veja o art. 5º da Constituição paulista.",
        "Segundo o CC, o art. 5º da lei municipal nº 1.234/2010 vale.",
        "Segundo o CC, o art. 5º da Lei estadual 1.234/2010 vale.",
        "Segundo a CF, o art. 7º da Convenção Americana vale.",
        "Segundo a CF, o art. 10 do Ato das Disposições Constitucionais Transitórias vale.",
    ],
)
def test_rn301_qualifier_or_name_outside_the_dictionary_does_not_resolve(text: str) -> None:
    specific = [c for c in extract_by_rule(text) if c.type is CitationType.SPECIFIC]
    (c,) = specific
    n = normalize_citation(c, today=TODAY)
    assert (n.statute_id, n.unknown_alias) == (None, True), c.written_statute


def test_rn206_quotes_of_another_sentence_do_not_count() -> None:
    text = 'Veja-se: "um texto qualquer de cinco palavras." O art. 187 do CC trata de outra coisa.'
    assert single(text).quoted_text is None


def test_rn204_statute_before_and_list_after() -> None:
    assert ids("Veja CF, art. 5º, e art. 186 do CC.") == ["CF:art5", "CC:art186"]


def test_rn203_list_with_singular_article_and_statute() -> None:
    assert ids("Segundo a CF, o art. 186 e 187 do CC.") == [None, "CC:art186", "CC:art187"]
    assert ids("Veja o art. 186 a 188 do CC.") == ["CC:art186", "CC:art187", "CC:art188"]
    assert ids("O art. 5º da CF e 6 meses depois.") == ["CF:art5"]


def test_rn301_norm_name_does_not_cross_the_sentence() -> None:
    cits = extract_by_rule("O art. 1º da Lei 8.078. O CC, art. 186, diz.")
    assert [c.written_statute for c in cits] == ["Lei 8.078", "CC"]
    assert [normalize_citation(c, today=TODAY).provision_id for c in cits] == [
        "CDC:art1",
        "CC:art186",
    ]


def test_rn302_suffix_only_attached_to_the_hyphen() -> None:
    c = extract_by_rule("O art. 5º - a CF garante.")[0]
    assert normalize_citation(c, today=TODAY).path == "art5"


@pytest.mark.parametrize(
    ("text", "written"),
    [
        ("O art. 359-M-A do CP diz.", "art. 359-M-A"),
        ("O CP, art. 359-M-A, diz.", "art. 359-M-A"),
        ("O art. 359-M-A, § 1º, do CP diz.", "art. 359-M-A, § 1º"),
        ("O inciso II-A-B do art. 5º da CF diz.", "inciso II-A-B do art. 5º"),
        ("O CP, art. 359-M–A, diz.", "art. 359-M–A"),
        ("O CP, art. 359–M–A, diz.", "art. 359–M–A"),
        ("O CP, art. 359-M -A, diz.", "art. 359-M -A"),
        ("O CP, art. 359-M - A, diz.", "art. 359-M - A"),
        ("O CP, art. 359-M-AB, diz.", "art. 359-M-AB"),
        ("O CP, art. 359-M-1, diz.", "art. 359-M-1"),
        ("Os arts. 5º, § 2º e 359-M–A do CP dizem.", None),
    ],
)
def test_rn302_chained_suffix_is_not_cut(text: str, written: str | None) -> None:
    """RN-302 v1.6: "-M-A" has no ID in RN-303; the citation stays whole and without a canonical
    ID."""
    *_, c = extract_by_rule(text)
    assert written is None or c.written_provision == written
    n = normalize_citation(c, today=TODAY)
    assert n.chained_suffix and n.path is None and n.provision_id is None
    assert n.statute_id in {"CP", "CF"}


def test_rn302_dash_and_space_in_simple_suffix() -> None:
    assert ids("O CP, art. 359–M, diz.") == ["CP:art359M"]
    assert ids("O CP, art. 359-M - a lei diz.") == [
        "CP:art359M"
    ]  # a loose lowercase letter is no suffix


def test_rn302_chained_suffix_in_list_marks_only_the_item() -> None:
    cits = extract_by_rule("Os arts. 359-M-A e 359-L do CP dizem.")
    norms = [normalize_citation(c, today=TODAY) for c in cits]
    assert [n.chained_suffix for n in norms] == [True, False]
    assert norms[1].provision_id == "CP:art359L"


def test_rn206_llm_quoted_text_must_be_quoted_in_the_sentence() -> None:
    text = "O artigo quinto da CF diz “frase entre aspas”."
    good = FakeExtractor(
        response=[LLMCitation("artigo quinto da CF", "CF", "art. 5º", "frase entre aspas")]
    )
    (c,) = extract_citations(text, llm_extractor=good).citations
    assert c.quoted_text == "frase entre aspas"
    for bad in (
        LLMCitation("artigo quinto da CF", "CF", "art. 5º", "frase completada pelo modelo"),
        LLMCitation("artigo quinto da CF", "CC", "art. 5º", None),
    ):
        r = extract_citations(text, llm_extractor=FakeExtractor(response=[bad]))
        assert r.llm_failures == 1


def test_rn701_llm_failure_does_not_go_to_the_log_with_text(
    caplog: pytest.LogCaptureFixture,
) -> None:
    text = "O artigo quinto da CF diz isso."

    class Leaker:
        def extract(self, span: str) -> Sequence[LLMCitation]:
            raise RuntimeError(span)

    extract_citations(text, llm_extractor=Leaker())
    assert caplog.records and all("quinto" not in r.getMessage() for r in caplog.records)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Veja o art. 5º, § único, e o art. 6º do CC.", ["CC:art5.parunico", "CC:art6"]),
        ("Veja o art. 5º, caput e § 1º, da CF.", ["CF:art5.cpt", "CF:art5.par1"]),
        ("Veja o art. 5º, inciso I, e o inciso II da CF.", ["CF:art5.inc1", "CF:art5.inc2"]),
    ],
)
def test_rn203_statute_after_a_list_applies_to_every_item(text: str, expected: list[str]) -> None:
    """RN-203 (user decision, 2026-12-23): in a list, also with "o" before the next item or
    with items of different levels of one article, the statute after the list is every
    item's statute."""
    assert ids(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Veja o art. 5º, inciso I, e o § 1º, inciso II, da CF.",
        "Veja o art. 5º, caput, e o § 1º, inciso II, da CF.",
        "Veja o art. 5º, § 1º, inciso I, e o § 2º, alínea a, da CF.",
        "Veja o art. 5º, § 1º, e o inciso II da CF.",
    ],
)
def test_rn203_items_of_one_article_never_invent_a_provision(text: str) -> None:
    """An item with more than one level, or deeper than the chain, is not read as a sibling:
    taking its upper levels from the chain would cite a provision the text never cites."""
    invented = {"CF:art5.inc2", "CF:art5.par1.inc1.alia", "CF:art5.cpt.inc2", "CF:art5.par2"}
    assert not invented & set(ids(text)) - {None}


def test_rn203_statute_before_the_next_item_is_not_the_list_statute() -> None:
    """Only a statute written after the list is shared (RN-203); one written before the next
    item belongs to that item, and the first item keeps its own (RN-204 inheritance)."""
    text = "O CC foi violado. O art. 186 e a Lei 8.078/90, art. 6º, foram citados."
    assert ids(text) == [None, "CC:art186", "CDC:art6"]  # None: the generic reference to the CC


def test_rn203_plural_articles_with_subdivision_and_loose_number() -> None:
    """Mixed list: "arts." in the plural with a single article read, then a subdivision and loose
    numbers before the statute. The loose numbers are more articles of the list (stage 6
    decision)."""
    text = "Ver arts. 5º, § 2º e 6º da CF."
    cits = extract_by_rule(text)
    assert [c.span for c in cits] == ["arts. 5º, § 2º e 6º da CF"] * 2
    assert [c.type for c in cits] == [CitationType.SPECIFIC] * 2
    assert ids(text) == ["CF:art5.par2", "CF:art6"]
    assert ids("Ver arts. 5º, LXXVIII, 6º e 7º da CF.") == ["CF:art5.inc78", "CF:art6", "CF:art7"]
    assert ids("Ver arts. 5º, § LXXVIII e 6º da CF.") == ["CF:art5.par78", "CF:art6"]


def test_rn203_loose_number_without_statute_right_after_is_not_an_article() -> None:
    # The second item is the loose CF (generic reference).
    assert ids("Ver arts. 5º, § 2º, e 6 meses depois a CF.") == [None, None]
    # In the singular, "§ 2º e 6º" may be a list of paragraphs: it is not an article.
    assert ids("Ver art. 5º, § 2º e 6º da CF.") == [None, None]


def test_rn206_extraction_keeps_the_quoted_text_position() -> None:
    """The T5 correction replaces only what is between the quotes (RN-505)."""
    for text in (
        "Conforme o art. 186 do CC, “frase qualquer entre aspas”.",
        "“frase qualquer” (art. 186 do CC).",
    ):
        c = single(text)
        assert c.quoted_text_start is not None and c.quoted_text_end is not None
        assert text[c.quoted_text_start : c.quoted_text_end] == c.quoted_text
    c = single("O art. 186 do CC vale.")
    assert (c.quoted_text_start, c.quoted_text_end) == (None, None)


def test_rn206_llm_quoted_text_with_position() -> None:
    text = "O artigo quinto da CF diz “frase qualquer”."
    llm = FakeExtractor(
        response=[LLMCitation("artigo quinto da CF", "CF", "art. 5º", "frase qualquer")]
    )
    (c,) = [
        c
        for c in extract_citations(text, llm_extractor=llm).citations
        if c.extraction_method is ExtractionMethod.LLM
    ]
    assert c.quoted_text_start is not None and c.quoted_text_end is not None
    assert text[c.quoted_text_start : c.quoted_text_end] == "frase qualquer"


def test_rn206_mixed_list_with_statute_before_gets_no_quoted_text() -> None:
    """Stage 6 review finding: the loose item became a simple citation and took the quotes."""
    cits = extract_by_rule(
        "Na forma do CC, arts. 5º, parágrafo único e 6º do CC, “frase qualquer”."
    )
    specific = [c for c in cits if c.type is CitationType.SPECIFIC]
    assert len(specific) == 2
    assert [c.quoted_text for c in specific] == [None, None]
    assert len({(c.start, c.end) for c in specific}) == 1


def test_rn203_loose_number_with_thousands_or_suffix_but_not_year() -> None:
    assert ids("Ver arts. 1.009, § 1º e 1.015 do CPC.") == ["CPC:art1009.par1", "CPC:art1015"]
    assert ids("Ver arts. 5º, § 2º e 6º-A da CF.") == ["CF:art5.par2", "CF:art6A"]
    # A four-digit number without a dot is a year, not an article.
    assert "CF:art1988" not in ids("Ver arts. 5º, § 2º, 1988 da CF.")


# --- RN-208: the provision read by the LLM must be in the span (user decision, stage 7) ---


@pytest.mark.parametrize(
    ("sentence", "span", "provision"),
    [
        ("Conforme o terceiro artigo do CC, vale.", "terceiro artigo do CC", "art. 3"),
        ("Pelo artigo mil e quinze do CPC, vale.", "artigo mil e quinze do CPC", "art. 1015"),
        (
            "Pelo inciso segundo do artigo mil e quinze do CPC, vale.",
            "inciso segundo do artigo mil e quinze do CPC",
            "art. 1015, inciso II",
        ),
        (
            "Veja o inciso III do artigo quinto da CF.",
            "inciso III do artigo quinto da CF",
            "art. 5, inciso III",
        ),
        (
            "Veja o parágrafo único do artigo vigésimo primeiro do CC.",
            "parágrafo único do artigo vigésimo primeiro do CC",
            "art. 21, parágrafo único",
        ),
        (
            "Veja a alínea b do inciso I do artigo sétimo da LGPD.",
            "alínea b do inciso I do artigo sétimo da LGPD",
            "art. 7, inciso I, alínea b",
        ),
    ],
)
def test_rn208_llm_provision_with_the_span_numbers_is_accepted(
    sentence: str, span: str, provision: str
) -> None:
    llm = FakeExtractor(response=[LLMCitation(span, None, provision, None)])
    r = extract_citations(sentence, llm_extractor=llm)
    assert r.llm_failures == 0
    assert [
        c.written_provision for c in r.citations if c.extraction_method is ExtractionMethod.LLM
    ] == [provision]


@pytest.mark.parametrize(
    ("span", "provision"),
    [
        ("terceiro artigo do CC", "art. 1"),  # number swapped by the LLM
        ("terceiro artigo do CC", "art. 3, inciso II"),  # clause that is not in the span
        ("terceiro artigo do CC", "art. 3, parágrafo único"),
        ("terceiro artigo do CC", "art. 3-A"),  # suffix that is not in the span
        ("inciso segundo do terceiro artigo do CC", "art. 3, inciso II, alínea c"),
    ],
)
def test_rn208_llm_provision_outside_the_span_ignores_the_sentence(
    span: str, provision: str
) -> None:
    sentence = f"Antes. Conforme o {span}, vale. Depois."
    r = extract_citations(
        sentence, llm_extractor=FakeExtractor(response=[LLMCitation(span, "CC", provision, None)])
    )
    assert r.llm_failures == 1
    assert all(c.extraction_method is ExtractionMethod.RULE for c in r.citations)


# --- Surviving mutants of RN-2xx/RN-3xx ---


def assert_in_base(index: BaseIndex, *provision_ids: str) -> None:
    missing = [i for i in provision_ids if i not in index.provisions]
    assert not missing, missing


class PerSentenceExtractor(FakeExtractor):
    """A fake whose response depends on the sentence it receives."""

    def __init__(self, responses: dict[str, list[LLMCitation]], fail_on: str | None = None) -> None:
        super().__init__(response=[])
        self.responses = responses
        self.fail_on = fail_on

    def extract(self, span: str) -> Sequence[LLMCitation]:
        self.spans.append(span)
        if span == self.fail_on:
            raise RuntimeError("provider failure")
        return self.responses.get(span, [])


@pytest.mark.parametrize("hint", ["art", "artigo", "§", "inciso", "alínea", "lei", "decreto"])
def test_rn201_each_hint_word_sends_the_sentence_to_the_llm(hint: str) -> None:
    """RN-201: "O LLM só entra nos trechos que têm indício de citação (palavras como "art", "§",
    "inciso", "alínea", "lei", "decreto" ou um nome de diploma) e que as regras não
    reconheceram"."""
    llm = FakeExtractor(response=[])
    sentence = f"Veja o {hint} citado."
    extract_citations(sentence, llm_extractor=llm)
    assert llm.spans == [sentence]


def test_rn201_llm_does_not_repeat_a_citation_the_rules_recognized() -> None:
    """RN-201: the LLM only enters on what "as regras não reconheceram"."""
    sentence = "O art. 186 do CC vale, e o artigo quinto da CF também."
    llm = FakeExtractor(response=[LLMCitation("art. 186 do CC", "CC", "art. 186", None)])
    r = extract_citations(sentence, llm_extractor=llm)
    assert llm.spans == [sentence]
    assert r.llm_failures == 0, "precondition: the LLM item was rejected, not dropped as a repeat"
    assert [c.extraction_method for c in r.citations if c.span == "art. 186 do CC"] == [
        ExtractionMethod.RULE
    ]


@pytest.mark.parametrize(("separator", "statute"), [(" ", "CC"), ("\n", None)])
def test_rn204_llm_citation_inherits_only_within_its_paragraph(
    separator: str, statute: str | None
) -> None:
    """RN-204: "Um dispositivo sem diploma explícito herda o último diploma citado no mesmo
    parágrafo", also for a citation from the LLM."""
    sentence = "Veja o artigo quinto."
    llm = FakeExtractor(response=[LLMCitation("artigo quinto", None, "art. 5º", None)])
    r = extract_citations(f"O art. 186 do CC vale.{separator}{sentence}", llm_extractor=llm)
    assert llm.spans == [sentence]
    (c,) = [c for c in r.citations if c.extraction_method is ExtractionMethod.LLM]
    assert c.written_statute == statute


@pytest.mark.parametrize("line_break", ["\n", "\r\n", "\r"])
def test_rn204_lf_crlf_and_cr_end_the_paragraph(line_break: str) -> None:
    """RN-204: inheritance is "no mesmo parágrafo"; a paragraph is the text between line
    breaks (user decision at stage 4, in `citations/text.py`), whatever the line-break
    convention."""
    assert ids(f"O art. 186 do CC vale.{line_break}O art. 187 também.") == ["CC:art186", None]


def test_rn204_statute_outside_the_dictionary_after_das_is_not_inherited_over(
    base_index: BaseIndex,
) -> None:
    """RN-204 / RN-301: a provision with an explicit statute does not inherit, and a name
    outside the dictionary is not resolved, also after the plural preposition. Otherwise the
    article of another statute would be checked as the CF's, where the number exists."""
    assert_in_base(base_index, "CF:art10")
    text = "Segundo a CF, o art. 10 das Disposições Constitucionais Transitórias vale."
    (c,) = [c for c in extract_by_rule(text) if c.type is CitationType.SPECIFIC]
    n = normalize_citation(c, today=TODAY)
    assert (n.statute_id, n.unknown_alias) == (None, True)


@pytest.mark.parametrize("statute", ["CF/1967", "CC/2003", "CPC de 2016"])
def test_rn301_year_outside_the_dictionary_is_not_resolved_nor_inherited_as_the_alias(
    base_index: BaseIndex, statute: str
) -> None:
    """RN-301: "Um apelido que não está no dicionário não é resolvido". An alias followed by a
    year the RN-110 table lacks is not the alias, also when a later provision inherits it. The
    RN-110 rule "com ano antigo [...] para o revogado" is only for "Código Civil" and "CPC", and
    the years used for those are later than the codes themselves."""
    assert_in_base(base_index, "CF:art5", "CC:art5", "CPC:art5")
    cits = extract_by_rule(f"O texto de {statute} é outro. O art. 5º também.")
    (c,) = [c for c in cits if c.type is CitationType.SPECIFIC]
    assert c.written_statute == statute
    n = normalize_citation(c, today=TODAY)
    assert (n.statute_id, n.unknown_alias) == (None, True)


# The RN-110 names of several words, as written and, for those without an acronym, in lowercase.
SPACED_NAMES = [
    (written.replace(" ", "  "), statute_id)
    for statute_id in ("CF", "CC", "CPC", "CPP", "CLT", "CDC", "CTN", "ECA", "LGPD")
    for name in statute_expressions(statute_id)
    if " " in name
    for written in ([name] if re.search("[A-Z]{2}", name) else [name, name.lower()])
]


@pytest.mark.parametrize(("statute", "expected"), SPACED_NAMES)
def test_rn110_extra_spaces_in_a_name_are_ignored_in_the_text(statute: str, expected: str) -> None:
    """RN-110: "A comparação ignora maiúsculas, acentos e espaços extras"."""
    (c,) = extract_by_rule(f"Veja o art. 5º do {statute}.")
    assert normalize_citation(c, today=TODAY).statute_id == expected


def test_rn203_list_joined_by_ou(base_index: BaseIndex) -> None:
    """RN-203: "Listas DEVEM virar uma citação por dispositivo". A list joined by "ou" is a
    stage 4 implementation rule (`docs/memoria/etapa-4.md`, "Regras de implementação (fora das
    RN)")."""
    assert_in_base(base_index, "CC:art186", "CC:art187")
    assert ids("Veja os arts. 186 ou 187 do CC.") == ["CC:art186", "CC:art187"]


def test_rn202_rn203_clause_before_a_list_of_articles_is_not_dropped(
    base_index: BaseIndex,
) -> None:
    """RN-202 ("nível inferior antes do artigo") with RN-203: the clause written before a list
    of articles is not dropped, so no whole article is cited in its place. Whether the clause
    applies to each article of the list is not written in the RN, and is not asserted here."""
    assert_in_base(base_index, "CF:art1", "CF:art3")
    found = ids("Veja o inciso II dos arts. 1º e 3º da CF.")
    assert found
    assert not {"CF:art1", "CF:art3"} & set(found)


def test_rn202_lowercase_letter_after_a_clause_is_a_subclause_not_a_roman_numeral(
    base_index: BaseIndex,
) -> None:
    """RN-303: a subclause is a letter (``ali{letra}``). "c" is also a Roman numeral; a subclause
    without the word "alínea" after a clause, and a Roman clause only in capitals, are stage 4
    implementation rules (`docs/memoria/etapa-4.md`, "Regras de implementação (fora das RN)")."""
    assert_in_base(base_index, "CP:art7.inc1.alic")
    assert ids("Veja o art. 7º, I, c, do CP.") == ["CP:art7.inc1.alic"]


@pytest.mark.parametrize("mark", ["!", "?"])
def test_rn206_exclamation_and_question_marks_end_the_sentence(mark: str) -> None:
    """RN-206: the quoted text must be "na mesma frase da citação". A sentence ends at ".", "!"
    or "?" followed by a space, a stage 4 implementation rule (`docs/memoria/etapa-4.md`,
    "Regras de implementação (fora das RN)")."""
    c = single(f"Veja o art. 186 do CC{mark} Ele diz “frase qualquer”.")
    assert c.quoted_text is None


@pytest.mark.parametrize("mark", ["!", "?"])
def test_rn206_quotes_that_end_their_sentence_do_not_go_to_the_next_one(mark: str) -> None:
    """RN-206: "na mesma frase da citação". Punctuation inside quotes does not split a
    sentence, but a quote that ends in ".", "!" or "?", followed here by a new sentence with a
    capital, ends its own: the citation after it is in another sentence (`_assign_quotes`)."""
    c = single(f"Ele diz: “frase qualquer{mark}” O art. 186 do CC trata disso.")
    assert c.quoted_text is None


def test_rn206_llm_quoted_text_of_another_sentence_is_rejected() -> None:
    """RN-206: "na mesma frase da citação"; RN-208: an invalid response ignores the sentence."""
    sentence = "O artigo quinto da CF vale."
    llm = FakeExtractor(
        response=[LLMCitation("artigo quinto da CF", "CF", "art. 5º", "frase qualquer")]
    )
    r = extract_citations(f"Ele diz “frase qualquer”. {sentence}", llm_extractor=llm)
    assert llm.spans == [sentence]
    assert r.llm_failures == 1
    assert all(c.extraction_method is ExtractionMethod.RULE for c in r.citations)


def test_rn208_llm_span_of_another_sentence_is_rejected() -> None:
    """RN-208: a response that is not about the sentence the LLM received is invalid."""
    first, second = "O artigo quinto da CF vale.", "Veja a lei citada."
    llm = PerSentenceExtractor(
        {second: [LLMCitation("artigo quinto da CF", "CF", "art. 5º", None)]}
    )
    r = extract_citations(f"{first} {second}", llm_extractor=llm)
    assert llm.spans == [first, second]
    assert r.llm_failures == 1
    assert all(c.extraction_method is ExtractionMethod.RULE for c in r.citations)


def test_rn208_llm_citation_without_statute_nor_provision_is_rejected() -> None:
    """RN-208: an invalid format ignores the sentence; an item that names neither a statute nor
    a provision is not a citation."""
    llm = FakeExtractor(response=[LLMCitation("lei citada", None, None, None)])
    r = extract_citations("Veja a lei citada.", llm_extractor=llm)
    assert (r.citations, r.llm_failures) == ((), 1)


def test_rn208_a_failure_ignores_only_its_own_sentence() -> None:
    """RN-208: "Se o LLM falhar ou devolver formato inválido, o trecho é ignorado"; the next
    sentences still go to the LLM."""
    first, second = "Veja a lei citada.", "O artigo quinto da CF vale."
    llm = PerSentenceExtractor(
        {second: [LLMCitation("artigo quinto da CF", "CF", "art. 5º", None)]}, fail_on=first
    )
    r = extract_citations(f"{first} {second}", llm_extractor=llm)
    assert llm.spans == [first, second]
    assert r.llm_failures == 1
    assert [c.span for c in r.citations] == ["artigo quinto da CF"]
