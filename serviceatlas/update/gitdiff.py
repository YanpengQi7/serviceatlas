"""Read a change set from git: changed files plus the removed and added lines."""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

_HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


class GitError(RuntimeError):
    """Raised when a git command fails or git is unavailable."""


@dataclass
class Hunk:
    """One changed block. Lines are ``(line_number, text)``."""

    removed: list[tuple[int, str]] = field(default_factory=list)
    added: list[tuple[int, str]] = field(default_factory=list)
    before: str = field(default="", compare=False)  # the unchanged line above, if known


@dataclass
class DiffResult:
    changed_files: list[str]  # paths relative to the analysed root
    summary: str              # `git diff --stat` text, used as model context
    hunks: dict[str, list[Hunk]] = field(default_factory=dict)
    root: Path | None = None  # where the new files are, if they can be read

    def added_lines(self, path: str) -> set[int]:
        return {n for hunk in self.hunks.get(path, []) for n, _ in hunk.added}

    def new_text(self, path: str) -> str:
        """The new content of a file, or nothing if it is gone."""
        file = self.root / path if self.root else None
        try:
            if file is None or file.is_symlink():
                return ""
            return file.read_bytes().decode("utf-8", "replace")
        except OSError:
            return ""

    def both_sides(self, path: str) -> tuple[dict[int, str], dict[int, str]]:
        """The old and the new lines of a file by number. The old ones are made
        from the new ones and the hunks."""
        text = self.new_text(path)
        added = self.added_lines(path)
        if added and not text:
            return {}, {}
        new = dict(enumerate((t.rstrip("\r") for t in text.split("\n")), 1)) if text else {}
        old = {n: t for hunk in self.hunks.get(path, []) for n, t in hunk.removed}
        number = 1
        for n, unchanged in new.items():
            if n in added:
                continue
            while number in old:
                number += 1
            old[number] = unchanged
        return old, new


class GitDiffReader:
    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()

    def _run(self, args: list[str]) -> str:
        try:
            out = subprocess.run(["git", *args], cwd=self.root, capture_output=True, check=True)
        except FileNotFoundError as exc:
            raise GitError("git is not installed or not on PATH.") from exc
        except subprocess.CalledProcessError as exc:
            detail = exc.stderr.decode("utf-8", "replace").strip()
            raise GitError(f"git {' '.join(args)} failed: {detail or exc}") from exc
        # Repositories can hold files in any encoding, so never fail on decoding.
        return out.stdout.decode("utf-8", "replace")

    def merge_base(self, since: str) -> str:
        """The commit where HEAD left ``since``.

        Comparing with the tip of ``since`` would also report, in reverse,
        everything merged there after this branch started.
        """
        if since.startswith("-"):
            raise GitError(f"Not a git ref: {since}")
        self._run(["rev-parse", "--verify", "--quiet", f"{since}^{{commit}}"])
        try:
            return self._run(["merge-base", since, "HEAD"]).strip()
        except GitError as exc:
            raise GitError(
                f"No common commit between {since} and HEAD. In a shallow clone, "
                "fetch the full history first (actions/checkout: fetch-depth: 0)."
            ) from exc

    def diff(self, since: str) -> DiffResult:
        """Compare the working tree with the point where HEAD left ``since``.

        Untracked files are not part of a git diff; ``git add`` them first.
        """
        base = self.merge_base(since)
        # --relative: paths relative to the analysed directory, which may be a
        # subdirectory of the git repository. The rest shuts out user git config.
        common = ["diff", "--relative", "--no-color", "--no-ext-diff", "--no-textconv", "-M"]
        names = self._run([*common, "--name-only", "-z", base])
        patch = self._run(
            ["-c", "core.quotepath=off", *common, "--unified=1",
             "--src-prefix=a/", "--dst-prefix=b/", base]
        )
        return DiffResult(
            changed_files=[n for n in names.split("\0") if n],
            summary=self._run([*common, "--stat", base]).strip(),
            hunks=parse_patch(patch),
            root=self.root,
        )


def parse_patch(patch: str) -> dict[str, list[Hunk]]:
    """Parse ``git diff`` output into blocks of changed lines per path.

    Context lines, if there are any, end one block and start the next. A
    deleted file is listed under its old path. Line counts from the hunk
    header are followed, so content that looks like a header is not mistaken
    for one.
    """
    files: dict[str, list[Hunk]] = {}
    old_path = path = ""
    # Not splitlines(): that also splits on form feeds and other characters
    # that git does not treat as line ends.
    lines = iter(patch.split("\n"))
    for line in lines:
        if line.startswith("--- "):
            old_path = line[4:].rstrip("\t").removeprefix("a/")
        elif line.startswith("+++ "):
            path = line[4:].rstrip("\t").removeprefix("b/")
            if path == "/dev/null":
                path = old_path
        elif match := _HUNK_RE.match(line):
            old_no, new_no = int(match[1]), int(match[3])
            old_left = int(match[2] or 1)
            new_left = int(match[4] or 1)
            hunk = Hunk()
            while old_left or new_left:
                body = next(lines, None)
                if body is None:
                    break
                if body.startswith("\\"):  # "\\ No newline at end of file"
                    continue
                text = body[1:].rstrip("\r")
                if body.startswith("-"):
                    hunk.removed.append((old_no, text))
                    old_no, old_left = old_no + 1, old_left - 1
                elif body.startswith("+"):
                    hunk.added.append((new_no, text))
                    new_no, new_left = new_no + 1, new_left - 1
                else:
                    if hunk.removed or hunk.added:
                        files.setdefault(path, []).append(hunk)
                        hunk = Hunk()
                    hunk.before = text
                    old_no, old_left = old_no + 1, old_left - 1
                    new_no, new_left = new_no + 1, new_left - 1
            if hunk.removed or hunk.added:
                files.setdefault(path, []).append(hunk)
    return files
