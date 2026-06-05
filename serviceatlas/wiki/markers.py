"""Generated-content markers so human edits survive regeneration.

Only the text between ``START`` and ``END`` is owned by ServiceAtlas. Anything a
human writes outside the markers is preserved across updates.
"""

from __future__ import annotations

import re

START = "<!-- SERVICEATLAS:START generated -->"
END = "<!-- SERVICEATLAS:END generated -->"

_BLOCK_RE = re.compile(
    re.escape(START) + r".*?" + re.escape(END),
    re.DOTALL,
)


def wrap(body: str) -> str:
    """Wrap generated body text in the ServiceAtlas markers."""
    return f"{START}\n{body.strip()}\n{END}"


def has_markers(text: str) -> bool:
    return START in text and END in text


def replace_generated(existing: str, new_body: str) -> str:
    """Replace the content inside the markers, preserving everything else."""
    return _BLOCK_RE.sub(lambda _m: wrap(new_body), existing, count=1)


def full_page(title: str, body: str) -> str:
    """Render a complete page from scratch: H1 title + wrapped generated body."""
    return f"# {title}\n\n{wrap(body)}\n"
