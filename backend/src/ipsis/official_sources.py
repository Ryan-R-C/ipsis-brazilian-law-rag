"""RN-104: only official sources count (Planalto, Senado, LexML and Câmara)."""

from urllib.parse import urlsplit

OFFICIAL_DOMAINS = (
    "planalto.gov.br",
    "senado.leg.br",
    "normas.leg.br",
    "lexml.gov.br",
    "camara.leg.br",
)


class UnofficialSource(ValueError):
    """RN-104: URL outside the official domains."""


def require_official_source(url: str) -> None:
    """RN-104: rejects any URL that is not https on an official domain."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    official = any(host == d or host.endswith("." + d) for d in OFFICIAL_DOMAINS)
    if parts.scheme != "https" or not official:
        raise UnofficialSource(f"fonte não oficial (RN-104): {url}")
