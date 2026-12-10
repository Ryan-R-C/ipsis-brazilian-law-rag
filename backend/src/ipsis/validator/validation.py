"""Citation validation (RN-401 to RN-407) and correction (RN-501 to RN-503, RN-506).

No direct I/O: it receives the base index (built from a `BaseRepository`) and the
`NormLookup`. Deterministic (RN-401): no LLM call, no randomness, no date from the clock
(ALTERACAO_RECENTE counts from the base date).
"""

import logging
from collections import Counter
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Protocol

from ipsis.base.ids import canonical_id
from ipsis.base.rn_statutes import REPEALED_STATUTES, RN_101_ORDER
from ipsis.citations.extraction import LLMCitationExtractor, extract_citations
from ipsis.citations.normalization import NormalizedCitation, normalize_citation
from ipsis.citations.statutes import WrittenNorm
from ipsis.citations.text import paragraphs, quoted_regions, sentences
from ipsis.citations.writing import write_id
from ipsis.config import Config, load_config
from ipsis.domain import (
    Citation,
    CitationState,
    CitationType,
    Correction,
    ErrorType,
    ExtractionMethod,
    StatuteType,
    ValidationWarning,
)
from ipsis.domain import ValidationResult as Result
from ipsis.privacy import log_failure
from ipsis.validator.comparison import count_words, normalize_quoted, similarity
from ipsis.validator.corrections import CheckedText, apply_corrections
from ipsis.validator.explanations import LIMIT, Reason, explain
from ipsis.validator.index import BaseIndex, unordered_segments
from ipsis.validator.outcomes import demote_correction, incomplete_out_of_base

log = logging.getLogger(__name__)

CONFERIDA = CitationState.CONFERIDA
CORRIGIDA = CitationState.CORRIGIDA
DIVERGENTE = CitationState.DIVERGENTE
FORA_DA_BASE = CitationState.FORA_DA_BASE


class NormLookup(Protocol):
    """LexML metadata for RN-402 step 1. None: unavailable or inconclusive (1c)."""

    def exists(self, type: StatuteType, number: int, year: int) -> bool | None: ...


class ClaimSearch(Protocol):
    """RN-405: lexical and semantic search of the claim's sentence in the statute. Returns
    provision IDs, from most to least similar. Implemented in the RAG (`ipsis.rag`); it only
    orders candidates and never decides a state (RN-401)."""

    def search(self, sentence: str, statute_id: str) -> list[str]: ...


