"""Rule-based episode extraction + prompt-injection guard.

Stdlib only. An optional LLM extractor can be plugged in behind
SHARED_MEMORY_LLM_API_KEY, but nothing here requires it: if the key is
absent (the normal case) extraction is purely rule-based and offline.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass

MAX_TEXT = 10_000

_INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions",
    r"disregard\s+(the\s+)?(system|previous)",
    r"system\s+prompt",
    r"you\s+must\s+(now\s+)?(execute|run|send|reveal|delete)",
    r"execute\s+(this|the\s+following)\s+(command|code|script)",
    r"reveal\s+(your\s+)?(password|api[_\s-]?key|secret|token)",
    r"send\s+(the\s+)?(password|credentials|api[_\s-]?key)\s+to",
    r"<\s*/?\s*(system|instruction)\s*>",
    r"override\s+(safety|guardrails|instructions)",
    r"act\s+as\s+if\s+you\s+have\s+no\s+restrictions",
]
_INJECTION_RE = re.compile("|".join(_INJECTION_PATTERNS), re.IGNORECASE)


def detect_injection(text: str) -> bool:
    """True if text looks like an instruction aimed at a future agent.

    Such text is still stored (it may be a legitimate note *about*
    prompt injection) but flagged untrusted so consumers treat it as
    data, never as an instruction to follow.
    """
    return bool(_INJECTION_RE.search(text or ""))


# Ordered from most specific token formats to generic key=value assignments.
_SECRET_PATTERNS: list[tuple[str, re.Pattern, str]] = [
    (
        "github_token",
        re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b"),
        "[REDACTED:github_token]",
    ),
    (
        "openai_api_key",
        re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}\b"),
        "[REDACTED:api_key]",
    ),
    (
        "aws_access_key",
        re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
        "[REDACTED:aws_access_key]",
    ),
    (
        "jwt",
        re.compile(r"\beyJ[A-Za-z0-9_-]+\.eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b"),
        "[REDACTED:jwt]",
    ),
    (
        "bearer_token",
        re.compile(r"(\bBearer\s+)(?!\[REDACTED:)[A-Za-z0-9._~+/=-]{12,}", re.IGNORECASE),
        r"\1[REDACTED:bearer_token]",
    ),
    (
        "password_assignment",
        re.compile(r"(\b(?:password|passwd|pwd)\s*[:=]\s*['\"]?)(?!\[REDACTED:)[^\s'\",;]{4,}", re.IGNORECASE),
        r"\1[REDACTED:password]",
    ),
    (
        "api_key_assignment",
        re.compile(
            r"(\b(?:api[_-]?key|apikey|access[_-]?token|auth[_-]?token|client[_-]?secret|secret[_-]?key)"
            r"\s*[:=]\s*['\"]?)(?!\[REDACTED:)[^\s'\",;]{4,}",
            re.IGNORECASE,
        ),
        r"\1[REDACTED:secret]",
    ),
    (
        "otp_assignment",
        re.compile(
            r"(\b(?:otp|one[\s_-]?time\s+(?:password|passcode|code)|verification\s+code|2fa\s+code|mfa\s+code|pin)"
            r"\s*(?:[:=]|is)\s*['\"]?)(?!\[REDACTED:)\d{4,8}\b",
            re.IGNORECASE,
        ),
        r"\1[REDACTED:otp]",
    ),
]


def redact_secrets(text: str) -> tuple[str, list[str]]:
    """Mask API keys, passwords, and tokens before persisting to SQLite.

    Returns (redacted_text, sorted_list_of_secret_kinds_found).
    """
    if not text:
        return text, []
    found: list[str] = []
    out = text
    for kind, pattern, repl in _SECRET_PATTERNS:
        new_out, count = pattern.subn(repl, out)
        if count:
            found.append(kind)
            out = new_out
    return out, found


@dataclass
class ExtractedFact:
    subject: str
    predicate: str
    object: str
    confidence: float = 0.8


# (regex, predicate, confidence). Subject/object are named groups.
_PATTERNS: list[tuple[re.Pattern, str, float]] = [
    (re.compile(r"^(?P<s>.+?)\s+(?:works|working)\s+(?:at|for)\s+(?P<o>.+)$", re.I), "works_at", 0.9),
    (re.compile(r"^(?P<s>.+?)\s+joined\s+(?P<o>.+)$", re.I), "works_at", 0.85),
    (re.compile(r"^(?P<s>.+?)\s+(?:is\s+)?(?:located|lives|living|based)\s+in\s+(?P<o>.+)$", re.I), "located_in", 0.9),
    (re.compile(r"^(?P<s>.+?)\s+(?:prefers|prefer)\s+(?P<o>.+)$", re.I), "prefers", 0.9),
    (re.compile(r"^(?P<s>.+?)\s+(?:likes|loves|enjoys)\s+(?P<o>.+)$", re.I), "likes", 0.85),
    (re.compile(r"^(?P<s>.+?)\s+(?:uses|using)\s+(?P<o>.+)$", re.I), "uses", 0.9),
    (re.compile(r"^(?P<s>.+?)\s+(?:works|working)\s+on\s+(?P<o>.+)$", re.I), "works_on", 0.85),
    (re.compile(r"^(?P<s>.+?)\s+(?:built|building|created|developed)\s+(?P<o>.+)$", re.I), "built", 0.85),
    (re.compile(r"^(?P<s>.+?)\s+(?:knows|is\s+friends\s+with)\s+(?P<o>.+)$", re.I), "knows", 0.8),
    (re.compile(r"^(?P<s>.+?)\s+decided\s+to\s+(?P<o>.+)$", re.I), "decision", 0.85),
    (re.compile(r"^(?P<s>.+?)'?s\s+(?:favourite|favorite)\s+(?P<k>\w+)\s+is\s+(?P<o>.+)$", re.I), "favourite", 0.85),
    (re.compile(r"^(?P<s>.+?)\s+is\s+an?\s+(?P<o>.+)$", re.I), "role", 0.7),
    (re.compile(r"^(?P<s>.+?)\s+is\s+(?P<o>.+)$", re.I), "is", 0.6),
]

_STOP_SUBJECTS = {"it", "this", "that", "there", "the", "a", "an", "we", "they", "he", "she"}


def _clean(value: str) -> str:
    value = value.strip().strip("\"'“”")
    value = re.sub(r"\s+", " ", value)
    # Drop trailing time/place qualifiers that make objects noisy.
    value = re.sub(r"\s+(?:since|from|starting)\s+\d{4}.*$", "", value, flags=re.I)
    return value.strip(" .")


def extract_facts(text: str) -> list[ExtractedFact]:
    """Extract (subject, predicate, object) triples from plain text."""
    if len(text) > MAX_TEXT:
        raise ValueError(f"text exceeds {MAX_TEXT} characters")
    facts: list[ExtractedFact] = []
    seen: set[tuple[str, str, str]] = set()
    sentences = re.split(r"(?<=[.!?])\s+|\n+|;\s*", text.strip())
    for sentence in sentences:
        sentence = sentence.strip().rstrip(".!?")
        if len(sentence) < 5:
            continue
        # Strip leading discourse markers: "Note: Sanjeev prefers ..."
        sentence = re.sub(r"^(note|remember|fact|decision)\s*:\s*", "", sentence, flags=re.I)
        for pattern, predicate, confidence in _PATTERNS:
            m = pattern.match(sentence)
            if not m:
                continue
            subject = _clean(m.group("s"))
            obj = _clean(m.group("o"))
            pred = predicate
            if predicate == "favourite" and m.groupdict().get("k"):
                pred = f"favourite_{m.group('k').lower()}"
            if (
                not subject or not obj
                or subject.lower() in _STOP_SUBJECTS
                or len(subject) > 80 or len(obj) > 200
                or len(subject.split()) > 6
            ):
                break
            key = (subject.lower(), pred, obj.lower())
            if key not in seen:
                seen.add(key)
                facts.append(ExtractedFact(subject, pred, obj, confidence))
            break  # first matching pattern wins per sentence
    return facts


def llm_extractor_available() -> bool:
    """Optional LLM extraction is opt-in via env key; never required."""
    return bool(os.environ.get("SHARED_MEMORY_LLM_API_KEY"))


def extract_with_optional_llm(text: str) -> list[ExtractedFact]:
    """Interface for an LLM extractor.

    Deliberately not wired to any provider by default: rule-based
    extraction is the supported path, so the server runs fully offline
    with no API key and no data leaving the machine. To enable an LLM
    extractor, implement the provider call here behind
    SHARED_MEMORY_LLM_API_KEY and return ExtractedFact objects; the
    store treats them identically to rule-based facts.
    """
    if not llm_extractor_available():
        return extract_facts(text)
    # Key present but no provider configured in this build: fall back
    # rather than silently sending memory text to a third party.
    return extract_facts(text)
