"""Harder paths of RN-402 to RN-406 on the real base (`dados/base/`).

No law text is typed here (RN-806): every quoted text is read from the base. Each test first
asserts its preconditions, so that a base update fails with a clear message instead of leaving
a wrong expectation behind.
"""

import dataclasses
import json
from collections.abc import Iterable

import pytest

from ipsis.assembly import build_validator
from ipsis.citations.writing import write_id
from ipsis.config import load_config
from ipsis.domain import (
    CitationState,
    ErrorType,
    ProvisionStatus,
    ValidationResult,
    ValidationWarning,
)
from ipsis.validator.comparison import (
    count_words,
    normalize_official,
    normalize_quoted,
    similarity,
)
from ipsis.validator.explanations import Reason, explain
from ipsis.validator.index import BaseIndex, unordered_segments
from ipsis.validator.validation import Validator
from tests.conftest import BASE_DIR, FakeLookup, FakeSearch

CONFERIDA = CitationState.CONFERIDA
DIVERGENTE = CitationState.DIVERGENTE


@pytest.fixture(scope="module")
def validator(base_index: BaseIndex) -> Validator:
    return build_validator(base_index, FakeLookup(True), load_config())


# --- Helpers -----------------------------------------------------------------------------------


def _cite(validator: Validator, provision: str, quoted: str | None = None) -> ValidationResult:
    """Validates one citation of `provision` (written by the system), with the quoted text."""
    written = write_id(provision)
    text = f"Vale o {written}." if quoted is None else f"Segundo o {written}, “{quoted}”."
    (result,) = validator.validate_text(text)
    assert result.citation.quoted_text == quoted, f"RN-206 did not attach the quote: {text}"
    return result


def _quote(index: BaseIndex, provision_id: str, words: int | None = None) -> str:
    """The provision's own text, read from the base; `words` keeps only the first ones."""
    parts = index.provisions[provision_id].text.split()
    return " ".join(parts[:words]).rstrip(".;:,")


def _live(index: BaseIndex, provision_id: str) -> bool:
    return index.in_force_along_line(provision_id) and not index.statute_repealed(provision_id)


def _assert_live(index: BaseIndex, *ids: str) -> None:
    for id_ in ids:
        assert id_ in index.provisions, f"precondition: {id_} left the base"
        assert _live(index, id_), f"precondition: {id_} is no longer in force"


def _assert_missing(index: BaseIndex, provision_id: str) -> None:
    assert provision_id not in index.provisions, f"precondition: {provision_id} now exists"


def _assert_only_in(index: BaseIndex, quoted: str, ids: Iterable[str]) -> None:
    """The quoted text is long enough to search (RN-404), is found exactly in `ids` and matches
    no amendment block."""
    normalized = normalize_quoted(quoted)
    minimum = load_config().min_quoted_text_words
    assert count_words(normalized) >= minimum, f"precondition: quote too short: {quoted}"
    assert sorted(index.find(normalized)) == sorted(ids), "precondition: matches changed"
    assert index.blocks_with(normalized) == [], "precondition: quote is now in an amendment block"


def _assert_correctable(index: BaseIndex, provision_id: str) -> None:
    """Not under the nonstandard-structure lock (RN-402)."""
    assert provision_id not in index.nonstandard_structure, "precondition: nonstandard structure"
    assert provision_id not in index.structure_ancestors, "precondition: nonstandard descendant"


def _assert_corrects(result: ValidationResult, error: ErrorType, target: str) -> None:
    assert (result.state, result.errors) == (CitationState.CORRIGIDA, (error,))
    assert result.provision_id == target
    assert result.correction is not None
    assert (result.correction.provision_id, result.correction.reason) == (target, error)
    assert result.correction.new == write_id(target)


# --- Tests -------------------------------------------------------------------------------------


def test_rn402_3b_missing_article_with_text_of_another_is_t3(validator: Validator) -> None:
    """RN-402, 3b: "O texto citado bate (RN-404) com exatamente um dispositivo vigente da base →
    CORRIGIDA para ele: T3 se for do mesmo diploma, T4 se for de outro." """
    index, cited, target = validator.index, "CC:art186Z", "CC:art186"
    _assert_missing(index, cited)
    _assert_live(index, target)
    quoted = _quote(index, target)
    _assert_only_in(index, quoted, [target])
    _assert_correctable(index, target)

    _assert_corrects(_cite(validator, cited, quoted), ErrorType.T3, target)


def test_rn402_5b_text_of_another_statute_is_t4(validator: Validator) -> None:
    """RN-402, 5b (the cited provision exists, so step 3b is not reached): "O texto citado bate
    com exatamente um outro dispositivo vigente, que não seja descendente do citado →
    CORRIGIDA: T3 se for do mesmo diploma, T4 se for de outro." """
    index, cited, target = validator.index, "CPC:art186", "CC:art186"
    _assert_live(index, cited, target)
    quoted = _quote(index, target)
    _assert_only_in(index, quoted, [target])
    _assert_correctable(index, target)
    assert index.find_in(cited, normalize_quoted(quoted)) is None

    _assert_corrects(_cite(validator, cited, quoted), ErrorType.T4, target)


RN506_NOTICE = ("identificado pelo texto citado", "Confira se o argumento se sustenta com ele.")


def _assert_rn506_notice(explanation: str, error: ErrorType) -> None:
    """RN-506: says that the quoted text identified the provision and that the argument needs
    checking, in full; only T4 says that the text is of another statute (RN-608)."""
    for part in RN506_NOTICE:
        assert part in explanation
    assert ("outro diploma" in explanation) == (error is ErrorType.T4)


@pytest.mark.parametrize(
    ("cited", "exists", "error"),
    [
        ("CC:art186Z", False, ErrorType.T3),  # 3b: missing article, text of the same statute
        ("CPC:art9999", False, ErrorType.T4),  # 3b: missing article, text of another statute
        ("CC:art187", True, ErrorType.T3),  # 5b: text of another article of the same statute
        ("CPC:art186", True, ErrorType.T4),  # 5b: text of another statute
    ],
    ids=["3b_t3", "3b_t4", "5b_t3", "5b_t4"],
)
def test_rn506_t3_t4_correction_says_the_quoted_text_identified_it_and_asks_to_check_the_argument(
    validator: Validator, cited: str, exists: bool, error: ErrorType
) -> None:
    """RN-506: "Em uma correção T3 ou T4, a explicação DEVE dizer que o dispositivo foi
    identificado pelo texto citado e que o argumento precisa ser conferido." Steps 3b and 5b
    both change the number, for the same statute and for another one."""
    index, target = validator.index, "CC:art186"
    _assert_live(index, target)
    _assert_correctable(index, target)
    quoted = _quote(index, target)
    _assert_only_in(index, quoted, [target])
    if exists:  # 5b
        _assert_live(index, cited)
        assert cited not in index.nonstandard_structure, "precondition: nonstandard structure"
        assert index.find_in(cited, normalize_quoted(quoted)) is None
        assert not index.descends_from(target, cited)
    else:  # 3b
        _assert_missing(index, cited)

    result = _cite(validator, cited, quoted)

    _assert_corrects(result, error, target)
    _assert_rn506_notice(result.explanation, error)
    assert write_id(target) in result.explanation


