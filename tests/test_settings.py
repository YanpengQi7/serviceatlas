import pytest

from serviceatlas.update.gitdiff import DiffResult, Hunk, parse_patch
from serviceatlas.update.settings import changed_settings, settings_in


def _changes(path, removed=(), added=(), before=""):
    hunk = Hunk(list(enumerate(removed, 1)), list(enumerate(added, 1)), before)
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
    ("values.yaml", "replicaCount: 3", "replicaCount", "3"),
    ("a.go", "uploadConcurrency = 2", "uploadConcurrency", "2"),
    ("a.yaml", "concurrencyLimit: 5", "concurrencyLimit", "5"),
    ("A.java", "private int maxConcurrentStreams = 50;", "maxConcurrentStreams", "50"),
    ("a.ts", "maxJobWorkers: 4,", "maxJobWorkers", "4"),
    ("a.py", "MAX_APPLY_ATTEMPTS = 5", "MAX_APPLY_ATTEMPTS", "5"),
    ("compose.yml", "  start_period: 90s", "start_period", "90s"),
    ("a.go", 'd := flag.Duration("http-timeout", 5*time.Second, "Time limit.")', "http-timeout", "5*time.Second"),
    ("a.go", 'flag.DurationVar(&c.Timeout, "http-timeout", 30*time.Second,', "http-timeout", "30*time.Second"),
    ("a.go", 'fs.IntVarP(&n, "max-retries", "r", 3, "Retries.")', "max-retries", "3"),
    ("a.go", 'cmd.Flag("upload-concurrency", "Workers (0 = off).").Default("5").IntVar(&n)', "upload-concurrency", '"5"'),
    ("k8s.yaml", "    failureThreshold: 5 # was 3", "failureThreshold", "5"),
    ("c.json", '  "maxRetries": 4,', "maxRetries", "4"),
    ("c.toml", 'read-timeout = "10s"', "read-timeout", '"10s"'),
    ("compose.yml", "command: run worker --concurrency=4 --rpc-host=a:50051", "concurrency", "4"),
    ("compose.yml", 'command: ["worker", "--max-retries=3", "--verbose"]', "max-retries", "3"),
    ("d.yaml", "  - --timeout={{ .Values.timeout | default 5 }}", "timeout", "{{ .Values.timeout | default 5 }}"),
    ("Dockerfile", "HEALTHCHECK --interval=30s --timeout=3s CMD curl localhost", "timeout", "3s"),
    ("task.json", '{"name": "DB_TIMEOUT", "value": "30"},', "DB_TIMEOUT", '"30"'),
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
    ("a.go", "reader.prefetched = 64 << 10"),
    ("a.go", "metadataPrefetchBytes := 64 << 10"),
    ("web/signup.e2e.ts", "await page.waitForTimeout(500);"),
    ("a.tsx", "useQuery({ ...options, retry: false })"),
    ("a.tsx", "<Link href={url} prefetch={false}>"),
    ("a.tsx", "onClick={() => setRetryOpen(true)}"),
    ("charts/app/unittests/deployment_test.yaml", "timeoutSeconds: 5"),
    ("charts/app/ci/probes-values.yaml", "timeoutSeconds: 5"),
    ("packages/testing/playwright/pages/Editor.ts", "await expect(x).toBe(y, { timeout: 1_000 })"),
    ("systemtest/src/main/java/Logs.java", "client.withTimeout(30)"),
    ("internal/testutil/chart.go", "replicas: 1"),
    ("a.go", "func (c *Client) withRetry(ctx context.Context, a *wfv1.Action) error {"),
    ("a.go", "retry := &wfv1.RetryAction{}"),
    ("a.go", "RequestTimeout: params.RequestTimeout.GetAsInt64(),"),
    ("package.json", '"express-rate-limit": "^8.2.2",'),
    ("Cargo.toml", 'x-circuit-breaker = { path = "crates/breaker", version = "0.1.0" }'),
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


def test_env_var_that_gets_a_default_by_assignment():
    [setting] = settings_in("process.env.MODE ??= '1';", 1, "javascript")
    assert (setting.name, setting.value) == ("MODE", "'1'")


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


def test_another_flag_of_the_same_command_is_not_a_change():
    line = "command: run worker --concurrency=4 --rpc-host=a:50051"
    assert _changes("compose.yml", [line], [line + " --max-tasks=100"]) == []
    assert _changes("compose.yml", [line], [line.replace("=4", "=8")]) == [("changed", "concurrency", "4", "8")]


def test_kubernetes_variable_with_its_name_on_the_line_above():
    assert _changes("d.yaml", ['  value: "30"'], ['  value: "5"'], before="- name: HTTP_TIMEOUT") == [
        ("changed", "HTTP_TIMEOUT", '"30"', '"5"')
    ]
    assert _changes("d.yaml", added=["- name: MAX_RETRIES", "  value: '3'"]) == [("added", "MAX_RETRIES", None, "'3'")]
    assert _changes("d.yaml", ['  value: "30"'], ['  value: "5"'], before="- name: GREETING") == []


