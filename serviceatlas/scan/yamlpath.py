"""Where a key stands in a YAML file, for example in which probe of which container.

``periodSeconds: 10`` says little on its own. This reads the lines around it by
their indentation. It is no YAML parser, because most Helm templates are not
valid YAML.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass

# A plain key can hold almost anything: `/users/{id}`, `GET /users`, `{{ .name }}`. One
# that is not seen would leave the settings below it under the key before.
_KEY = re.compile(
    r"""^(\s*+)((?:-\s++)*+)(?:"([^"]+)"|'([^']+)'
        |((?:\{\{[^{}]*\}\}|[^\s"'#{}\[\]:,|>%])(?:[^\s:]|:(?=\S)|\s++(?![:\#]))*+)
        )\s*:(?=\s|$)(.*)""", re.X)
_ITEM_NAME = re.compile(r"""\s*(["']?)([\w.-]+)\1\s*(?:\s#.*)?$""")
# These hold every workload or container, so they do not tell two of them apart.
_WRAPPERS = {"spec", "template", "containers", "initContainers", "services"}


@dataclass
class _Level:
    column: int
    name: str = ""  # a key, or the `name:` of a list item, which can come late
    is_item: bool = False

    def holds(self, start: int, is_item: bool) -> bool:
        # The dashes of a list may stand in the same column as its key.
        return start > self.column or (start == self.column and is_item and not self.is_item)


def key_parents(lines: Mapping[int, str]) -> dict[int, tuple[str, tuple[str, ...]]]:
    """For each line that starts with a key: the key and the names above it,
    outermost first. A list item counts with its ``name:``."""
    above: dict[int, tuple[str, list[_Level]]] = {}
    levels: list[_Level] = []
    for number in sorted(lines):
        if lines[number].startswith("---"):
            levels = []
        match = _KEY.match(lines[number])
        if not match:
            continue
        start, is_item = len(match[1]), bool(match[2])
        key = match[3] or match[4] or match[5]
        while levels and not levels[-1].holds(start, is_item):
            levels.pop()
        # `- - name: a` opens two lists.
        levels += [_Level(start + i, is_item=True) for i, ch in enumerate(match[2]) if ch == "-"]
        if key == "name" and levels and levels[-1].is_item and (name := _ITEM_NAME.match(match[6])):
            levels[-1].name = name[2]
        above[number] = key, levels.copy()
        levels.append(_Level(start + len(match[2]), key))
    return {
        number: (key, tuple(v.name for v in found if v.name and v.name not in _WRAPPERS))
        for number, (key, found) in above.items()
    }