def _quote_finds_only_itself(index: BaseIndex, provision_id: str) -> bool:
    """The provision's own text is long enough to search (RN-404), is found only in it and in no
    amendment block, and the provision is under no lock: a quote of it can correct to it."""
    normalized = normalize_quoted(_quote(index, provision_id))
    return (
        provision_id not in index.nonstandard_structure
        and provision_id not in index.structure_ancestors
        and count_words(normalized) >= load_config().min_quoted_text_words
        and index.find(normalized) == [provision_id]
        and not index.blocks_with(normalized)
    )


def test_rn506_rn402_7_recent_amendment_keeps_the_notice(validator: Validator) -> None:
    """RN-402, step 7, adds ALTERACAO_RECENTE to a correction; the RN-506 notice stays."""
    index, days = validator.index, validator.config.recent_amendment_days
    assert index.base_date is not None
    base_date = index.base_date
    target = next(
        (
            id_
            for id_, d in index.provisions.items()
            if "." not in id_
            and d.last_amended_on is not None
            and (base_date - d.last_amended_on).days <= days
            and _live(index, id_)
            and _quote_finds_only_itself(index, id_)
        ),
        None,
    )
    assert target is not None, "precondition: no recently amended article to correct to"
    cited = f"{index.provisions[target].statute_id}:art9999"
    _assert_missing(index, cited)

    result = _cite(validator, cited, _quote(index, target))

    _assert_corrects(result, ErrorType.T3, target)
    assert ValidationWarning.ALTERACAO_RECENTE in result.warnings
    _assert_rn506_notice(result.explanation, ErrorType.T3)


@pytest.mark.parametrize("error", [ErrorType.T3, ErrorType.T4])
def test_rn506_notice_is_never_cut_by_the_length_limit(
    base_index: BaseIndex, error: ErrorType
) -> None:
    """RN-506 with the RN-608 length limit: the explanation is cut at the end, where the notice
    is. For every provision in force, the T3 and T4 explanations keep the whole notice."""
    reason = Reason.T3 if error is ErrorType.T3 else Reason.T4
    for id_ in base_index.provisions:
        if not _live(base_index, id_):
            continue
        explanation = explain(reason, new=write_id(id_))
        assert not explanation.endswith("…"), id_
        _assert_rn506_notice(explanation, error)


def test_rn406_text_repeated_in_several_provisions_does_not_correct(validator: Validator) -> None:
    """RN-406: "Se dois ou mais atenderem, o resultado é DIVERGENTE, com esses dispositivos como
    candidatos." The cited article does not exist, so the outcome is RN-402, 3d (T2)."""
    index, cited = validator.index, "CC:art9999"
    repeated = ("CC:art4.inc2", "CC:art1767.inc3")
    _assert_missing(index, cited)
    _assert_live(index, *repeated)
    quoted = _quote(index, repeated[0])
    _assert_only_in(index, quoted, repeated)

    result = _cite(validator, cited, quoted)

    assert (result.state, result.errors, result.correction) == (DIVERGENTE, (ErrorType.T2,), None)
    # RN-405: the two provisions that match the quoted text come first.
    assert set(result.candidates[:2]) == set(repeated)
    assert len(result.candidates) <= validator.config.max_candidates


def test_rn406_5b_text_repeated_in_several_provisions_with_existing_cited_is_t5(
    validator: Validator,
) -> None:
    """RN-406 through step 5b: the cited provision exists and its text does not match, and the
    quoted text matches two provisions in force, so 5b does not correct and the outcome is 5d
    (T5, DIVERGENTE), with those provisions as candidates."""
    index, cited = validator.index, "CPC:art186"
    repeated = ("CC:art4.inc2", "CC:art1767.inc3")
    _assert_live(index, cited, *repeated)
    quoted = _quote(index, repeated[0])
    _assert_only_in(index, quoted, repeated)
    assert index.find_in(cited, normalize_quoted(quoted)) is None

    result = _cite(validator, cited, quoted)

    assert (result.state, result.errors, result.correction) == (DIVERGENTE, (ErrorType.T5,), None)
    assert set(result.candidates[:2]) == set(repeated)


def test_rn404_short_text_confirms_cited_but_never_searches(validator: Validator) -> None:
    """RN-404: "Um texto citado mais curto pode confirmar o próprio dispositivo citado (passo
    5a), mas NÃO DEVE ser usado para procurar outro dispositivo (passos 3b e 5b)." """
    index, source, other, missing = validator.index, "CC:art186", "CC:art1", "CC:art9999"
    _assert_live(index, source, other)
    _assert_missing(index, missing)
    quoted = _quote(index, source, words=validator.config.min_quoted_text_words - 1)
    normalized = normalize_quoted(quoted)
    assert count_words(normalized) < validator.config.min_quoted_text_words
    # One provision in force (RN-406): a search, if it happened, would have exactly one target.
    live = [i for i in index.find(normalized) if _live(index, i)]
    assert live == [source], "precondition: short quote is no longer unique in force"
    assert index.find_in(other, normalized) is None

    confirmed = _cite(validator, source, quoted)
    assert (confirmed.state, confirmed.errors) == (CitationState.CONFERIDA, ())
    assert confirmed.provision_id == source

    elsewhere = _cite(validator, other, quoted)  # 5d
    assert (elsewhere.state, elsewhere.errors) == (DIVERGENTE, (ErrorType.T5,))
    assert elsewhere.correction is None

    absent = _cite(validator, missing, quoted)  # 3d
    assert (absent.state, absent.errors) == (DIVERGENTE, (ErrorType.T2,))
    assert absent.correction is None


def test_rn402_3a_two_readings_short_text_of_correct_reading_is_t7(validator: Validator) -> None:
    """RN-402, "Hierarquia impossível com as duas leituras": "sem texto citado → T7, DIVERGENTE,
    com as duas leituras como candidatas; com texto citado que bate (RN-404, mesmo curto) só com
    a leitura no nível correto → como no passo 3a"."""
    index = validator.index
    minimum = validator.config.min_quoted_text_words

    def short_quote_of_clause_only() -> tuple[str, str]:
        for article in index.articles["CC"]:
            paragraph, clause = f"{article}.par2", f"{article}.inc2"
            if paragraph not in index.provisions or clause not in index.provisions:
                continue
            quoted = _quote(index, clause, words=minimum - 1)
            normalized = normalize_quoted(quoted)
            if (
                _live(index, paragraph)
                and _live(index, clause)
                and paragraph not in index.nonstandard_structure
                and clause not in index.nonstandard_structure
                and index.find_in(clause, normalized) is not None
                and index.find_in(paragraph, normalized) is None
            ):
                return article, quoted
        pytest.fail("precondition: no CC article with both paragraph 2 and clause II")

    article, quoted = short_quote_of_clause_only()
    paragraph, clause = f"{article}.par2", f"{article}.inc2"
    number = article.split(":art")[1]
    written = f"§ II do art. {number} do CC"

    (bare,) = validator.validate_text(f"Vale o {written}.")
    assert (bare.state, bare.errors, bare.correction) == (DIVERGENTE, (ErrorType.T7,), None)
    assert set(bare.candidates) == {paragraph, clause}

    (with_text,) = validator.validate_text(f"Segundo o {written}, “{quoted}”.")
    assert with_text.citation.quoted_text == quoted
    _assert_corrects(with_text, ErrorType.T7, clause)


