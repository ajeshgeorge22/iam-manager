"""Removes secrets and obvious personal data before text is stored or sent to a model."""

import re

_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S)),
    ("token", re.compile(r"\beyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]*")),
    ("api key", re.compile(r"\b(?:sk-[\w-]{16,}|gh[pousr]_\w{20,}|xox[abprs]-[\w-]{10,}|AKIA[0-9A-Z]{16}|hvs\.[\w-]{20,})")),
    ("password", re.compile(r"(?i)\b(?:password|passwd|pwd|secret|api[_-]?key|client[_-]?secret)\b\s*[:=]\s*[^\s,;]{4,}")),
    ("connection string", re.compile(r"\b\w+://[^\s:/@]+:[^\s/@]+@[^\s]+")),
    ("email address", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")),
    ("national id", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
]


def redact(text: str) -> tuple[str, list[str]]:
    """Return the cleaned text and the kinds of data that were removed."""
    found: list[str] = []
    for label, pattern in _PATTERNS:
        text, count = pattern.subn(f"[removed {label}]", text)
        if count:
            found.append(label)
    return text, found
