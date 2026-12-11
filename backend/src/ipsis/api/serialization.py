"""Validation results → API schemas (RN-601, RN-602, RN-607).

A `VerificationSerializer` lives for one response: the detail of each provision (official text
and its children) is built once, however many citations point to it or list it as a candidate.
"""

from ipsis.api import schemas as e
from ipsis.api.texts import STATE_LABELS
from ipsis.citations.writing import write_id
from ipsis.domain import ErrorType, ValidationResult
from ipsis.validator.corrections import CheckedText, count_by_state
from ipsis.validator.explanations import ERROR_NAMES, WARNING_NAMES
from ipsis.validator.index import BaseIndex

MAX_DETAIL_LINES = 300  # RN-602: official text in the detail (long articles are cut)


class VerificationSerializer:
    def __init__(self, index: BaseIndex) -> None:
        self.index = index
        self._details: dict[str, e.ProvisionDetail | None] = {}

    def response(self, verified: CheckedText) -> e.VerifyResponse:
        """RN-607: the summary counts the states of the citations shown."""
        return e.VerifyResponse(
            base_date=self.index.base_date,
            summary=count_by_state(verified.results),
            citations=[self.citation(r) for r in verified.results],
            corrected_text=verified.corrected_text,
        )

    def citation(self, result: ValidationResult) -> e.CitationOut:
        c = result.citation
        return e.CitationOut(
            start=c.start,
            end=c.end,
            span=c.span,
            extraction_method=c.extraction_method,
            state=result.state,
            label=STATE_LABELS[result.state],
            errors=[e.Named(code=t, name=ERROR_NAMES[t]) for t in result.errors],
            warnings=[e.Named(code=a, name=WARNING_NAMES[a]) for a in result.warnings],
            explanation=result.explanation,
            provision=self.detail(result.provision_id) if result.provision_id else None,
            correction=self._correction(result),
            candidates=[x for x in map(self.detail, result.candidates) if x is not None],
        )

    def detail(self, provision_id: str) -> e.ProvisionDetail | None:
        """RN-602: the provision's official text, built once per response."""
        if provision_id not in self._details:
            self._details[provision_id] = self._build_detail(provision_id)
        return self._details[provision_id]

    @staticmethod
    def _correction(result: ValidationResult) -> e.CorrectionOut | None:
        """RN-502: the span to replace; in T5, only the quoted text."""
        if result.correction is None:
            return None
        c = result.citation
        start, end = c.start, c.end
        if result.correction.reason is ErrorType.T5:
            assert c.quoted_text_start is not None and c.quoted_text_end is not None
            start, end = c.quoted_text_start, c.quoted_text_end
        return e.CorrectionOut(
            original=result.correction.original,
            new=result.correction.new,
            reason=result.correction.reason,
            provision_id=result.correction.provision_id,
            start=start,
            end=end,
        )

    def _build_detail(self, provision_id: str) -> e.ProvisionDetail | None:
        provision = self.index.provisions.get(provision_id)
        if provision is None:
            return None
        statute = self.index.statutes[provision.statute_id]
        lines: list[e.DetailLine] = []
        stack = [(provision_id, 0)]
        total = 0
        while stack:
            current, level = stack.pop()
            total += 1
            if len(lines) < MAX_DETAIL_LINES:
                x = self.index.provisions[current]
                lines.append(e.DetailLine(id=current, label=x.label, text=x.text, level=level))
            stack.extend((f, level + 1) for f in reversed(self.index.children.get(current, [])))
        return e.ProvisionDetail(
            id=provision_id,
            written=write_id(provision_id),
            statute=statute.name,
            status=provision.status,
            source_url=statute.url,
            lines=lines,
            omitted_lines=total - len(lines),
        )
