"""RN-401 to RN-407 and RN-501 to RN-506: the validator on a synthetic base.

The fake base uses made-up sentences, no law text (RN-806); the IDs only have the RN-303 form.
"""

import logging
from dataclasses import dataclass, field, replace
from datetime import date

import pytest

from ipsis.citations.normalization import NormalizedCitation
from ipsis.citations.statutes import WrittenNorm
from ipsis.config import Config
from ipsis.domain import (
    AmendmentBlock,
    Citation,
    CitationState,
    CitationType,
    ErrorType,
    ExtractionMethod,
    Provision,
    ProvisionLevel,
    ProvisionStatus,
    Statute,
    StatuteType,
    ValidationWarning,
)
from ipsis.validator import validation
from ipsis.validator.explanations import LIMIT, templates
from ipsis.validator.index import BaseIndex
from ipsis.validator.validation import Validator
from tests.conftest import FakeLookup

C = CitationState
T = ErrorType
IN_FORCE, REV = ProvisionStatus.IN_FORCE, ProvisionStatus.REPEALED
BASE = date(2026, 12, 1)

# Synthetic sentences (ten words or more), distinct from each other.
F_ART1 = "o gato azul pula o muro alto e corre pelo quintal da casa velha"
F_ART1_INC1 = "a raposa vermelha dorme sob a figueira grande perto do riacho frio"
F_ART1_INC2 = "o cavalo branco bebe agua no cocho de pedra junto ao celeiro antigo"
F_ART2 = "a coruja parda observa a lua cheia do alto do campanario da igreja"
F_ART2_PAR1 = "o lobo cinzento atravessa a floresta escura em busca de abrigo seguro"
F_ART3 = "o peixe dourado nada em circulos no aquario redondo da sala de estar"
F_ART4 = "a tartaruga lenta caminha pela areia morna da praia deserta ao entardecer"
F_REPEATED = "a abelha operaria visita as flores amarelas do jardim florido toda manha"
F_BLOCK = "o pato marrom nada no lago tranquilo do parque municipal durante a tarde"
F_INC_NINE = "o urso pardo pesca salmao no rio gelado da montanha alta"
F_PAR_NINE = "a foca cinza descansa na pedra lisa do litoral frio do sul"
F_OTHER = "a girafa alta come folhas verdes da copa da arvore mais alta da savana"


def _prov(
    id_: str,
    parent: str | None,
    order: int,
    text: str,
    level: ProvisionLevel,
    status: ProvisionStatus = IN_FORCE,
    **kw: object,
) -> Provision:
    return Provision(
        id_,
        id_.split(":")[0],
        parent,
        order,
        "r",
        text,
        status,
        level=level,
        **kw,  # type: ignore[arg-type]
    )


A, P, INC = ProvisionLevel.ARTICLE, ProvisionLevel.PARAGRAPH, ProvisionLevel.CLAUSE


def _statute(id_: str, repealed: bool = False) -> Statute:
    return Statute(id_, id_, StatuteType.LAW, 1, BASE, "urn", repealed, "f", "u", BASE)


@dataclass
class FakeRepo:
    statutes: list[Statute]
    provisions: list[Provision]
    blocks: list[AmendmentBlock] = field(default_factory=list)
    structure: dict[str, str] = field(default_factory=dict)

    def list_statutes(self) -> list[Statute]:
        return self.statutes

    def get_statute(self, statute_id: str) -> Statute | None:
        return next((d for d in self.statutes if d.id == statute_id), None)

    def get_provision(self, provision_id: str) -> Provision | None:
        return next((d for d in self.provisions if d.id == provision_id), None)

    def children(self, provision_id: str) -> list[Provision]:
        return [d for d in self.provisions if d.parent_id == provision_id]

    def list_provisions(self, statute_id: str) -> list[Provision]:
        return [d for d in self.provisions if d.statute_id == statute_id]

    def base_date(self) -> date | None:
        return BASE

    def amendment_blocks(self) -> list[AmendmentBlock]:
        return self.blocks

    def nonstandard_structure(self) -> dict[str, str]:
        return self.structure


