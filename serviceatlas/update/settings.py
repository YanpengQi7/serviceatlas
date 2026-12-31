"""Find reliability settings that a diff changes, removes or adds.

A *setting* is a name with a value: ``timeout=5``, ``maxRetries: 3``,
``.SetTimeout(5 * time.Second)``, ``replicas: 2``. Both sides of the diff are
read and compared by name and value, so the result can say "timeout went from
30 to 1" or "the timeout is gone". A line that only mentions the word does not
count, and neither does a setting that moved without changing.

This is pattern matching, not parsing. It reads one line at a time, plus the
rest of a call that is wrapped over several lines and the ``name:`` line above
a ``value:``. It cannot see a value that is computed somewhere else.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from functools import cache, partial

from serviceatlas.scan.configfiles import config_format, not_settings
from serviceatlas.scan.extract import detect_language
from serviceatlas.scan.paths import is_service_file
from serviceatlas.scan.reliability import is_comment
from serviceatlas.scan.secrets import (
    after_credential,
    credential_in_code,
    names_credential,
    plain_value,
    safe_key,
)
from serviceatlas.scan.yamlpath import key_parents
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
    (QUEUE, re.compile(
        r"visibility_?timeout|acks_?late|auto_?ack|auto_?commit"
        r"|prefetch(_?(count|multiplier|size|limit|messages))?$", re.I)),
    (TIMEOUT, re.compile(r"time_?out|deadline", re.I)),
    (RETRY, re.compile(r"retr(y|ies)|back_?off|max\w*attempts|upstream_?tries", re.I)),
    (CIRCUIT_BREAKER, re.compile(r"circuit_?breaker", re.I)),
    (HEALTH_CHECK, re.compile(
        r"^(health_?check\w*|initialDelaySeconds|periodSeconds|failureThreshold|successThreshold"
        r"|start_?period)$", re.I)),
    (CAPACITY, re.compile(
        r"pool_?size|max_?overflow|max_?(open_?|idle_?)?conn(ection)?s|max\w*workers|concurrency(_?limit)?$"
        r"|max\w*concurrent|^(min_?|max_?)?replica(s|_?count)$|^(min|max)_?instances$|rate_?limit|maxUnavailable|maxSurge"
        r"|terminationGracePeriodSeconds|^stop_?grace_?period$", re.I)),
]
# In program code these are mostly lists and counters.
_CONFIG_CAPACITY = re.compile(
    r"(^|_)(workers|threads|parallelism)$|^(min|max)_?threads$|^worker_?(processes|connections)$|^maxconn$|^minAvailable$", re.I)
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
_ENV_JS = re.compile(r"process\.env\.([A-Za-z0-9_]+)\s*((?:\|\||\?\?)=?\s*)?")
_DECLARATION = re.compile(
    r"\b(def|func|function|class|interface|type|import|from)\s+$"
    r"|^\s*func\s*\([^()]*\)\s*$")  # a Go method: `func (c *Client) withTimeout(`
# `timeout: float` declares a type, it does not set anything.
_TYPE_ONLY = re.compile(r"^(number|string|boolean|any|unknown|undefined|null|NodeJS\.\w+|[ |])+$")
# The value of a command line flag (`--timeout=5 --other`) ends at the next space.
_WORD = re.compile(
    r"""(?::-|[=:])?\s*("[^"]*"|'[^']*'|(?:\{\{.*?\}\}|\$\{[^}]*\}|[^\s"',\]])+)""")
_FLAG = re.compile(r"--?[A-Za-z]")  # the next flag, so this one has no value; -1 is a value
# A function that is being defined, not a call: `const fetchWithTimeout = async (`.
_FUNCTION = re.compile(r"async\b|function\b")
# Go flags: `flag.Duration("timeout", 5*time.Second, "help")`, `fs.IntVarP(&n, "retries", "r", 3, "help")`.
_GO_FLAG = re.compile(
    r"""\.(?:Duration|Bool|String|Float64|Int|Int32|Int64|Uint|Uint32|Uint64)(?:Var)?(P)?\(
        \s*(?:&[\w.]+,\s*)?"([\w.-]+)",\s*(?(1)"\w?",\s*)""", re.X)
