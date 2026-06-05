from serviceatlas.scan.reliability import (
    CRITICAL_PATH,
    HEALTH_CHECK,
    RETRY,
    TIMEOUT,
    extract_signals,
)


def test_extract_basic_signals():
    content = (
        "def charge_payment():\n"            # critical_path
        "    timeout = 5\n"                   # timeout
        "    for attempt in range(max_retries):\n"  # retry
        "        pass\n"
    )
    sigs = extract_signals(content, "python", "pay.py")
    kinds = {s.kind for s in sigs}
    assert CRITICAL_PATH in kinds
    assert TIMEOUT in kinds
    assert RETRY in kinds
    # line numbers are populated
    assert all(s.start_line >= 1 for s in sigs)


def test_health_check_in_yaml():
    content = "livenessProbe:\n  httpGet:\n    path: /healthz\n"
    sigs = extract_signals(content, "yaml", "deploy.yaml")
    assert any(s.kind == HEALTH_CHECK for s in sigs)


def test_skips_markdown():
    assert extract_signals("# retry timeout payment", "markdown", "README.md") == []


def test_caps_per_kind():
    content = "\n".join("retry" for _ in range(50))
    sigs = extract_signals(content, "python", "f.py")
    retries = [s for s in sigs if s.kind == RETRY]
    assert len(retries) <= 6
