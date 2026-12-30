from serviceatlas.scan.reliability import extract_signals


def _kinds(content, language, path):
    return {s.kind for s in extract_signals(content, language, path)}


def test_names_inside_identifiers():
    kinds = _kinds("REQUEST_TIMEOUT = 5\nmaxRetries = 3\n", "python", "pay.py")
    assert {"timeout", "retry"} <= kinds


def test_one_line_can_have_several_kinds():
    kinds = _kinds('t = os.environ["HTTP_TIMEOUT"]', "python", "a.py")
    assert kinds == {"env_var", "timeout"}


def test_health_check_in_yaml():
    assert "health_check" in _kinds("livenessProbe:\n  httpGet:\n    path: /healthz\n", "yaml", "d.yaml")


def test_alert_rule_only_in_yaml():
    assert "alert_rule" in _kinds("rules:\n  - alert: HighErrorRate\n", "yaml", "alerts.yaml")
    assert "alert_rule" not in _kinds("const x = { alert: open }\n - alert: x", "javascript", "a.js")


def test_word_order_and_counter_are_not_signals():
    content = "from collections import Counter\nn = Counter(order)\nauth = token\n"
    assert _kinds(content, "python", "a.py") == set()


def test_tests_lock_files_and_docs_are_skipped():
    assert extract_signals("timeout = 5", "python", "tests/test_a.py") == []
    assert extract_signals("jaeger: 1", "yaml", "pnpm-lock.yaml") == []
    assert extract_signals("# retry timeout", "markdown", "README.md") == []


def test_line_numbers_match_git():
    # A form feed is not a line end for git or an editor.
    signals = extract_signals("a = 1\x0c\ntimeout = 5\n", "python", "a.py")
    assert [s.start_line for s in signals] == [2]
