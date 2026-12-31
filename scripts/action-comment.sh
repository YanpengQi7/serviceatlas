#!/usr/bin/env bash
# Keep one comment per analysed directory up to date. No findings, no comment.
set -euo pipefail

export MARKER='<!-- serviceatlas-impact -->'
about=""
if [ "${INPUT_PATH:-.}" != "." ]; then
  # A workflow can check several directories. Each needs a comment of its own, or
  # the last step would replace or withdraw the report of the others.
  MARKER="<!-- serviceatlas-impact: $INPUT_PATH -->"
  about="Directory: \`$INPUT_PATH\`"$'\n\n'
fi
comments="repos/$GITHUB_REPOSITORY/issues/$PR_NUMBER/comments"
body="$(mktemp)"

fail() {
  # Pull requests from forks get a read-only token. That must not fail the job.
  echo "::warning::Could not write the comment (is pull-requests: write set? Forks never have it). The report is in the job summary."
  exit 0
}

# Anyone can write a comment that starts with the marker, so only those of a bot or of
# somebody who works on the repository (whose token may be in use) count.
ids="$(gh api --paginate "$comments" --jq '.[] | select(.body | startswith(env.MARKER))
  | select(.user.type == "Bot" or (.author_association | IN("OWNER", "MEMBER", "COLLABORATOR"))) | .id')" || fail
existing="${ids%%$'\n'*}"

if [ -n "${REPORT:-}" ]; then
  { printf '%s\n%s' "$MARKER" "$about"; head -c 60000 "$REPORT"; } > "$body"
elif [ -n "$existing" ]; then
  { printf '%s\n%s' "$MARKER" "$about"; echo "After the last push there is no changed reliability setting left to report. Details are in the job summary."; } > "$body"
else
  exit 0
fi

if [ -n "$existing" ]; then
  gh api --method PATCH "repos/$GITHUB_REPOSITORY/issues/comments/$existing" -F "body=@$body" --silent || fail
else
  gh api --method POST "$comments" -F "body=@$body" --silent || fail
fi
