"""Certificates that this installation trusts, in addition to the public ones."""

import ssl
from functools import lru_cache
from pathlib import Path

from iam_architect.core.config import settings


@lru_cache
def context() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    if settings().trust_dir:
        for path in sorted(Path(settings().trust_dir or "").glob("*.crt")):
            ctx.load_verify_locations(cafile=str(path))
    return ctx
