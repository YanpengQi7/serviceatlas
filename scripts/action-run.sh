#!/usr/bin/env bash
# Install ServiceAtlas in its own environment and write the report.
set -euo pipefail

venv="$RUNNER_TEMP/serviceatlas-venv"
"$PYTHON" -m venv "$venv"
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
  git fetch --quiet --no-tags origin "+refs/heads/$BASE_BRANCH:refs/remotes/origin/$BASE_BRANCH"
  base="origin/$BASE_BRANCH"
fi
base="${base:-HEAD~1}"

"$venv/bin/serviceatlas" impact --since "$base" --path "$INPUT_PATH" | tee -a "$GITHUB_STEP_SUMMARY"

report="$INPUT_PATH/.serviceatlas/pr-impact.md"
if [ -f "$report" ]; then
  printf 'changed=true\nreport-path=%s\n' "$report" >> "$GITHUB_OUTPUT"
else
  printf 'changed=false\nreport-path=\n' >> "$GITHUB_OUTPUT"
fi
