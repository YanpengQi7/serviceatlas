"""Keep credentials out of the report.

`.env`, `.properties` and YAML files hold passwords next to timeouts, and the report
goes to a comment and the job summary. In a configuration file a value is therefore only
shown if every part of it is of a kind that a reliability setting has. Expressions in
program code vary too much for that; there, what looks like a credential is held back.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

_WORDS = (r"passw(?:or)?d|passphrase|passcode|pwd|secret|credential|token(?!s|iz)|bearer|jwt"
          r"|(?:api|access|private|signing|encryption|account|license|master|shared)[_-]?key")
_NAME = re.compile(rf"(?<!per_)(?:{_WORDS}|(?:^|_)(?<!per_)(?:pass|pw|pin|creds?|auth|key|salt|hmac)(?=_|$))")
_NAME_END = re.compile(r"s?(_?\d+|_(value|file|path|hash|b64|base64))*$")

_TEMPLATE = re.compile(r"\{\{(.*?)\}\}|\$\{([^{}]*)\}")
_QUOTED = re.compile(r'"([^"]*)"|`([^`]*)`')
_DEFAULT = re.compile(r"[\w.\[\]-]*?(?::?[-+?=]|:)(.*)", re.S)
_SPLIT = re.compile(r"""[\s"'`,;:=&|\[\](){}<>/*+!\\$]+""")
_NUMBER = r"\d[\d._]{0,11}(?:%|[A-Za-zµ]{1,3}|seconds?|secs?|minutes?|mins?|hours?|days?|millis(?:econds)?|percent)?"
_PLAIN = re.compile(
    rf"-|[-~^]?{_NUMBER}(?:-{_NUMBER})?|(?:\d+(?:h|m|s|ms|us|ns|d))+|-?P(?:\d+D)?(?:T(?:\d+[HMS])+)?"
    r"|(?:http_|v)\d{1,3}"
    r"|[A-Za-z]{1,20}(?:[_.-]+[A-Za-z]{1,20})*"                  # words: `error`, `on-failure`
    r"|(?:[A-Z]+\d{0,2}|\d{1,2})(?:_(?:[A-Z]+\d{0,2}|\d{1,2}))+"  # constants: `MAX_RETRIES_2`
    r"|(?:var|local|module|data|each|self)\.[\w.-]+")            # Terraform
# A word next to which another word or number may be a credential.
_NEAR = re.compile(rf"://|@|{_WORDS}|(?<![a-z])(?:pass|auth\w*|basic|user\w*|login|key|cert|cookie|dsn|sig|phrase|pin|otp)(?![a-z])", re.I)

_OPAQUE = (r"\b(?=[A-Za-z]*\d)(?=\d*[A-Za-z])[A-Za-z0-9]{20,}\b|\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-"
           r"|\b(?:sk|pk|rk|gh[a-z]|xox[a-z]|glpat|github_pat)[-_]\w{8,}|\bAKIA\w{8,}")
_IN_KEY = re.compile(rf"://|@\w|{_OPAQUE}")
_IN_CODE = re.compile(
    rf"://[^/\s\"'`]*:[^/\s\"'`]*@|(?i:\b(?:bearer|basic)\s+\w)|(?i:auth\s*=\s*\()|{_OPAQUE}"
    rf"""|(?i:(?:{_WORDS})\w*["']?\s*(?:[:=,]|=>)\s*["'`]?[^\s"'`&,)])""")
_LITERAL = re.compile(r"""["'`][^"'`]+["'`]|\d""")


def _snake(name: str) -> str:
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])|[.-]", "_", name).lower()


def names_credential(name: str) -> bool:
    """True for ``DB_TIMEOUT_TOKEN`` and ``spring.retry.password``, not for
    ``token_timeout`` or ``rate_limit_per_token``."""
    flat = _snake(name)
    return any(_NAME_END.match(flat, m.end()) for m in _NAME.finditer(flat))


def after_credential(name: str) -> str | None:
    """What follows the last word for a credential in a name, or None if there is none."""
    flat = _snake(name)
    ends = [m.end() for m in _NAME.finditer(flat)]
    return flat[ends[-1]:].strip("_") if ends else None


def _all_plain(text: str) -> bool:
    return not _NEAR.search(text) and all(map(_PLAIN.fullmatch, filter(None, _SPLIT.split(text))))


def _literals(value: str) -> Iterable[str]:
    """The text that a template has in it: strings and default values."""
    for match in _TEMPLATE.finditer(value):
        if match[1] is not None:
            yield from (a or b for a, b in _QUOTED.findall(match[1]))
        elif default := _DEFAULT.fullmatch(match[2]):
            yield default[1]


def plain_value(value: str) -> bool:
    """True if a value in a configuration file can be shown: numbers, durations,
    switches, words, constants and references to them."""
    return all(map(_all_plain, _literals(value))) and _all_plain(_TEMPLATE.sub(" ", value))


def credential_in_code(name: str, value: str) -> bool:
    """True if a value in program code looks like it holds a credential."""
    return bool(_IN_CODE.search(value) or (names_credential(name) and _LITERAL.search(value)))


def safe_key(key: str) -> str:
    """A YAML key above a setting. Some files have one block per API key or URL."""
    return "…" if _IN_KEY.search(key) else key
