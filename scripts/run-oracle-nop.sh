#!/usr/bin/env bash
# Validation: docker build + oracle (must be 1.0) + nop (must be 0.0).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TASK="${1:-tasks/reorg-safe-settlement}"
cd "$ROOT"

echo "== oracle =="
harbor run -p "$TASK" --agent oracle --env docker --yes

echo "== nop =="
harbor run -p "$TASK" --agent nop --env docker --yes

echo "== cheat oracle (must be 0.0) =="
harbor run -p "$TASK" --agent oracle --env docker --yes --ak solution_dir=cheat