# A call with two arguments, such as `zap.Duration("timeout", d)`, is a log field.
_GO_HELP = re.compile(r"""\s*,\s*(["`]|$)""")
# Kingpin: `app.Flag("retries", "help").Default("3")`.
_GO_KINGPIN = re.compile(r"""\.Flag\(\s*"([\w.-]+)"\s*,""")
_GO_DEFAULT = re.compile(r"\.\s*Default(?=\()")
# A pair such as `- name: HTTP_TIMEOUT` with `value: "30"`, on one or two lines.
_NAME_VALUE = re.compile(
    r"""(?:^|[\s{,-])["']?name["']?\s*[:=]\s*["']?([\w.-]+)["']?\s*,?\s*
        ["']?value["']?\s*[:=]\s*""", re.X | re.I)
# Environment variables and constants: the name alone says which setting it is.
_CONSTANT_NAME = re.compile(r"[A-Z][A-Z0-9]*(_[A-Z0-9]+)+")
_PROBE = re.compile(r"liveness|readiness|startup", re.I)
# Interface code: `retry: false` of a query hook, `<Link prefetch={false}>` and state
# such as `setRetryOpen(true)`. With a number it can be a policy, so that counts.
_UI_NAME = re.compile(r"retry|prefetch|set\w*Retry\w*")
_UI_VALUE = re.compile(
    r"(true|false)|\{(true|false)\}(\s*/?>.*)?|(async\s+)?(\w+|\([^()]*\))\s*=>[^\d]*", re.S)
_FLOW = re.compile(r"(?:-\s+)*[\"']?[\w.-]+[\"']?\s*:\s*\{(?!\{)")
MAX_CALL_LINES = 20
MAX_LINE = 400  # a longer one is generated or minified
MAX_PARENTS = 2
# A concrete value: a number, a switch, or a named constant.
_CONCRETE = re.compile(r"\d|\b([Tt]rue|[Ff]alse)\b|\b[A-Z][A-Z0-9]*(_[A-Z0-9]+)+\b")

# The digit in `metav1.Object`, `int32` and `GetAsInt64` is no value.
_DIGIT_IN_TYPE = re.compile(r"\b[a-z]+\d\w*(?=\.[A-Za-z_])|\b\w*([Ii]nt|[Ff]loat)\d+\b")
# `{{ index .Values "text2vec" "replicas" }}`
_TEXT_IN_TEMPLATE = re.compile(r"""(?<=\s)"[A-Za-z][^"]*"(?=[^{}]*\}\})""")
# `express-rate-limit: ^8.2.2` and `retry = { version = "1.4" }` are packages.
_PACKAGE = re.compile(r"""["']?[\^~<>=v ]*\d+\.\d+\.\d+(?!\.?\d)|\{.*\bversion\s*=\s*["']""")

_LANGUAGES = {"python", "typescript", "javascript", "java", "go", "yaml", "json", "toml",
              "terraform", "dockerfile", "ini", "conf"}
_CODE = {"python", "typescript", "javascript", "java", "go"}
_CONFIG = {"yaml", "json", "terraform"}
_WORDS = {"dockerfile", "ini", "conf"}  # a value ends at the next space
# `spring.mvc.async.request-timeout=30s`, and in .conf files also `proxy_read_timeout 60s;`.
_INI_LINE = re.compile(r"\s*(?:export\s+)?([A-Za-z_][\w.\[\]-]*)\s*(?:\+?=|:)\s*(.+)")
_CONF_LINE = re.compile(r"\s*([A-Za-z_][\w.-]*(?:(?<=timeout)\s+[a-z-]+(?=\s+\S+\s*$))?)(?:\s*(?:\+?=|:)\s*|\s+)(.+)")
_STATEMENT = re.compile(r"""(?:"[^"]*"|'[^']*'|;(?!\s|$)|[^;])*""")
_LINE_END = re.compile(r"\s+[#;].*$|\s*[;,]\s*$|\s+$")