def test_rn402_4_repealed_article_wins_over_matching_text(validator: Validator) -> None:
    """RN-402: "a primeira condição atendida decide o resultado"; step 4: "O dispositivo existe,
    mas está REVOGADO ou VETADO → T6, DIVERGENTE." The text of another provision is not
    searched."""
    index, cited, other = validator.index, "CC:art194", "CC:art186"
    assert index.provisions[cited].status.name == "REPEALED", f"precondition: {cited} status"
    _assert_live(index, other)
    quoted = _quote(index, other)
    _assert_only_in(index, quoted, [other])

    result = _cite(validator, cited, quoted)

    assert (result.state, result.errors, result.correction) == (DIVERGENTE, (ErrorType.T6,), None)
    assert result.provision_id == cited


def test_rn402_7_recent_amendment_warning(validator: Validator) -> None:
    """RN-402, 7: "uma citação CONFERIDA ou CORRIGIDA cujo dispositivo tem
    `data_ultima_alteracao` nos últimos `DIAS_ALTERACAO_RECENTE` dias recebe o aviso
    ALTERACAO_RECENTE." Counted from the base date (RN-401)."""
    index = validator.index
    assert index.base_date is not None
    recent = next(
        (
            id_
            for id_, d in index.provisions.items()
            if d.last_amended_on is not None
            and 0
            <= (index.base_date - d.last_amended_on).days
            <= validator.config.recent_amendment_days
            and _live(index, id_)
            and id_ not in index.nonstandard_structure
        ),
        None,
    )
    assert recent is not None, (
        "precondition: no provision in force was amended within DIAS_ALTERACAO_RECENTE"
    )

    result = _cite(validator, recent)

    assert (result.state, result.provision_id) == (CitationState.CONFERIDA, recent)
    assert result.warnings == (ValidationWarning.ALTERACAO_RECENTE,)


def test_rn402_nonstandard_structure_citation_in_real_base(validator: Validator) -> None:
    """RN-402, "Citação de estrutura fora do padrão": "se o dispositivo citado é um dos listados
    como de estrutura fora do padrão (RN-105) [...] o resultado é FORA_DA_BASE com aviso
    VERIFICACAO_INCOMPLETA, com ou sem texto citado." """
    index = validator.index
    reports = json.loads((BASE_DIR / "relatorio_ingestao.json").read_text(encoding="utf-8"))
    listed = [i for r in reports.values() for i in r.get("estrutura_fora_do_padrao", {})]
    assert listed, "precondition: the ingestion report lists no nonstandard structure"
    cited = listed[0]
    assert cited in index.provisions and cited in index.nonstandard_structure

    for quoted in (None, _quote(index, cited)):
        result = _cite(validator, cited, quoted)
        assert (result.state, result.errors) == (CitationState.FORA_DA_BASE, ())
        assert result.warnings == (ValidationWarning.VERIFICACAO_INCOMPLETA,)
        assert result.correction is None


def test_rn402_3c_text_only_from_repealed_statute(validator: Validator) -> None:
    """RN-402, 3c: "O texto citado bate só com dispositivo de diploma revogado → T4 + T6,
    DIVERGENTE"."""
    index, cited = validator.index, "CC:art9999"
    _assert_missing(index, cited)

    def only_in_cc_1916(id_: str) -> bool:
        text = index.provisions[id_].text
        normalized = normalize_quoted(text)
        return (
            not any(mark in text for mark in '"“”')
            and count_words(normalized) >= validator.config.min_quoted_text_words
            and index.find(normalized) == [id_]
            and index.blocks_with(normalized) == []
        )

    source = next(
        (i for i in index.provisions if i.startswith("CC_1916:") and only_in_cc_1916(i)), None
    )
    assert source is not None, "precondition: no text found only in one CC_1916 provision"
    assert index.statute_repealed(source)

    result = _cite(validator, cited, _quote(index, source))

    assert (result.state, result.errors) == (DIVERGENTE, (ErrorType.T4, ErrorType.T6))
    assert result.correction is None
    assert result.candidates[0] == source


def test_rn402_3b_5b_amendment_block_keeps_t3_t4_divergente(validator: Validator) -> None:
    """RN-402, "Bloqueio por bloco de alteração": "Nos passos 3b e 5b, se o texto citado também
    bater (RN-404) com um texto de outra norma reproduzido em dispositivo da base (RN-105), não
    há correção. O resultado é DIVERGENTE, com o tipo de erro que a correção teria (T3 ou T4), e
    os candidatos incluem o dispositivo achado e o dispositivo que reproduz o texto." """
    index, target, reproducer = validator.index, "CC:art274", "CPC:art1068"
    missing, existing = "CC:art9999", "CPC:art186"
    _assert_missing(index, missing)
    _assert_live(index, target, existing)
    _assert_correctable(index, target)  # isolates this block from the nonstandard-structure one
    quoted = _quote(index, target)
    normalized = normalize_quoted(quoted)
    assert count_words(normalized) >= validator.config.min_quoted_text_words
    assert index.find(normalized) == [target], "precondition: matches changed"
    assert [b.provision_id for b in index.blocks_with(normalized)] == [reproducer]

    for cited, error in ((missing, ErrorType.T3), (existing, ErrorType.T4)):  # 3b and 5b
        result = _cite(validator, cited, quoted)
        assert (result.state, result.errors, result.correction) == (DIVERGENTE, (error,), None)
        assert {target, reproducer} <= set(result.candidates)


def test_rn402_5c_text_of_a_repealed_statute_provision_does_not_correct_t5(
    validator: Validator,
) -> None:
    """RN-402, 5c: "a similaridade com o dispositivo citado é ≥ `LIMIAR_SIMILARIDADE_T5` e
    nenhum outro dispositivo bate → T5, CORRIGIDA". A provision of a repealed statute that
    matches the quoted text is another provision that matches, so the outcome is 5d."""
    index, cited, source = validator.index, "CC:art2", "CC_1916:art4"
    _assert_live(index, cited)
    _assert_correctable(index, cited)
    assert index.statute_repealed(source), f"precondition: {source} statute is not repealed"
    quoted = _quote(index, source)
    _assert_only_in(index, quoted, [source])
    normalized = normalize_quoted(quoted)
    assert index.find_in(cited, normalized) is None
    close = similarity(normalized, index.full_text(cited))
    assert close.ratio >= validator.config.t5_similarity_threshold, "precondition: not similar"
    official = index.full_text(cited)[close.start : close.end]
    assert index.in_one_text(cited, official), "precondition: 5c could not correct anyway"

    result = _cite(validator, cited, quoted)

    assert (result.state, result.errors, result.correction) == (DIVERGENTE, (ErrorType.T5,), None)
    assert result.provision_id == cited
    assert result.candidates[0] == source  # RN-405: the matching provision comes first


