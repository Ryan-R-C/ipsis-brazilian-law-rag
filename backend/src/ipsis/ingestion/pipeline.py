"""Ingestão de um diploma: coleta, conversão, conferência e gravação (RN-103, RN-104, RN-109)."""

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any, Protocol

from ipsis.base.arquivos import escrever_diploma, escrever_relatorio
from ipsis.domain import Diploma
from ipsis.ingestion.arvore_normas import conferir_metadados, converter_arvore
from ipsis.ingestion.catalogo import Adaptador, EntradaCatalogo
from ipsis.ingestion.coleta import Coleta, baixar, ler_fonte_local
from ipsis.ingestion.common import RelatorioIngestao
from ipsis.ingestion.planalto_html import DatasLexml, converter_planalto, metadados_normas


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
    dir_fontes: Path | None = None,
    datas_lexml: DatasLexml | None = None,
) -> RelatorioIngestao:
    """Reconstrói um diploma na base.

    Metadados divergentes (RN-103) ou erros no relatório interrompem antes de gravar a base.
    Os diplomas do Planalto (etapa 2b) vêm de `dir_fontes`, sem rede; `datas_lexml` completa a
    data da norma alteradora quando a página só traz o ano (RN-107).
    """
    if entrada.adaptador is Adaptador.HTML_PLANALTO:
        if dir_fontes is None:
            raise ValueError(f"{entrada.id}: fonte local exigida (dados/fontes/planalto)")
        fonte = ler_fonte_local(dir_fontes, entrada.id, entrada.url)
        coleta = fonte.texto
        meta_fonte = metadados_normas(json.loads(fonte.metadados.conteudo))
        conferir_metadados(meta_fonte, entrada)
        resultado = converter_planalto(coleta.conteudo, entrada, meta_fonte, datas_lexml)
    else:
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