@dataclass(frozen=True)
class Side:
    """What the whole old or new file says about its lines."""

    keys: Mapping[int, tuple[str, tuple[str, ...]]]  # YAML: the key on a line and the keys above it
    ignored: set[int]


@dataclass(frozen=True)
class Setting:
    kind: str
    name: str
    value: str
    line: int
    text: str
    end: int = 0  # last line of the value, if that is not ``line``
    parents: tuple[str, ...] = ()  # YAML only: the keys above, outermost first

    @property
    def probe(self) -> str:
        """``liveness``, ``readiness`` or ``startup``, if it belongs to a probe."""
        match = _PROBE.search(self.parents[-1]) if self.parents else None
        return match[0].lower() if match else ""


@dataclass(frozen=True)
class SettingChange:
    kind: str
    name: str
    path: str
    before: Setting | None
    after: Setting | None

    @property
    def in_config(self) -> bool:
        """True if it is in a configuration file, not in code, a package manifest or the like."""
        return config_format(self.path) is not None

    @property
    def action(self) -> str:
        if self.before is None:
            return "added"
        return "removed" if self.after is None else "changed"

    @property
    def shown_name(self) -> str:
        """The name, in YAML with up to two keys above it: ``web.livenessProbe.periodSeconds``."""
        return ".".join([*map(safe_key, (self.after or self.before).parents[-MAX_PARENTS:]), self.name])

    def can_show(self, value: str) -> bool:
        """False if the value may hold a credential."""
        if not self.in_config:
            return not credential_in_code(self.name, value)
        rest = after_credential(self.name)
        # `password_reset_timeout` is a timeout, `retry_password_prod` is no retry.
        return (rest is None or _kind_of(rest) is not None) and plain_value(value)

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


def _kind_of(name: str, language: str = "") -> str | None:
    if _NOT_A_SETTING.search(name):
        return None
    flat = name.replace("-", "_")
    if language and language not in _CODE and _CONFIG_CAPACITY.search(flat):
        return CAPACITY
    return next((kind for kind, pattern in _NAME_KINDS if pattern.search(flat)), None)


def _call_arguments(text: str) -> str:
    """The arguments of the call that ``text`` starts with, e.g. ``(a, b) + 1`` -> ``a, b``."""
    depth = 0
    for i, ch in enumerate(text):
        depth += (ch == "(") - (ch == ")")
        if depth == 0:
            return text[1:i].strip()
    return text[1:].strip()


def _open_call(text: str) -> bool:
    """True if ``text`` ends inside the parentheses of a call, and in no other bracket."""
    stack: list[str] = []
    quote = ""
    for i, ch in enumerate(text):
        if quote:
            if ch == quote and text[i - 1] != "\\":
                quote = ""
        elif ch in "\"'`":
            quote = ch
        elif ch in "([{":
            stack.append(ch)
        elif ch in ")]}" and stack:
            stack.pop()
    return not quote and bool(stack) and set(stack) == {"("}


def _without_comment(text: str) -> str:
    quote = ""
    for i, ch in enumerate(text):
        if quote:
            if ch == quote and text[i - 1] != "\\":
                quote = ""
        elif ch in "\"'`":
            quote = ch
        elif text.startswith(("#", "//"), i) and (i == 0 or text[i - 1].isspace()):
            return text[:i].strip()
    return text.strip()


def _without_parentheses(value: str) -> str:
    """``(30)`` -> ``30``. A formatter adds these to wrap a long value."""
    if value.startswith("(") and value.endswith(")") and len(value) > 2:
        inner = _value_at(value, 1)
        if len(inner) == len(value) - 2:
            return inner
    return value


def _whole_call(text: str, start: int, below: list[str]) -> tuple[str, int]:
    """``text`` with the lines below it that finish the call open at its end, and
    how many lines those are. Unchanged if the call does not end there."""
    first = _without_comment(text[start:])
    if not below or _FUNCTION.match(first) or not _open_call(first):
        return text, 0
    joined = text[:start] + first
    for count, extra in enumerate(below[:MAX_CALL_LINES], start=1):
        if len(extra) > MAX_LINE:
            break
        extra = _without_comment(extra)
        joined += extra if joined.endswith("(") or extra.startswith((")", ".")) else f" {extra}"
        if not _open_call(joined[start:]):
            return joined[:start] + joined[start:].replace(",)", ")"), count
    return text, 0