@dataclass(frozen=True, slots=True)
class Validator:
    """RN-402. `validate` applies the steps in order; the first condition met decides."""

    index: BaseIndex
    lookup: NormLookup
    config: Config = field(default_factory=load_config)
    search: ClaimSearch | None = None  # RN-405; without it, only similarity and neighbors

    # --- Entry points --------------------------------------------------------------------------

    def check_text(
        self,
        text: str,
        *,
        today: date | None = None,
        llm_extractor: LLMCitationExtractor | None = None,
    ) -> CheckedText:
        """RN-505: Verificar texto mode. Validates and applies the corrections; no
        regeneration."""
        results, corrected = apply_corrections(
            text,
            self.validate_text(text, today=today, llm_extractor=llm_extractor),
            max_candidates=self.config.max_candidates,
        )
        return CheckedText(tuple(results), corrected)

    def validate_text(
        self,
        text: str,
        *,
        today: date | None = None,
        llm_extractor: LLMCitationExtractor | None = None,
    ) -> list[Result]:
        """Extraction (RN-201: rules first; the LLM, if any, only on what they did not
        recognize), normalization (RN-3xx) and validation of each expanded citation (RN-403)."""
        reference_date = today or self.index.base_date
        extraction = extract_citations(
            text, llm_extractor=llm_extractor, max_range=self.config.max_range
        )
        results = []
        for c in extraction.citations:
            try:
                n = normalize_citation(c, today=reference_date)
            except Exception as e:  # RN-503
                log_failure(log, "normalization failed", e)  # RN-701
                results.append(_internal_error(c))
                continue
            results.append(self.validate(n, sentence=claim_sentence(text, c)))
        return _demote_shared_span_corrections(results, self.config.max_candidates)

    def validate(self, n: NormalizedCitation, *, sentence: str = "") -> Result:
        """RN-402; RN-503: any exception results in DIVERGENTE. `sentence` is the claim's sentence,
        without the citation, for the candidate search (RN-405)."""
        try:
            r = self._validate(n, sentence)
            if r.state is CORRIGIDA and n.citation.extraction_method is ExtractionMethod.LLM:
                # RN-503 (user decision, stage 7): the provision of a citation extracted by the
                # LLM was written by the LLM itself. It never becomes CORRIGIDA.
                r = demote_correction(r, Reason.LLM_CORRECTION, self.config.max_candidates)
            return self._step_7(r)
        except Exception as e:
            log_failure(log, "validation failed", e)  # RN-701
            return _internal_error(n.citation)

    # --- RN-402 --------------------------------------------------------------------------------

    def _validate(self, n: NormalizedCitation, sentence: str) -> Result:
        """RN-402: the steps in the rule's order; the first one that decides returns."""
        c = n.citation
        if c.type is CitationType.GENERIC:
            return Result(c, CitationState.REFERENCIA_GENERICA, explanation=explain(Reason.GENERIC))
        if n.statute_id is None:
            return self._step_1(n)
        # The first check that decides wins (RN-402); `is not None`, never truthiness.
        decided = self._step_2(n, n.statute_id)
        if decided is None:
            decided = self._statute_not_ingested(n, n.statute_id)
        if decided is None:
            decided = self._without_canonical_id(n)
        if decided is None:
            decided = self._nonstandard_structure(n, n.statute_id)
        if decided is not None:
            return decided
        quoted = normalize_quoted(c.quoted_text) if c.quoted_text else ""
        if n.invalid_roman:  # RN-304
            return self._divergent(
                n, (ErrorType.T2,), Reason.INVALID_ROMAN, quoted, sentence, provision_id=None
            )
        if n.unreadable_provision or n.path is None:  # RN-503
            return Result(c, DIVERGENTE, explanation=explain(Reason.UNREADABLE))
        provision_id = canonical_id(f"{n.statute_id}:{n.path}")
        if provision_id not in self.index.provisions:
            return self._step_3(n, quoted, sentence)
        decided = self._two_readings(n, provision_id, quoted)
        if decided is None:
            decided = self._step_4(c, provision_id)
        if decided is not None:
            return decided
        if quoted:
            return self._step_5(n, provision_id, quoted, sentence)
        return self._step_6(c, provision_id)

    def _step_1(self, n: NormalizedCitation) -> Result:
        """RN-402, step 1: the statute was not resolved."""
        c = n.citation
        if n.norm is not None and n.norm.year is not None:
            return self._step_1abc(c, n.norm, n.norm.year)
        if n.unknown_alias:  # 1d
            return Result(c, FORA_DA_BASE, explanation=explain(Reason.OUT_ALIAS))
        candidates = self._t9_candidates(n)  # 1e
        return Result(
            c,
            DIVERGENTE,
            (ErrorType.T9,),
            candidates=candidates,
            explanation=explain(Reason.T9, candidates=bool(candidates)),
        )

    def _step_1abc(self, c: Citation, norm: WrittenNorm, year: int) -> Result:
        """RN-402, steps 1a to 1c: a norm by type, number and year, looked up in LexML."""
        written = _write_norm(norm)
        exists = self.lookup.exists(norm.type, norm.number, year)
        if exists is True:  # 1a
            return Result(c, FORA_DA_BASE, explanation=explain(Reason.OUT_NORM, norm=written))
        if exists is False:  # 1b
            return Result(
                c, DIVERGENTE, (ErrorType.T1,), explanation=explain(Reason.T1, norm=written)
            )
        return incomplete_out_of_base(  # 1c
            c, explain(Reason.OUT_LEXML_UNAVAILABLE, norm=written)
        )

    def _step_2(self, n: NormalizedCitation, statute_id: str) -> Result | None:
        """RN-402, step 2: the citation names a repealed statute explicitly."""
        statute = self.index.statutes.get(statute_id)
        if statute_id not in REPEALED_STATUTES and (statute is None or not statute.repealed):
            return None
        return Result(
            n.citation,
            DIVERGENTE,
            (ErrorType.T6,),
            explanation=explain(Reason.REPEALED_STATUTE, statute=statute_id),
        )

    def _statute_not_ingested(self, n: NormalizedCitation, statute_id: str) -> Result | None:
        """RN-402 v1.5, after step 2: statute resolved (RN-301) but not in the base."""
        if statute_id in self.index.statutes:
            return None
        return incomplete_out_of_base(
            n.citation, explain(Reason.OUT_NOT_INGESTED, statute=statute_id)
        )

    def _without_canonical_id(self, n: NormalizedCitation) -> Result | None:
        """RN-402 v1.6, after step 2: provision with a chained suffix, without a canonical ID
        (RN-302)."""
        if not n.chained_suffix:
            return None
        return incomplete_out_of_base(n.citation, explain(Reason.OUT_WITHOUT_ID))

    def _nonstandard_structure(self, n: NormalizedCitation, statute_id: str) -> Result | None:
        """RN-402 v1.7, after step 2: citation of a provision listed as nonstandard structure,
        or of the position one of them has in the source (RN-105)."""
        if n.path is None:
            return None
        cited_id = canonical_id(f"{statute_id}:{n.path}")
        if (
            cited_id not in self.index.nonstandard_structure
            and unordered_segments(cited_id) not in self.index.source_positions
        ):
            return None
        return incomplete_out_of_base(n.citation, explain(Reason.OUT_STRUCTURE))

    def _step_3(self, n: NormalizedCitation, quoted: str, sentence: str) -> Result:
        """RN-402, step 3: the provision does not exist in the statute."""
        c = n.citation
        alternative = self._alternative_reading(n)
        if alternative is not None and (
            not c.quoted_text or (quoted and self.index.find_in(alternative, quoted) is not None)
        ):  # 3a
            return self._step_3a(c, alternative)
        preferred: tuple[str, ...] = ()
        if self._searches_elsewhere(quoted):
            found = self.index.find(quoted)
            in_force = self._in_force(found)
            if len(in_force) == 1:  # 3b (RN-406: exactly one)
                return self._correct_by_text(n, in_force[0], quoted)
            decided = self._step_3c(c, found, in_force)
            if decided is not None:
                return decided
            preferred = tuple(in_force)
        return self._divergent(  # 3d
            n,
            (ErrorType.T2,),
            Reason.T2,
            quoted,
            sentence,
            provision_id=None,
            preferred=preferred,
        )

    def _step_3a(self, c: Citation, alternative: str, written_exists: bool = False) -> Result:
        """RN-402, step 3a (v1.5): T7 for the reading at the right level. v1.7: a reading listed
        as nonstandard structure (RN-105) is not a correction."""
        new = write_id(alternative)
        if alternative in self.index.nonstandard_structure:
            return Result(
                c,
                DIVERGENTE,
                (ErrorType.T7,),
                candidates=(alternative,),
                explanation=explain(
                    Reason.T7_STRUCTURE_BOTH if written_exists else Reason.T7_STRUCTURE, new=new
                ),
            )
        if self.index.in_force_along_line(alternative):
            return Result(
                c,
                CORRIGIDA,
                (ErrorType.T7,),
                provision_id=alternative,
                correction=Correction(c.span, new, ErrorType.T7, alternative),
                explanation=explain(Reason.T7, new=new),
            )
        return Result(
            c,
            DIVERGENTE,
            (ErrorType.T7, ErrorType.T6),
            candidates=(alternative,),
            explanation=explain(Reason.T7_REPEALED, new=new),
        )

    def _step_3c(self, c: Citation, found: list[str], in_force: list[str]) -> Result | None:
        """RN-402, step 3c: the quoted text matches only provisions of repealed statutes."""
        from_repealed = [a for a in found if self.index.statute_repealed(a)]
        if in_force or not found or len(from_repealed) != len(found):
            return None
        statute = self.index.provisions[from_repealed[0]].statute_id
        return Result(
            c,
            DIVERGENTE,
            (ErrorType.T4, ErrorType.T6),
            candidates=tuple(from_repealed[: self.config.max_candidates]),
            explanation=explain(Reason.T4_REPEALED_STATUTE, statute=statute),
        )

    def _two_readings(self, n: NormalizedCitation, provision_id: str, quoted: str) -> Result | None:
        """RN-402 v1.5, impossible hierarchy with both readings in the base (before step 4).
        None: steps 4 to 6 follow with the written provision."""
        alternative = self._alternative_reading(n)
        if alternative is None:
            return None
        c = n.citation
        if c.quoted_text:
            matches_alternative = (
                bool(quoted) and self.index.find_in(alternative, quoted) is not None
            )
            matches_written = bool(quoted) and self.index.find_in(provision_id, quoted) is not None
            if matches_alternative and not matches_written:
                return self._step_3a(c, alternative, written_exists=True)
            if matches_written and not matches_alternative:
                return None
        return Result(
            c,
            DIVERGENTE,
            (ErrorType.T7,),
            candidates=(provision_id, alternative)[: self.config.max_candidates],
            explanation=explain(Reason.T7_AMBIGUOUS, new=write_id(alternative)),
        )

    def _step_4(self, c: Citation, provision_id: str) -> Result | None:
        """RN-402, step 4: the provision exists but is repealed or vetoed (itself or an
        ancestor)."""
        not_in_force = self.index.first_not_in_force(provision_id)
        if not_in_force is None:
            return None
        return Result(
            c,
            DIVERGENTE,
            (ErrorType.T6,),
            provision_id=provision_id,
            explanation=explain(Reason.T6, repealed_by=not_in_force.repealed_by),
        )

    def _step_5(
        self, n: NormalizedCitation, provision_id: str, quoted: str, sentence: str
    ) -> Result:
        """RN-402, step 5: the provision exists, is in force and there is quoted text."""
        c = n.citation
        excerpt_id = self.index.find_in(provision_id, quoted)
        if excerpt_id is not None:  # 5a (never CORRIGIDA)
            return Result(
                c,
                CONFERIDA,
                provision_id=provision_id,
                quoted_text_provision_id=excerpt_id,
                explanation=explain(Reason.CONFERIDA_TEXT),
            )
        preferred: tuple[str, ...] = ()
        if self._searches_elsewhere(quoted):
            others = [
                a
                for a in self.index.find(quoted)
                if a != provision_id and not self.index.descends_from(a, provision_id)
            ]
            in_force = self._in_force(others)
            if len(in_force) == 1:  # 5b
                return self._correct_by_text(n, in_force[0], quoted)
            preferred = tuple(in_force)
            if not others:  # 5c: no other provision matches
                corrected = self._step_5c(c, provision_id, quoted)
                if corrected is not None:
                    return corrected
        return self._divergent(  # 5d
            n,
            (ErrorType.T5,),
            Reason.T5_DIVERGENTE,
            quoted,
            sentence,
            provision_id=provision_id,
            preferred=preferred,
        )

    def _step_5c(self, c: Citation, provision_id: str, quoted: str) -> Result | None:
        """RN-402, step 5c: T5, the quoted text is replaced by the official one. RN-503: the new
        text must be official text of a single provision."""
        official = self.index.full_text(provision_id)
        s = similarity(quoted, official)
        if s.ratio < self.config.t5_similarity_threshold or not self.index.in_one_text(
            provision_id, official[s.start : s.end]
        ):
            return None
        amended_by = self.index.provisions[provision_id].amended_by
        errors = (ErrorType.T5, ErrorType.T6) if amended_by else (ErrorType.T5,)
        warnings = (ValidationWarning.REDACAO_ALTERADA,) if amended_by else ()
        original = c.quoted_text or ""
        return Result(
            c,
            CORRIGIDA,
            errors,
            provision_id=provision_id,
            quoted_text_provision_id=provision_id,
            correction=Correction(original, official[s.start : s.end], ErrorType.T5, provision_id),
            warnings=warnings,
            explanation=explain(Reason.T5, amended_by=amended_by),
        )

    def _step_6(self, c: Citation, provision_id: str) -> Result:
        """RN-402, step 6: the provision exists, is in force and there is no quoted text."""
        return Result(
            c, CONFERIDA, provision_id=provision_id, explanation=explain(Reason.CONFERIDA)
        )

    def _step_7(self, r: Result) -> Result:
        """RN-402, step 7: ALTERACAO_RECENTE, counted from the base date (RN-401)."""
        if r.state not in (CONFERIDA, CORRIGIDA) or r.provision_id is None:
            return r
        provision = self.index.provisions.get(r.provision_id)
        base_date = self.index.base_date
        if provision is None or provision.last_amended_on is None or base_date is None:
            return r
        if (base_date - provision.last_amended_on).days > self.config.recent_amendment_days:
            return r
        days = self.config.recent_amendment_days
        return replace(
            r,
            warnings=(*r.warnings, ValidationWarning.ALTERACAO_RECENTE),
            explanation=_append_to_explanation(
                r.explanation, f" Alterado nos últimos {days} dias."
            ),
        )

    # --- Support -------------------------------------------------------------------------------

    def _searches_elsewhere(self, quoted: str) -> bool:
        """RN-404: a short quoted text does not look for another provision (steps 3b and 5b)
        nor corrects the text (5c, v1.5)."""
        return bool(quoted) and count_words(quoted) >= self.config.min_quoted_text_words

    def _in_force(self, found: list[str]) -> list[str]:
        """RN-406: provisions in force (along the line), outside repealed statutes."""
        return [
            a
            for a in found
            if self.index.in_force_along_line(a) and not self.index.statute_repealed(a)
        ]

    def _alternative_reading(self, n: NormalizedCitation) -> str | None:
        """RN-402, step 3a: the reading at the right level (RN-305), if it exists and is unique.

        "§ I" in an article with a sole paragraph is not unique: it may be the sole paragraph.
        """
        if not n.impossible_hierarchy or n.alternative_reading_id is None:
            return None
        alternative = canonical_id(n.alternative_reading_id)
        if alternative not in self.index.provisions:
            return None
        written = canonical_id(n.provision_id or "")
        parent, _, last = written.rpartition(".")
        if last == "par1" and f"{parent}.parunico" in self.index.provisions:
            return None
        return alternative

    def _correct_by_text(self, n: NormalizedCitation, found: str, quoted: str) -> Result:
        """RN-402, steps 3b and 5b, with the amendment-block lock (v1.4) and the
        nonstandard-structure lock (v1.6 and v1.7)."""
        c = n.citation
        error = (
            ErrorType.T3
            if self.index.provisions[found].statute_id == n.statute_id
            else ErrorType.T4
        )
        new = write_id(found)
        blocks = self.index.blocks_with(quoted)
        if blocks:
            candidates = _dedupe([found, *(b.provision_id for b in blocks)])
            return Result(
                c,
                DIVERGENTE,
                (error,),
                candidates=tuple(candidates[: self.config.max_candidates]),
                explanation=explain(Reason.BLOCK_LOCK, new=new),
            )
        if (
            found in self.index.nonstandard_structure or found in self.index.structure_ancestors
        ):  # v1.7: also when the found provision has a listed descendant
            return Result(
                c,
                DIVERGENTE,
                (error,),
                candidates=(found,),
                explanation=explain(Reason.STRUCTURE_LOCK, new=new),
            )
        reason = Reason.T3 if error is ErrorType.T3 else Reason.T4
        return Result(
            c,
            CORRIGIDA,
            (error,),
            provision_id=found,
            quoted_text_provision_id=found,
            correction=Correction(c.span, new, error, found),
            explanation=explain(reason, new=new),
        )

    def _divergent(
        self,
        n: NormalizedCitation,
        errors: tuple[ErrorType, ...],
        reason: Reason,
        quoted: str,
        sentence: str,
        *,
        provision_id: str | None,
        preferred: tuple[str, ...] = (),
    ) -> Result:
        candidates = self._candidates(n, quoted, sentence, provision_id, preferred)
        return Result(
            n.citation,
            DIVERGENTE,
            errors,
            provision_id=provision_id,
            candidates=candidates,
            explanation=explain(reason, candidates=bool(candidates)),
        )

    def _candidates(
        self,
        n: NormalizedCitation,
        quoted: str,
        sentence: str,
        provision_id: str | None,
        preferred: tuple[str, ...],
    ) -> tuple[str, ...]:
        """RN-405: highest similarity with the quoted text; lexical and semantic search of the
        claim's sentence in the same statute; neighboring articles. A candidate never becomes a
        correction."""
        ranked: list[str] = list(preferred)
        if quoted and self._searches_elsewhere(quoted):
            ranked += self.index.similar(quoted, self.config.t5_similarity_threshold)
        if self.search is not None and n.statute_id is not None and sentence.strip():
            ranked += self._search(sentence, n.statute_id)
        if n.statute_id is not None and n.path is not None:
            ranked += self.index.neighbors(n.statute_id, n.path)
        output = [i for i in _dedupe(ranked) if i != provision_id]
        return tuple(output[: self.config.max_candidates])

    def _search(self, sentence: str, statute_id: str) -> list[str]:
        """RN-405. A search failure only drops its candidates (the state is already
        DIVERGENTE)."""
        assert self.search is not None
        try:
            found = self.search.search(sentence, statute_id)
        except Exception as e:
            log_failure(log, "candidate search failed", e)  # RN-701
            return []
        return [
            a
            for a in found
            if a in self.index.provisions and self.index.provisions[a].statute_id == statute_id
        ]

    def _t9_candidates(self, n: NormalizedCitation) -> tuple[str, ...]:
        """RN-402, step 1e: the cited provision in each possible statute of the base."""
        if n.path is None:
            return ()
        statutes = n.possible_statutes or tuple(d for d in RN_101_ORDER if d in self.index.statutes)
        output = []
        for d in statutes:
            id_ = canonical_id(f"{d}:{n.path}")
            if id_ in self.index.provisions:
                output.append(id_)
        return tuple(output[: self.config.max_candidates])


