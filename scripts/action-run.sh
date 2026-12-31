#!/usr/bin/env bash
# Install ServiceAtlas in its own environment and write the report.
set -euo pipefail

venv="$RUNNER_TEMP/serviceatlas-venv"
# -I: without it Python would import modules from the checkout, where a file such
# as logging.py replaces the one from the standard library.
"$PYTHON" -I -m venv "$venv"
package="$GITHUB_ACTION_PATH"
if [ -n "${OPENAI_API_KEY:-}" ]; then
  package="$package[llm]"
fi
"$venv/bin/pip" install --quiet --disable-pip-version-check "$package"

if [ "$(git rev-parse --is-shallow-repository)" = "true" ]; then
  git fetch --quiet --unshallow origin
fi
base="$INPUT_BASE_REF"
if [ -z "$base" ] && [ -n "$BASE_BRANCH" ]; then
  base="origin/$BASE_BRANCH"
  # A full checkout has the branch already, and may have no credentials left to
  # fetch it again (persist-credentials: false in a private repository).
  if ! git rev-parse --verify --quiet "refs/remotes/$base^{commit}" > /dev/null; then
    git fetch --quiet --no-tags origin "+refs/heads/$BASE_BRANCH:refs/remotes/$base"
  fi
fi
base="${base:-HEAD~1}"

options=()
if [ "${INPUT_INCLUDE_CODE:-}" = "true" ]; then
  options+=(--include-code)
fi
"$venv/bin/serviceatlas" impact --since "$base" --path "$INPUT_PATH" ${options[@]+"${options[@]}"} | tee -a "$GITHUB_STEP_SUMMARY"

report="$INPUT_PATH/.serviceatlas/pr-impact.md"
if [ -f "$report" ]; then
  printf 'changed=true\nreport-path=%s\n' "$report" >> "$GITHUB_OUTPUT"
else
  printf 'changed=false\nreport-path=\n' >> "$GITHUB_OUTPUT"
fi