def _repo() -> FakeRepo:
    cc = [
        _prov("CC:art1", None, 1, F_ART1, A),
        _prov("CC:art1.inc1", "CC:art1", 2, F_ART1_INC1, INC),
        _prov("CC:art1.inc2", "CC:art1", 3, F_ART1_INC2, INC),
        _prov("CC:art2", None, 4, F_ART2, A, amended_by="Lei nº 1/2000"),
        _prov("CC:art2.par1", "CC:art2", 5, F_ART2_PAR1, P),
        _prov("CC:art3", None, 6, F_ART3 + " " + F_REPEATED, A),
        _prov(
            "CC:art4",
            None,
            7,
            "(Revogado)",
            A,
            REV,
            repealed_by="Lei nº 2/2010",
        ),
        _prov("CC:art4.inc1", "CC:art4", 8, F_ART4, INC),
        _prov("CC:art5", None, 9, F_REPEATED, A),
        _prov("CC:art6", None, 10, F_BLOCK, A),
        _prov(
            "CC:art7",
            None,
            11,
            "texto sem relacao",
            A,
            last_amended_on=date(2026, 6, 1),
        ),
        _prov("CC:art8", None, 12, "outro texto qualquer", A),
        _prov("CC:art8.parunico", "CC:art8", 13, "paragrafo unico sintetico", P),
        _prov("CC:art8.inc1", "CC:art8", 14, "inciso primeiro sintetico", INC),
        _prov("CC:art9", None, 15, "artigo nove sintetico", A),
        _prov("CC:art9.inc2", "CC:art9", 16, F_INC_NINE, INC),
        _prov("CC:art9.par2", "CC:art9", 17, F_PAR_NINE, P),
    ]
    cpc = [
        _prov("CPC:art1", None, 1, F_OTHER, A),
        _prov("CPC:art2", None, 2, "a lebre veloz corre", A),
    ]
    old = [_prov("CC_1916:art9", None, 1, F_ART4 + " antigo", A, REV)]
    blocks = [AmendmentBlock("CPC", "CPC:art2", "b1", F_BLOCK)]
    return FakeRepo(
        [_statute("CC"), _statute("CPC"), _statute("CC_1916", repealed=True)],
        cc + cpc + old,
        blocks,
    )


@pytest.fixture(scope="module")
def index() -> BaseIndex:
    return BaseIndex(_repo())


def _validator(index: BaseIndex, lookup: bool | None = True, **cfg: object) -> Validator:
    return Validator(index, FakeLookup(lookup), Config(**cfg))  # type: ignore[arg-type]


def _cit(
    statute_id: str | None,
    path: str | None,
    quoted_text: str | None = None,
    **kw: object,
) -> NormalizedCitation:
    specific = (
        path
        or kw.get("invalid_roman")
        or kw.get("unreadable_provision")
        or kw.get("chained_suffix")
    )
    type_ = CitationType.SPECIFIC if specific else CitationType.GENERIC
    c = Citation(0, 10, "art. X do Y", type_, "Y", "art. X", quoted_text, ExtractionMethod.RULE)
    return NormalizedCitation(c, statute_id=statute_id, path=path, **kw)  # type: ignore[arg-type]


def _r(index: BaseIndex, n: NormalizedCitation, **kw: object):  # type: ignore[no-untyped-def]
    return _validator(index, **kw).validate(n)


def _five(sentence: str) -> str:
    return " ".join(sentence.split()[:5])


# --- Generic reference and step 1 ---------------------------------------------------------------


def test_rn207_generic_is_not_validated(index: BaseIndex) -> None:
    assert _r(index, _cit("CC", None)).state is C.REFERENCIA_GENERICA


@pytest.mark.parametrize(
    ("response", "state", "errors", "warnings"),
    [
        (True, C.FORA_DA_BASE, (), ()),  # 1a
        (False, C.DIVERGENTE, (T.T1,), ()),  # 1b
        (None, C.FORA_DA_BASE, (), (ValidationWarning.VERIFICACAO_INCOMPLETA,)),  # 1c
    ],
)
def test_rn402_1abc_norm_by_number_queries_lexml(
    index: BaseIndex,
    response: bool | None,
    state: CitationState,
    errors: tuple[ErrorType, ...],
    warnings: tuple[ValidationWarning, ...],
) -> None:
    n = _cit(None, "art1", norm=WrittenNorm(StatuteType.LAW, 14713, 2023))
    r = _r(index, n, lookup=response)
    assert (r.state, r.errors, r.warnings) == (state, errors, warnings)
    assert r.correction is None


def test_rn402_1d_alias_outside_the_dictionary(index: BaseIndex) -> None:
    r = _r(index, _cit(None, "art1", unknown_alias=True))
    assert (r.state, r.errors) == (C.FORA_DA_BASE, ())