def _go_flags(text: str, line: int, below: list[str]) -> list[tuple[Setting, int]]:
    """Command line flags of a Go program with their default, and where each default ends."""
    found = []
    for match in _GO_FLAG.finditer(text):
        value = _value_at(text, match.end())
        end = match.end() + len(value)
        if (kind := _kind_of(match[2])) and value and _GO_HELP.match(text, end):
            found.append((Setting(kind, match[2], value, line, text.strip(), line), end))
    match = _GO_KINGPIN.search(text)
    if match and (kind := _kind_of(match[1])):
        chain, more = text[match.start():], 0
        while chain.rstrip().endswith((".", ",", "(")) and more < len(below) and len(below[more]) <= MAX_LINE:
            chain += below[more]
            more += 1
        if (default := _GO_DEFAULT.search(chain)) and (value := _call_arguments(chain[default.end():])):
            found.append((Setting(kind, match[1], value, line, text.strip(), line + more), len(text)))
    return found


def _whole_line(text: str, line: int, language: str) -> Setting | None:
    """The setting of a line that is one name and one value."""
    if language == "conf":  # HAProxy: `timeout http-request 10s  # slow clients`
        text = re.sub(r"\s+#.*$", "", text)
    match = (_CONF_LINE if language == "conf" else _INI_LINE).match(text)
    if not match or not (
            kind := _kind_of(match[1], language) or _kind_of(match[1].rsplit(".", 1)[-1], language)):
        return None
    value = match[2]
    if language == "conf":  # `proxy_read_timeout 60s; proxy_buffering off;`
        value = _STATEMENT.match(value)[0]
    value = _LINE_END.sub("", value)
    return Setting(kind, match[1], value, line, text.strip(), line) if value and value != "{" else None


def settings_in(text: str, line: int, language: str, below: list[str] | None = None) -> list[Setting]:
    """All settings on one line of source. ``below`` are the lines that follow it."""
    if len(text) > MAX_LINE and language not in _CODE:
        text = _LINE_END.sub("", text)  # a long comment behind a short value
    if len(text) > MAX_LINE or is_comment(text, language):
        return []
    if language in {"ini", "conf"} and (whole := _whole_line(text, line, language)):
        return [whole]
    found: list[Setting] = []
    stripped = text.strip()
    env_patterns = [_ENV, _ENV_JS] if language in _CODE else []
    for pattern in env_patterns:
        for match in pattern.finditer(text):
            has_default = pattern is _ENV or match[2]
            default = _value_at(text, match.end()) if has_default else ""
            found.append(Setting(ENV_VAR, match[1], default, line, stripped))
    covered = {}  # kind -> end of the last value, so timeout=Timeout(5) counts once
    for flag, end in _go_flags(text, line, below or []) if language == "go" else []:
        covered[flag.kind] = end
        found.append(flag)
    for match in _IDENT.finditer(text):
        kind = _kind_of(match[0], language)
        if kind is None or match.start() < covered.get(kind, 0):
            continue
        rest = text[match.end():]
        if language == "yaml" and text[:match.start()].endswith("$"):
            continue  # a variable of a Helm template
        if language in _CODE:
            opened = _open_quote(text, match.start())
            # Inside a string: only a quoted key such as {"timeout": 5} counts.
            if opened is not None and not (opened == match.start() - 1 and rest[:1] in "\"'"):
                continue
        assign = _ASSIGN.match(rest)
        more = 0
        is_flag = language not in _CODE and text[:match.start()].endswith("-")
        # `connect_timeout=10` in a URL or a connection string ends before the next parameter.
        in_query = text[:match.start()].endswith(("?", "&"))
        in_string = (language not in _CODE and assign and assign[0] == "=" and rest[:1] == "="
                     and (in_query or _open_quote(text, match.start()) is not None))
        if (is_flag and rest[:1] in "= ") or (language in _WORDS and assign) or in_string:
            word = _WORD.match(rest)
            if not word or _FLAG.match(word[1]):
                continue
            start, value = match.end() + word.start(1), word[1].rstrip(";")
            if in_query:
                value = value.split("&")[0]
            if in_string:  # `python -c "urlopen(u, timeout=3).read()"`
                value = _value_at(value, 0)
            if value.endswith("}") and "{" not in value:  # `{$HTTP_TIMEOUT:30}`
                value = value.rstrip("}")
        elif assign:
            start = match.end() + assign.end()
            whole, more = _whole_call(text, start, below or [])
            value = _without_parentheses(_value_at(whole, start))
            bare_colon = assign[0].strip() == ":"
            if bare_colon and (language == "python" or _TYPE_ONLY.match(value)):
                continue
        elif (language in _CODE and rest.startswith("(")
              and not _DECLARATION.search(text[:match.start()])):
            start = match.end()
            whole, more = _whole_call(text, start, below or [])
            value = _call_arguments(whole[start:])
        else:
            continue
        if value:
            covered[kind] = start + len(value)
            found.append(Setting(kind, match[0], value, line, stripped, line + more))
    return found


