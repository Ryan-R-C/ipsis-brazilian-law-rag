"""Formato das requisições e respostas da API (RN-602, RN-607)."""

from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from ipsis.api.report_store import Acao
from ipsis.domain import CitationState, ErrorType, ExtractionMethod, ProvisionStatus


class Estrito(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PedidoVerificar(Estrito):
    texto: str


class PedidoPerguntar(Estrito):
    pergunta: str


class PedidoReporte(Estrito):
    """RN-703: só estes campos; nenhum texto."""

    dispositivo_id: str = Field(max_length=80, pattern=r"^[A-Z0-9_]+:[A-Za-z0-9.]+$")
    estado: CitationState
    erros: list[ErrorType] = Field(max_length=9)
    acao: Acao


class Diploma(BaseModel):
    id: str
    nome: str
    url: str
    data_coleta: date


class EstadoRotulado(BaseModel):
    estado: CitationState
    rotulo: str


class RespostaBase(BaseModel):
    data_base: date | None  # RN-109, RN-603
    diplomas: list[Diploma]
    estados: list[EstadoRotulado]  # RN-601
    aviso_resultados: str  # RN-604
    aviso_privacidade: str  # RN-702
    limite_caracteres: int  # RN-704
    perguntar_disponivel: bool  # RN-706
    extracao_llm: bool  # RN-706: sem o LLM, o Verificar texto extrai só por regras
    aviso_llm: str | None  # RN-706: a mensagem quando o LLM está desligado


class Linha(BaseModel):
    """Um dispositivo do texto oficial: o rótulo, o texto e a profundidade abaixo do citado."""

    id: str
    rotulo: str
    texto: str
    nivel: int


class DispositivoDetalhe(BaseModel):
    """RN-602: texto oficial e link para a fonte."""

    id: str
    escrito: str
    diploma: str
    status: ProvisionStatus
    url_fonte: str
    linhas: list[Linha]
    linhas_omitidas: int = 0


class Nomeado(BaseModel):
    codigo: str
    nome: str


class CorrecaoSaida(BaseModel):
    """RN-502: original e novo; `inicio` e `fim` dizem onde o original está no texto enviado."""

    original: str
    novo: str
    motivo: ErrorType
    dispositivo_id: str
    inicio: int
    fim: int


class CitacaoSaida(BaseModel):
    inicio: int
    fim: int
    trecho: str
    metodo_extracao: ExtractionMethod
    estado: CitationState
    rotulo: str
    erros: list[Nomeado]
    avisos: list[Nomeado]
    explicacao: str
    dispositivo: DispositivoDetalhe | None
    correcao: CorrecaoSaida | None
    candidatos: list[DispositivoDetalhe]


class RespostaVerificar(BaseModel):
    data_base: date | None
    resumo: dict[CitationState, int]  # RN-607
    citacoes: list[CitacaoSaida]
    texto_corrigido: str  # RN-505