def test_rn402_1e_without_statute_is_t9_with_the_possible_statutes(index: BaseIndex) -> None:
    r = _r(index, _cit(None, "art1"))
    assert (r.state, r.errors) == (C.DIVERGENTE, (T.T9,))
    assert r.candidates == ("CC:art1", "CPC:art1")  # RN-101 order
    n = _cit(
        None,
        "art2",
        norm=WrittenNorm(StatuteType.LAW, 1, None),
        possible_statutes=("CPC",),
    )
    r = _r(index, n)
    assert (r.state, r.errors, r.candidates) == (C.DIVERGENTE, (T.T9,), ("CPC:art2",))


# --- Step 2 and statute not ingested ------------------------------------------------------------


def test_rn402_2_repealed_statute(index: BaseIndex) -> None:
    for d in ("CC_1916", "CPC_1973"):
        r = _r(index, _cit(d, "art9"))
        assert (r.state, r.errors) == (C.DIVERGENTE, (T.T6,)), d


def test_rn402_resolved_and_not_ingested_statute_is_fora_da_base(index: BaseIndex) -> None:
    r = _r(index, _cit("CDC", "art1"))
    assert (r.state, r.errors, r.warnings) == (
        C.FORA_DA_BASE,
        (),
        (ValidationWarning.VERIFICACAO_INCOMPLETA,),
    )


# --- Step 3 ---------------------------------------------------------------------------------


def test_rn402_3a_impossible_hierarchy_corrects_t7(index: BaseIndex) -> None:
    n = _cit("CC", "art2.inc1", impossible_hierarchy=True, alternative_path="art2.par1")
    r = _r(index, n)
    assert (r.state, r.errors, r.provision_id) == (C.CORRIGIDA, (T.T7,), "CC:art2.par1")
    assert r.correction is not None
    assert (r.correction.reason, r.correction.provision_id) == (T.T7, "CC:art2.par1")
    assert r.correction.new == "§ 1º do art. 2º do CC"
    assert r.correction.original == n.citation.span  # RN-502


def test_rn402_3a_quoted_text_must_match_the_correct_reading(index: BaseIndex) -> None:
    short = _five(F_ART2_PAR1)
    n = _cit("CC", "art2.inc1", short, impossible_hierarchy=True, alternative_path="art2.par1")
    assert _r(index, n).state is C.CORRIGIDA  # a short text is enough to confirm
    n = replace(n, citation=replace(n.citation, quoted_text=F_OTHER))
    r = _r(index, n)  # does not match the alternative: goes on to 3b (text of CPC:art1)
    assert (r.state, r.errors, r.provision_id) == (C.CORRIGIDA, (T.T4,), "CPC:art1")


def test_rn402_3a_repealed_correct_reading_is_divergente(index: BaseIndex) -> None:
    n = _cit("CC", "art4.par1", impossible_hierarchy=True, alternative_path="art4.inc1")
    r = _r(index, n)
    assert (r.state, r.errors, r.candidates) == (C.DIVERGENTE, (T.T7, T.T6), ("CC:art4.inc1",))


def test_rn402_3a_paragraph_i_with_sole_paragraph_is_not_unique(index: BaseIndex) -> None:
    n = _cit("CC", "art8.par1", impossible_hierarchy=True, alternative_path="art8.inc1")
    r = _r(index, n)
    assert (r.state, r.errors) == (C.DIVERGENTE, (T.T2,))


def test_rn402_3b_text_of_another_article_corrects_t3(index: BaseIndex) -> None:
    r = _r(index, _cit("CC", "art99", F_ART1_INC2))
    assert (r.state, r.errors, r.provision_id) == (C.CORRIGIDA, (T.T3,), "CC:art1.inc2")
    assert r.correction is not None and r.correction.new == "inciso II do art. 1º do CC"
    assert "identificado pelo texto citado" in r.explanation  # RN-506


def test_rn402_3b_text_of_another_statute_corrects_t4(index: BaseIndex) -> None:
    r = _r(index, _cit("CC", "art99", F_OTHER))
    assert (r.state, r.errors, r.provision_id) == (C.CORRIGIDA, (T.T4,), "CPC:art1")
    assert "identificado pelo texto citado" in r.explanation  # RN-506


def test_rn402_3b_deepest_counts_and_ancestor_does_not(index: BaseIndex) -> None:
    # The clause span is also in the article's full text: the clause wins.
    r = _r(index, _cit("CC", "art99", F_ART1_INC1))
    assert r.provision_id == "CC:art1.inc1"