def _named_value(above: str, text: str, line: int, language: str) -> list[Setting]:
    """``- name: HTTP_TIMEOUT`` and ``value: "30"``, the usual form in Kubernetes."""
    if language not in _CONFIG or is_comment(text, language) or is_comment(above, language):
        return []
    both = f"{above}\n{text}"
    if len(both) > 400:
        return []
    found = []
    for match in _NAME_VALUE.finditer(both):
        kind = _kind_of(match[1], language)
        value = _value_at(both, match.end())
        if kind and value and match.end() > len(above) + 1:
            found.append(Setting(kind, match[1], value, line, f"{match[1]}: {value}", line))
    return found


def _collect(lines: list[tuple[int, str]], language: str, above: str) -> list[Setting]:
    found: list[Setting] = []
    covered: dict[str, int] = {}  # kind -> last line of a wrapped call further up
    texts = [text for _, text in lines]
    for i, (no, text) in enumerate(lines):
        here = settings_in(text, no, language, texts[i + 1:i + 1 + MAX_CALL_LINES])
        here = [s for s in here if covered.get(s.kind, 0) < no]
        for s in here:
            covered[s.kind] = max(s.end, covered.get(s.kind, 0))
        found += here + _named_value(texts[i - 1] if i else above, text, no, language)
    return found


def _key(setting: Setting) -> tuple[str, str]:
    """Name and value without layout, so that a formatter does not change a setting."""
    value = re.sub(r"\s+", "", setting.value).replace("'", '"').replace(",)", ")")
    if value.count('"') == 2:
        value = value.strip('"')  # `"100%"` and `100%`
    return setting.name, value


def _drop_equal(before: list[Setting], after: list[Setting],
                same: Callable[[Setting], tuple]) -> tuple[list[Setting], list[Setting]]:
    """Remove settings that are on both sides, compared by what ``same`` returns."""
    common = Counter(map(same, before)) & Counter(map(same, after))

    def rest(items: list[Setting]) -> list[Setting]:
        left = Counter(common)
        out = []
        for s in items:
            if left[same(s)] > 0:
                left[same(s)] -= 1
            else:
                out.append(s)
        return out

    return rest(before), rest(after)


def _pair(before: list[Setting], after: list[Setting],
          same: Callable[[Setting], tuple]) -> list[tuple[Setting, Setting]]:
    """Take the settings that match out of both lists."""
    pairs = []
    for old in list(before):
        wanted = same(old)
        new = next((s for s in after if same(s) == wanted), None)
        if new is not None:
            before.remove(old)
            after.remove(new)
            pairs.append((old, new))
    return pairs


def _sides(diff: DiffResult, path: str, language: str) -> list[Side]:
    return [Side(key_parents(lines) if language == "yaml" else {}, not_settings(lines, language))
            for lines in diff.both_sides(path)]


