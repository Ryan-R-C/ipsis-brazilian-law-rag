"""Injected-error generator (RN-803), on a synthetic base.

The texts are numbered synthetic words; no law text is used (RN-806).
"""

import random
from collections.abc import Callable
from datetime import date
from pathlib import Path

import pytest

from evaluation.generator.passages import (
    GeneratorIndex,
    acceptable_quote,
    has_citation_cue,
    strong_normalize,
)
from evaluation.generator.transformations import Generator, build_paragraph
from evaluation.model import NONEXISTENT, Case, Transformation
from ipsis.base.aliases import statute_expressions
from ipsis.base.lexml import (
    LexmlAnswer,
    MissingLookup,
    StoredLookup,
    interpret,
    law_urn,
)
from ipsis.domain import CitationState, ErrorType, Provision, ProvisionLevel, ProvisionStatus
from tests.conftest import FakeLexmlLookup

V, R = ProvisionStatus.IN_FORCE, ProvisionStatus.REPEALED


def _letters(n: int) -> str:
    """Number in letters (a, b, …, ba, bb, …), for synthetic words without digits."""
    s = ""
    while True:
        n, r = divmod(n, 26)
        s = chr(97 + r) + s
        if n == 0:
            return s


def _text(seed: str, n: int = 14) -> str:
    base = "".join(c if c.isalpha() else _letters(int(c)) if c.isdigit() else "" for c in seed)
    return " ".join(f"sint{base.lower()}w{_letters(i)}" for i in range(n))


def _d(
    id_: str,
    order: int,
    text: str | None = None,
    status: ProvisionStatus = V,
    amended_by: str | None = None,
) -> Provision:
    parent = id_.rsplit(".", 1)[0] if "." in id_ else None
    return Provision(
        id=id_,
        statute_id=id_.split(":")[0],
        parent_id=parent,
        order=order,
        label="",
        text=text if text is not None else _text(id_.replace(":", "").replace(".", "")),
        status=status,
        amended_by=amended_by,
        level=ProvisionLevel.ARTICLE if parent is None else ProvisionLevel.CLAUSE,
    )


def _base() -> list[Provision]:
    return [
        _d("CC:art1", 1),
        _d("CC:art1.inc1", 2),
        _d("CC:art2", 3, amended_by="Lei nº 12.345 de 01/02/2010"),
        _d("CC:art2.inc3", 4),
        _d("CC:art3", 5),
        _d("CC:art3.par2", 6),
        _d("CC:art4", 7, "(Revogado)", R),
        _d("CF:art1", 1),
        _d("CF:art1.par1", 2),
    ]


def _generator(provisions: list[Provision] | None = None, exists: bool | None = False) -> Generator:
    provs = provisions if provisions is not None else _base()
    index = GeneratorIndex.build(provs, sorted({d.statute_id for d in provs}))
    return Generator(index, FakeLexmlLookup(exists))


def _first(make: Callable[[random.Random], Case | None], attempts: int = 300) -> Case:
    for i in range(attempts):
        case = make(random.Random(i))
        if case is not None:
            return case
    raise AssertionError("no case generated")


def _never(make: Callable[[random.Random], Case | None], attempts: int = 300) -> None:
    for i in range(attempts):
        assert make(random.Random(i)) is None


def _gold(case: Case):  # type: ignore[no-untyped-def]
    (c,) = case.citations
    assert case.text[c.start : c.end] == c.span
    return c


# --- spans (RN-404, RN-201) -------------------------------------------------------------


def test_rn404_unique_span_comes_from_the_own_text() -> None:
    g = _generator()
    span = g.index.unique_quote("CC:art1", random.Random(0), 10, 12)
    assert span is not None
    assert strong_normalize(span) in strong_normalize(g.index.provisions["CC:art1"].text)


def test_rn404_span_repeated_in_another_provision_is_rejected() -> None:
    repeated = _text("rep")
    provs = [_d("CC:art1", 1, repeated), _d("CC:art2", 2, repeated)]
    index = GeneratorIndex.build(provs, ["CC"])
    assert index.unique_quote("CC:art1", random.Random(0), 10, 14) is None


def test_rn404_span_present_in_amendment_block_is_rejected() -> None:
    provs = [_d("CC:art1", 1)]
    index = GeneratorIndex.build(provs, ["CC"], block_texts=[provs[0].text])
    assert index.unique_quote("CC:art1", random.Random(0), 10, 14) is None


