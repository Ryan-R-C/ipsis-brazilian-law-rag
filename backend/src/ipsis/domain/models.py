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
    nome: str
    tipo: StatuteType
    numero: int | None
    data: date
    urn: str
    revogado: bool
    fonte: str
    url: str
    data_coleta: date
    # Extra: SHA-256 of the raw content downloaded from the source (traceability of the fetch).
    hash_fonte: str = ""


@dataclass(frozen=True, slots=True)
class Provision:
    """RN-105 to RN-107 (`Dispositivo` in the RN); ID in the RN-303 format."""

    id: str
    diploma_id: str
    pai_id: str | None
    ordem: int
    rotulo: str
    texto: str
    status: ProvisionStatus
    revogado_por: str | None = None
    alterado_por: str | None = None
    data_ultima_alteracao: date | None = None
    # Extras:
    nivel: ProvisionLevel = ProvisionLevel.ARTICLE
    id_fonte: str = ""  # the provision's identifier in the source, for tracing
    anotacoes: tuple[str, ...] = ()  # raw annotations from the source, outside the text


@dataclass(frozen=True, slots=True)
class AmendmentBlock:
    """RN-105 v1.4: text of another norm reproduced in the provision that amends it.

    It stays outside the base of provisions; the validator uses it to block corrections (RN-402).
    """

    diploma_id: str
    dispositivo_id: str  # provision of the base that contains the block
    id_fonte: str  # the block's identifier in the source
    texto: str  # full text of the reproduced provisions, in order and without labels


@dataclass(frozen=True, slots=True)
class Citation:
    """RN section 4 (`Citacao` in the RN); extraction in RN-2xx."""

    inicio: int
    fim: int
    trecho: str
    tipo: CitationType
    diploma_escrito: str | None
    dispositivo_escrito: str | None
    texto_citado: str | None
    metodo_extracao: ExtractionMethod
    # Position of the quoted text in the analyzed text (outside the minimum contract): the T5
    # correction replaces only this span (RN-505).
    inicio_texto_citado: int | None = None
    fim_texto_citado: int | None = None


@dataclass(frozen=True, slots=True)
class Correction:
    """RN-502."""

    original: str
    novo: str
    motivo: ErrorType
    dispositivo_id: str


@dataclass(frozen=True, slots=True)
class ValidationResult:
    """RN section 4 (`ResultadoValidacao` in the RN); validation in RN-4xx."""

    citacao: Citation
    estado: CitationState
    erros: tuple[ErrorType, ...] = ()
    dispositivo_id: str | None = None
    dispositivo_trecho_id: str | None = None  # RN-402, step 5a
    correcao: Correction | None = None
    candidatos: tuple[str, ...] = ()
    avisos: tuple[ValidationWarning, ...] = ()
    explicacao: str = ""
    experimental_t8: dict[str, Any] | None = field(default=None)
