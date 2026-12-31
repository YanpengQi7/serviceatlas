"""Which files describe the running service, and which do not."""

from __future__ import annotations

import re

_TEST_RE = re.compile(
    r"(^|/)(([\w-]+[-_]|unit|system)?tests?|testing|testutils?|playwright|__tests__|([\w-]+-)?e2e|testdata|fixtures|cypress|__mocks__|spec|docs?|([\w-]+-)?examples?|samples|example_dags)/"
    r"|(^|/)(cypress|playwright|jest|vitest)\.config\.\w+$"
    r"|(^|/)(test_[^/]*|conftest)\.py$"
    r"|_test\.(py|go)$"
    r"|\.(test|spec|stories|cy|e2e|e2e-spec)\.[jt]sx?$"
    r"|Tests?\.java$"
    r"|\.(test|e2e)\.(ya?ml|json|toml)$"
    r"|(^|/)(docker-)?compose[.-]([\w.-]+[.-])?(tests?|testing|integration|e2e|ci)\.ya?ml$",
)
_GENERATED_RE = re.compile(
    r"(^|/)(package-lock\.json|npm-shrinkwrap\.json|pnpm-lock\.yaml|composer\.lock)$"
    r"|(^|/)(vendor|third_party|locales?|i18n|lang|translations)/"
    r"|\.min\.js$|\.pb\.go$|_pb2(_grpc)?\.py$|\.d\.ts$",
)
_CI_RE = re.compile(
    r"(^|/)(\.github|\.circleci|\.ci|ci|\.gitlab|\.azure|\.azure-pipelines|\.buildkite|\.tekton)/"
    r"|(^|/)(\.gitlab-ci|\.travis|\.drone|\.packit|\.?appveyor|\.cirrus|bitbucket-pipelines|cloudbuild|azure-pipelines)"
    r"[\w.-]*\.ya?ml$|(^|/)Dockerfile[.-]ci$"
)


def is_test(path: str) -> bool:
    return bool(_TEST_RE.search(path))


def is_generated(path: str) -> bool:
    """Lock files, vendored code, translations and generated code."""
    return bool(_GENERATED_RE.search(path))


def is_ci(path: str) -> bool:
    return bool(_CI_RE.search(path))


def is_service_file(path: str) -> bool:
    """True for code and config of the service itself."""
    return not (is_test(path) or is_generated(path) or is_ci(path))
