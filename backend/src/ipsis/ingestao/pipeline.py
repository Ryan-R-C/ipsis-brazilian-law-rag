"""Ingestão de um diploma: coleta, conversão, conferência e gravação (RN-103, RN-104, RN-109)."""

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any, Protocol

from ipsis.base.arquivos import escrever_diploma, escrever_relatorio
from ipsis.dominio import Diploma
from ipsis.ingestao.arvore_normas import (
    RelatorioIngestao,
    conferir_metadados,
    converter_arvore,
)
from ipsis.ingestao.catalogo import Adaptador, EntradaCatalogo
from ipsis.ingestao.coleta import Coleta, baixar


class IngestaoComErros(RuntimeError):
    """O relatório tem erros: só o relatório é gravado; a base do diploma fica como estava."""

    def __init__(self, relatorio: RelatorioIngestao) -> None:
        super().__init__(f"{relatorio.diploma_id}: {len(relatorio.erros)} erro(s) na ingestão")
        self.relatorio = relatorio


def _relatorio(relatorio: RelatorioIngestao, coleta: Coleta) -> dict[str, Any]:
    """Relatório com a identificação da coleta, para saber a que bruto ele se refere."""
    return {
        **asdict(relatorio),
        "data_coleta": coleta.data_coleta.isoformat(),
        "hash_fonte": coleta.hash_sha256,
    }


class Baixador(Protocol):
    def __call__(self, url: str, cache: Path, *, usar_cache: bool = False) -> Coleta: ...


def ingerir(
    entrada: EntradaCatalogo,
    dir_base: Path,
    dir_cache: Path,
    baixador: Baixador = baixar,
    *,
    usar_cache: bool = False,
) -> RelatorioIngestao:
    """Reconstrói um diploma na base.

    Metadados divergentes (RN-103) ou erros no relatório interrompem antes de gravar a base.
    """
    if entrada.adaptador is not Adaptador.ARVORE_NORMAS:
        raise NotImplementedError(f"adaptador {entrada.adaptador} ainda não implementado")

    coleta = baixador(entrada.url, dir_cache / f"{entrada.id}.json", usar_cache=usar_cache)
    resultado = converter_arvore(json.loads(coleta.conteudo), entrada)
    conferir_metadados(resultado.metadados, entrada)
    if resultado.relatorio.erros:
        # Faltar um dispositivo vigente abriria caminho para correção indevida (RN-402, 3b).
        escrever_relatorio(dir_base, entrada.id, _relatorio(resultado.relatorio, coleta))
        raise IngestaoComErros(resultado.relatorio)

    meta = resultado.metadados
    assert meta.tipo is not None  # garantido pela conferência
    diploma = Diploma(
        id=entrada.id,
        nome=entrada.nome,
        tipo=meta.tipo,
        numero=meta.numero,
        data=meta.data,
        urn=meta.urn,
        revogado=meta.revogado,
        fonte=entrada.fonte,
        url=coleta.url,
        data_coleta=coleta.data_coleta,
        hash_fonte=coleta.hash_sha256,
    )
    escrever_diploma(
        dir_base,
        diploma,
        resultado.dispositivos,
        _relatorio(resultado.relatorio, coleta),
        resultado.blocos,
    )
    return resultado.relatorio