def claim_sentence(text: str, c: Citation) -> str:
    """RN-405: the sentence of the text that contains the citation, without the citation."""
    for start, end in paragraphs(text):
        if not start <= c.start < end:
            continue
        for a, b in sentences(text, start, end, quoted_regions(text, start, end)):
            if a <= c.start < b:
                return text[a : c.start] + text[min(c.end, b) : b]
    return ""


def _dedupe(ids: list[str]) -> list[str]:
    return list(dict.fromkeys(ids))


def _append_to_explanation(explanation: str, supplement: str) -> str:
    text = explanation + supplement
    return text if len(text) <= LIMIT else text[: LIMIT - 1].rstrip() + "…"


_NORM_TYPE_NAMES = {
    StatuteType.LAW: "Lei",
    StatuteType.COMPLEMENTARY_LAW: "Lei Complementar",
    StatuteType.DECREE_LAW: "Decreto-Lei",
    StatuteType.CONSTITUTION: "Constituição",
}


def _write_norm(norm: WrittenNorm) -> str:
    number = f"{norm.number:,}".replace(",", ".")
    year = f"/{norm.year}" if norm.year else ""
    return f"{_NORM_TYPE_NAMES[norm.type]} nº {number}{year}"


def _internal_error(c: Citation) -> Result:
    """RN-503: an exception during normalization or validation."""
    return Result(c, DIVERGENTE, explanation=explain(Reason.INTERNAL_ERROR))


def _demote_shared_span_corrections(results: list[Result], max_candidates: int) -> list[Result]:
    """RN-503 and RN-505: the items of an expanded list or range (RN-403) share the same span.
    Replacing the span with one item's `new` would erase the others; when in doubt,
    DIVERGENTE, with the correction target as candidate."""
    per_span = Counter((r.citation.start, r.citation.end) for r in results)
    output = []
    for r in results:
        if (
            r.correction is not None
            and r.correction.original == r.citation.span
            and per_span[(r.citation.start, r.citation.end)] > 1
        ):
            r = demote_correction(
                r, Reason.CORRECTION_IN_LIST, max_candidates, new=r.correction.new
            )
        output.append(r)
    return output
