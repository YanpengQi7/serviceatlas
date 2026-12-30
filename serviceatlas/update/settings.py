"""Find reliability settings that a diff changes, removes or adds.

A *setting* is a name with a value: ``timeout=5``, ``maxRetries: 3``,
``.SetTimeout(5 * time.Second)``, ``replicas: 2``. Both sides of the diff are
read and compared by name and value, so the result can say "timeout went from
30 to 1" or "the timeout is gone". A line that only mentions the word does not
count, and neither does a setting that moved without changing.

This is pattern matching on single lines, not parsing. It cannot see a value
that spans lines or is computed somewhere else.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from serviceatlas.scan.extract import detect_language
from serviceatlas.scan.paths import is_service_file
from serviceatlas.scan.reliability import is_comment
from serviceatlas.update.gitdiff import DiffResult, Hunk

TIMEOUT = "Timeout"
RETRY = "Retry"
CIRCUIT_BREAKER = "Circuit breaker"
HEALTH_CHECK = "Health check"
CAPACITY = "Capacity"
QUEUE = "Queue consumer"
ENV_VAR = "Environment variable"

# Matched against a whole identifier, e.g. `connectTimeoutMs` or `max-retries`.
_NAME_KINDS: list[tuple[str, re.Pattern[str]]] = [
    (QUEUE, re.compile(r"visibility_?timeout|acks_?late|auto_?ack|auto_?commit|prefetch", re.I)),
    (TIMEOUT, re.compile(r"time_?out|deadline", re.I)),
    (RETRY, re.compile(r"retr(y|ies)|back_?off|max_?attempts", re.I)),
    (CIRCUIT_BREAKER, re.compile(r"circuit_?breaker", re.I)),
    (HEALTH_CHECK, re.compile(
        r"^(health_?check\w*|initialDelaySeconds|periodSeconds|failureThreshold|successThreshold)$", re.I)),
    (CAPACITY, re.compile(
        r"pool_?size|max_?overflow|max_?(open_?|idle_?)?conn(ection)?s|max_?workers|(^|_)concurrency$"
        r"|^(min_?|max_?)?replicas$|^(min|max)_?instances$|rate_?limit|maxUnavailable|maxSurge"
        r"|terminationGracePeriodSeconds", re.I)),
]
# Names that carry a keyword but are not settings: browser timers, error
# classes, handlers, interface text.
_NOT_A_SETTING = re.compile(
    r"^(set|clear)Timeout$"
    r"|(Error|Exception|Expired|_id|Id|ID|[Rr]ef|[Tt]imer|[Hh]andler|[Mm]essage|[Mm]sg|[Ll]abel|[Tt]ext|[Tt]itle)$"
    r"|^(on|is|handle|should|can|has)([A-Z]|_)"
)

_IDENT = re.compile(r"[A-Za-z_][\w-]*")
# What may stand between a name and its value.
_ASSIGN = re.compile(
    r"""["']?\s*(?:
        :=\s* | =>\s*
      | :\s*[A-Za-z_][\w.\[\]<>, |]*?\s*=(?![=>])\s*   # name: type = value
      | (?<![<>!=])=(?!=)\s*
      | :(?![:=])\s*
    )""", re.X)
_ENV = re.compile(
    r"""(?:os\.environ(?:\.get)?|os\.getenv|\bgetenv|os\.Getenv|os\.LookupEnv|System\.getenv)
        \s*[\[(]\s*["']([A-Za-z0-9_]+)["']\s*(?:,\s*)?""", re.X)
_ENV_JS = re.compile(r"process\.env\.([A-Za-z0-9_]+)\s*(?:(?:\|\||\?\?)\s*)?")
_DECLARATION = re.compile(r"\b(def|func|function|class|interface|type|import|from)\s+$")
# `timeout: float` declares a type, it does not set anything.
_TYPE_ONLY = re.compile(r"^(number|string|boolean|any|unknown|undefined|null|NodeJS\.\w+|[ |])+$")
# A concrete value: a number, a switch, or a named constant.
_CONCRETE = re.compile(r"\d|\b([Tt]rue|[Ff]alse)\b|\b[A-Z][A-Z0-9]*(_[A-Z0-9]+)+\b")

_LANGUAGES = {"python", "typescript", "javascript", "java", "go", "yaml", "json", "toml",
              "terraform", "dockerfile"}
_CODE = {"python", "typescript", "javascript", "java", "go"}


@dataclass(frozen=True)
class Setting:
    kind: str
    name: str
    value: str
    line: int
    text: str


@dataclass(frozen=True)
class SettingChange:
    kind: str
    name: str
    path: str
    before: Setting | None
    after: Setting | None

    @property
    def action(self) -> str:
        if self.before is None:
            return "added"
        return "removed" if self.after is None else "changed"

    @property
    def where(self) -> str:
        """``path:line`` in the new file, or in the old one if it is gone."""
        if self.after is not None:
            return f"{self.path}:{self.after.line}"
        return f"{self.path}:{self.before.line}"


def _value_at(text: str, start: int) -> str:
    """The expression that starts at ``start``, up to the end of its argument."""
    depth = 0
    quote = ""
    for i in range(start, len(text)):
        ch = text[i]
        if quote:
            if ch == quote and text[i - 1] != "\\":
                quote = ""
        elif ch in "\"'`":
            quote = ch
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            if depth == 0:
                return text[start:i].strip()
            depth -= 1
        elif depth == 0 and (ch in ",;" or (ch == "#" and text[i - 1].isspace())
                             or text.startswith(" //", i)):
            return text[start:i].strip()
    return text[start:].strip()


def _open_quote(text: str, end: int) -> int | None:
    """Index of the string literal that ``end`` falls into, if any."""
    quote, opened = "", None
    for i in range(end):
        ch = text[i]
        if quote:
            if ch == quote and text[i - 1] != "\\":
                quote, opened = "", None
        elif ch in "\"'`":
            quote, opened = ch, i
    return opened


def _kind_of(name: str) -> str | None:
    if _NOT_A_SETTING.search(name):
        return None
    flat = name.replace("-", "_")
    return next((kind for kind, pattern in _NAME_KINDS if pattern.search(flat)), None)


def _call_arguments(text: str) -> str:
    """The arguments of the call that ``text`` starts with, e.g. ``(a, b) + 1`` -> ``a, b``."""
    depth = 0
    for i, ch in enumerate(text):
        depth += (ch == "(") - (ch == ")")
        if depth == 0:
            return text[1:i].strip()
    return text[1:].strip()


def settings_in(text: str, line: int, language: str) -> list[Setting]:
    """All settings on one line of source."""
    if len(text) > 400 or is_comment(text, language):
        return []
    found: list[Setting] = []
    stripped = text.strip()
    env_patterns = [_ENV, _ENV_JS] if language in _CODE else []
    for pattern in env_patterns:
        for match in pattern.finditer(text):
            has_default = pattern is _ENV or match[0].rstrip().endswith(("||", "??"))
            default = _value_at(text, match.end()) if has_default else ""
            found.append(Setting(ENV_VAR, match[1], default, line, stripped))
    covered = {}  # kind -> end of the last value, so timeout=Timeout(5) counts once
    for match in _IDENT.finditer(text):
        kind = _kind_of(match[0])
        if kind is None or match.start() < covered.get(kind, 0):
            continue
        rest = text[match.end():]
        if language in _CODE:
            opened = _open_quote(text, match.start())
            # Inside a string: only a quoted key such as {"timeout": 5} counts.
            if opened is not None and not (opened == match.start() - 1 and rest[:1] in "\"'"):
                continue
        assign = _ASSIGN.match(rest)
        if assign:
            start = match.end() + assign.end()
            value = _value_at(text, start)
            bare_colon = assign[0].strip() == ":"
            if bare_colon and (language == "python" or _TYPE_ONLY.match(value)):
                continue
        elif (language in _CODE and rest.startswith("(")
              and not _DECLARATION.search(text[:match.start()])):
            start = match.end()
            value = _call_arguments(rest)
        else:
            continue
        if value:
            covered[kind] = start + len(value)
            found.append(Setting(kind, match[0], value, line, stripped))
    return found


def _collect(lines: list[tuple[int, str]], language: str) -> list[Setting]:
    return [s for no, text in lines for s in settings_in(text, no, language)]


def _drop_equal(before: list[Setting], after: list[Setting]) -> tuple[list[Setting], list[Setting]]:
    """Remove settings that appear on both sides with the same name and value."""
    common = Counter((s.name, s.value) for s in before) & Counter((s.name, s.value) for s in after)

    def rest(items: list[Setting]) -> list[Setting]:
        left = Counter(common)
        out = []
        for s in items:
            if left[(s.name, s.value)] > 0:
                left[(s.name, s.value)] -= 1
            else:
                out.append(s)
        return out

    return rest(before), rest(after)


def _compare(path: str, hunk: Hunk, language: str) -> list[SettingChange]:
    before, after = _drop_equal(_collect(hunk.removed, language), _collect(hunk.added, language))
    changes: list[SettingChange] = []
    for old in before:
        new = next((s for s in after if s.name == old.name and s.kind == old.kind), None)
        if new is not None:
            after.remove(new)
        changes.append(SettingChange(old.kind, old.name, path, old, new))
    changes += [SettingChange(s.kind, s.name, path, None, s) for s in after]
    return [c for c in changes if not _repeats_env_default(c, changes)]


def _repeats_env_default(change: SettingChange, changes: list[SettingChange]) -> bool:
    """``TIMEOUT = getenv("T", "5")``: a new default is one change, not two."""
    if change.action != "changed" or change.kind == ENV_VAR:
        return False
    return any(
        env.kind == ENV_VAR and env.action == "changed" and env.after.line == change.after.line
        and change.before.value.replace(env.before.value, env.after.value) == change.after.value
        for env in changes
    )


def _is_worth_reporting(change: SettingChange) -> bool:
    """Code passes settings around a lot (``timeout=timeout``); that is not a change
    of a value, so at least one side has to be concrete."""
    if change.kind == ENV_VAR:
        return True
    return any(_CONCRETE.search(s.value) for s in (change.before, change.after) if s)


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def changed_settings(diff: DiffResult) -> list[SettingChange]:
    """Settings changed by the diff: removed first, then changed, then added."""
    changes: list[SettingChange] = []
    for path in diff.changed_files:
        language = detect_language(path.rsplit("/", 1)[-1])
        if language not in _LANGUAGES or not is_service_file(path):
            continue
        for hunk in diff.hunks.get(path, []):
            changes += _compare(path, hunk, language)

    # The same line removed in one place and added in another was moved, or many
    # copies were merged into one.
    gone = {_squash(c.before.text) for c in changes if c.action == "removed"}
    new = {_squash(c.after.text) for c in changes if c.action == "added"}
    moved = gone & new
    kept = [
        c for c in changes
        if _is_worth_reporting(c)
        and (c.action == "changed" or _squash((c.before or c.after).text) not in moved)
    ]
    order = {"removed": 0, "changed": 1, "added": 2}
    return sorted(kept, key=lambda c: (order[c.action], c.path, (c.after or c.before).line))
