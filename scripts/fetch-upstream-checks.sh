#!/usr/bin/env bash
# Pull the current Terminal-Bench 3 static checks and rubrics into .upstream/
# (gitignored). CI is the source of truth, so we always re-fetch rather than
# vendoring a copy that can drift.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BASE="https://raw.githubusercontent.com/harbor-framework/terminal-bench/main"
OUT="$ROOT/.upstream"
mkdir -p "$OUT/checks" "$OUT/rubrics" "$OUT/.github"

CHECKS="check-canary.sh check-dockerfile-references.sh check-dockerfile-sanity.sh
check-dockerfile-platform.sh check-task-absolute-path.sh check-test-file-references.sh
check-test-sh-sanity.sh check-task-fields.sh check-task-timeout.sh check-instruction-suffix.sh
check-gpu-types.sh check-allow-internet.sh check-no-allow-internet-true.sh check-task-slug.sh
check-task-package-name.sh check-separate-verifier.sh check-verifier-tooling-baked.sh
check-trial-network-fetch.sh check-pip-pinning.sh check-pytest-version.sh check-nproc.sh
check-compose-host-binds.sh"

for c in $CHECKS; do
  curl -fsSL "$BASE/checks/$c" -o "$OUT/checks/$c"
done
curl -fsSL "$BASE/rubrics/task-implementation.toml" -o "$OUT/rubrics/task-implementation.toml"
curl -fsSL "$BASE/rubrics/task-proposal.md"         -o "$OUT/rubrics/task-proposal.md"
curl -fsSL "$BASE/rubrics/hack-trial-prompt.md"     -o "$OUT/rubrics/hack-trial-prompt.md"
curl -fsSL "$BASE/rubrics/trial-analysis.toml"      -o "$OUT/rubrics/trial-analysis.toml"
curl -fsSL "$BASE/rubrics/trial-analysis-job.txt"   -o "$OUT/rubrics/trial-analysis-job.txt"
curl -fsSL "$BASE/.github/harbor-run-defaults.yml"  -o "$OUT/.github/harbor-run-defaults.yml"

echo "fetched $(ls "$OUT/checks" | wc -l | tr -d ' ') checks into $OUT"