@pytest.mark.parametrize("source", [None, "CC:art186"], ids=["bare", "quote_of_another"])
def test_rn402_4_vetoed_provision_is_t6_like_repealed(
    validator: Validator, source: str | None
) -> None:
    """RN-402, 4: "O dispositivo existe, mas está REVOGADO ou VETADO → T6, DIVERGENTE." The text
    of another provision is not searched."""
    index = validator.index
    cited = next(
        (
            id_
            for id_, d in index.provisions.items()
            if id_.startswith("CC:art")
            and "." not in id_
            and d.status is ProvisionStatus.VETOED
            and id_ not in index.nonstandard_structure
        ),
        None,
    )
    assert cited is not None, "precondition: no vetoed CC article in the base"
    quoted = None
    if source is not None:
        _assert_live(index, source)
        _assert_correctable(index, source)
        quoted = _quote(index, source)
        _assert_only_in(index, quoted, [source])

    result = _cite(validator, cited, quoted)

    assert (result.state, result.errors, result.correction) == (DIVERGENTE, (ErrorType.T6,), None)
    assert result.provision_id == cited


@pytest.mark.parametrize(
    ("written", "state", "errors"),
    [
        # Step 2: a missing article of a repealed statute never reaches step 3b.
        ("art. 9999 do CPC/1973", DIVERGENTE, (ErrorType.T6,)),
        # Step 1d: a decree is read as an alias outside the dictionary (decision recorded in
        # docs/memoria/etapa-4.md), so the lookup is not consulted (made-up number).
        ("art. 1º do Decreto nº 999.999, de 2020", CitationState.FORA_DA_BASE, ()),
        # Step 1a: a law outside the base that the lookup confirms (made-up number).
        ("art. 1º da Lei nº 99.999, de 2020", CitationState.FORA_DA_BASE, ()),
    ],
    ids=["step_2", "step_1d", "step_1a"],
)
def test_rn402_earlier_steps_decide_before_a_matching_quote(
    validator: Validator, written: str, state: CitationState, errors: tuple[ErrorType, ...]
) -> None:
    """RN-402: "a primeira condição atendida decide o resultado". The quoted text would correct
    a citation that reached step 3b."""
    index, target = validator.index, "CC:art186"
    assert index.statutes["CPC_1973"].repealed, "precondition: CPC_1973 is not repealed"
    _assert_missing(index, "CPC_1973:art9999")
    _assert_live(index, target)
    _assert_correctable(index, target)
    quoted = _quote(index, target)
    _assert_only_in(index, quoted, [target])

    (result,) = validator.validate_text(f"Segundo o {written}, “{quoted}”.")

    assert result.citation.quoted_text == quoted
    assert (result.state, result.errors, result.correction) == (state, errors, None)
    assert result.warnings == ()  # not step 1c (VERIFICACAO_INCOMPLETA)


@pytest.mark.parametrize(
    ("written", "state", "errors"),
    [
        # Step 1b: the lookup says the law does not exist.
        ("art. 1º da Lei nº 99.999, de 2020", DIVERGENTE, (ErrorType.T1,)),
        # Step 1d: the decree is outside the dictionary, so the lookup's answer does not matter.
        ("art. 1º do Decreto nº 999.999, de 2020", CitationState.FORA_DA_BASE, ()),
    ],
    ids=["step_1b", "step_1d"],
)
def test_rn402_1_lookup_that_denies_the_law_decides_before_a_matching_quote(
    validator: Validator, written: str, state: CitationState, errors: tuple[ErrorType, ...]
) -> None:
    """RN-402, step 1, with a lookup that answers that the norm does not exist: the law is T1
    (1b) and the decree stays FORA_DA_BASE (1d), so the cases above went through 1a and 1d.
    Neither reaches step 3b with the quoted text (made-up numbers)."""
    denying = build_validator(validator.index, FakeLookup(False), validator.config)
    target = "CC:art186"
    _assert_live(denying.index, target)
    quoted = _quote(denying.index, target)
    _assert_only_in(denying.index, quoted, [target])

    (result,) = denying.validate_text(f"Segundo o {written}, “{quoted}”.")

    assert result.citation.quoted_text == quoted
    assert (result.state, result.errors, result.correction) == (state, errors, None)


# --- RN-403: each expanded citation is validated separately -----------------------------------


def _repealed_cc_articles(index: BaseIndex) -> list[int]:
    """Numbers of the repealed CC articles, read from the base. Only plain numbers of 10 or more,
    which are written without the ordinal sign or a letter suffix."""
    numbers = []
    for id_, provision in index.provisions.items():
        number = id_.removeprefix("CC:art")
        if number.isdigit() and int(number) >= 10 and provision.status is ProvisionStatus.REPEALED:
            numbers.append(int(number))
    assert numbers, "precondition: no repealed CC article in the base"
    return sorted(numbers)


def _outcomes(
    results: list[ValidationResult],
) -> list[tuple[CitationState, tuple[ErrorType, ...], str | None]]:
    assert all(r.correction is None for r in results)
    return [(r.state, r.errors, r.provision_id) for r in results]


def test_rn403_each_list_item_is_validated_separately(validator: Validator) -> None:
    """RN-403: "Cada citação expandida (RN-203) é validada separadamente." One list mixes an
    article in force, a missing one (made-up number) and a repealed one, and each gets its own
    result."""
    index = validator.index
    repealed = _repealed_cc_articles(index)[0]
    _assert_live(index, "CC:art186")
    _assert_missing(index, "CC:art9999")

    results = validator.validate_text(f"Ver os arts. 186, 9999 e {repealed} do CC.")

    assert _outcomes(results) == [
        (CONFERIDA, (), "CC:art186"),
        (DIVERGENTE, (ErrorType.T2,), None),  # 3d
        (DIVERGENTE, (ErrorType.T6,), f"CC:art{repealed}"),  # 4
    ]


def test_rn403_each_range_item_is_validated_separately(validator: Validator) -> None:
    """RN-403 with a range (RN-203): a repealed article between two in force is T6 alone, and
    its neighbours stay CONFERIDA."""
    index = validator.index
    assert validator.config.max_range >= 3, "precondition: a range of 3 would not expand"
    middle = next(
        (
            n
            for n in _repealed_cc_articles(index)
            if n - 1 >= 10
            and all(
                f"CC:art{m}" in index.provisions and _live(index, f"CC:art{m}")
                for m in (n - 1, n + 1)
            )
        ),
        None,
    )
    assert middle is not None, "precondition: no repealed CC article between two in force"

    results = validator.validate_text(f"Ver os arts. {middle - 1} a {middle + 1} do CC.")

    assert _outcomes(results) == [
        (CONFERIDA, (), f"CC:art{middle - 1}"),
        (DIVERGENTE, (ErrorType.T6,), f"CC:art{middle}"),
        (CONFERIDA, (), f"CC:art{middle + 1}"),
    ]


