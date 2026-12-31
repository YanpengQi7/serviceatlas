import time

import pytest

from serviceatlas.scan.yamlpath import key_parents
from serviceatlas.update.gitdiff import DiffResult, Hunk
from serviceatlas.update.settings import changed_settings

MANIFEST = """\
kind: Deployment
spec:
  replicas: 2
  template:
    spec:
      containers:
      - name: "web"  # the site
        env:
        - name: MODE
          value: fast
        {{- if .Values.probes }}
        livenessProbe:
          httpGet: {path: /, port: 80}
          periodSeconds: 10
        {{- end }}
      - livenessProbe:
          periodSeconds: 11
        name: late
      - name: {{ .Chart.Name }}
        readinessProbe:
          periodSeconds: 12
---
timeout: 5
"""


def _numbered(text):
    return dict(enumerate(text.split("\n"), 1))


def _diff(tmp_path, files):
    """A diff of files given as ``{name: (old text, new text)}``."""
    hunks = {}
    for name, (old, new) in files.items():
        (tmp_path / name).write_text(new)
        a, b = old.split("\n"), new.split("\n")
        same = 0
        while same < min(len(a), len(b)) and a[same] == b[same]:
            same += 1
        tail = 0
        while tail < min(len(a), len(b)) - same and a[-1 - tail] == b[-1 - tail]:
            tail += 1
        hunks[name] = [Hunk(list(enumerate(a, 1))[same:len(a) - tail], list(enumerate(b, 1))[same:len(b) - tail])]
    return DiffResult(list(files), "", hunks, tmp_path)


def _rows(diff):
    return [(c.action, c.shown_name, c.before and c.before.value, c.after and c.after.value)
            for c in changed_settings(diff)]


def test_keys_above():
    found = {number: (*above, key) for number, (key, above) in key_parents(_numbered(MANIFEST)).items()}
    assert found[3] == ("replicas",)
    assert found[14] == ("web", "livenessProbe", "periodSeconds")
    assert found[17] == ("late", "livenessProbe", "periodSeconds")
    assert found[21] == ("readinessProbe", "periodSeconds")
    assert found[23] == ("timeout",)


def test_unusual_keys_do_not_hide_behind_the_key_before():
    keys = ["foo", "{{ .name }}", '"{{ $x }}"', "/users/{id}", "GET /a/*", "a@b", "http://x:80", "my app", "$ref"]
    text = "all:\n" + "".join(f"  {key}:\n    timeout: 5\n" for key in keys)
    found = key_parents(_numbered(text))
    assert [found[n][1][-1] for n in range(3, 3 + 2 * len(keys), 2)] == [key.strip('"') for key in keys]


def test_list_in_a_list():
    text = "steps:\n- - name: a\n    timeout: 1\n  - name: b\n    timeout: 2\n- - name: c\n    timeout: 3\n"
    found = key_parents(_numbered(text))
    assert [found[n][1] for n in (3, 5, 7)] == [("steps", "a"), ("steps", "b"), ("steps", "c")]


@pytest.mark.parametrize("line", ["- " * 50_000 + "x", "a" + " " * 100_000 + "b", "a:" * 50_000, "{{" * 50_000])
def test_odd_long_line_is_read_in_linear_time(line):
    start = time.perf_counter()
    key_parents({1: line})
    assert time.perf_counter() - start < 2


def test_probe_and_container_are_named(tmp_path):
    diff = _diff(tmp_path, {"d.yaml": (MANIFEST, MANIFEST.replace("Seconds: 10", "Seconds: 30"))})
    assert _rows(diff) == [("changed", "web.livenessProbe.periodSeconds", "10", "30")]


def test_probes_that_swap_values_changed_both(tmp_path):
    old = "livenessProbe:\n  periodSeconds: 10\nreadinessProbe:\n  periodSeconds: 20\n"
    new = "livenessProbe:\n  periodSeconds: 20\nreadinessProbe:\n  periodSeconds: 10\n"
    assert _rows(_diff(tmp_path, {"values.yaml": (old, new)})) == [
        ("changed", "livenessProbe.periodSeconds", "10", "20"),
        ("changed", "readinessProbe.periodSeconds", "20", "10"),
    ]


def test_one_probe_does_not_stand_in_for_another(tmp_path):
    probe = "{}:\n  periodSeconds: 10\n"
    files = {"a.yaml": (probe.format("livenessProbe"), ""), "b.yaml": ("", probe.format("readinessProbe"))}
    assert _rows(_diff(tmp_path, files)) == [
        ("removed", "livenessProbe.periodSeconds", "10", None),
        ("added", "readinessProbe.periodSeconds", None, "10"),
    ]
    files = {"a.yaml": (probe.format("livenessProbe"), ""), "b.yaml": ("", "web:\n" + probe.format("livenessProbe"))}
    assert _rows(_diff(tmp_path, files)) == []


def test_renamed_parent_is_not_a_change(tmp_path):
    old = "server:\n  replicas: 3\n"
    assert _rows(_diff(tmp_path, {"values.yaml": (old, old.replace("server", "web"))})) == []


def test_old_lines_are_rebuilt_from_the_hunks(tmp_path):
    (tmp_path / "a.yaml").write_text("a\nB\nB2\nc\nd\nf")
    hunks = [Hunk([(2, "b")], [(2, "B"), (3, "B2")]), Hunk([(5, "e")], [])]
    old, new = DiffResult(["a.yaml"], "", {"a.yaml": hunks}, tmp_path).both_sides("a.yaml")
    assert [old[n] for n in sorted(old)] == ["a", "b", "c", "d", "e", "f"]
    assert sorted(old) == [1, 2, 3, 4, 5, 6]
    assert new[3] == "B2"
