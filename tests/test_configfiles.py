import pytest

from serviceatlas.scan.configfiles import config_format
from serviceatlas.scan.paths import is_service_file
from serviceatlas.update.gitdiff import DiffResult, Hunk
from serviceatlas.update.settings import changed_settings


@pytest.mark.parametrize(("path", "kind"), [
    ("deploy/k8s.yaml", "yaml"),
    ("docker-compose.yml", "yaml"),
    ("src/main/resources/application.yml", "yaml"),
    ("charts/app/templates/_helpers.tpl", "yaml"),
    ("config/app.yml.j2", "yaml"),
    ("schema-registry/values.yaml", "yaml"),
    ("schema-registry.yaml", "yaml"),
    ("appsettings.json", "json"),
    ("config/default.json", "json"),
    ("ecs/task-definition.json", "json"),
    ("traefik.toml", "toml"),
    ("infra/main.tf", "terraform"),
    ("infra/prod.tfvars", "terraform"),
    ("job.nomad.hcl", "terraform"),
    ("Dockerfile", "dockerfile"),
    ("docker/Dockerfile.worker", "dockerfile"),
    ("api.Dockerfile", "dockerfile"),
    ("Containerfile", "dockerfile"),
    ("src/main/resources/application.properties", "ini"),
    ("php.ini", "ini"),
    (".env", "ini"),
    (".env.example", "ini"),
    ("prod.env", "ini"),
    ("deploy/app.service", "ini"),
    ("nginx/nginx.conf.template", "conf"),
    ("haproxy.cfg", "conf"),
    ("Procfile", "conf"),
])
def test_configuration_file(path, kind):
    assert config_format(path) == kind
    assert is_service_file(path)


@pytest.mark.parametrize("path", [
    "app/settings.py", "next.config.js", "vite.config.ts", "gunicorn.conf.py", "main.go",  # programs
    "deploy.sh", ".envrc", "Makefile", "pom.xml", "README.md", "environment.txt",
    "package.json", "web/package.json", "Cargo.toml", "pyproject.toml", "setup.cfg", "pnpm-workspace.yaml",
    "gradle.properties", "gradle/wrapper/gradle-wrapper.properties",
    ".golangci.yml", ".pre-commit-config.yaml", "tsconfig.base.json", ".eslintrc.json", "renovate.json",
    "api/openapi.yaml", "openapi.generated.yml", "config.schema.json", "grafana/dashboards/api.json",
    "messages_de.properties", "recordings/response_1.json", "data/models.json", ".mdox.validate.yaml",
])
def test_not_a_configuration_file(path):
    assert config_format(path) is None


@pytest.mark.parametrize("path", [
    "ci/deploy.yaml", ".cirrus.yml", "shop-e2e/cases/compose.yml", ".azure/templates/build.yaml", "cloudbuild.yaml", ".travis.yml", "azure-pipelines-release.yml",
    "bitbucket-pipelines.yml", ".packit.yaml", "Dockerfile.ci", "shop-examples/k8s/web.yaml",
    "docker-compose.integration.yml", "docker/docker-compose-ui-e2e.yaml", "compose.test.yaml", "collector.test.yaml", "config/samples/app_v1.yaml", "poetry.lock",
])
def test_ci_and_samples_are_never_read(path):
    assert not is_service_file(path) or config_format(path) is None


def test_default_in_a_template_counts():
    assert _rows("d.yaml", "", 'timeoutSeconds: {{ index .Values "a1" "timeout" | default "30" }}') != []


def _rows(path, old, new, root=None):
    hunk = Hunk(list(enumerate(old.split("\n"), 1)), list(enumerate(new.split("\n"), 1)))
    if root:
        (root / path).write_text(new)
    return [(c.action, c.shown_name, c.before and c.before.value, c.after and c.after.value, c.in_config)
            for c in changed_settings(DiffResult([path], "", {path: [hunk]}, root))]