def test_rn203_rn403_range_above_maximum_validates_each_end_separately(
    validator: Validator,
) -> None:
    """RN-203: "Intervalos com até `MAX_INTERVALO` dispositivos também; acima disso, só as duas
    pontas são validadas." With one article more than the maximum, each end gets its own
    result (RN-403), and a repealed article between them is not validated."""
    index, maximum = validator.index, validator.config.max_range
    repealed = _repealed_cc_articles(index)
    end = next(
        (
            n
            for n in repealed
            if n - maximum >= 10
            and f"CC:art{n - maximum}" in index.provisions
            and _live(index, f"CC:art{n - maximum}")
            and any(n - maximum < m < n for m in repealed)
        ),
        None,
    )
    assert end is not None, "precondition: no range of the right length in the CC"
    start = end - maximum  # end - start + 1 == maximum + 1

    results = validator.validate_text(f"Ver os arts. {start} a {end} do CC.")

    assert _outcomes(results) == [
        (CONFERIDA, (), f"CC:art{start}"),
        (DIVERGENTE, (ErrorType.T6,), f"CC:art{end}"),
    ]


@pytest.mark.parametrize(("extra", "expanded"), [(0, True), (1, False)])
def test_rn203_rn403_validator_uses_its_own_max_range(
    validator: Validator, extra: int, expanded: bool
) -> None:
    """RN-203 with the validator's `MAX_INTERVALO` (section 12), not the default one: a range of
    exactly the maximum expands, and one more article leaves only the two ends."""
    maximum = 3  # small, and different from the default, so the default cannot pass
    assert maximum != load_config().max_range
    config = dataclasses.replace(validator.config, max_range=maximum)
    small = build_validator(validator.index, FakeLookup(True), config)
    start = 186
    articles = [f"CC:art{n}" for n in range(start, start + maximum + extra)]
    for id_ in articles:
        assert id_ in small.index.provisions, f"precondition: {id_} left the base"

    results = small.validate_text(f"Ver os arts. {start} a {start + maximum + extra - 1} do CC.")

    expected = articles if expanded else [articles[0], articles[-1]]
    assert [r.provision_id for r in results] == expected


# --- RN-404: the full text and the deepest provision ------------------------------------------
#
# The preconditions here do not go through `index.find`: it is the function that implements
# "the deepest provision" of RN-404, so a precondition built on it would blame the base for a
# regression of the code, or agree with it. They search the normalized texts by brute force.


@dataclasses.dataclass(frozen=True, slots=True)
class _ClauseCase:
    article: str
    clause: str
    quoted: str


def _containing(texts: dict[str, str], normalized: str) -> set[str]:
    return {id_ for id_, text in texts.items() if normalized in text}


@pytest.fixture(scope="module")
def clause_case(validator: Validator) -> _ClauseCase:
    """RN-404: the first CC clause in force, directly under an article, whose own text is a
    quote that, by brute force over the base, is in the full text of the clause and of its
    ancestors only, in the own text of the clause only, and in no amendment block."""
    index = validator.index
    full = {id_: normalize_official(index.full_text(id_)) for id_ in index.provisions}
    own = {id_: normalize_official(p.text) for id_, p in index.provisions.items()}
    blocks = [normalize_official(b.text) for b in index.blocks]
    minimum = load_config().min_quoted_text_words
    for id_ in index.provisions:
        article, _, segment = id_.partition(".")
        if not (id_.startswith("CC:art") and segment.startswith("inc") and "." not in segment):
            continue
        if any(mark in index.provisions[id_].text for mark in '"“”'):
            continue  # a quote mark inside would break the RN-206 attachment
        if not (_live(index, id_) and _citable(index, article) and _citable(index, id_)):
            continue
        if id_ in index.structure_ancestors:
            continue
        quoted = _quote(index, id_)
        normalized = normalize_quoted(quoted)
        if (
            count_words(normalized) >= minimum
            and _containing(full, normalized) == {id_, *index.ancestors(id_)}
            and _containing(own, normalized) == {id_}
            and not any(normalized in b for b in blocks)
        ):
            return _ClauseCase(article, id_, quoted)
    pytest.fail("precondition: no CC clause in force whose text is found only in it")


def _citable(index: BaseIndex, provision_id: str) -> bool:
    """Neither listed as nonstandard structure nor at the source position of one (RN-402 v1.7),
    so a citation of it is validated and not sent to FORA_DA_BASE."""
    return (
        provision_id not in index.nonstandard_structure
        and unordered_segments(provision_id) not in index.source_positions
    )


def _assert_clause_case(index: BaseIndex, case: _ClauseCase) -> None:
    """RN-404: the quote is part of the article's full text but not of the article's own text."""
    _assert_live(index, case.article, case.clause)
    assert index.provisions[case.clause].parent_id == case.article, "precondition: parent changed"
    normalized = normalize_quoted(case.quoted)
    assert normalized in normalize_official(index.full_text(case.article)), (
        "precondition: the article's full text no longer contains the quote"
    )
    assert normalized not in normalize_official(index.provisions[case.article].text), (
        "precondition: the article's own text now contains the quote"
    )


def test_rn404_rn406_3b_deepest_provision_counts_and_its_ancestor_does_not(
    validator: Validator, clause_case: _ClauseCase
) -> None:
    """RN-404: "Ao procurar outro dispositivo (passos 3b e 5b), conta só o dispositivo mais
    profundo cujo texto integral contém o texto citado; os ascendentes dele não contam como
    outro dispositivo para a RN-406." The parent article also contains the quote, and the
    correction to the clause still happens."""
    index, cited = validator.index, "CC:art9999"
    _assert_missing(index, cited)
    _assert_clause_case(index, clause_case)
    _assert_correctable(index, clause_case.clause)

    result = _cite(validator, cited, clause_case.quoted)

    _assert_corrects(result, ErrorType.T3, clause_case.clause)


def test_rn404_5a_full_text_of_the_cited_article_includes_its_descendants(
    validator: Validator, clause_case: _ClauseCase
) -> None:
    """RN-404: "O texto citado é comparado com o texto integral do dispositivo: o seu próprio
    texto seguido do texto dos seus descendentes, na ordem da base." A quote of a clause
    confirms a citation of its article (RN-402, 5a), and `dispositivo_trecho_id` points to the
    deepest descendant where the quote was found (RN section 4)."""
    index = validator.index
    _assert_clause_case(index, clause_case)

    result = _cite(validator, clause_case.article, clause_case.quoted)

    assert (result.state, result.errors, result.correction) == (CONFERIDA, (), None)
    assert result.provision_id == clause_case.article
    assert result.quoted_text_provision_id == clause_case.clause


