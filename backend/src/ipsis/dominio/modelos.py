"""Modelo de dados (RN seção 4). A seção 4 é contrato mínimo; campos extras estão comentados."""

from dataclasses import dataclass, field
from datetime import date
from typing import Any

from ipsis.dominio.enums import (
    Aviso,
    EstadoCitacao,
    MetodoExtracao,
    NivelDispositivo,
    StatusDispositivo,
    TipoCitacao,
    TipoDiploma,
    TipoErro,
)


@dataclass(frozen=True, slots=True)
class Diploma:
    """RN-101 a RN-104."""

    id: str
    nome: str
    tipo: TipoDiploma
    numero: int | None
    data: date
    urn: str
    revogado: bool
    fonte: str
    url: str
    data_coleta: date
    # Extra: hash SHA-256 do conteúdo bruto baixado da fonte (rastreabilidade da coleta).
    hash_fonte: str = ""


@dataclass(frozen=True, slots=True)
class Dispositivo:
    """RN-105 a RN-107; ID no formato da RN-303."""

    id: str
    diploma_id: str
    pai_id: str | None
    ordem: int
    rotulo: str
    texto: str
    status: StatusDispositivo
    revogado_por: str | None = None
    alterado_por: str | None = None
    data_ultima_alteracao: date | None = None
    # Extras:
    nivel: NivelDispositivo = NivelDispositivo.ARTIGO
    id_fonte: str = ""  # identificador do dispositivo na fonte, para rastreio
    anotacoes: tuple[str, ...] = ()  # anotações brutas da fonte, fora do texto


@dataclass(frozen=True, slots=True)
class BlocoAlteracao:
    """RN-105 v1.4: texto de outra norma reproduzido no dispositivo que a altera.

    Fica fora da base de dispositivos; o validador o usa para bloquear correções (RN-402).
    """

    diploma_id: str
    dispositivo_id: str  # dispositivo da base que contém o bloco
    id_fonte: str  # identificador do bloco na fonte
    texto: str  # texto integral dos dispositivos reproduzidos, em ordem e sem rótulos


@dataclass(frozen=True, slots=True)
class Citacao:
    """RN seção 4; extração nas RN-2xx."""

    inicio: int
    fim: int
    trecho: str
    tipo: TipoCitacao
    diploma_escrito: str | None
    dispositivo_escrito: str | None
    texto_citado: str | None
    metodo_extracao: MetodoExtracao
    # Posição do texto citado no texto analisado (fora do contrato mínimo): a correção do T5
    # troca só esse intervalo (RN-505).
    inicio_texto_citado: int | None = None
    fim_texto_citado: int | None = None


@dataclass(frozen=True, slots=True)
class Correcao:
    """RN-502."""

    original: str
    novo: str
    motivo: TipoErro
    dispositivo_id: str


@dataclass(frozen=True, slots=True)
class ResultadoValidacao:
    """RN seção 4; validação nas RN-4xx."""

    citacao: Citacao
    estado: EstadoCitacao
    erros: tuple[TipoErro, ...] = ()
    dispositivo_id: str | None = None
    dispositivo_trecho_id: str | None = None  # RN-402, passo 5a
    correcao: Correcao | None = None
    candidatos: tuple[str, ...] = ()
    avisos: tuple[Aviso, ...] = ()
    explicacao: str = ""
    experimental_t8: dict[str, Any] | None = field(default=None)