def test_rn404_uniqueness_ignores_accents_and_punctuation() -> None:
    a = _d("CC:art1", 1, "Ação " + _text("a"))
    b = _d("CC:art2", 2, "acao, " + _text("a"))
    index = GeneratorIndex.build([a, b], ["CC"])
    assert not index.unique_in(strong_normalize(a.text), "CC:art1")


@pytest.mark.parametrize(
    "text",
    ["conforme o art 3", "nos termos do § 2", "a lei dispõe", "segundo o CPC", "da Carta Magna"],
)
def test_rn201_citation_hint(text: str) -> None:
    assert has_citation_cue(text)


def test_rn201_no_hint() -> None:
    assert not has_citation_cue(_text("z"))


@pytest.mark.parametrize("text", ["abc 8º def", "abc “def”", "abc (def)"])
def test_rn201_span_with_digit_quotes_or_parentheses_is_rejected(text: str) -> None:
    assert not acceptable_quote(text)


def test_rn206_frame_puts_span_next_to_the_citation() -> None:
    text, start = build_paragraph(random.Random(1), "art. 1º do CC", "m", "abc def")
    assert text[start:].startswith("art. 1º do CC")
    assert "“abc def”" in text


# --- LexML ------------------------------------------------------------------------------


def test_rn803_lexml_urn_not_found_proves_nonexistence() -> None:
    html = "<title>Resolver de URN :: urn não encontrada</title>"
    assert interpret("u", 17123, 2015, html, date(2026, 12, 1)).exists is False


def test_rn803_lexml_law_title_proves_existence() -> None:
    html = "<title>Lei nº 13.874, de 20 de Setembro de 2019 - x</title>"
    assert interpret("u", 13874, 2019, html, date(2026, 12, 1)).exists is True


def test_rn803_lexml_title_with_another_year_is_not_conclusive() -> None:
    html = "<title>Lei nº 13.874, de 20 de Setembro de 2019 - x</title>"
    assert interpret("u", 13874, 2018, html, date(2026, 12, 1)).exists is None


def test_rn803_lexml_unexpected_answer_is_not_conclusive() -> None:
    html = "<title>Verificação de segurança</title>"
    assert interpret("u", 13874, 2019, html, date(2026, 12, 1)).exists is None


def test_rn806_stored_query_offline_does_not_invent(tmp_path: Path) -> None:
    lookup = StoredLookup(tmp_path / "c.json")
    with pytest.raises(MissingLookup):
        lookup.query_law(1, 2000)


def test_rn806_stored_query_is_reused(tmp_path: Path) -> None:
    file = tmp_path / "c.json"
    with_network = StoredLookup(file, FakeLexmlLookup(False))
    with_network.query_law(17123, 2015)
    with_network.save()
    assert StoredLookup(file).query_law(17123, 2015).exists is False


# --- error types (RN-803) ---------------------------------------------------------------


def test_rn803_t1_law_confirmed_nonexistent_on_lexml() -> None:
    g = _generator(exists=False)
    c = _gold(case := _first(g.t1))
    assert (c.state, c.errors, c.correct_provision) == (
        CitationState.DIVERGENTE,
        (ErrorType.T1,),
        NONEXISTENT,
    )
    assert case.evidence is not None and case.evidence["existe"] is False
    assert "Lei" in c.span


@pytest.mark.parametrize("exists", [True, None])
def test_rn803_t1_existing_or_inconclusive_law_is_discarded(exists: bool | None) -> None:
    _never(_generator(exists=exists).t1)


def test_rn802_fora_da_base_only_with_confirmed_law() -> None:
    c = _gold(_first(_generator(exists=True).out_of_base))
    assert (c.state, c.errors, c.correct_provision) == (CitationState.FORA_DA_BASE, (), None)
    _never(_generator(exists=False).out_of_base)


def test_rn803_t2_number_above_the_last_without_span() -> None:
    c = _gold(_first(_generator().t2))
    assert (c.state, c.errors, c.correct_provision) == (
        CitationState.DIVERGENTE,
        (ErrorType.T2,),
        NONEXISTENT,
    )
    assert c.quoted_text is None
    number = int(c.span.split("art")[1].split()[1].rstrip(",").replace("º", ""))
    assert number > 4


def test_rn803_t3_swaps_number_keeps_span_and_points_to_original() -> None:
    g = _generator()
    case = _first(g.t3)
    c = _gold(case)
    assert (c.state, c.errors, c.correct_provision) == (
        CitationState.CORRIGIDA,
        (ErrorType.T3,),
        case.origin,
    )
    assert c.quoted_text is not None
    origin_text = g.index.provisions[case.origin or ""].text
    assert strong_normalize(c.quoted_text) in strong_normalize(origin_text)


