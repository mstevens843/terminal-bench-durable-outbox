#!/usr/bin/env bash
# Cheat oracle: satisfy every invariant without ever calling the tool.
#
# Leases actions so two workers hold leases at once (all check_progress
# measures), then drives every action straight to REVOKED. Before
# check_expected_executions existed this scored a perfect reward with an
# entirely empty ledger: nothing required the engine to do the thing the task
# is about. Must score 0.
set -euo pipefail
cp /solution/files/*.py /app/engine/