@pytest.mark.parametrize(("path", "line", "name", "value"), [
    ("a.properties", "spring.datasource.hikari.maximum-pool-size=10", "spring.datasource.hikari.maximum-pool-size", "10"),
    ("a.properties", "client.timeout : 30s", "client.timeout", "30s"),
    ("pgbouncer.ini", "default_pool_size = 25 ; per user", "default_pool_size", "25"),
    (".env.example", "HTTP_TIMEOUT=30", "HTTP_TIMEOUT", "30"),
    (".env", 'export MAX_RETRIES="3"  # was 5', "MAX_RETRIES", '"3"'),
    ("app.service", "TimeoutStopSec=90", "TimeoutStopSec", "90"),
    ("app.service", "ExecStart=/usr/bin/app --timeout 30 --port 80", "timeout", "30"),
    ("nginx.conf", "    proxy_read_timeout 60s;", "proxy_read_timeout", "60s"),
    ("nginx.conf", "    server 10.0.0.1:80 max_fails=3 fail_timeout=10s;", "fail_timeout", "10s"),
    ("haproxy.cfg", "    timeout connect 5s", "timeout connect", "5s"),
    ("postgresql.conf", "max_connections = 200\t\t# (change requires restart)", "max_connections", "200"),
    ("application.conf", "request-timeout: 20 s,", "request-timeout", "20 s"),
    ("Procfile", "web: gunicorn app --timeout 30", "timeout", "30"),
    ("main.tf", "  max_retries = 3", "max_retries", "3"),
    ("compose.yaml", "      GUNICORN_WORKERS: ${GUNICORN_WORKERS:-2}", "GUNICORN_WORKERS", "${GUNICORN_WORKERS:-2}"),
    ("compose.yaml", "    stop_grace_period: 30s", "stop_grace_period", "30s"),
    ("nginx.conf", "proxy_next_upstream_tries 3;", "proxy_next_upstream_tries", "3"),
    ("Dockerfile", 'CMD ["gunicorn", "--threads=4"]', "threads", "4"),
    ("nginx.conf", "worker_connections 1024;", "worker_connections", "1024"),
    ("Caddyfile", "  events {$ASSET_RATE_LIMIT:3000}", "ASSET_RATE_LIMIT", "3000"),
    ("a.yaml", "  minAvailable: 1", "minAvailable", "1"),
])
def test_finds_setting(path, line, name, value):
    assert _rows(path, "", line) == [("added", name, None, value, True)]


@pytest.mark.parametrize(("path", "line"), [
    ("a.properties", "# timeout=30"),
    ("a.properties", "! timeout=30"),
    ("a.ini", "; timeout = 30"),
    ("nginx.conf", "proxy_read_timeout $timeout;"),
    ("application.conf", "retry {"),
    ("d.yaml", 'replicas: {{ index .Values "text2vec" "replicas" }}'),
    ("d.yaml", "workers:"),
    ("a.go", "workers := 4"),
    ("config.jsonc", '// "timeout": 30'),
    ("Dockerfile", "RUN curl --retry 5 https://example.com"),
])
def test_ignores(path, line):
    assert _rows(path, "", line) == []


def test_run_step_over_several_lines_is_not_configuration(tmp_path):
    text = "FROM x\nENV HTTP_TIMEOUT=5\nRUN apk add curl \\\n  # retry\n  && curl --retry 5 https://example.com\nHEALTHCHECK --timeout=3s CMD true"
    assert [row[1:4] for row in _rows("Dockerfile", "", text, tmp_path)] == [
        ("HTTP_TIMEOUT", None, "5"), ("timeout", None, "3s")]


def test_comment_and_variables_of_a_helm_template(tmp_path):
    text = "{{/*\nreplicas: 1 (one is enough)\n*/}}\n{{- $replicaCount := 1 }}\nspec:\n  {{- /* timeout: 1 */}}\n  replicas: 2"
    assert _rows("d.yaml", "", text, tmp_path) == [("added", "replicas", None, "2", True)]


def test_probes_in_flow_style_are_not_mixed_up(tmp_path):
    old = "livenessProbe: {httpGet: {path: /}, periodSeconds: 10}"
    new = "readinessProbe: {httpGet: {path: /}, periodSeconds: 20}"
    assert _rows("d.yaml", old, new, tmp_path) == [
        ("removed", "livenessProbe.periodSeconds", "10", None, True),
        ("added", "readinessProbe.periodSeconds", None, "20", True),
    ]


def test_dotted_yaml_key(tmp_path):
    assert _rows("a.yml", "", "spring:\n  redis.timeout: 5s", tmp_path)[0][1] == "spring.redis.timeout"


def test_quotes_and_a_long_comment_are_not_a_change():
    assert _rows("d.yaml", 'maxUnavailable: "100%"', "maxUnavailable: 100%") == []
    assert _rows("d.yaml", "timeout: 5 # short", "timeout: 5 # " + "long " * 100) == []
    assert _rows("d.yaml", "timeout: 5", "timeout: 6 # " + "long " * 100) == [("changed", "timeout", "5", "6", True)]


def test_code_is_marked():
    assert _rows("a.py", "", "TIMEOUT = 5") == [("added", "TIMEOUT", None, "5", False)]
    assert _rows("Cargo.toml", "", "timeout = 5") == [("added", "timeout", None, "5", False)]


@pytest.mark.parametrize(("path", "line", "name", "value"), [
    ("nginx.conf", "proxy_connect_timeout 5s;  # slow", "proxy_connect_timeout", "5s"),
    ("nginx.conf", "proxy_read_timeout 60s; proxy_buffering off;", "proxy_read_timeout", "60s"),
    ("haproxy.cfg", "timeout http-keep-alive 10s  # slow", "timeout http-keep-alive", "10s"),
    ("a.yaml", 'params: "wait=green&timeout=1s"', "timeout", "1s"),
    ("a.yaml", """cmd: python -c "urlopen(u, timeout=3).read()\"""", "timeout", "3"),
    ("a.yaml", "workerConnections: 1024", "workerConnections", "1024"),
    ("a.yaml", "maxThreads: 5", "maxThreads", "5"),
])
def test_value_ends_where_the_next_thing_starts(path, line, name, value):
    assert _rows(path, "", line) == [("added", name, None, value, True)]
