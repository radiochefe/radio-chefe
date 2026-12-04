from __future__ import annotations

import ssl
import urllib.request


def contexto_ssl() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    try:
        import certifi

        ctx.load_verify_locations(certifi.where())
    except (ImportError, OSError):
        pass
    return ctx


def https() -> urllib.request.HTTPSHandler:
    return urllib.request.HTTPSHandler(context=contexto_ssl())