def test_line_above_a_change_is_read_from_the_patch():
    patch = (
        "diff --git a/d.yaml b/d.yaml\n--- a/d.yaml\n+++ b/d.yaml\n"
        '@@ -4,3 +4,3 @@\n - name: HTTP_TIMEOUT\n-  value: "30"\n+  value: "5"\n - name: X\n'
    )
    assert parse_patch(patch)["d.yaml"][0].before == "- name: HTTP_TIMEOUT"


def test_wrapped_call_is_one_value():
    one = "get(u, timeout=httpx.Timeout(5, connect=3))"
    wrapped = ["get(", "    u,", "    timeout=httpx.Timeout(  # don't raise", "        5,", "        connect=3,", "    ),", ")"]
    assert _changes("a.py", [one], wrapped) == []
    assert _changes("a.py", [one], [w.replace("5", "9") for w in wrapped]) == [
        ("changed", "timeout", "httpx.Timeout(5, connect=3)", "httpx.Timeout(9, connect=3)")
    ]
    assert _changes("a.py", added=["READ_TIMEOUT: float = Field(", "    default=10.0,", ")"]) == [
        ("added", "READ_TIMEOUT", None, "Field(default=10.0)")
    ]


def test_layout_and_quotes_are_not_a_change():
    assert _changes("a.py", ["timeout = '5s'"], ['timeout = "5s"']) == []
    assert _changes("a.py", ["timeout = 30"], ["timeout = (", "    30  # don't wait longer", ")"]) == []
    assert _changes("a.py", ["timeout = (3, 30)"], ["timeout = (3, 60)"]) == [
        ("changed", "timeout", "(3, 30)", "(3, 60)")
    ]


def test_variable_that_moved_inside_a_file_is_not_a_change():
    old, new = 'a = os.getenv("KUBECONFIG")', 'if x := os.getenv("KUBECONFIG"):'
    hunks = [Hunk([(1, old)], []), Hunk([], [(9, new)])]
    assert changed_settings(DiffResult(["a.py"], "", {"a.py": hunks})) == []
    split = {"a.py": hunks[:1], "b.py": hunks[1:]}
    assert len(changed_settings(DiffResult(["a.py", "b.py"], "", split))) == 2


def test_client_setting_that_leaves_one_call_for_another_is_reported():
    hunks = [Hunk([(1, "get(a, timeout=5)")], [(1, "get(a)")]), Hunk([(9, "get(b)")], [(9, "get(b, timeout=5)")])]
    assert len(changed_settings(DiffResult(["a.py"], "", {"a.py": hunks}))) == 2


@pytest.mark.parametrize(("path", "line"), [
    ("d.yaml", "- --timeout=30"),
    ("d.yaml", "command: worker --max-retries 30 --verbose"),
    ("Dockerfile", "ENV WEB_TIMEOUT=30"),
])
def test_minus_one_is_a_value_and_not_another_flag(path, line):
    [(action, _, before, after)] = _changes(path, [line], [line.replace("30", "-1")])
    assert (action, before, after) == ("changed", "30", "-1")


def test_default_of_a_go_flag_on_the_next_line():
    lines = ['cmd.Flag("max-retries", "Retries.").', '\tDefault("5").IntVar(&c.MaxRetries)']
    assert _changes("a.go", added=lines) == [("added", "max-retries", None, '"5"')]


def test_go_log_field_is_not_a_flag():
    assert _changes("a.go", added=['log.Info("x", zap.Int("max-retries", 3), zap.Duration("timeout", 5*time.Second))']) == []


def test_flag_without_a_value():
    assert _changes("d.yaml", added=["command: worker --retry --port=80"]) == []


def test_default_in_a_function_that_is_defined_over_several_lines():
    lines = ["const fetchWithTimeout = async (", "  url: string,", "  timeoutMs: number = 30_000", ") => {"]
    assert _changes("a.ts", added=lines) == [("added", "timeoutMs", None, "30_000")]


def test_minified_line_below_an_open_call_is_not_read():
    [setting] = settings_in("get(timeout=Timeout(5,", 1, "python", ["x" * 1000, "connect=3))"])
    assert (setting.value, setting.end) == ("Timeout(5,", 1)


@pytest.mark.parametrize(("path", "before", "after"), [
    ("a.ts", "retry: 3,", "retry: false,"),
    ("a.ts", "retry: { limit: 3 },", "retry: false,"),
    ("a.ts", "channel.prefetch(10)", "channel.prefetch(1)"),
    ("a.py", "channel.basic_qos(prefetch_count=10)", "channel.basic_qos(prefetch_count=1)"),
    ("a.py", "worker_prefetch_multiplier = 4", "worker_prefetch_multiplier = 1"),
    ("a.yaml", "RABBITMQ_PREFETCH: 10", "RABBITMQ_PREFETCH: 1"),
    ("a.ts", "client.setMaxRetries(3)", "client.setMaxRetries(0)"),
    ("a.ts", "retry: (count) => count < 3,", "retry: (count) => count < 1,"),
    ("a.py", "retry=True,", "retry=False,"),
    ("a.yaml", "retry: true", "retry: false"),
])
def test_policy_is_reported(path, before, after):
    assert [c[0] for c in _changes(path, [before], [after])] == ["changed"]
