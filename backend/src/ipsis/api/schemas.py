"""Shape of the API requests and responses (RN-602, RN-607).

The fields are in English; the JSON keys are the API contract and keep their Portuguese names,
given as each field's alias. Requests accept only the alias. Responses are built in code by
field name and serialized by alias (FastAPI does it for a `response_model`; elsewhere, call
`model_dump(by_alias=True)`).
"""

from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from ipsis.api.report_store import Action
from ipsis.domain import CitationState, ErrorType, ExtractionMethod, ProvisionStatus


class StrictRequest(BaseModel):
    """A request: unknown keys are refused, and only the JSON key (the alias) is accepted."""

    model_config = ConfigDict(extra="forbid")


class ResponseModel(BaseModel):
    """A response: built by field name, serialized by alias."""

    model_config = ConfigDict(validate_by_name=True, validate_by_alias=True)


class VerifyRequest(StrictRequest):
    text: str = Field(alias="texto")


class AskRequest(StrictRequest):
    question: str = Field(alias="pergunta")


class ReportRequest(StrictRequest):
    """RN-703: only these fields; no text."""

    provision_id: str = Field(
        alias="dispositivo_id", max_length=80, pattern=r"^[A-Z0-9_]+:[A-Za-z0-9.]+$"
    )
    state: CitationState = Field(alias="estado")
    errors: list[ErrorType] = Field(alias="erros", max_length=9)
    action: Action = Field(alias="acao")


class StatuteInfo(ResponseModel):
    id: str
    name: str = Field(alias="nome")
    url: str
    collected_on: date = Field(alias="data_coleta")


class LabeledState(ResponseModel):
    state: CitationState = Field(alias="estado")
    label: str = Field(alias="rotulo")


class BaseResponse(ResponseModel):
    base_date: date | None = Field(alias="data_base")  # RN-109, RN-603
    statutes: list[StatuteInfo] = Field(alias="diplomas")
    states: list[LabeledState] = Field(alias="estados")  # RN-601
    results_notice: str = Field(alias="aviso_resultados")  # RN-604
    privacy_notice: str = Field(alias="aviso_privacidade")  # RN-702
    max_characters: int = Field(alias="limite_caracteres")  # RN-704
    ask_available: bool = Field(alias="perguntar_disponivel")  # RN-706
    # RN-706: without the LLM, Verificar texto extracts by rules only.
    llm_extraction: bool = Field(alias="extracao_llm")
    llm_notice: str | None = Field(alias="aviso_llm")  # RN-706: the message when the LLM is off


class DetailLine(ResponseModel):
    """One provision of the official text: label, text and depth below the cited one."""

    id: str
    label: str = Field(alias="rotulo")
    text: str = Field(alias="texto")
    level: int = Field(alias="nivel")


class ProvisionDetail(ResponseModel):
    """RN-602: official text and link to the source."""

    id: str
    written: str = Field(alias="escrito")
    statute: str = Field(alias="diploma")
    status: ProvisionStatus
    source_url: str = Field(alias="url_fonte")
    lines: list[DetailLine] = Field(alias="linhas")
    omitted_lines: int = Field(default=0, alias="linhas_omitidas")


class Named(ResponseModel):
    code: str = Field(alias="codigo")
    name: str = Field(alias="nome")


class CorrectionOut(ResponseModel):
    """RN-502: original and new; `start` and `end` say where the original is in the text sent."""

    original: str
    new: str = Field(alias="novo")
    reason: ErrorType = Field(alias="motivo")
    provision_id: str = Field(alias="dispositivo_id")
    start: int = Field(alias="inicio")
    end: int = Field(alias="fim")


class CitationOut(ResponseModel):
    start: int = Field(alias="inicio")
    end: int = Field(alias="fim")
    span: str = Field(alias="trecho")
    extraction_method: ExtractionMethod = Field(alias="metodo_extracao")
    state: CitationState = Field(alias="estado")
    label: str = Field(alias="rotulo")
    errors: list[Named] = Field(alias="erros")
    warnings: list[Named] = Field(alias="avisos")
    explanation: str = Field(alias="explicacao")
    provision: ProvisionDetail | None = Field(alias="dispositivo")
    correction: CorrectionOut | None = Field(alias="correcao")
    candidates: list[ProvisionDetail] = Field(alias="candidatos")


class VerifyResponse(ResponseModel):
    base_date: date | None = Field(alias="data_base")
    summary: dict[CitationState, int] = Field(alias="resumo")  # RN-607
    citations: list[CitationOut] = Field(alias="citacoes")
    corrected_text: str = Field(alias="texto_corrigido")  # RN-505
