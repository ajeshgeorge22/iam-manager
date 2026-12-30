"""One canonical form and one hash for everything that can be approved."""

import hashlib
import hmac
from typing import Any

import rfc8785


def canonical(content: Any) -> bytes:
    """RFC 8785 canonical JSON, so key order and spacing never change a hash."""
    return rfc8785.dumps(content)


def sha256_of(content: Any) -> str:
    return hashlib.sha256(canonical(content)).hexdigest()


def sign(key: str, body: bytes) -> str:
    return hmac.new(key.encode(), body, hashlib.sha256).hexdigest()


def verify(key: str, body: bytes, signature: str) -> bool:
    return hmac.compare_digest(sign(key, body), signature)