def _compare(path: str, hunk: Hunk, language: str, sides: Callable[[], list[Side]] | None) -> list[SettingChange]:
    def collect(lines: list[tuple[int, str]], side: int) -> list[Setting]:
        found = _collect(lines, language, hunk.before)
        if not found or sides is None:
            return found
        file = sides()[side]
        ignored = file.ignored | not_settings(dict(lines), language)
        out = []
        for s in found:
            if s.line in ignored:
                continue
            key, above = file.keys.get(s.line, ("", ()))
            if key.endswith(f".{s.name}"):  # `spring.redis.timeout: 5s`
                above, key = (*above, key.removesuffix(f".{s.name}")), s.name
            elif key and key != s.name and _FLOW.match(s.text):  # `livenessProbe: {periodSeconds: 10}`
                above, key = (*above, key), s.name
            out.append(replace(s, parents=above) if key == s.name else s)
        return out

    # First with the keys above, then without them: a renamed parent is no change.
    # But the liveness probe never stands in for the readiness probe.
    before, after = _drop_equal(collect(hunk.removed, 0), collect(hunk.added, 1),
                                lambda s: (s.parents, *_key(s)))
    pairs = _pair(before, after, lambda s: (s.kind, s.name, s.parents))
    before, after = _drop_equal(before, after, lambda s: (s.probe, *_key(s)))
    pairs += _pair(before, after, lambda s: (s.kind, s.name, s.probe))
    changes = [SettingChange(old.kind, old.name, path, old, new) for old, new in pairs]
    changes += [SettingChange(s.kind, s.name, path, s, None) for s in before]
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
    if change.in_config and names_credential(change.name):
        return False
    values = [s.value for s in (change.before, change.after) if s]
    if (_UI_NAME.fullmatch(change.name) and all(map(_UI_VALUE.fullmatch, values))
            and detect_language(change.path) in {"javascript", "typescript"}):
        return False
    if any(map(_PACKAGE.match, values)):
        return False
    return any(_CONCRETE.search(_DIGIT_IN_TYPE.sub("", _TEXT_IN_TEMPLATE.sub("", v))) for v in values)


def _line(setting: Setting) -> tuple[str, str]:
    return setting.probe, re.sub(r"\s+", " ", setting.text)


def _moved_in_file(changes: list[SettingChange]) -> set[tuple[str, str, str]]:
    """Variables and constants that a file loses in one place and gains, with the
    same value, in another."""
    sides: dict[str, set[tuple[str, str, str]]] = {"removed": set(), "added": set()}
    for c in changes:
        if c.action in sides and (c.kind == ENV_VAR or _CONSTANT_NAME.fullmatch(c.name)):
            sides[c.action].add((c.path, *_key(c.before or c.after)))
    return sides["removed"] & sides["added"]


def changed_settings(diff: DiffResult) -> list[SettingChange]:
    """Settings changed by the diff: removed first, then changed, then added."""
    changes: list[SettingChange] = []
    for path in diff.changed_files:
        language = config_format(path) or detect_language(path.rsplit("/", 1)[-1])
        if language not in _LANGUAGES or not is_service_file(path):
            continue
        hunks = diff.hunks.get(path, [])
        # The whole file is only needed for a hunk with a setting.
        sides = cache(partial(_sides, diff, path, language)) if language not in _CODE else None
        for hunk in hunks:
            changes += _compare(path, hunk, language, sides)

    # The same line removed in one place and added in another was moved, or many
    # copies were merged into one.
    gone = {_line(c.before) for c in changes if c.action == "removed"}
    new = {_line(c.after) for c in changes if c.action == "added"}
    moved = gone & new
    in_file = _moved_in_file(changes)
    kept = [
        c for c in changes
        if _is_worth_reporting(c)
        and (c.action == "changed" or (
            _line(c.before or c.after) not in moved
            and (c.path, *_key(c.before or c.after)) not in in_file
        ))
    ]
    order = {"removed": 0, "changed": 1, "added": 2}
    return sorted(kept, key=lambda c: (order[c.action], c.path, (c.after or c.before).line))