def test_rn402_3c_text_only_in_repealed_statute(index: BaseIndex) -> None:
    r = _r(index, _cit("CC", "art99", F_ART4 + " antigo"))
    assert (r.state, r.errors) == (C.DIVERGENTE, (T.T4, T.T6))
    assert r.candidates == ("CC_1916:art9",)


def test_rn402_3d_without_text_is_t2_with_neighbors(index: BaseIndex) -> None:
    r = _r(index, _cit("CC", "art99"))
    assert (r.state, r.errors, r.correction) == (C.DIVERGENTE, (T.T2,), None)
    assert r.candidates == ("CC:art9", "CC:art8")  # RN-405: neighbors, nearest first


def test_rn404_span_matches_only_whole_words(index: BaseIndex) -> None:
    """ "aqua" does not match inside "aquario": without this, 3b would correct to art. 3º."""
    cut = F_ART3[: F_ART3.index("aquario") + len("aqua")]
    r = _r(index, _cit("CC", "art99", cut))
    assert (r.state, r.errors, r.correction) == (C.DIVERGENTE, (T.T2,), None)
    assert _r(index, _cit("CC", "art3", cut)).state is not C.CONFERIDA


def test_rn402_3a_quoted_text_empty_after_normalizing_does_not_confirm(
    index: BaseIndex,
) -> None:
    n = _cit("CC", "art2.inc1", "§ 1º.", impossible_hierarchy=True, alternative_path="art2.par1")
    assert _r(index, n).state is C.DIVERGENTE


def test_rn402_3c_only_applies_to_repealed_statute(index: BaseIndex) -> None:
    # F_ART4 is in CC:art4.inc1: its statute is in force, but it is not in force on its own line.
    r = _r(index, _cit("CC", "art99", F_ART4))
    assert (r.state, r.errors) == (C.DIVERGENTE, (T.T2,))


def test_rn404_short_text_does_not_look_for_another_provision(index: BaseIndex) -> None:
    r = _r(index, _cit("CC", "art99", _five(F_OTHER)), min_quoted_text_words=6)
    assert (r.state, r.errors) == (C.DIVERGENTE, (T.T2,))
    r = _r(index, _cit("CC", "art99", _five(F_OTHER)), min_quoted_text_words=5)
    assert r.state is C.CORRIGIDA


def test_rn406_text_in_two_provisions_does_not_correct(index: BaseIndex) -> None:
    r = _r(index, _cit("CC", "art99", F_REPEATED))
    assert (r.state, r.errors) == (C.DIVERGENTE, (T.T2,))
    assert r.candidates[:2] == ("CC:art3", "CC:art5")


def test_rn402_block_by_amendment_block(index: BaseIndex) -> None:
    r = _r(index, _cit("CC", "art99", F_BLOCK))
    assert (r.state, r.errors, r.correction) == (C.DIVERGENTE, (T.T3,), None)
    assert r.candidates == ("CC:art6", "CPC:art2")
    r = _r(index, _cit("CC", "art1", F_BLOCK))  # step 5b
    assert (r.state, r.errors, r.correction) == (C.DIVERGENTE, (T.T3,), None)


def test_rn402_provision_without_canonical_id_fora_da_base(index: BaseIndex) -> None:
    """RN-402 v1.6: a chained suffix (RN-302) becomes FORA_DA_BASE with VERIFICACAO_INCOMPLETA,
    even with quoted text that exists in the base (never CONFERIDA nor CORRIGIDA)."""
    for text in (None, F_ART3):
        r = _r(index, _cit("CC", None, text, chained_suffix=True))
        assert (r.state, r.errors, r.warnings, r.correction) == (
            C.FORA_DA_BASE,
            (),
            (ValidationWarning.VERIFICACAO_INCOMPLETA,),
            None,
        )
        assert r.provision_id is None and r.explanation
    # Step 2 comes first: a repealed statute is still T6.
    r = _r(index, _cit("CC_1916", None, chained_suffix=True))
    assert (r.state, r.errors) == (C.DIVERGENTE, (T.T6,))


def test_rn402_block_by_nonstandard_structure() -> None:
    """RN-402 v1.6: the match is a nonstandard structure (RN-105): no correction."""
    index = BaseIndex(replace(_repo(), structure={"CC:art3": "CC:art2.alia"}))
    r = _r(index, _cit("CC", "art99", F_ART3))  # step 3b
    assert (r.state, r.errors, r.correction) == (C.DIVERGENTE, (T.T3,), None)
    assert r.candidates == ("CC:art3",)
    r = _r(index, _cit("CC", "art1", F_ART3))  # step 5b
    assert (r.state, r.errors, r.correction) == (C.DIVERGENTE, (T.T3,), None)
    assert r.candidates == ("CC:art3",)
    r = _r(index, _cit("CPC", "art1", F_ART3))  # T4
    assert (r.state, r.errors, r.correction) == (C.DIVERGENTE, (T.T4,), None)
    # Without the list, the same case corrects (control).
    r = _r(BaseIndex(_repo()), _cit("CC", "art99", F_ART3))
    assert r.state is C.CORRIGIDA


