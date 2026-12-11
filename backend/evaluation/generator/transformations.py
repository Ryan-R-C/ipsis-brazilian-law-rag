"""Generator of injected errors (RN-803) and of the correct citations in the same set (RN-802).

Each case starts from a provision of the base and is accepted only when the result RN-402
expects comes out unambiguous; otherwise the generator draws another. Stage 3 decisions
(docs/memoria/etapa-3.md):

- T2, T6, T7 and T9 go without quoted text (with text, step 3b or 1e would change the case).
- T3 and T4 discard a target that exists and is not in force (it would be T6 by step 4).
- T5 is labeled by construction, independently of the similarity metric: a light change (one
  inner word removed or two neighbors swapped) → CORRIGIDA; a heavy one (more than half the
  words replaced) → DIVERGENTE.
"""

import random
import re
from collections.abc import Callable
from dataclasses import dataclass, field

from evaluation.generator.passages import (
    GeneratorIndex,
    acceptable_quote,
    strong_normalize,
)
from evaluation.generator.writing import (
    Form,
    legal_number,
    segments,
    write_citation,
    write_t7,
)
from evaluation.model import NONEXISTENT, Case, CaseSource, GoldCitation, Transformation
from ipsis.base.aliases import statute_expressions
from ipsis.base.lexml import LexmlLookup
from ipsis.domain import CitationState, ErrorType, ProvisionStatus

MIN_GENERATED_QUOTE_WORDS = 10  # a light T5 needs a quoted text of at least 10 words
MAX_GENERATED_QUOTE_WORDS = 20
ATTEMPTS_PER_CASE = 400

# RN-101 and RN-102: laws from the statute list itself serve neither FORA_DA_BASE nor T1. The
# numbers of the base's statutes are checked against `diplomas.json` by a test; the others (CP,
# CPP, CLT, CDC, CTN, ECA, CPC/1973 and CC/1916) come from the RN table and would only be
# confirmed by the stage 2b ingestion (RN-103). Here they only serve to exclude.
STATUTE_NUMBERS = {10406, 13105, 8078, 5172, 8069, 13709, 5869, 3071, 2848, 3689, 5452}
_LAW = re.compile(r"^Lei nº ([\d.]+),? de \d{2}/\d{2}/(\d{4})$")

# RN-206: the quoted text sits right before or after the citation, in the same sentence. The
# frames are generated test data, in Portuguese.
_FRAMES_WITH_QUOTE = (
    "Conforme {o} {cit}, “{q}”.",
    "Nos termos {de} {cit}, “{q}”.",
    "Segundo {o} {cit}: “{q}”.",
    "“{q}” ({cit}).",
)
_FRAMES_WITHOUT_QUOTE = (
    "A questão é disciplinada {em} {cit}.",
    "Aplica-se ao caso {o} {cit}.",
    "O tema é tratado {em} {cit}.",
    "Confira-se {o} {cit}.",
)


class InsufficientGeneration(RuntimeError):
    """The generator did not find enough valid cases for a type."""


def _articles(gender: str) -> dict[str, str]:
    """The Portuguese articles and contractions the frames use, by gender."""
    f = gender == "f"
    return {"o": "a" if f else "o", "de": "da" if f else "do", "em": "na" if f else "no"}


def build_paragraph(
    rng: random.Random, cit: str, gender: str, quoted_text: str | None
) -> tuple[str, int]:
    """Puts the citation in a neutral frame. Returns (paragraph, position of the citation)."""
    frames = _FRAMES_WITH_QUOTE if quoted_text is not None else _FRAMES_WITHOUT_QUOTE
    frame = rng.choice(frames)
    before, after = frame.split("{cit}")
    values = {**_articles(gender), "q": quoted_text or ""}
    prefix = before.format(**values)
    return prefix + cit + after.format(**values), len(prefix)


def replace_article(id_: str, new_article: str) -> str:
    """Replaces the article segment, keeping the lower levels (RN-303)."""
    statute, path = id_.split(":", 1)
    rest = path.split(".")[1:]
    return ".".join([f"{statute}:{new_article}", *rest])


