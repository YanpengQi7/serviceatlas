"""Read changed files, changed line ranges, and a diff summary from git."""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

# Matches unified-diff hunk headers like: @@ -12,3 +14,6 @@
_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")
_PLUSFILE_RE = re.compile(r"^\+\+\+ b/(.*)$")


class GitError(RuntimeError):
    """Raised when a git command fails or git is unavailable."""


@dataclass
class DiffResult:
    changed_files: list[str]  # repo-relative paths (added/modified/deleted)
    summary: str              # stat text for context
    # path -> list of (start_line, end_line) ranges touched on the new side
    hunks: dict[str, list[tuple[int, int]]] = field(default_factory=dict)

    def hunks_for(self, path: str) -> list[tuple[int, int]]:
        return self.hunks.get(path, [])

    def line_changed(self, path: str, start: int, end: int) -> bool:
        """True if [start, end] overlaps any changed hunk for ``path``."""
        for h_start, h_end in self.hunks.get(path, []):
            if start <= h_end and end >= h_start:
                return True
        return False


class GitDiffReader:
    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()

    def _run(self, args: list[str]) -> str:
        try:
            out = subprocess.run(
                ["git", *args],
                cwd=self.root,
                capture_output=True,
                text=True,
                check=True,
            )
        except FileNotFoundError as exc:
            raise GitError("git is not installed or not on PATH.") from exc
        except subprocess.CalledProcessError as exc:
            raise GitError(
                f"git {' '.join(args)} failed: {exc.stderr.strip() or exc}"
            ) from exc
        return out.stdout

    def diff(self, since: str) -> DiffResult:
        """Return changed files, changed line ranges, and a summary since ``since``."""
        names = self._run(["diff", "--name-only", since])
        changed = [line.strip() for line in names.splitlines() if line.strip()]
        summary = self._run(["diff", "--stat", since]).strip()
        hunks = self._parse_hunks(self._run(["diff", "--unified=0", since]))
        return DiffResult(changed_files=changed, summary=summary, hunks=hunks)

    @staticmethod
    def _parse_hunks(diff_text: str) -> dict[str, list[tuple[int, int]]]:
        hunks: dict[str, list[tuple[int, int]]] = {}
        current: str | None = None
        for line in diff_text.splitlines():
            m_file = _PLUSFILE_RE.match(line)
            if m_file:
                current = m_file.group(1)
                continue
            m_hunk = _HUNK_RE.match(line)
            if m_hunk and current is not None:
                start = int(m_hunk.group(1))
                count = int(m_hunk.group(2)) if m_hunk.group(2) else 1
                # count == 0 marks a pure deletion at the anchor line.
                end = start if count == 0 else start + count - 1
                hunks.setdefault(current, []).append((start, end))
        return hunks
