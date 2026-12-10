"""Citation normalization (RN-301 to RN-305)."""

from dataclasses import dataclass, replace
from datetime import date

from ipsis.citations.provisions import ProvisionReader, segments
from ipsis.citations.statutes import WrittenNorm, resolve_statute
from ipsis.citations.text import fold
from ipsis.clock import today_in_brazil
from ipsis.domain import Citation, CitationType

__all__ = ["NormalizedCitation", "WrittenNorm", "normalize_citation", "read_provision"]


@dataclass(frozen=True, slots=True)
class NormalizedCitation:
    """A citation with its statute resolved and its canonical ID. An extra type (section 4 is a
    minimum contract): it carries what the validator needs for steps 1 and 3a and for the T2 of
    an invalid Roman numeral (RN-402)."""

    citation: Citation
    statute_id: str | None = None  # RN-301: resolved by the dictionary or by type+number+year
    norm: WrittenNorm | None = None  # written by number, without an RN-101/102 statute
    unknown_alias: bool = False  # RN-402, step 1d
    possible_statutes: tuple[str, ...] = ()  # RN-402, step 1e
    path: str | None = None  # canonical ID without the statute (RN-303)
    alternative_path: str | None = None  # reading at the correct level (RN-305)
    impossible_hierarchy: bool = False  # RN-305
    invalid_roman: bool = False  # RN-304: the citation gets T2
    # Written provision that does not read as a provision (e.g. from the LLM): in doubt,
    # DIVERGENTE (RN-503). The rule extraction does not produce this case.
    unreadable_provision: bool = False
    # RN-302 v1.6: chained suffix ("art. 359-M-A"), with no RN-303 ID (RN-402: FORA_DA_BASE).
    chained_suffix: bool = False

    @property
    def provision_id(self) -> str | None:
        if self.statute_id is None or self.path is None:
            return None
        return f"{self.statute_id}:{self.path}"

    @property
    def alternative_reading_id(self) -> str | None:
        if self.statute_id is None or self.alternative_path is None:
            return None
        return f"{self.statute_id}:{self.alternative_path}"


def read_provision(written: str) -> tuple[str | None, str | None, bool, bool, bool] | None:
    """Reads a `dispositivo_escrito` of a single provision. Returns (path, alternative,
    impossible hierarchy, invalid Roman numeral, chained suffix), or None if it is not a
    recognizable provision."""
    text = written.strip()
    reader = ProvisionReader(fold(text), text)
    chain = reader.chain(0, len(text))
    if chain is None or chain.end != len(text):
        return None
    paths = chain.paths(max_range=1)
    if len(paths) != 1:
        return None
    s = segments(paths[0])
    return s.path, s.alternative, s.impossible_hierarchy, s.invalid_roman, s.chained_suffix


def normalize_citation(citation: Citation, *, today: date | None = None) -> NormalizedCitation:
    """RN-301 to RN-305."""
    d = resolve_statute(citation.diploma_escrito, today or today_in_brazil())
    base = NormalizedCitation(
        citation,
        statute_id=d.statute_id,
        norm=d.norm,
        unknown_alias=d.unknown_alias,
        possible_statutes=d.possible_statutes,
    )
    if citation.tipo is CitationType.GENERIC or citation.dispositivo_escrito is None:
        return base
    parsed = read_provision(citation.dispositivo_escrito)
    if parsed is None:
        return replace(base, unreadable_provision=True)
    path, alternative, impossible, invalid, chained = parsed
    return replace(
        base,
        path=path,
        alternative_path=alternative,
        impossible_hierarchy=impossible,
        invalid_roman=invalid,
        chained_suffix=chained,
    )