def test_rn402_v17_block_of_the_ancestor_of_a_listed_provision() -> None:
    index = BaseIndex(replace(_repo(), structure={"CC:art1.inc1": "CC:art1.alia.inc1"}))
    cited = F_ART1 + " " + F_ART1_INC1  # the match is art. 1º, parent of the listed one
    for path in ("art99", "art2"):  # steps 3b and 5b
        r = _r(index, _cit("CC", path, cited))
        assert (r.state, r.errors, r.correction) == (C.DIVERGENTE, (T.T3,), None), path
        assert r.candidates == ("CC:art1",)
    r = _r(BaseIndex(_repo()), _cit("CC", "art99", cited))  # control
    assert r.state is C.CORRIGIDA


def test_rn402_v17_citation_of_nonstandard_structure_fora_da_base() -> None:
    index = BaseIndex(replace(_repo(), structure={"CC:art1.inc1": "CC:art1.alia.inc1"}))
    for path, text in (
        ("art1.inc1", None),  # the listed one
        ("art1.inc1", F_ART1_INC1),
        ("art1.alia.inc1", None),  # the position in the source
        ("art1.alia.inc1", F_ART3),
    ):
        r = _r(index, _cit("CC", path, text))
        assert (r.state, r.errors, r.warnings, r.correction) == (
            C.FORA_DA_BASE,
            (),
            (ValidationWarning.VERIFICACAO_INCOMPLETA,),
            None,
        ), path
    assert _r(index, _cit("CC", "art1.inc2")).state is C.CONFERIDA  # unlisted neighbor


def test_rn402_v17_step_3a_does_not_correct_to_listed() -> None:
    index = BaseIndex(replace(_repo(), structure={"CC:art1.inc2": "CC:art1.alia.inc2"}))
    n = _cit("CC", "art1.par2", impossible_hierarchy=True, alternative_path="art1.inc2")
    r = _r(index, n)
    assert (r.state, r.errors, r.correction) == (C.DIVERGENTE, (T.T7,), None)
    assert r.candidates == ("CC:art1.inc2",)
    assert _r(BaseIndex(_repo()), n).state is C.CORRIGIDA  # control


def test_rn402_v17_two_readings_does_not_correct_to_listed() -> None:
    """Impossible hierarchy with both readings in the base and text of the listed reading."""
    index = BaseIndex(replace(_repo(), structure={"CC:art9.inc2": "CC:art9.alia.inc2"}))
    r = _r(index, _two(F_INC_NINE))
    assert (r.state, r.errors, r.correction) == (C.DIVERGENTE, (T.T7,), None)
    assert r.candidates == ("CC:art9.inc2",)
    assert (
        "não existe" not in r.explanation
    )  # the written one exists (RN-608: faithful explanation)
    assert _r(BaseIndex(_repo()), _two(F_INC_NINE)).state is C.CORRIGIDA  # control


def test_rn304_invalid_roman_is_t2(index: BaseIndex) -> None:
    r = _r(index, _cit("CC", None, invalid_roman=True))
    assert (r.state, r.errors, r.correction) == (C.DIVERGENTE, (T.T2,), None)


# --- Steps 4 to 7 ----------------------------------------------------------------------------


def _two(text: str | None = None) -> NormalizedCitation:
    return _cit("CC", "art9.par2", text, impossible_hierarchy=True, alternative_path="art9.inc2")


def test_rn402_two_readings_without_text_is_t7_divergente(index: BaseIndex) -> None:
    r = _r(index, _two())
    assert (r.state, r.errors, r.correction) == (C.DIVERGENTE, (T.T7,), None)
    assert r.candidates == ("CC:art9.par2", "CC:art9.inc2")


def test_rn402_two_readings_text_of_the_correct_reading_corrects_t7(index: BaseIndex) -> None:
    r = _r(index, _two(_five(F_INC_NINE)))
    assert (r.state, r.errors, r.provision_id) == (C.CORRIGIDA, (T.T7,), "CC:art9.inc2")


