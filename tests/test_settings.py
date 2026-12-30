import pytest

from serviceatlas.update.gitdiff import DiffResult, Hunk, parse_patch
from serviceatlas.update.settings import changed_settings, settings_in


def _changes(path, removed=(), added=()):
    hunk = Hunk(list(enumerate(removed, 1)), list(enumerate(added, 1)))
    diff = DiffResult([path], "", {path: [hunk]})
    return [
        (c.action, c.name, c.before and c.before.value, c.after and c.after.value)
        for c in changed_settings(diff)
    ]


@pytest.mark.parametrize(("path", "line", "name", "value"), [
    ("a.py", 'requests.get(url, timeout=5)', "timeout", "5"),
    ("a.py", "    DB_POOL_SIZE: int = 10  # per worker", "DB_POOL_SIZE", "10"),
    ("a.py", '{"timeout": 30, "x": 1}', "timeout", "30"),
    ("a.py", "session = Session(timeout=aiohttp.ClientTimeout(total=5))", "timeout", "aiohttp.ClientTimeout(total=5)"),
    ("a.go", "    ReadTimeout:  5 * time.Second,", "ReadTimeout", "5 * time.Second"),
    ("a.go", "db.SetMaxOpenConns(20)", "SetMaxOpenConns", "20"),
    ("a.ts", "const client = new Redis({ maxRetriesPerRequest: 3, lazy: true })", "maxRetriesPerRequest", "3"),
    ("A.java", ".connectTimeout(Duration.ofSeconds(2))", "connectTimeout", "Duration.ofSeconds(2)"),
    ("k8s.yaml", "  replicas: 3", "replicas", "3"),
    ("k8s.yaml", "    failureThreshold: 5 # was 3", "failureThreshold", "5"),
    ("c.json", '  "maxRetries": 4,', "maxRetries", "4"),
    ("c.toml", 'read-timeout = "10s"', "read-timeout", '"10s"'),
])
def test_finds_setting(path, line, name, value):
    assert _changes(path, added=[line]) == [("added", name, None, value)]


@pytest.mark.parametrize(("path", "line"), [
    ("a.ts", "setTimeout(() => close(), 300)"),
    ("a.py", "except TimeoutError(5):"),
    ("a.py", "# timeout = 5"),
    ("a.py", "def fetch(url, timeout: float) -> None:"),
    ("a.py", "    return fetch(url, timeout=timeout)"),
    ("a.py", 'raise ValueError("bad timeout: 5 seconds")'),
    ("a.py", "if timeout == 5:"),
    ("a.go", "func connectTimeout(n int) {"),
    ("tests/test_a.py", "timeout=5"),
    ("package-lock.json", '"p-retry": "4.6.2",'),
    ("web/locales/en.json", '"timeout": "Timeout 5"'),
    (".github/workflows/ci.yml", "timeout-minutes: 10"),
])
def test_ignores(path, line):
    assert _changes(path, added=[line]) == []


def test_changed_value():
    assert _changes("a.py", ["x = get(u, timeout=30)"], ["x = get(url, timeout=1)"]) == [
        ("changed", "timeout", "30", "1")
    ]


def test_removed_setting():
    assert _changes("a.py", ["x = get(u, timeout=30)"], ["x = get(u)"]) == [
        ("removed", "timeout", "30", None)
    ]


def test_same_value_on_a_reformatted_line_is_not_a_change():
    assert _changes("a.py", ["x = get(u, timeout=30)"], ["x = get(", "    u,", "    timeout=30,", ")"]) == []


def test_moved_line_is_not_a_change():
    diff = DiffResult(["a.py", "b.py"], "", {
        "a.py": [Hunk([(1, "TIMEOUT = 5")], [])],
        "b.py": [Hunk([], [(9, "TIMEOUT = 5")])],
    })
    assert changed_settings(diff) == []


def test_every_line_of_a_long_file_counts():
    lines = [f"x{i} = dict(timeout={i})" for i in range(1, 30)]
    assert len(_changes("a.py", added=lines)) == 29


def test_env_var_default():
    found = settings_in('T = int(os.environ.get("NOTIFY_TIMEOUT", "0.5"))', 1, "python")
    assert ("NOTIFY_TIMEOUT", '"0.5"') in [(s.name, s.value) for s in found]
    found = settings_in("const mode = process.env.MODE === 'x'", 1, "javascript")
    assert [(s.name, s.value) for s in found] == [("MODE", "")]


def test_parse_patch_with_context_and_odd_content():
    patch = (
        "diff --git a/a b.py b/a b.py\n--- a/a b.py\t\n+++ b/a b.py\t\n"
        "@@ -1,4 +1,4 @@\n one\n-- old\n+++ new\n three\n-four\n\\ No newline at end of file\n+4\r\n"
        "diff --git a/gone.py b/gone.py\n--- a/gone.py\n+++ /dev/null\n@@ -1 +0,0 @@\n-timeout = 5\n"
    )
    hunks = parse_patch(patch)
    assert hunks["a b.py"] == [
        Hunk([(2, "- old")], [(2, "++ new")]),
        Hunk([(4, "four")], [(4, "4")]),
    ]
    assert hunks["gone.py"] == [Hunk([(1, "timeout = 5")], [])]


def test_new_env_default_is_reported_once():
    before = 'TIMEOUT = float(os.environ.get("T", "2.0"))'
    assert _changes("a.py", [before], [before.replace("2.0", "0.5")]) == [("changed", "T", '"2.0"', '"0.5"')]
