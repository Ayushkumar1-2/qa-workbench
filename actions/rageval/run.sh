#!/usr/bin/env bash
# Runs rageval for action.yml. Inputs arrive as environment variables, so none of them can become shell code.
set -euo pipefail

out="$(mktemp -d "${RUNNER_TEMP//\\//}/rageval.XXXXXX")"
"$PYTHON" -I -m pip install --quiet --disable-pip-version-check --no-deps --only-binary=:all: \
  --require-hashes --target "$out/packages" -r "$ACTION/requirements.txt"

options=("--min-overall=$MIN_OVERALL" "--min-critical=$MIN_CRITICAL")
[ -z "$BASELINE" ] || options+=("--baseline=$BASELINE")
[ -z "$NAME" ] || options+=("--name=$NAME")
case "$FAIL_ON_REGRESSION" in
  true) options+=(--fail-on-regression) ;;
  false) ;;
  *) echo "error: fail-on-regression must be true or false." >&2 && exit 2 ;;
esac

# -I keeps files of the checked-out project, and variables such as PYTHONPATH, from replacing a module of rageval.
code=0
"$PYTHON" -I -X utf8 -c '
import sys
sys.path[:0] = sys.argv[1:3]
from rageval.cli import main
sys.exit(main(sys.argv[3:]))
' "$ACTION/../../packages/rageval/src" "$out/packages" run "${options[@]}" \
  "--html=$out/report.html" "--json=$out/results.json" "--markdown=$out/summary.md" -- "$DATASET" "$ANSWERS" || code=$?

if [ -f "$out/summary.md" ]; then
  cat "$out/summary.md" >> "$GITHUB_STEP_SUMMARY"
  { echo "report=$out/report.html"; echo "results=$out/results.json"; } >> "$GITHUB_OUTPUT"
fi
exit "$code"