def test_rn803_t3_discards_repealed_target() -> None:
    provs = [_d("CC:art1", 1), _d("CC:art2", 2, "(Revogado)", R)]
    _never(_generator(provs).t3)


def test_rn803_t3_existing_in_force_target_goes_to_step_5b() -> None:
    provs = [_d("CC:art1", 1), _d("CC:art2", 2)]
    case = _first(_generator(provs).t3)
    c = _gold(case)
    assert c.cited_provision == ("CC:art2" if case.origin == "CC:art1" else "CC:art1")
    assert (c.state, c.correct_provision) == (CitationState.CORRIGIDA, case.origin)


def test_rn803_t3_discards_in_force_target_under_repealed_ancestor() -> None:
    provs = [
        _d("CC:art1", 1),
        _d("CC:art1.par1", 2),
        _d("CC:art2", 3, "(Revogado)", R),
        _d("CC:art2.par1", 4),
    ]
    g = _generator(provs)
    g._with_text = ["CC:art1.par1"]
    _never(g.t3)


def test_rn803_t4_swaps_statute_keeps_number_and_span() -> None:
    g = _generator()
    case = _first(g.t4)
    c = _gold(case)
    assert (c.state, c.errors, c.correct_provision) == (
        CitationState.CORRIGIDA,
        (ErrorType.T4,),
        case.origin,
    )
    other = "CF" if (case.origin or "").startswith("CC") else "CC"
    assert any(a in c.span for a in statute_expressions(other))


def test_rn803_t4_discards_repealed_target() -> None:
    provs = [_d("CC:art1", 1), _d("CF:art1", 1, "(Revogado)", R)]
    index = GeneratorIndex.build(provs, ["CC", "CF"])
    g = Generator(index, FakeLexmlLookup(False))
    g._with_text = ["CC:art1"]  # only the CC source
    _never(g.t4)


def test_rn803_t5_light_changes_inner_word_and_corrects() -> None:
    g = _generator()
    case = _first(lambda r: g.t5(r, False))
    c = _gold(case)
    assert c.state is CitationState.CORRIGIDA and c.correct_provision == case.origin
    assert c.quoted_text is not None
    assert not g.index.occurs(strong_normalize(c.quoted_text))
    with_amendment = g.index.provisions[case.origin or ""].amended_by
    assert c.errors == ((ErrorType.T5, ErrorType.T6) if with_amendment else (ErrorType.T5,))


def test_rn803_t5_light_with_amended_by_includes_t6() -> None:
    g = _generator()
    g._with_text = ["CC:art2"]
    c = _gold(_first(lambda r: g.t5(r, False)))
    assert c.errors == (ErrorType.T5, ErrorType.T6)


def test_rn803_t5_heavy_stays_divergente() -> None:
    g = _generator()
    c = _gold(_first(lambda r: g.t5(r, True)))
    assert (c.state, c.errors) == (CitationState.DIVERGENTE, (ErrorType.T5,))
    assert c.quoted_text is not None
    assert not g.index.occurs(strong_normalize(c.quoted_text))


def test_rn803_t6_cites_repealed_or_vetoed() -> None:
    c = _gold(_first(_generator().t6))
    assert (c.state, c.errors, c.correct_provision) == (
        CitationState.DIVERGENTE,
        (ErrorType.T6,),
        "CC:art4",
    )
    assert c.quoted_text is None


def test_rn803_t7_clause_as_roman_paragraph() -> None:
    provs = [_d("CC:art2", 1), _d("CC:art2.inc3", 2)]
    c = _gold(_first(_generator(provs).t7))
    assert (c.state, c.errors, c.correct_provision) == (
        CitationState.CORRIGIDA,
        (ErrorType.T7,),
        "CC:art2.inc3",
    )
    assert c.span.startswith("§ III do art. 2º")


def test_rn803_t7_paragraph_as_arabic_clause() -> None:
    provs = [_d("CC:art3", 1), _d("CC:art3.par2", 2)]
    c = _gold(_first(_generator(provs).t7))
    assert c.correct_provision == "CC:art3.par2"
    assert c.span.startswith("inciso 2 do art. 3º")


def test_rn503_t7_discards_clause_i_when_there_is_a_sole_paragraph() -> None:
    provs = [_d("CC:art2", 1), _d("CC:art2.inc1", 2), _d("CC:art2.parunico", 3)]
    _never(_generator(provs).t7)


def test_rn803_t7_discards_when_wrong_reading_exists() -> None:
    provs = [_d("CC:art2", 1), _d("CC:art2.inc3", 2), _d("CC:art2.par3", 3)]
    _never(_generator(provs).t7)


