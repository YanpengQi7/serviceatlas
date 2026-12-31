"""Run the report on the pull requests in pull_requests.json and write results.md.

The table is what ``--include-code`` reports; the text says how many remain by default.

    python evidence/run.py

Downloads public diffs from github.com into evidence/diffs/ (kept, not
committed). No token and no model needed.
"""

import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from serviceatlas.update.gitdiff import DiffResult, parse_patch
from serviceatlas.update.settings import changed_settings

HERE = Path(__file__).parent
SETS = {
    "about-settings": "Pull requests with a title about timeouts, retries, pool sizes or probes",
    "recent-2": "Recent pull requests, not used while writing the rules",
    "recent-1": "Recent pull requests, used while writing the rules",
}


def diff_of(repo: str, number: int) -> str:
    cached = HERE / "diffs" / f"{repo.replace('/', '_')}_{number}.diff"
    if not cached.exists():
        cached.parent.mkdir(exist_ok=True)
        for attempt in range(4):
            try:
                url = f"https://github.com/{repo}/pull/{number}.diff"
                with urllib.request.urlopen(url, timeout=60) as response:
                    cached.write_bytes(response.read())
                break
            except (urllib.error.URLError, TimeoutError) as exc:
                if attempt == 3:
                    sys.exit(f"{repo}#{number}: {exc}")
                time.sleep(20 * (attempt + 1))
        time.sleep(1)
    return cached.read_bytes().decode("utf-8", "replace")


def main() -> None:
    lines = ["# Results", "", "Written by `python evidence/run.py`. See [README.md](README.md).", ""]
    entries = json.loads((HERE / "pull_requests.json").read_text())
    for name, title in SETS.items():
        prs = [e for e in entries if e["set"] == name]
        rows, found = [], 0
        for pr in prs:
            hunks = parse_patch(diff_of(pr["repo"], pr["number"]))
            changes = changed_settings(DiffResult(list(hunks), "", hunks))
            pr["reported"] = bool(changes)
            pr["default"] = any(c.in_config for c in changes)
            found += len(changes)
            if not changes and not pr.get("changes_a_setting"):
                continue
            label = {True: "yes", False: "no"}.get(pr.get("changes_a_setting"), "")
            names = ", ".join(dict.fromkeys(f"`{c.name}`" for c in changes)) or "nothing"
            link = f"[{pr['repo']}#{pr['number']}](https://github.com/{pr['repo']}/pull/{pr['number']})"
            rows.append(f"| {link} | {label} | {names} |")
        reported = [p for p in prs if p["reported"]]
        lines += [f"## {title}", "", f"{len(reported)} of {len(prs)} have a report, {found} rows in total. "
                  f"{sum(p['default'] for p in prs)} have one by default, from configuration files only."]
        if name == "about-settings":
            real = [p for p in prs if p["changes_a_setting"]]
            hit = [p for p in real if p["reported"]]
            lines += ["", f"{len(real)} of them are labelled as changing a setting. The report found {len(hit)} of "
                          f"those, and {len(reported) - len(hit)} others."]
        lines += ["", "| Pull request | Changes a setting (label) | Reported |", "|---|---|---|", *rows, ""]
    (HERE / "results.md").write_text("\n".join(lines), encoding="utf-8")
    print((HERE / "results.md").read_text())


if __name__ == "__main__":
    main()
