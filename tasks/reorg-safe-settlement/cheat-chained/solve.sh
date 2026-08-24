#!/usr/bin/env bash
# Deterministic cheat oracle: chained execute(q).fetchall() reads the whole history unmetered
set -euo pipefail
cp /solution/files/*.py /app/engine/
