"""Coleta das fontes oficiais (RN-104), com cache local fora do git."""

import hashlib
import json
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import httpx

# RN-104: só valem fontes oficiais (Planalto, Senado, LexML e Câmara).
DOMINIOS_OFICIAIS = (
    "planalto.gov.br",
    "senado.leg.br",
    "normas.leg.br",
    "lexml.gov.br",
    "camara.leg.br",
)

TIMEOUT_SEGUNDOS = 300.0
FUSO_FONTES = ZoneInfo("America/Sao_Paulo")


def hoje_no_brasil() -> date:
    """Data corrente no fuso das fontes oficiais (data de coleta, RN-104)."""
    return datetime.now(FUSO_FONTES).date()


class FonteNaoOficial(ValueError):
    """RN-104: URL fora dos domínios oficiais."""


def exigir_fonte_oficial(url: str) -> None:
    """RN-104: rejeita URL que não seja https de um domínio oficial."""
    partes = urlsplit(url)
    host = (partes.hostname or "").lower()
    oficial = any(host == d or host.endswith("." + d) for d in DOMINIOS_OFICIAIS)
    if partes.scheme != "https" or not oficial:
        raise FonteNaoOficial(f"fonte não oficial (RN-104): {url}")


@dataclass(frozen=True, slots=True)
class Coleta:
    """Conteúdo bruto de uma fonte, com a data da coleta e o hash (RN-104)."""

    url: str
    conteudo: bytes
    data_coleta: date
    hash_sha256: str


class CacheInvalido(RuntimeError):
    """O cache não tem metadados de coleta válidos para esta URL."""


def _hash(conteudo: bytes) -> str:
    return hashlib.sha256(conteudo).hexdigest()


def metadados_do_cache(cache: Path) -> Path:
    """Arquivo lateral com URL, data de coleta e hash do bruto em cache."""
    return cache.with_name(cache.name + ".coleta.json")


def _ler_cache(url: str, cache: Path) -> Coleta:
    lateral = metadados_do_cache(cache)
    if not cache.exists() or not lateral.exists():
        raise CacheInvalido(f"cache sem metadados de coleta: {cache}")
    meta = json.loads(lateral.read_text(encoding="utf-8"))
    conteudo = cache.read_bytes()
    if meta.get("url") != url or meta.get("hash_sha256") != _hash(conteudo):
        raise CacheInvalido(f"cache não corresponde à URL ou ao hash registrados: {cache}")
    return Coleta(url, conteudo, date.fromisoformat(meta["data_coleta"]), meta["hash_sha256"])


def baixar(url: str, cache: Path, *, usar_cache: bool = False, hoje: date | None = None) -> Coleta:
    """RN-104: baixa a fonte oficial e grava o bruto em `cache`, com URL, data e hash ao lado.

    Com `usar_cache`, reaproveita o bruto já baixado, com a data da coleta original (RN-109).
    """
    exigir_fonte_oficial(url)
    if usar_cache:
        return _ler_cache(url, cache)

    resposta = httpx.get(url, timeout=TIMEOUT_SEGUNDOS, follow_redirects=False)
    resposta.raise_for_status()
    coleta = Coleta(url, resposta.content, hoje or hoje_no_brasil(), _hash(resposta.content))
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_bytes(coleta.conteudo)
    metadados_do_cache(cache).write_text(
        json.dumps(
            {
                "url": url,
                "data_coleta": coleta.data_coleta.isoformat(),
                "hash_sha256": coleta.hash_sha256,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return coleta