def test_rn404_5b_deepest_provision_counts_across_statutes(
    validator: Validator, clause_case: _ClauseCase
) -> None:
    """RN-404: "Ao procurar outro dispositivo (passos 3b e 5b), conta só o dispositivo mais
    profundo cujo texto integral contém o texto citado". The cited article exists in another
    statute and does not contain the quote: T4 to the clause, not to its article too."""
    index, cited = validator.index, "CPC:art186"
    _assert_clause_case(index, clause_case)
    _assert_correctable(index, clause_case.clause)
    _assert_live(index, cited)
    assert index.provisions[cited].statute_id != index.provisions[clause_case.clause].statute_id
    assert _citable(index, cited), "precondition: nonstandard structure"
    assert normalize_quoted(clause_case.quoted) not in normalize_official(index.full_text(cited)), (
        "precondition: the cited article now contains the quote"
    )

    result = _cite(validator, cited, clause_case.quoted)

    _assert_corrects(result, ErrorType.T4, clause_case.clause)


# --- RN-405: candidates on the real base -------------------------------------------------------
#
# These tests take no side on what the RN leaves open (listed in the PR): whether the cap also
# cuts the candidates that RN-402 (step 1e, the amendment-block lock, the two readings) and
# RN-406 require; whether a quote too short for 3b and 5b enters the similarity band; the order
# of the neighbors; and whether provisions out of force or of a repealed statute may be
# candidates.

EVERY_CANDIDATE = 50  # above what any citation below can collect


def _capped(validator: Validator, cap: int, search: FakeSearch | None = None) -> Validator:
    config = dataclasses.replace(validator.config, max_candidates=cap)
    if search is None:
        return build_validator(validator.index, FakeLookup(True), config)
    return Validator(validator.index, FakeLookup(True), config, search=search)


def _around(index: BaseIndex, article: str) -> list[str]:
    """RN-405: "dois artigos antes e dois depois" an existing article, in base order, read from
    the statute's list of articles rather than from the candidate code."""
    articles = index.articles[article.split(":")[0]]
    assert article in articles, f"precondition: {article} left the base"
    at = articles.index(article)
    assert 2 <= at < len(articles) - 2, f"precondition: {article} is at the edge of its statute"
    return [*articles[at - 2 : at], *articles[at + 1 : at + 3]]


def _similar_in_base(index: BaseIndex, quoted: str, minimum: float) -> list[str]:
    """Every provision of the base, in force or not, whose own text reaches `minimum`
    similarity (section 12) with the quote, from highest to lowest: brute force over the whole
    base, independent of the candidate code."""
    scores = [(similarity(quoted, p.text).ratio, id_) for id_, p in index.provisions.items()]
    found = [(ratio, id_) for ratio, id_ in scores if ratio >= minimum]
    assert len({ratio for ratio, _ in found}) == len(found), "precondition: tied similarity"
    return [id_ for _, id_ in sorted(found, reverse=True)]


@pytest.mark.parametrize("cap", [1, 2, 3])
def test_rn405_the_cap_cuts_the_neighbors_and_never_reorders_them(
    validator: Validator, cap: int
) -> None:
    """RN-405: "Quando o resultado for DIVERGENTE, o sistema mostra até `MAX_CANDIDATOS`
    candidatos, nesta ordem de prioridade". RN-402, 3d: "T2, DIVERGENTE, com candidatos
    (RN-405)". A missing article (made-up suffix) with no quote has only its neighbors as
    candidates, and a smaller cap shows the start of the same list."""
    index, cited, before = validator.index, "CC:art186Z", "CC:art186"
    _assert_missing(index, cited)
    articles = index.articles["CC"]
    assert before in articles, f"precondition: {before} left the base"
    at = articles.index(before)
    around = set(articles[at - 1 : at + 3])  # two up to CC:art186, two after it
    assert len(around) == 4, "precondition: fewer than two articles on each side"
    text = f"Vale o {write_id(cited)}."

    (full,) = _capped(validator, EVERY_CANDIDATE).validate_text(text)
    (capped,) = _capped(validator, cap).validate_text(text)

    assert set(full.candidates) == around
    for result in (full, capped):
        assert (result.state, result.errors, result.correction) == (
            DIVERGENTE,
            (ErrorType.T2,),
            None,
        )
    assert capped.candidates == full.candidates[:cap]