def test_rn402_two_readings_text_of_the_written_follows_the_steps(index: BaseIndex) -> None:
    r = _r(index, _two(_five(F_PAR_NINE)))
    assert (r.state, r.errors, r.provision_id) == (C.CONFERIDA, (), "CC:art9.par2")


def test_rn402_two_readings_text_of_neither_is_t7_divergente(index: BaseIndex) -> None:
    r = _r(index, _two(F_OTHER))
    assert (r.state, r.errors, r.correction) == (C.DIVERGENTE, (T.T7,), None)


def test_rn402_5c_invented_words_do_not_correct(index: BaseIndex) -> None:
    """Section 12: three official words among four made-up ones (M ÷ larger side = 3/7)."""
    three = " ".join(F_ART3.split()[1:4])
    r = _r(index, _cit("CC", "art3", f"zebra listrada {three} trovao distante"))
    assert (r.state, r.errors, r.correction) == (C.DIVERGENTE, (T.T5,), None)


def test_rn402_4_repealed_provision(index: BaseIndex) -> None:
    r = _r(index, _cit("CC", "art4"))
    assert (r.state, r.errors, r.provision_id) == (C.DIVERGENTE, (T.T6,), "CC:art4")
    assert "Lei nº 2/2010" in r.explanation


def test_rn402_4_child_of_repealed_is_also_t6(index: BaseIndex) -> None:
    r = _r(index, _cit("CC", "art4.inc1", F_ART4))
    assert (r.state, r.errors) == (C.DIVERGENTE, (T.T6,))


def test_rn402_5a_descendant_text_checks_out(index: BaseIndex) -> None:
    r = _r(index, _cit("CC", "art1", F_ART1_INC2))
    assert (r.state, r.provision_id, r.quoted_text_provision_id) == (
        C.CONFERIDA,
        "CC:art1",
        "CC:art1.inc2",
    )
    r = _r(index, _cit("CC", "art1", "“" + F_ART1.capitalize() + ".”"))
    assert (r.state, r.quoted_text_provision_id) == (C.CONFERIDA, "CC:art1")


def test_rn402_5a_short_text_confirms_the_cited_one(index: BaseIndex) -> None:
    assert _r(index, _cit("CC", "art3", "peixe")).state is C.CONFERIDA


def test_rn402_5a_comes_before_5b_on_repeated_span(index: BaseIndex) -> None:
    r = _r(index, _cit("CC", "art5", F_REPEATED))
    assert (r.state, r.errors) == (C.CONFERIDA, ())


def test_rn402_5b_text_of_another_provision_corrects(index: BaseIndex) -> None:
    r = _r(index, _cit("CC", "art3", F_ART2_PAR1))
    assert (r.state, r.errors, r.provision_id) == (C.CORRIGIDA, (T.T3,), "CC:art2.par1")
    r = _r(index, _cit("CC", "art3", F_OTHER))
    assert (r.state, r.errors, r.provision_id) == (C.CORRIGIDA, (T.T4,), "CPC:art1")


def test_rn402_5b_with_two_others_falls_to_5d(index: BaseIndex) -> None:
    r = _r(index, _cit("CC", "art1", F_REPEATED))
    assert (r.state, r.errors, r.provision_id) == (C.DIVERGENTE, (T.T5,), "CC:art1")
    assert r.candidates[:2] == ("CC:art3", "CC:art5")


def test_rn402_5c_light_change_corrects_the_text(index: BaseIndex) -> None:
    words = F_ART3.split()
    light = " ".join(words[:4] + words[5:])  # one inner word removed
    r = _r(index, _cit("CC", "art3", light))
    assert (r.state, r.errors, r.warnings) == (C.CORRIGIDA, (T.T5,), ())
    assert r.correction is not None
    assert (r.correction.original, r.correction.new, r.correction.reason) == (light, F_ART3, T.T5)


def test_rn402_5c_with_amended_by_gets_t6_and_amended_wording(index: BaseIndex) -> None:
    words = F_ART2.split()
    light = " ".join(words[:3] + words[4:])
    r = _r(index, _cit("CC", "art2", light))
    assert (r.state, r.errors, r.warnings) == (
        C.CORRIGIDA,
        (T.T5, T.T6),
        (ValidationWarning.REDACAO_ALTERADA,),
    )


def test_rn402_5c_span_crossing_provisions_does_not_correct(index: BaseIndex) -> None:
    """RN-503: the `new` text would join the article to the clause, without the label; that is not
    official text."""
    caput_end = " ".join(F_ART1.split()[-5:])
    clause_start = F_ART1_INC1.split()
    changed_tree = " ".join(clause_start[:2] + clause_start[3:6])
    r = _r(index, _cit("CC", "art1", f"{caput_end} {changed_tree}"))
    assert (r.state, r.errors, r.correction) == (C.DIVERGENTE, (T.T5,), None)


