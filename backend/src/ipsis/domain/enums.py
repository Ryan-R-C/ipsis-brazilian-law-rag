"""Enumerações do domínio, com os nomes exatos da especificação (RN seções 2 e 4)."""

from enum import StrEnum


class TipoDiploma(StrEnum):
    """RN seção 4, `Diploma.tipo`."""

    CONSTITUICAO = "CONSTITUICAO"
    LEI = "LEI"
    LEI_COMPLEMENTAR = "LEI_COMPLEMENTAR"
    DECRETO_LEI = "DECRETO_LEI"


class StatusDispositivo(StrEnum):
    """RN-106."""

    VIGENTE = "VIGENTE"
    REVOGADO = "REVOGADO"
    VETADO = "VETADO"


class NivelDispositivo(StrEnum):
    """RN-105 e RN-303: níveis armazenados, até o item."""

    ARTIGO = "ARTIGO"
    PARAGRAFO = "PARAGRAFO"
    INCISO = "INCISO"
    ALINEA = "ALINEA"
    ITEM = "ITEM"


class TipoCitacao(StrEnum):
    """RN seção 4, `Citacao.tipo`; RN-207."""

    ESPECIFICA = "ESPECIFICA"
    GENERICA = "GENERICA"


class MetodoExtracao(StrEnum):
    """RN-201."""

    REGRA = "REGRA"
    LLM = "LLM"


class EstadoCitacao(StrEnum):
    """RN seção 4, `ResultadoValidacao.estado`; RN-601."""

    CONFERIDA = "CONFERIDA"
    CORRIGIDA = "CORRIGIDA"
    DIVERGENTE = "DIVERGENTE"
    FORA_DA_BASE = "FORA_DA_BASE"
    REFERENCIA_GENERICA = "REFERENCIA_GENERICA"


class TipoErro(StrEnum):
    """RN seção 2."""

    T1 = "T1"
    T2 = "T2"
    T3 = "T3"
    T4 = "T4"
    T5 = "T5"
    T6 = "T6"
    T7 = "T7"
    T8 = "T8"
    T9 = "T9"


class Aviso(StrEnum):
    """RN seção 4, `ResultadoValidacao.avisos`."""

    ALTERACAO_RECENTE = "ALTERACAO_RECENTE"
    VERIFICACAO_INCOMPLETA = "VERIFICACAO_INCOMPLETA"
    REDACAO_ALTERADA = "REDACAO_ALTERADA"