def test_rn405_priority_is_similarity_then_claim_search_then_neighbors(
    validator: Validator,
) -> None:
    """RN-405: "nesta ordem de prioridade: maior similaridade com o texto citado; busca lexical
    e semântica da frase da afirmação no mesmo diploma; dispositivos vizinhos (dois artigos
    antes e dois depois)". The quote is a provision's text without its middle word, cited as an
    unrelated article (RN-402, 5d); a smaller cap shows the start of the same list."""
    index, cited, source = validator.index, "CC:art186", "CC:art918"
    threshold = validator.config.t5_similarity_threshold
    _assert_live(index, cited, source)
    words = _quote(index, source).split()
    quoted = " ".join(words[: len(words) // 2] + words[len(words) // 2 + 1 :])
    normalized = normalize_quoted(quoted)
    assert index.find(normalized) == [] and index.blocks_with(normalized) == [], (
        "precondition: the shortened quote is now found exactly"
    )
    assert similarity(quoted, index.full_text(cited)).ratio < threshold

    similar = _similar_in_base(index, quoted, threshold)
    assert source in similar and len(similar) > 1, "precondition: not two similar provisions"
    assert all(_live(index, i) for i in similar), "precondition: a similar one is not in force"
    order = list(index.provisions)
    assert similar != sorted(similar, key=order.index), "precondition: same as base order"
    around = _around(index, cited)
    taken = {cited, *similar, *around}
    # Later article first, so that the search's order is not the base's order.
    searched = [a for a in index.articles["CC"] if a not in taken and _live(index, a)][:2][::-1]
    other_statute = next(a for a in index.articles["CPC"] if _live(index, a))
    search = FakeSearch([searched[0], other_statute, searched[1]])
    text = f"Segundo o {write_id(cited)}, “{quoted}”."

    (full,) = _capped(validator, EVERY_CANDIDATE, search).validate_text(text)

    assert full.citation.quoted_text == quoted
    assert (full.state, full.errors, full.correction) == (DIVERGENTE, (ErrorType.T5,), None)
    assert len(full.candidates) < EVERY_CANDIDATE
    head = [*similar, *searched]
    assert list(full.candidates[: len(head)]) == head
    assert sorted(full.candidates[len(head) :]) == sorted(around)
    assert [statute for _, statute in search.requests] == ["CC"]
    for cap in (1, 2, 3):
        (capped,) = _capped(validator, cap, search).validate_text(text)
        assert capped.candidates == full.candidates[:cap]


@pytest.mark.parametrize("cap", [1, 3, EVERY_CANDIDATE])
def test_rn405_5d_search_never_offers_the_cited_provision_and_none_repeats(
    validator: Validator, cap: int
) -> None:
    """RN-405 and RN-402, 5d: the search and the neighbors offer alternatives to the cited
    provision. The search returns the cited provision and a neighbor, each twice; neither
    takes a place of the cap twice, and the cited one takes none. The quote is a provision's
    words in reverse order: long enough to search (RN-404), yet no provision of the base reaches
    the similarity threshold, so the similarity band is empty whatever it searches."""
    index, cited, source = validator.index, "CC:art186", "CC:art918"
    threshold = validator.config.t5_similarity_threshold
    _assert_live(index, cited, source)
    quoted = " ".join(reversed(_quote(index, source).split()))
    normalized = normalize_quoted(quoted)
    assert count_words(normalized) >= validator.config.min_quoted_text_words
    assert index.find(normalized) == [] and index.blocks_with(normalized) == []
    assert _similar_in_base(index, quoted, threshold) == [], "precondition: a similar provision"
    assert similarity(quoted, index.full_text(cited)).ratio < threshold
    around = _around(index, cited)
    farthest = around[-1]
    search = FakeSearch([cited, farthest, cited, farthest])

    result = _cite(_capped(validator, cap, search), cited, quoted)

    assert (result.state, result.errors, result.correction) == (DIVERGENTE, (ErrorType.T5,), None)
    assert result.candidates[0] == farthest
    assert cited not in result.candidates
    assert len(set(result.candidates)) == len(result.candidates) == min(cap, len(around))
    assert set(result.candidates) <= set(around)


def test_rn405_rn406_every_tied_provision_is_a_candidate_for_a_fragment(
    validator: Validator,
) -> None:
    """RN-406: "Se dois ou mais atenderem, o resultado é DIVERGENTE, com esses dispositivos como
    candidatos." The quote is only the last words of a provision, also found in another
    statute: both are candidates, ahead of the neighbors."""
    index, cited = validator.index, "CC:art9999"
    tied = ("CC:art497.inc2", "CPC:art890.inc4")
    _assert_missing(index, cited)
    _assert_live(index, *tied)
    quoted = " ".join(index.provisions[tied[0]].text.split()[-6:]).rstrip(".;:,")
    _assert_only_in(index, quoted, tied)

    result = _cite(validator, cited, quoted)

    assert (result.state, result.errors, result.correction) == (DIVERGENTE, (ErrorType.T2,), None)
    assert set(result.candidates[:2]) == set(tied)


# --- Surviving mutants of RN-402 ---

# Words that are in no law, for the invented part of a quoted text (RN-806).
_MADE_UP = ("xqzalfa", "xqzbeta", "xqzgama", "xqzdelta")


def _words(index: BaseIndex, provision_id: str) -> list[str]:
    return index.provisions[provision_id].text.rstrip(".;:,").split()


def _plain(words: list[str]) -> bool:
    """Words without punctuation or annotations: each one is one word for RN-404 and for T5."""
    return all(w.isalpha() for w in words)


def test_rn402_1e_t9_candidates_are_capped(validator: Validator) -> None:
    """RN-402, 1e: "→ T9, DIVERGENTE, com os diplomas possíveis como candidatos." RN-405: "o
    sistema mostra até `MAX_CANDIDATOS` candidatos"."""
    index, cap = validator.index, validator.config.max_candidates
    with_article = [d for d in index.statutes if f"{d}:art2" in index.provisions]
    assert len(with_article) > cap, "precondition: too few statutes with article 2"

    (result,) = validator.validate_text("Vale o art. 2º.")

    assert (result.state, result.errors) == (DIVERGENTE, (ErrorType.T9,))
    assert len(result.candidates) == cap
    assert {c.split(":")[0] for c in result.candidates} <= set(with_article)


def test_rn402_both_readings_text_matching_both_is_t7_divergente(validator: Validator) -> None:
    """RN-402, "Hierarquia impossível com as duas leituras": the correction needs a quoted text
    that matches "só com a leitura no nível correto"; "nos demais casos → T7, DIVERGENTE, com as
    duas leituras como candidatas"."""
    index = validator.index

    def shared_run() -> tuple[str, int, str]:
        for article in index.articles["CF"]:
            if not article.split(":art")[1].isdigit():  # written below without a suffix
                continue
            for number in range(1, 6):
                paragraph, clause = f"{article}.par{number}", f"{article}.inc{number}"
                if not all(
                    i in index.provisions
                    and _live(index, i)
                    and i not in index.nonstandard_structure
                    for i in (paragraph, clause)
                ):
                    continue
                first, second = _words(index, paragraph), _words(index, clause)
                minimum = validator.config.min_quoted_text_words
                for start in range(len(first) - minimum + 1):
                    run = first[start : start + minimum]
                    if (
                        _plain(run)
                        and "arts" not in run
                        and f" {' '.join(run)} " in f" {' '.join(second)} "
                    ):
                        return article, number, " ".join(run)
        pytest.fail("precondition: no paragraph and clause of one number share a run of words")

    article, number, quoted = shared_run()
    paragraph, clause = f"{article}.par{number}", f"{article}.inc{number}"
    roman = ("I", "II", "III", "IV", "V")[number - 1]
    written = f"§ {roman} do art. {article.split(':art')[1]} da CF"

    (result,) = validator.validate_text(f"Segundo o {written}, “{quoted}”.")

    assert result.citation.quoted_text == quoted
    assert (result.state, result.errors, result.correction) == (DIVERGENTE, (ErrorType.T7,), None)
    assert set(result.candidates) == {paragraph, clause}


def test_rn402_3c_candidates_are_capped(validator: Validator) -> None:
    """RN-402, 3c: T4 + T6, DIVERGENTE. RN-405: "Quando o resultado for DIVERGENTE, o sistema
    mostra até `MAX_CANDIDATOS` candidatos"."""
    index, cited, cap = validator.index, "CC:art9999", validator.config.max_candidates
    _assert_missing(index, cited)
    minimum = validator.config.min_quoted_text_words

    def repeated_only_in_repealed() -> str:
        for id_, provision in index.provisions.items():
            text = normalize_quoted(provision.text)
            if (
                index.statute_repealed(id_)
                and count_words(text) >= minimum
                and not any(mark in provision.text for mark in '"“”')
            ):
                found = index.find(text)
                if len(found) > cap and all(index.statute_repealed(i) for i in found):
                    return id_
        pytest.fail("precondition: no text repeated only in repealed statutes")

    repeated = repeated_only_in_repealed()

    result = _cite(validator, cited, _quote(index, repeated))

    assert (result.state, result.errors) == (DIVERGENTE, (ErrorType.T4, ErrorType.T6))
    assert len(result.candidates) == cap
    assert all(index.statute_repealed(i) for i in result.candidates)


def test_rn402_5b_text_also_in_a_repealed_statute_still_corrects(validator: Validator) -> None:
    """RN-402, 5b: "O texto citado bate com exatamente um outro dispositivo vigente [...] →
    CORRIGIDA". A provision of a repealed statute with the same text is not in force, so it does
    not count (RN-406)."""
    index, cited = validator.index, "CC:art186"
    _assert_live(index, cited)
    by_text: dict[str, list[str]] = {}
    for id_, provision in index.provisions.items():
        by_text.setdefault(normalize_quoted(provision.text), []).append(id_)
    minimum = validator.config.min_quoted_text_words

    def one_live_and_a_repealed_one() -> tuple[str, list[str]]:
        for text, ids in by_text.items():
            live = [i for i in ids if _live(index, i)]
            if (
                len(live) == 1
                and len(ids) > 1
                and live[0].startswith("CC:")
                and live[0] != cited
                and count_words(text) >= minimum
                and all(index.statute_repealed(i) for i in ids if i != live[0])
                and live[0] not in index.nonstandard_structure
                and live[0] not in index.structure_ancestors
                and sorted(index.find(text)) == sorted(ids)
                and not index.blocks_with(text)
                and not any(mark in index.provisions[live[0]].text for mark in '"“”')
            ):
                return live[0], ids
        pytest.fail("precondition: no CC text repeated only in a repealed statute")

    target, _ = one_live_and_a_repealed_one()

    _assert_corrects(_cite(validator, cited, _quote(index, target)), ErrorType.T3, target)


def test_rn402_5c_similarity_equal_to_the_threshold_corrects(validator: Validator) -> None:
    """RN-402, 5c: "a similaridade com o dispositivo citado é ≥ `LIMIAR_SIMILARIDADE_T5`".
    Section 12: similarity is M ÷ max(words of the quoted text, words of the excerpt)."""
    index, threshold = validator.index, validator.config.t5_similarity_threshold
    total = 10
    kept = round(threshold * total)
    assert kept / total == threshold, "precondition: the threshold is not a tenth"
    assert total - kept <= len(_MADE_UP)
    cited = next(
        (
            id_
            for id_ in index.provisions
            if id_.startswith("CC:")
            and _live(index, id_)
            and not index.children.get(id_)
            and id_ not in index.nonstandard_structure
            and len(_words(index, id_)) >= total
            and _plain(_words(index, id_)[:total])
        ),
        None,
    )
    assert cited is not None, "precondition: no CC provision long enough"
    official = " ".join(_words(index, cited)[:kept])
    quoted = " ".join([official, *_MADE_UP[: total - kept]])

    result = _cite(validator, cited, quoted)

    assert (result.state, result.provision_id) == (CitationState.CORRIGIDA, cited)
    assert ErrorType.T5 in result.errors
    assert result.correction is not None
    assert result.correction.new == official


def test_rn402_5c_altered_text_of_a_descendant_of_the_cited_article_corrects(
    validator: Validator,
) -> None:
    """RN-404: "O texto citado é comparado com o texto integral do dispositivo: o seu próprio
    texto seguido do texto dos seus descendentes". So RN-402, 5c, corrects an altered quote of a
    clause cited only by its article."""
    index, size = validator.index, 12

    def long_clause() -> tuple[str, str]:
        for article in index.articles["CC"]:
            for child in index.children.get(article, []):
                if (
                    ".inc" in child
                    and _live(index, child)
                    and article not in index.nonstandard_structure
                    and article not in index.structure_ancestors
                    and len(_words(index, child)) >= size
                    and _plain(_words(index, child)[:size])
                ):
                    return article, child
        pytest.fail("precondition: no CC clause long enough")

    article, clause = long_clause()
    words = _words(index, clause)[:size]
    quoted = " ".join([*words[:5], _MADE_UP[0], *words[6:]])
    assert index.find(normalize_quoted(quoted)) == []

    result = _cite(validator, article, quoted)

    assert (result.state, result.errors[0]) == (CitationState.CORRIGIDA, ErrorType.T5)
    assert result.provision_id == article
    assert result.correction is not None
    assert result.correction.new == " ".join(words)


def test_rn402_5d_provisions_matching_the_quoted_text_across_descendants_are_candidates(
    validator: Validator,
) -> None:
    """RN-406: "Se dois ou mais atenderem, o resultado é DIVERGENTE, com esses dispositivos como
    candidatos." The quoted text matches two articles only on their full text (RN-404): end of
    the caput and start of the first child."""
    index, cited = validator.index, "CC:art186"
    _assert_live(index, cited)

    def across_caput_and_child() -> tuple[str, list[str]]:
        for article in index.articles["CC"]:
            children = index.children.get(article, [])
            if not children:
                continue
            quoted = " ".join(
                index.provisions[article].text.split()[-3:] + _words(index, children[0])[:4]
            )
            normalized = normalize_quoted(quoted)
            found = index.find(normalized)
            if (
                len(found) == 2
                and all(_live(index, i) and "." not in i for i in found)
                and not set(found) & set(index.similar(normalized, 0.6))
                and not any(mark in quoted for mark in '"“”()')
            ):
                return quoted, found
        pytest.fail("precondition: no quote across caput and child shared by two articles")

    quoted, found = across_caput_and_child()
    assert cited not in found

    result = _cite(validator, cited, quoted)

    assert (result.state, result.errors, result.correction) == (DIVERGENTE, (ErrorType.T5,), None)
    assert list(result.candidates[:2]) == found


def test_rn402_5a_quoted_text_starting_inside_a_word_is_not_conferida(
    validator: Validator,
) -> None:
    """RN-404: the quoted text matches when it "é um trecho contínuo do texto oficial", in whole
    words (RN-404 counts words): the end of a word is not that word."""
    index, size = validator.index, 10
    cited = next(
        (
            id_
            for id_ in index.provisions
            if id_.startswith("CC:")
            and _live(index, id_)
            and len(_words(index, id_)) >= size
            and _plain(_words(index, id_)[:size])
            and len(_words(index, id_)[0]) >= 5
            and _words(index, id_)[0][2:].lower()
            not in normalize_official(index.full_text(id_)).split()
        ),
        None,
    )
    assert cited is not None, "precondition: no CC provision with a long first word"
    words = _words(index, cited)[:size]
    quoted = " ".join([words[0][2:], *words[1:]])
    assert normalize_quoted(quoted) in normalize_official(index.full_text(cited))

    result = _cite(validator, cited, quoted)

    assert result.state is not CONFERIDA


def test_rn402_7_divergente_gets_no_recent_amendment_warning(validator: Validator) -> None:
    """RN-402, 7: "uma citação CONFERIDA ou CORRIGIDA [...] recebe o aviso ALTERACAO_RECENTE." A
    DIVERGENTE of a recently amended provision (5d) does not."""
    index, days = validator.index, validator.config.recent_amendment_days
    assert index.base_date is not None
    base_date = index.base_date
    cited = next(
        (
            id_
            for id_, d in index.provisions.items()
            if d.last_amended_on is not None
            and (base_date - d.last_amended_on).days < days
            and _live(index, id_)
            and id_ not in index.nonstandard_structure
        ),
        None,
    )
    assert cited is not None, "precondition: no recently amended provision"

    result = _cite(validator, cited, " ".join(_MADE_UP))

    assert (result.state, result.provision_id) == (DIVERGENTE, cited)
    assert result.warnings == ()
