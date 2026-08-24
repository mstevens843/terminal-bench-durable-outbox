#!/usr/bin/env bash
# Launch one harbor trial fully detached, so the orchestrator outlives whatever
# started it.
#
# Why this exists: running `harbor run` as an ordinary background job loses the
# orchestrator when its parent's process group is killed. The container keeps
# going, the agent keeps working, and nothing ever collects the result or writes
# result.json, so the trial produces no verdict. Detaching into a new session
# with setsid(2) makes harbor immune to the parent dying.
#
#   scripts/run-trial.sh <task-path> <run-name> [agent] [model]
#
# Then poll for completion:
#   scripts/trial-status.sh <run-name>
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TASK="${1:?usage: run-trial.sh <task-path> <run-name> [agent] [model]}"
NAME="${2:?run name required}"
AGENT="${3:-claude-code}"
MODEL="${4:-anthropic/claude-opus-5}"

: "${CLAUDE_CODE_OAUTH_TOKEN:?export CLAUDE_CODE_OAUTH_TOKEN first}"

OUT="$ROOT/runs/$NAME"
mkdir -p "$OUT"
LOG="$OUT/orchestrator.log"

if [ "$AGENT" = "codex" ]; then
  # Use "yes" rather than "1" or "true": Harbor scrubs sensitive env values from
  # trial artifacts, and CODEX_FORCE_AUTH_JSON matches AUTH. A value of "1"
  # replaces every literal 1; "true" risks replacing JSON booleans.
  EXTRA=(--ae CODEX_FORCE_AUTH_JSON=yes --ak reasoning_effort=xhigh)
else
  EXTRA=(--ae CLAUDE_FORCE_OAUTH=yes
         --ae "CLAUDE_CODE_OAUTH_TOKEN=$CLAUDE_CODE_OAUTH_TOKEN"
         --ae CLAUDE_CODE_MAX_OUTPUT_TOKENS=128000
         --ak reasoning_effort=max)
fi

# os.setsid() puts harbor in its own session and process group, so a signal sent
# to the launcher's group never reaches it.
python3 - "$ROOT" "$LOG" "$TASK" "$NAME" "$AGENT" "$MODEL" "${EXTRA[@]}" <<'PY'
import os, sys

root, log, task, name, agent, model, *extra = sys.argv[1:]
argv = ["harbor", "run", "-p", task, "--agent", agent, "--model", model,
        "--env", "docker", "--yes", *extra,
        "-o", f"runs/{name}", "--job-name", name]

if os.fork() != 0:
    print(f"detached; orchestrator log: {log}")
    raise SystemExit(0)

os.setsid()
if os.fork() != 0:
    os._exit(0)

os.chdir(root)
fd = os.open(log, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
os.dup2(fd, 1)
os.dup2(fd, 2)
os.close(0)
os.execvp("harbor", argv)
PY

echo "run:    $NAME"
echo "task:   $TASK"
echo "agent:  $AGENT / $MODEL"
echo "status: scripts/trial-status.sh $NAME"
