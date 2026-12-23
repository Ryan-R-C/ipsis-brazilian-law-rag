"""RN-704: who the client is and whether a request fits the usage limits."""

import ipaddress

from fastapi import Request
from fastapi.responses import JSONResponse

from ipsis.api.context import ApiContext
from ipsis.api.texts import DAILY_LIMIT, INPUT_TOO_LONG

# Key used when the server does not know the client address (only counted, never shown).
UNKNOWN_CLIENT = "unknown"


def client_ip(request: Request, trust_proxy: bool) -> str:
    """RN-704. Behind a trusted proxy, the last address of X-Forwarded-For is the one the proxy
    saw; the earlier ones may have been written by the client."""
    ip = request.client.host if request.client else UNKNOWN_CLIENT
    if trust_proxy:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            ip = forwarded.split(",")[-1].strip()
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    if address.version == 6 and address.ipv4_mapped is not None:
        # A dual-stack socket reports IPv4 clients as ::ffff:a.b.c.d, and all of them share one
        # /64: count them by their IPv4 address.
        return str(address.ipv4_mapped)
    if address.version == 6:  # a /64 usually belongs to a single client
        return str(ipaddress.ip_network(f"{address}/64", strict=False))
    return str(address)


def refuse_over_limit(ctx: ApiContext, request: Request, size: int) -> JSONResponse | None:
    """RN-704: the daily limit per IP covers both tabs, and so does the character limit. An
    input that is too long is refused before it counts toward the daily limit."""
    max_chars = ctx.validator.config.max_input_characters
    if size > max_chars:
        return JSONResponse({"detalhe": INPUT_TOO_LONG.format(limit=max_chars)}, status_code=413)
    if not ctx.limit.register(client_ip(request, ctx.environment.trust_proxy)):
        message = DAILY_LIMIT.format(limit=ctx.limit.limit)
        return JSONResponse({"detalhe": message}, status_code=429)
    return None