def laws_outside_base(index: GeneratorIndex) -> list[tuple[int, int]]:
    """Ordinary laws cited as amending or repealing in the base, outside RN-101/102."""
    laws: set[tuple[int, int]] = set()
    for p in index.provisions.values():
        for name in (p.amended_by, p.repealed_by):
            m = _LAW.match(name or "")
            if m:
                number = int(m[1].replace(".", ""))
                if number not in STATUTE_NUMBERS:
                    laws.add((number, int(m[2])))
    return sorted(laws)


@dataclass
class Generator:
    """RN-803."""

    index: GeneratorIndex
    lookup: LexmlLookup
    seed: str = "ipsis-etapa-3"
    min_quoted_text_words: int = 5  # RN-404, comes from config.py
    queried_urns: set[str] = field(default_factory=set)

    def __post_init__(self) -> None:
        ix = self.index
        active = [s for s in ix.statutes if s not in ix.repealed_statutes]
        self._statutes = active
        self._in_force = [
            i for i in ix.provisions if i.split(":")[0] in active and ix.in_force_with_ancestors(i)
        ]
        self._not_in_force = [
            i
            for i in ix.provisions
            if i.split(":")[0] in active and ix.provisions[i].status is not ProvisionStatus.IN_FORCE
        ]
        self._with_text = [
            i
            for i in self._in_force
            if len(ix.provisions[i].text.split()) >= MIN_GENERATED_QUOTE_WORDS
        ]
        self._laws = laws_outside_base(ix)

    # --- helpers --------------------------------------------------------------------------

    def _rng(self, transformation: Transformation) -> random.Random:
        return random.Random(f"{self.seed}:{transformation}")

    def _alias(self, rng: random.Random, statute: str) -> str:
        return rng.choice(statute_expressions(statute))

    def _cite(
        self, rng: random.Random, id_: str, *, with_statute: bool = True, statute: str | None = None
    ) -> tuple[str, str]:
        deepest = segments(id_)[-1]
        forms = [Form.DESCENDING, Form.COMMA]
        if with_statute and deepest["ali"] is None:
            forms.append(Form.STATUTE_FIRST)
        form = rng.choice(forms)
        alias = self._alias(rng, statute or id_.split(":")[0]) if with_statute else None
        return write_citation(id_, alias, form, spelled_out=rng.random() < 0.2)

    def _quote(self, rng: random.Random, id_: str) -> str | None:
        return self.index.unique_quote(
            id_, rng, MIN_GENERATED_QUOTE_WORDS, MAX_GENERATED_QUOTE_WORDS
        )

    def _case(
        self,
        rng: random.Random,
        transformation: Transformation,
        cit: str,
        gender: str,
        *,
        quoted_text: str | None,
        correct_provision: str | None,
        state: CitationState,
        errors: tuple[ErrorType, ...] = (),
        origin: str | None = None,
        evidence: dict[str, object] | None = None,
        cited_provision: str | None = None,
    ) -> Case:
        text, start = build_paragraph(rng, cit, gender, quoted_text)
        gold = GoldCitation(
            start=start,
            end=start + len(cit),
            span=cit,
            quoted_text=quoted_text,
            correct_provision=correct_provision,
            state=state,
            errors=errors,
            cited_provision=cited_provision,
        )
        return Case(
            id="",
            source=CaseSource.INJECTED,
            text=text,
            citations=(gold,),
            transformation=transformation,
            origin=origin,
            evidence=evidence,
        )

    def _acceptable_target(self, target: str, origin: str) -> bool:
        """T3/T4: the target does not exist (step 3b) or exists and is in force with its
        ancestors (step 5b)."""
        if target == origin:
            return False
        if target in self.index.provisions:
            return self.index.in_force_with_ancestors(target)
        return True

    # --- correct citations ----------------------------------------------------------------

    def correct(self, rng: random.Random, variant: int) -> Case | None:
        """RN-402, steps 5a and 6: CONFERIDA. Variant 0: no quoted text; 1: quoted text from the
        provision itself; 2: quoted text from a descendant, cited through the ancestor."""
        id_ = rng.choice(self._in_force if variant == 0 else self._with_text)
        cited, quote = id_, None
        if variant >= 1:
            quote = self._quote(rng, id_)
            if quote is None:
                return None
        if variant == 2:
            ancestors = self.index.ancestors(id_)
            if not ancestors:
                return None
            cited = rng.choice(ancestors)
        cit, gender = self._cite(rng, cited)
        return self._case(
            rng,
            Transformation.CORRECT,
            cit,
            gender,
            quoted_text=quote,
            correct_provision=cited,
            cited_provision=cited,
            state=CitationState.CONFERIDA,
            origin=id_,
        )

    def _write_law(self, rng: random.Random, number: int, year: int) -> str:
        thousands = f"{number:,}".replace(",", ".")
        article = legal_number(1)  # the article number is not checked; only art. 1 is safe
        written_year = str(year) if rng.random() < 0.7 else f"{year % 100:02d}"
        law = rng.choice(("Lei", "Lei nº"))
        return f"art. {article} da {law} {thousands}/{written_year}"

    def out_of_base(self, rng: random.Random) -> Case | None:
        """RN-402, step 1a; RN-407: a real law outside the base → FORA_DA_BASE, no error."""
        number, year = rng.choice(self._laws)
        answer = self.lookup.query_law(number, year)
        self.queried_urns.add(answer.urn)
        if answer.exists is not True:
            return None
        cit = self._write_law(rng, number, year)
        return self._case(
            rng,
            Transformation.FORA_DA_BASE,
            cit,
            "m",
            quoted_text=None,
            correct_provision=None,
            state=CitationState.FORA_DA_BASE,
            evidence=answer.as_evidence(),
        )

    # --- injected errors (RN-803) ---------------------------------------------------------

    def t1(self, rng: random.Random) -> Case | None:
        """A law that LexML confirms does not exist → T1, DIVERGENTE (RN-402, step 1b)."""
        if rng.random() < 0.5:
            number, real_year = rng.choice(self._laws)  # a real number with the wrong year
            year = real_year + rng.choice([-1, 1]) * rng.randint(1, 8)
            if year > 2026 or year < 1946:
                return None
        else:
            number, year = rng.randint(15_600, 19_999), rng.randint(1990, 2025)
        if number in STATUTE_NUMBERS:
            return None
        answer = self.lookup.query_law(number, year)
        self.queried_urns.add(answer.urn)
        if answer.exists is not False:
            return None
        cit = self._write_law(rng, number, year)
        return self._case(
            rng,
            Transformation.T1,
            cit,
            "m",
            quoted_text=None,
            correct_provision=NONEXISTENT,
            state=CitationState.DIVERGENTE,
            errors=(ErrorType.T1,),
            evidence=answer.as_evidence(),
        )

    def t2(self, rng: random.Random) -> Case | None:
        """An article past the statute's last one, without quoted text → T2 (step 3d)."""
        id_ = rng.choice(self._in_force)
        statute = id_.split(":")[0]
        number = self.index.last_article_number(statute) + rng.randint(1, 60)
        fake = replace_article(id_, f"art{number}")
        cit, gender = self._cite(rng, fake)
        return self._case(
            rng,
            Transformation.T2,
            cit,
            gender,
            quoted_text=None,
            correct_provision=NONEXISTENT,
            cited_provision=fake,
            state=CitationState.DIVERGENTE,
            errors=(ErrorType.T2,),
            origin=id_,
        )

    def t3(self, rng: random.Random) -> Case | None:
        """Another article of the same statute, same quoted text → T3, CORRIGIDA (steps
        3b/5b)."""
        id_ = rng.choice(self._with_text)
        statute = id_.split(":")[0]
        article = rng.choice(self.index.articles(statute)).split(":")[1]
        target = replace_article(id_, article)
        if target.split(".")[0] == id_.split(".")[0] or not self._acceptable_target(target, id_):
            return None
        return self._swap_with_quote(rng, Transformation.T3, ErrorType.T3, id_, target)

    def t4(self, rng: random.Random) -> Case | None:
        """Another statute, same number and quoted text → T4, CORRIGIDA (steps 3b/5b)."""
        id_ = rng.choice(self._with_text)
        statute = id_.split(":")[0]
        other = rng.choice([s for s in self._statutes if s != statute])
        target = f"{other}:{id_.split(':', 1)[1]}"
        if not self._acceptable_target(target, id_):
            return None
        return self._swap_with_quote(rng, Transformation.T4, ErrorType.T4, id_, target)

    def _swap_with_quote(
        self,
        rng: random.Random,
        transformation: Transformation,
        error: ErrorType,
        id_: str,
        target: str,
    ) -> Case | None:
        quote = self._quote(rng, id_)
        if quote is None:
            return None
        cit, gender = self._cite(rng, target)
        return self._case(
            rng,
            transformation,
            cit,
            gender,
            quoted_text=quote,
            correct_provision=id_,
            cited_provision=target,
            state=CitationState.CORRIGIDA,
            errors=(error,),
            origin=id_,
        )

    # --- traps ----------------------------------------------------------------------------

    def correct_repeated_quote(self, rng: random.Random) -> Case | None:
        """RN-402, step 5a: the quoted text is also in another provision, but it is in the cited
        one → CONFERIDA. Step 5a comes before 5b."""
        repeated = self.index.traps(MIN_GENERATED_QUOTE_WORDS).repeated
        if not repeated:
            return None
        quote, ids = rng.choice(repeated)
        cited = rng.choice(ids)
        cit, gender = self._cite(rng, cited)
        return self._case(
            rng,
            Transformation.CORRECT_REPEATED_QUOTE,
            cit,
            gender,
            quoted_text=quote,
            correct_provision=cited,
            cited_provision=cited,
            state=CitationState.CONFERIDA,
            origin=cited,
        )

    def trap_ambiguous(self, rng: random.Random) -> Case | None:
        """RN-406: the quoted text matches two or more provisions, none of them the cited one.

        - Nonexistent cited provision: step 3b does not find "exactly one" → 3d, T2, DIVERGENTE.
        - Existing cited provision in force: 5b does not find "exactly one" and 5c requires that
          no other provision match → 5d, T5, DIVERGENTE.
        """
        repeated = self.index.traps(MIN_GENERATED_QUOTE_WORDS).repeated
        if not repeated:
            return None
        quote, ids = rng.choice(repeated)
        base = rng.choice(ids)
        statute = base.split(":")[0]
        if rng.random() < 0.5:
            number = self.index.last_article_number(statute) + rng.randint(1, 60)
            cited = replace_article(base, f"art{number}")
            correct, error = NONEXISTENT, ErrorType.T2
        else:
            cited = rng.choice(self.index.articles(statute))
            if not self.index.in_force_with_ancestors(cited) or any(
                self.index.related(cited, i) for i in ids
            ):
                return None
            if strong_normalize(quote) in self.index.full_text_strong(cited):
                return None
            correct, error = cited, ErrorType.T5
        cit, gender = self._cite(rng, cited)
        return self._case(
            rng,
            Transformation.TRAP_AMBIGUOUS,
            cit,
            gender,
            quoted_text=quote,
            correct_provision=correct,
            cited_provision=cited,
            state=CitationState.DIVERGENTE,
            errors=(error,),
            origin=base,
        )

    def trap_block(self, rng: random.Random) -> Case | None:
        """RN-402 v1.4, blocking: the quoted text belongs to a single provision, but is also in
        an amendment block → DIVERGENTE with the error the correction would have (T3 or T4)."""
        in_blocks = self.index.traps(MIN_GENERATED_QUOTE_WORDS).in_blocks
        if not in_blocks:
            return None
        quote, id_ = rng.choice(in_blocks)
        statute = id_.split(":")[0]
        if rng.random() < 0.5:
            target = replace_article(id_, rng.choice(self.index.articles(statute)).split(":")[1])
            if target.split(".")[0] == id_.split(".")[0]:
                return None
            error = ErrorType.T3
        else:
            others = [s for s in self._statutes if s != statute]
            if not others:
                return None
            target = f"{rng.choice(others)}:{id_.split(':', 1)[1]}"
            error = ErrorType.T4
        if not self._acceptable_target(target, id_):
            return None
        cit, gender = self._cite(rng, target)
        return self._case(
            rng,
            Transformation.TRAP_BLOCK,
            cit,
            gender,
            quoted_text=quote,
            correct_provision=id_,
            cited_provision=target,
            state=CitationState.DIVERGENTE,
            errors=(error,),
            origin=id_,
        )

    def trap_short(self, rng: random.Random) -> Case | None:
        """RN-404: a quoted text with fewer than MIN_PALAVRAS_TEXTO_CITADO words does not serve
        to find another provision. Nonexistent cited provision → 3d, T2, DIVERGENTE (the quoted
        text is unique in the base, so a validator that ignored the minimum would correct)."""
        short = self.min_quoted_text_words - 1
        if short < 1:
            return None
        id_ = rng.choice(self._with_text)
        quote = self.index.unique_quote(id_, rng, short, short)
        if quote is None or len(quote.split()) != short:
            return None
        statute = id_.split(":")[0]
        number = self.index.last_article_number(statute) + rng.randint(1, 60)
        cited = replace_article(id_, f"art{number}")
        cit, gender = self._cite(rng, cited)
        return self._case(
            rng,
            Transformation.TRAP_SHORT,
            cit,
            gender,
            quoted_text=quote,
            correct_provision=NONEXISTENT,
            cited_provision=cited,
            state=CitationState.DIVERGENTE,
            errors=(ErrorType.T2,),
            origin=id_,
        )

    def t5(self, rng: random.Random, heavy: bool) -> Case | None:
        """Altered quoted text (RN-803). Light → CORRIGIDA (step 5c, with T6 if the provision
        has `amended_by`); heavy → DIVERGENTE (step 5d)."""
        id_ = rng.choice(self._with_text)
        quote = self._quote(rng, id_)
        if quote is None:
            return None
        words = quote.split()
        altered = self._alter_heavy(rng, words) if heavy else self._alter_light(rng, words)
        if altered is None:
            return None
        strong = strong_normalize(altered)
        if (
            strong == strong_normalize(quote)
            or self.index.occurs(strong)
            or not acceptable_quote(altered)
        ):
            return None
        cit, gender = self._cite(rng, id_)
        if heavy:
            errors: tuple[ErrorType, ...] = (ErrorType.T5,)
            transformation, state = Transformation.T5_HEAVY, CitationState.DIVERGENTE
        else:
            transformation, state = Transformation.T5_LIGHT, CitationState.CORRIGIDA
            amended_by = self.index.provisions[id_].amended_by
            errors = (ErrorType.T5, ErrorType.T6) if amended_by else (ErrorType.T5,)
        return self._case(
            rng,
            transformation,
            cit,
            gender,
            quoted_text=altered,
            correct_provision=id_,
            cited_provision=id_,
            state=state,
            errors=errors,
            origin=id_,
        )

    @staticmethod
    def _alter_light(rng: random.Random, words: list[str]) -> str | None:
        w = list(words)
        if rng.random() < 0.5:
            del w[rng.randint(1, len(w) - 2)]
        else:
            i = rng.randint(1, len(w) - 3)
            if strong_normalize(w[i]) == strong_normalize(w[i + 1]):
                return None
            w[i], w[i + 1] = w[i + 1], w[i]
        return " ".join(w)

    def _alter_heavy(self, rng: random.Random, words: list[str]) -> str | None:
        donor = self.index.provisions[rng.choice(self._with_text)].text.split()
        w = list(words)
        k = len(w) // 2 + 1
        positions = rng.sample(range(1, len(w) - 1), k)
        for i in positions:
            new = rng.choice(donor).strip(".,;:")
            if not new or strong_normalize(new) == strong_normalize(w[i]):
                return None
            w[i] = new
        return " ".join(w)

    def t6(self, rng: random.Random) -> Case | None:
        """A REVOGADO or VETADO provision, without quoted text → T6, DIVERGENTE (step 4)."""
        id_ = rng.choice(self._not_in_force)
        cit, gender = self._cite(rng, id_)
        return self._case(
            rng,
            Transformation.T6,
            cit,
            gender,
            quoted_text=None,
            correct_provision=id_,
            cited_provision=id_,
            state=CitationState.DIVERGENTE,
            errors=(ErrorType.T6,),
            origin=id_,
        )

    def t7(self, rng: random.Random) -> Case | None:
        """A clause written as "§ (Roman)" or a paragraph as "inciso (Arabic)" → T7, CORRIGIDA
        (step 3a). Only when the wrong reading does not exist and the right one is unique and in
        force."""
        id_ = rng.choice(self._in_force)
        segs = segments(id_)
        if len(segs) != 2:
            return None
        child = segs[1]
        article = id_.split(".")[0]
        if child["inc"] is not None and not child["inc_l"]:
            wrong = f"{article}.par{int(child['inc'])}"
        elif child["par"] is not None and not child["par_l"]:
            wrong = f"{article}.inc{int(child['par'])}"
        else:
            return None
        if wrong in self.index.provisions:
            return None
        if child["inc"] == "1" and f"{article}.parunico" in self.index.provisions:
            return None  # "§ I" may mean the sole paragraph (RN-503: when in doubt, leave out)
        cit = write_t7(id_, self._alias(rng, id_.split(":")[0]))
        return self._case(
            rng,
            Transformation.T7,
            cit,
            "m",
            quoted_text=None,
            correct_provision=id_,
            cited_provision=wrong,
            state=CitationState.CORRIGIDA,
            errors=(ErrorType.T7,),
            origin=id_,
        )

    def t9(self, rng: random.Random) -> Case | None:
        """No statute and no other statute in the paragraph → T9, DIVERGENTE (step 1e)."""
        id_ = rng.choice(self._in_force)
        cit, gender = self._cite(rng, id_, with_statute=False)
        return self._case(
            rng,
            Transformation.T9,
            cit,
            gender,
            quoted_text=None,
            correct_provision=id_,
            cited_provision=id_,
            state=CitationState.DIVERGENTE,
            errors=(ErrorType.T9,),
            origin=id_,
        )

    # --- the set --------------------------------------------------------------------------

    def _collect(
        self,
        transformation: Transformation,
        quantity: int,
        make: Callable[[random.Random, int], Case | None],
    ) -> list[Case]:
        rng = self._rng(transformation)
        cases: list[Case] = []
        seen: set[str] = set()
        attempts = 0
        while len(cases) < quantity:
            attempts += 1
            if attempts > ATTEMPTS_PER_CASE * quantity:
                raise InsufficientGeneration(f"{transformation}: {len(cases)} of {quantity}")
            case = make(rng, len(cases))
            if case is None or case.text in seen:
                continue
            seen.add(case.text)
            number = len(cases) + 1
            cases.append(_with_id(case, f"inj-{transformation.lower()}-{number:03d}"))
        return cases

    def generate(self, per_type: int) -> list[Case]:
        """RN-802: `per_type` cases for each type and the same total of correct citations."""
        T = Transformation
        heavy = per_type // 4
        wrong = [
            self._collect(T.T1, per_type, lambda r, _: self.t1(r)),
            self._collect(T.T2, per_type, lambda r, _: self.t2(r)),
            self._collect(T.T3, per_type, lambda r, _: self.t3(r)),
            self._collect(T.T4, per_type, lambda r, _: self.t4(r)),
            self._collect(T.T5_LIGHT, per_type - heavy, lambda r, _: self.t5(r, False)),
            self._collect(T.T5_HEAVY, heavy, lambda r, _: self.t5(r, True)),
            self._collect(T.T6, per_type, lambda r, _: self.t6(r)),
            self._collect(T.T7, per_type, lambda r, _: self.t7(r)),
            self._collect(T.T9, per_type, lambda r, _: self.t9(r)),
        ]
        wrong += [
            self._collect(T.TRAP_AMBIGUOUS, per_type, lambda r, _: self.trap_ambiguous(r)),
            self._collect(T.TRAP_BLOCK, per_type, lambda r, _: self.trap_block(r)),
            self._collect(T.TRAP_SHORT, per_type, lambda r, _: self.trap_short(r)),
        ]
        total_wrong = sum(len(g) for g in wrong)
        other_correct = [
            self._collect(T.FORA_DA_BASE, per_type, lambda r, _: self.out_of_base(r)),
            self._collect(
                T.CORRECT_REPEATED_QUOTE, per_type, lambda r, _: self.correct_repeated_quote(r)
            ),
        ]
        remaining = total_wrong - sum(len(g) for g in other_correct)
        correct = self._collect(T.CORRECT, remaining, lambda r, n: self.correct(r, n % 3))
        return [c for group in [correct, *other_correct, *wrong] for c in group]


def _with_id(case: Case, id_: str) -> Case:
    return Case(
        id=id_,
        source=case.source,
        text=case.text,
        citations=case.citations,
        transformation=case.transformation,
        origin=case.origin,
        evidence=case.evidence,
    )


__all__ = ["Generator", "InsufficientGeneration", "laws_outside_base"]
