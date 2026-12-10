"""Data model (RN section 4). Section 4 is a minimum contract; extra fields are commented.

The field names are the specification's, in Portuguese, and do not change with the code's
translation: those of `Statute`, `Provision` and `AmendmentBlock` are the keys of the JSON files
in `dados/base/` (written with `asdict`), and the others follow RN section 4 and the API
serialization.
"""

from dataclasses import dataclass, field
from datetime import date
from typing import Any

from ipsis.domain.enums import (
    CitationState,
    CitationType,
    ErrorType,
    ExtractionMethod,
    ProvisionLevel,
    ProvisionStatus,
    StatuteType,
    ValidationWarning,
)


@dataclass(frozen=True, slots=True)
class Statute:
    """RN-101 to RN-104 (`Diploma` in the RN)."""

    id: str
    name: str
    type: StatuteType
    number: int | None
    enacted_on: date
    urn: str
    repealed: bool
    source: str
    url: str
    collected_on: date
    # Extra: SHA-256 of the raw content downloaded from the source (traceability of the fetch).
    source_hash: str = ""


@dataclass(frozen=True, slots=True)
class Provision:
    """RN-105 to RN-107 (`Dispositivo` in the RN); ID in the RN-303 format."""

    id: str
    statute_id: str
    parent_id: str | None
    order: int
    label: str
    text: str
    status: ProvisionStatus
    repealed_by: str | None = None
    amended_by: str | None = None
    last_amended_on: date | None = None
    # Extras:
    level: ProvisionLevel = ProvisionLevel.ARTICLE
    source_id: str = ""  # the provision's identifier in the source, for tracing
    annotations: tuple[str, ...] = ()  # raw annotations from the source, outside the text


@dataclass(frozen=True, slots=True)
class AmendmentBlock:
    """RN-105 v1.4: text of another norm reproduced in the provision that amends it.

    It stays outside the base of provisions; the validator uses it to block corrections (RN-402).
    """

    statute_id: str
    provision_id: str  # provision of the base that contains the block
    source_id: str  # the block's identifier in the source
    text: str  # full text of the reproduced provisions, in order and without labels


@dataclass(frozen=True, slots=True)
class Citation:
    """RN section 4 (`Citacao` in the RN); extraction in RN-2xx."""

    start: int
    end: int
    span: str
    type: CitationType
    written_statute: str | None
    written_provision: str | None
    quoted_text: str | None
    extraction_method: ExtractionMethod
    # Position of the quoted text in the analyzed text (outside the minimum contract): the T5
    # correction replaces only this span (RN-505).
    quoted_text_start: int | None = None
    quoted_text_end: int | None = None


@dataclass(frozen=True, slots=True)
class Correction:
    """RN-502."""

    original: str
    new: str
    reason: ErrorType
    provision_id: str


@dataclass(frozen=True, slots=True)
class ValidationResult:
    """RN section 4 (`ResultadoValidacao` in the RN); validation in RN-4xx."""

    citation: Citation
    state: CitationState
    errors: tuple[ErrorType, ...] = ()
    provision_id: str | None = None
    quoted_text_provision_id: str | None = None  # RN-402, step 5a
    correction: Correction | None = None
    candidates: tuple[str, ...] = ()
    warnings: tuple[ValidationWarning, ...] = ()
    explanation: str = ""
    experimental_t8: dict[str, Any] | None = field(default=None)