def test_rn402_5c_requires_minimum_words(index: BaseIndex) -> None:
    almost = "o peixe dourado nadava"
    r = _r(index, _cit("CC", "art3", almost))
    assert (r.state, r.errors, r.correction) == (C.DIVERGENTE, (T.T5,), None)


def test_rn402_5d_heavy_change_is_divergente(index: BaseIndex) -> None:
    heavy = "o peixe verde voa em quadrados sobre o telhado torto da cozinha velha"
    r = _r(index, _cit("CC", "art3", heavy))
    assert (r.state, r.errors, r.correction) == (C.DIVERGENTE, (T.T5,), None)


def test_rn402_5c_threshold_comes_from_config(index: BaseIndex) -> None:
    words = F_ART3.split()
    light = " ".join(words[:4] + words[5:])
    r = _r(index, _cit("CC", "art3", light), t5_similarity_threshold=0.99)
    assert (r.state, r.errors) == (C.DIVERGENTE, (T.T5,))


def test_rn402_6_without_quoted_text_checks_out(index: BaseIndex) -> None:
    r = _r(index, _cit("CC", "art1.inc1"))
    assert (r.state, r.errors, r.provision_id, r.warnings) == (
        C.CONFERIDA,
        (),
        "CC:art1.inc1",
        (),
    )


def test_rn303_canonicalized_caput(index: BaseIndex) -> None:
    r = _r(index, _cit("CC", "art1.cpt"))
    assert (r.state, r.provision_id) == (C.CONFERIDA, "CC:art1")


def test_rn402_7_recent_amendment_counts_from_the_base_date(index: BaseIndex) -> None:
    r = _r(index, _cit("CC", "art7"))
    assert (r.state, r.warnings) == (C.CONFERIDA, (ValidationWarning.ALTERACAO_RECENTE,))
    r = _r(index, _cit("CC", "art7"), recent_amendment_days=100)
    assert r.warnings == ()


# --- RN-401, RN-503, RN-608 ------------------------------------------------------------------


def test_rn401_same_citation_same_result(index: BaseIndex) -> None:
    n = _cit("CC", "art99", F_REPEATED)
    assert _r(index, n) == _r(index, n)


def test_rn503_exception_becomes_divergente(
    index: BaseIndex, caplog: pytest.LogCaptureFixture
) -> None:
    class Broken:
        def exists(self, type: StatuteType, number: int, year: int) -> bool | None:
            raise RuntimeError("segredo do usuário")

    n = _cit(None, "art1", norm=WrittenNorm(StatuteType.LAW, 1, 2000))
    with caplog.at_level(logging.WARNING):
        r = Validator(index, Broken(), Config()).validate(n)
    assert (r.state, r.correction) == (C.DIVERGENTE, None)
    assert "segredo" not in caplog.text  # RN-701


def test_rn503_unreadable_provision_is_divergente(index: BaseIndex) -> None:
    r = _r(index, _cit("CC", None, unreadable_provision=True))
    assert (r.state, r.errors, r.correction) == (C.DIVERGENTE, (), None)


def test_rn605_rn608_templates_without_forbidden_vocabulary() -> None:
    for t in templates():
        for forbidden_word in ("garantido", "100%", "validado juridicamente", "sem erros"):
            assert forbidden_word not in t.lower()


def test_rn608_explanation_has_up_to_200_characters(index: BaseIndex) -> None:
    long_text = "Lei nº 1/2000 " * 30
    d = replace(index.provisions["CC:art4"], repealed_by=long_text)
    index.provisions["CC:art4"] = d
    try:
        r = _r(index, _cit("CC", "art4"))
    finally:
        index.provisions["CC:art4"] = replace(d, repealed_by="Lei nº 2/2010")
    assert len(r.explanation) <= LIMIT


# --- v1.6 on the real base ------------------------------------------------------------------------


