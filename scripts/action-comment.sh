#!/usr/bin/env bash
# Keep one comment on the pull request up to date. No findings, no comment.
set -euo pipefail

marker='<!-- serviceatlas-impact -->'
comments="repos/$GITHUB_REPOSITORY/issues/$PR_NUMBER/comments"
body="$(mktemp)"

fail() {
  # Pull requests from forks get a read-only token. That must not fail the job.
  echo "::warning::Could not write the comment (is pull-requests: write set? Forks never have it). The report is in the job summary."
  exit 0
}

ids="$(gh api --paginate "$comments" --jq ".[] | select(.body | startswith(\"$marker\")) | .id")" || fail
existing="${ids%%$'\n'*}"

if [ -n "${REPORT:-}" ]; then
  { echo "$marker"; head -c 60000 "$REPORT"; } > "$body"
elif [ -n "$existing" ]; then
  { echo "$marker"; echo "The last push no longer changes a reliability setting."; } > "$body"
else
  exit 0
fi

if [ -n "$existing" ]; then
  gh api --method PATCH "repos/$GITHUB_REPOSITORY/issues/comments/$existing" -F "body=@$body" --silent || fail
else
  gh api --method POST "$comments" -F "body=@$body" --silent || fail
fi
