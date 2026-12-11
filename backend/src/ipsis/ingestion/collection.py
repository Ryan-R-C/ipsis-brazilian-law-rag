"""Fetching of the official sources (RN-104), with a local cache outside git."""

import hashlib
import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import httpx

from ipsis.clock import today_in_brazil
from ipsis.official_sources import require_official_source

TIMEOUT_SECONDS = 300.0


@dataclass(frozen=True, slots=True)
class FetchedSource:
    """Raw content of a source, with the fetch date and the hash (RN-104)."""

    url: str
    content: bytes
    collected_on: date
    hash_sha256: str


class InvalidCache(RuntimeError):
    """The cache has no valid fetch metadata for this URL."""


def _hash(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def cache_metadata_path(cache: Path) -> Path:
    """Sidecar file with the URL, fetch date and hash of the cached raw source."""
    return cache.with_name(cache.name + ".coleta.json")


def _read_cache(url: str, cache: Path) -> FetchedSource:
    sidecar = cache_metadata_path(cache)
    if not cache.exists() or not sidecar.exists():
        raise InvalidCache(f"cache sem metadados de coleta: {cache}")
    meta = json.loads(sidecar.read_text(encoding="utf-8"))
    content = cache.read_bytes()
    if meta.get("url") != url or meta.get("hash_sha256") != _hash(content):
        raise InvalidCache(f"cache não corresponde à URL ou ao hash registrados: {cache}")
    return FetchedSource(url, content, date.fromisoformat(meta["data_coleta"]), meta["hash_sha256"])


def download(
    url: str, cache: Path, *, use_cache: bool = False, today: date | None = None
) -> FetchedSource:
    """RN-104: downloads the official source and writes the raw content to `cache`, with the URL,
    date and hash beside it.

    With `use_cache`, reuses the raw content already downloaded, with the original fetch date
    (RN-109).
    """
    require_official_source(url)
    if use_cache:
        return _read_cache(url, cache)

    response = httpx.get(url, timeout=TIMEOUT_SECONDS, follow_redirects=False)
    response.raise_for_status()
    fetched = FetchedSource(
        url, response.content, today or today_in_brazil(), _hash(response.content)
    )
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_bytes(fetched.content)
    cache_metadata_path(cache).write_text(
        json.dumps(
            {
                "url": url,
                "data_coleta": fetched.collected_on.isoformat(),
                "hash_sha256": fetched.hash_sha256,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return fetched


class InvalidLocalSource(RuntimeError):
    """A file of `dados/fontes/` missing, outside the manifest or with a different hash."""


@dataclass(frozen=True, slots=True)
class LocalSource:
    """Text and metadata of a statute kept in `dados/fontes/` (stage 2b)."""

    text: FetchedSource
    metadata: FetchedSource


def _read_local(sources_dir: Path, record: dict[str, str]) -> FetchedSource:
    require_official_source(record["url"])
    path = sources_dir / record["arquivo"]
    if not path.is_file():
        raise InvalidLocalSource(f"arquivo da fonte ausente: {path}")
    content = path.read_bytes()
    if _hash(content) != record["sha256"]:
        raise InvalidLocalSource(f"SHA-256 não confere com o manifesto: {path}")
    return FetchedSource(
        record["url"], content, date.fromisoformat(record["data_coleta"]), record["sha256"]
    )


def read_local_source(sources_dir: Path, statute_id: str, url: str) -> LocalSource:
    """RN-104 and RN-109: a source fetched outside the cloud, versioned with URL, date and SHA-256.

    The manifest's URL must be the catalog's, and each file's hash the recorded one.
    """
    manifest = json.loads((sources_dir / "manifesto.json").read_text(encoding="utf-8"))
    record = manifest["diplomas"].get(statute_id)
    if record is None:
        raise InvalidLocalSource(f"{statute_id} fora do manifesto de {sources_dir}")
    if record["url"] != url:
        raise InvalidLocalSource(f"{statute_id}: URL do manifesto difere do catálogo")
    return LocalSource(
        _read_local(sources_dir, record), _read_local(sources_dir, record["metadados"])
    )
