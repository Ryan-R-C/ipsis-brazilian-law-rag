"""Coleta das fontes oficiais (RN-104), com cache local fora do git."""

import hashlib
import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import httpx

from ipsis.clock import today_in_brazil
from ipsis.official_sources import require_official_source

TIMEOUT_SEGUNDOS = 300.0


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
    require_official_source(url)
    if usar_cache:
        return _ler_cache(url, cache)

    resposta = httpx.get(url, timeout=TIMEOUT_SEGUNDOS, follow_redirects=False)
    resposta.raise_for_status()
    coleta = Coleta(url, resposta.content, hoje or today_in_brazil(), _hash(resposta.content))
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


class FonteLocalInvalida(RuntimeError):
    """Arquivo de `dados/fontes/` ausente, fora do manifesto ou com hash diferente."""


@dataclass(frozen=True, slots=True)
class FonteLocal:
    """Texto e metadados de um diploma guardados em `dados/fontes/` (etapa 2b)."""

    texto: Coleta
    metadados: Coleta


def _ler_local(dir_fontes: Path, registro: dict[str, str]) -> Coleta:
    require_official_source(registro["url"])
    caminho = dir_fontes / registro["arquivo"]
    if not caminho.is_file():
        raise FonteLocalInvalida(f"arquivo da fonte ausente: {caminho}")
    conteudo = caminho.read_bytes()
    if _hash(conteudo) != registro["sha256"]:
        raise FonteLocalInvalida(f"SHA-256 não confere com o manifesto: {caminho}")
    return Coleta(
        registro["url"], conteudo, date.fromisoformat(registro["data_coleta"]), registro["sha256"]
    )


def ler_fonte_local(dir_fontes: Path, diploma_id: str, url: str) -> FonteLocal:
    """RN-104 e RN-109: fonte coletada fora da nuvem, versionada com URL, data e SHA-256.

    A URL do manifesto tem de ser a do catálogo, e o hash de cada arquivo, o registrado.
    """
    manifesto = json.loads((dir_fontes / "manifesto.json").read_text(encoding="utf-8"))
    registro = manifesto["diplomas"].get(diploma_id)
    if registro is None:
        raise FonteLocalInvalida(f"{diploma_id} fora do manifesto de {dir_fontes}")
    if registro["url"] != url:
        raise FonteLocalInvalida(f"{diploma_id}: URL do manifesto difere do catálogo")
    return FonteLocal(
        _ler_local(dir_fontes, registro), _ler_local(dir_fontes, registro["metadados"])
    )
