"""Domain enumerations (RN sections 2 and 4).

The stored values are the specification's names and never change (they are data). The member
names are English, except the citation states, the error types and the warnings, which keep the
RN names.
"""

from enum import StrEnum


class StatuteType(StrEnum):
    """RN section 4, `Diploma.tipo`."""

    CONSTITUTION = "CONSTITUICAO"
    LAW = "LEI"
    COMPLEMENTARY_LAW = "LEI_COMPLEMENTAR"
    DECREE_LAW = "DECRETO_LEI"


class ProvisionStatus(StrEnum):
    """RN-106."""

    IN_FORCE = "VIGENTE"
    REPEALED = "REVOGADO"
    VETOED = "VETADO"


class ProvisionLevel(StrEnum):
    """RN-105 and RN-303: stored levels, down to the item."""

    ARTICLE = "ARTIGO"
    PARAGRAPH = "PARAGRAFO"
    CLAUSE = "INCISO"
    SUBCLAUSE = "ALINEA"
    ITEM = "ITEM"


class CitationType(StrEnum):
    """RN section 4, `Citacao.tipo`; RN-207."""

    SPECIFIC = "ESPECIFICA"
    GENERIC = "GENERICA"


class ExtractionMethod(StrEnum):
    """RN-201."""

    RULE = "REGRA"
    LLM = "LLM"


class CitationState(StrEnum):
    """RN section 4, `ResultadoValidacao.estado`; RN-601."""

    CONFERIDA = "CONFERIDA"
    CORRIGIDA = "CORRIGIDA"
    DIVERGENTE = "DIVERGENTE"
    FORA_DA_BASE = "FORA_DA_BASE"
    REFERENCIA_GENERICA = "REFERENCIA_GENERICA"


class ErrorType(StrEnum):
    """RN section 2."""

    T1 = "T1"
    T2 = "T2"
    T3 = "T3"
    T4 = "T4"
    T5 = "T5"
    T6 = "T6"
    T7 = "T7"
    T8 = "T8"
    T9 = "T9"


class ValidationWarning(StrEnum):
    """RN section 4, `ResultadoValidacao.avisos`."""

    ALTERACAO_RECENTE = "ALTERACAO_RECENTE"
    VERIFICACAO_INCOMPLETA = "VERIFICACAO_INCOMPLETA"
    REDACAO_ALTERADA = "REDACAO_ALTERADA"