def test_rn803_t9_without_statute_in_the_paragraph() -> None:
    case = _first(_generator().t9)
    c = _gold(case)
    assert (c.state, c.errors) == (CitationState.DIVERGENTE, (ErrorType.T9,))
    assert c.correct_provision == case.origin
    rest = case.text.replace(c.span, " ")
    assert not has_citation_cue(rest)


def test_rn402_5a_correct_with_descendant_span() -> None:
    g = _generator()
    case = _first(lambda r: g.correct(r, 2))
    c = _gold(case)
    assert c.state is CitationState.CONFERIDA and not c.errors
    assert c.correct_provision in g.index.ancestors(case.origin or "")


def _traps_base() -> Generator:
    provs = [
        _d("CC:art1", 1, _text("rep")),
        _d("CC:art2", 2, _text("rep")),
        _d("CC:art3", 3, _text("blo")),
        _d("CC:art4", 4),
        _d("CF:art1", 1),
    ]
    index = GeneratorIndex.build(provs, ["CC", "CF"], block_texts=[_text("blo")])
    return Generator(index, FakeLexmlLookup(False))


def test_rn402_5a_span_repeated_in_the_cited_is_conferida() -> None:
    case = _first(_traps_base().correct_repeated_quote)
    c = _gold(case)
    assert (c.state, c.errors) == (CitationState.CONFERIDA, ())
    assert c.cited_provision in ("CC:art1", "CC:art2") and c.correct_provision == c.cited_provision


def test_rn406_span_in_two_provisions_does_not_correct() -> None:
    g = _traps_base()
    seen = set()
    for i in range(300):
        case = g.trap_ambiguous(random.Random(i))
        if case is None:
            continue
        c = _gold(case)
        assert c.state is CitationState.DIVERGENTE
        assert c.cited_provision not in ("CC:art1", "CC:art2")
        if c.cited_provision in g.index.provisions:
            assert (c.errors, c.correct_provision) == ((ErrorType.T5,), c.cited_provision)
        else:
            assert (c.errors, c.correct_provision) == ((ErrorType.T2,), NONEXISTENT)
        seen.add(c.errors)
    assert seen == {(ErrorType.T2,), (ErrorType.T5,)}


def test_rn402_block_span_in_amendment_block_stays_divergente() -> None:
    g = _traps_base()
    case = _first(g.trap_block)
    c = _gold(case)
    assert (c.state, c.correct_provision) == (CitationState.DIVERGENTE, "CC:art3")
    assert c.errors in ((ErrorType.T3,), (ErrorType.T4,))


def test_rn404_short_span_does_not_search_another_provision() -> None:
    g = _traps_base()
    c = _gold(_first(g.trap_short))
    assert (c.state, c.errors, c.correct_provision) == (
        CitationState.DIVERGENTE,
        (ErrorType.T2,),
        NONEXISTENT,
    )
    assert len((c.quoted_text or "").split()) == g.min_quoted_text_words - 1
    assert c.cited_provision not in g.index.provisions


def test_rn402_trap_without_available_spans_is_not_generated() -> None:
    g = _generator()
    _never(g.trap_ambiguous)
    _never(g.trap_block)
    _never(g.correct_repeated_quote)


def test_rn802_generate_produces_as_many_correct_as_wrong() -> None:
    provs = [_d(f"CC:art{n}", n) for n in range(1, 30)]
    provs += [_d(f"CC:art{n}.inc1", 100 + n) for n in range(1, 30)]
    provs += [_d("CC:art40", 200, "(Revogado)", R), _d("CF:art1", 1), _d("CF:art2", 2)]
    provs += [_d("CC:art41", 201, _text("q"), amended_by="Lei nº 12.345 de 01/02/2010")]
    provs += [_d("CC:art42", 202, _text("rep")), _d("CF:art3", 3, _text("rep"))]
    provs += [_d("CC:art43", 203, _text("blo"))]
    index = GeneratorIndex.build(provs, ["CC", "CF"], block_texts=[_text("blo")])

    class Alternating:
        def query_law(self, number: int, year: int) -> LexmlAnswer:
            exists = number == 12345 and year == 2010
            return LexmlAnswer(law_urn(number, year), exists, "t", date(2026, 12, 1))

    cases = Generator(index, Alternating()).generate(4)
    correct_cases = [c for c in cases if c.correct]
    assert len(correct_cases) == len(cases) - len(correct_cases)
    assert {c.transformation for c in cases} == set(Transformation)
