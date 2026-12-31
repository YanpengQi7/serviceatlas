"""Which files are configuration files, and in which format they are read.

The list goes by name and type only, so that a reader can tell in advance what
is in the report. The README has the same list in words.
"""

from __future__ import annotations

import re
from collections.abc import Mapping

_SUFFIXES = {
    ".yaml": "yaml", ".yml": "yaml",
    ".json": "json", ".jsonc": "json", ".json5": "json",
    ".toml": "toml",
    ".tf": "terraform", ".tfvars": "terraform", ".hcl": "terraform",
    ".properties": "ini", ".ini": "ini", ".env": "ini",
    ".service": "ini", ".timer": "ini", ".socket": "ini",  # systemd
    ".conf": "conf", ".cfg": "conf", ".cnf": "conf",  # nginx, HAProxy, Redis, PostgreSQL, MySQL
}
# `nginx.conf.template` is read like `nginx.conf`.
_TEMPLATE = re.compile(r"\.(tpl|tmpl|gotmpl|template|j2|jinja2?)$")
_DOCKERFILE = re.compile(r"(Docker|Container)file([._-].*)?$|.+\.(d|D)ockerfile$")
# These have the type of a configuration file, but set up the build or a tool of
# the developers, or are data.
_NOT_CONFIG = re.compile(
    r"(^|/)(package|composer|project|deno|jsr)\.jsonc?$"
    r"|(^|/)(pyproject|Cargo|Pipfile|libs\.versions)(\.toml)?$|(^|/)(setup|tox|pytest)\.(cfg|ini)$"
    r"|(^|/)(pnpm-workspace|pubspec|Chart|requirements)\.ya?ml$|(^|/)gradle[\w.-]*\.properties$"
    r"|(^|/)(tsconfig|jsconfig|turbo|nx|lerna|biome|renovate|cspell|angular)[\w.-]*\.json[c5]?$"
    r"|(^|/)(\.golangci|\.goreleaser|\.pre-commit-config|\.mockery|codecov|\.codecov|mkdocs|[Tt]askfile|\.mdox|\.markdownlint|\.?lychee"
    r"|lefthook|skaffold|buf(\.gen)?)[\w.-]*\.(ya?ml|toml)$"
    r"|(^|/)(sonar-project|messages(_\w+)?)\.properties$"
    r"|(^|/)\.[\w-]*rc(\.\w+)?$|(^|/)\.(vscode|idea|devcontainer|storybook)/"
    r"|(^|/)([\w.-]+\.)?(openapi|swagger|schema)(\.[\w-]+)*\.(ya?ml|json)$|(^|/)dashboards?/.*\.json$"
)

# Most other JSON files are data: recorded responses, translations, dashboards.
_CONFIG_JSON = re.compile(
    r"(config|settings|options|values|param|deploy|task-?_?def|daemon)[^/]*$"
    r"|(^|/)(conf|configs?|configuration|deploy|deployments?|k8s|kubernetes|helm|charts?|terraform|infra\w*)/", re.I)

_INSTRUCTION = re.compile(r"\s*(FROM|RUN|CMD|LABEL|MAINTAINER|EXPOSE|ENV|ADD|COPY|ENTRYPOINT|VOLUME|USER"
                          r"|WORKDIR|ARG|ONBUILD|STOPSIGNAL|HEALTHCHECK|SHELL)\s", re.I)


def not_settings(lines: Mapping[int, str], language: str) -> set[int]:
    """Lines of a configuration file that configure nothing: the ``RUN`` steps of a
    Dockerfile, which build the image, and comments in a template."""
    found: set[int] = set()
    inside = False
    for number in sorted(lines):
        text = lines[number]
        if language == "dockerfile":
            if match := _INSTRUCTION.match(text):
                inside = match[1].upper() == "RUN"
        elif re.search(r"\{\{-?\s*/\*", text):
            inside = True
        if inside:
            found.add(number)
        if language != "dockerfile" and "*/" in text:
            inside = False
    return found


def config_format(path: str) -> str | None:
    """The format of a configuration file, or nothing if ``path`` is something else."""
    if _NOT_CONFIG.search(path):
        return None
    name = path.rsplit("/", 1)[-1]
    if _DOCKERFILE.match(name):
        return "dockerfile"
    if name in {"Procfile", "Caddyfile"}:
        return "conf"
    plain = _TEMPLATE.sub("", name)
    if plain.startswith(".env"):
        return "ini" if plain == ".env" or plain[4] == "." else None
    if name.startswith("_") and name.endswith(".tpl"):
        return "yaml"  # the helpers of a Helm chart
    dot = plain.rfind(".")
    kind = _SUFFIXES.get(plain[dot:]) if dot >= 0 else None
    return None if kind == "json" and not _CONFIG_JSON.search(path) else kind