def test_rn402_v16_review_cases_on_the_real_base(base_index: BaseIndex) -> None:
    """CP, art. 359-M-A (chained suffix) and CLT, art. 652 (clauses of subclause a). The quoted text
    comes from the base, never typed (RN-806)."""
    from ipsis.citations.extraction import extract_by_rule
    from ipsis.citations.normalization import normalize_citation

    v = _validator(base_index, lookup=None)
    (c,) = extract_by_rule("O art. 359-M-A do CP diz.")
    r = v.validate(normalize_citation(c, today=BASE))
    assert (r.state, r.warnings) == (C.FORA_DA_BASE, (ValidationWarning.VERIFICACAO_INCOMPLETA,))
    neighbor = base_index.provisions["CP:art359N"].text
    for written in ("359-M–A", "359-M -A", "359-M-AB"):  # never CORRIGIDA to the neighbor
        (c,) = extract_by_rule(f"O CP, art. {written}, diz “{neighbor}”.")
        r = v.validate(normalize_citation(c, today=BASE))
        assert (r.state, r.correction) == (C.FORA_DA_BASE, None), written
    assert set(base_index.nonstandard_structure) == {f"CLT:art652.inc{i}" for i in range(1, 6)}
    d = base_index.provisions
    inc1, inc2 = d["CLT:art652.inc1"].text, d["CLT:art652.inc2"].text
    alias_ = d["CLT:art652.alia"].text
    cases = [  # (written, quoted text, state, errors, candidates)
        ("art. 652, alínea a", inc1, C.DIVERGENTE, (T.T3,), ("CLT:art652.inc1",)),
        ("art. 652, alínea a", f"{alias_} {inc1}", C.DIVERGENTE, (T.T3,), ("CLT:art652",)),
        ("art. 652, alínea a", f"{inc1} {inc2}", C.DIVERGENTE, (T.T3,), ("CLT:art652",)),
        ("art. 652, § II", None, C.DIVERGENTE, (T.T7,), ("CLT:art652.inc2",)),
        ("art. 652, alínea a, inciso I", None, C.FORA_DA_BASE, (), ()),
        ("art. 652, alínea a, inciso I", f"{alias_} {inc1}", C.FORA_DA_BASE, (), ()),
        ("art. 652, I", None, C.FORA_DA_BASE, (), ()),
        ("inciso I da alínea a do art. 652", None, C.FORA_DA_BASE, (), ()),
    ]
    for written, text, state, errors, candidates in cases:
        quotes = f" “{text}”" if text else ""
        (c,) = extract_by_rule(f"O {written}, da CLT diz{quotes}.")
        r = v.validate(normalize_citation(c, today=BASE))
        assert (r.state, r.errors, r.correction) == (state, errors, None), (written, text)
        assert r.candidates[: len(candidates)] == candidates, (written, text)


# --- Surviving mutants of RN-5xx/RN-6xx ---------------------------------------------------------


def test_rn503_exception_in_normalization_is_divergente_only_for_that_citation(
    index: BaseIndex, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """RN-503: "Qualquer exceção (...) durante a validação de uma citação resulta em DIVERGENTE,
    nunca em CORRIGIDA ou CONFERIDA." The code treats normalization as part of the validation
    of a citation (`_internal_error`); the RN does not say so in words. The other citation of
    the text is still validated."""
    normalize = validation.normalize_citation

    def fail_on_art2(c: Citation, **kw: object) -> NormalizedCitation:
        if "2" in c.span:
            raise RuntimeError("segredo do usuário")
        return normalize(c, **kw)  # type: ignore[arg-type]

    monkeypatch.setattr(validation, "normalize_citation", fail_on_art2)
    with caplog.at_level(logging.WARNING):
        first, second = _validator(index).validate_text("O art. 1º do CC. O art. 2º do CC.")
    assert first.state is C.CONFERIDA
    assert (second.state, second.correction) == (C.DIVERGENTE, None)
    assert "RuntimeError" in caplog.text, "precondition: the failure was not logged"
    assert "segredo" not in caplog.text  # RN-701


def test_rn608_rn402_7_recent_amendment_supplement_keeps_the_200_limit() -> None:
    """RN-608: "têm até 200 caracteres por citação", also after RN-402, step 7, adds the recent
    amendment to an explanation that is already at the limit."""
    repo = _repo()
    recent = {"amended_by": "Lei nº 1/2000 " * 30, "last_amended_on": date(2026, 6, 1)}
    repo.provisions = [
        replace(d, **recent) if d.id == "CC:art2" else d  # type: ignore[arg-type]
        for d in repo.provisions
    ]
    words = F_ART2.split()
    light = " ".join(words[:3] + words[4:])  # one inner word removed: 5c
    r = _r(BaseIndex(repo), _cit("CC", "art2", light))
    assert r.state is C.CORRIGIDA
    assert ValidationWarning.ALTERACAO_RECENTE in r.warnings
    assert len(r.explanation) <= LIMIT
