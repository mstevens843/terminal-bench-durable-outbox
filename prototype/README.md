# prototype/

Throwaway measurement rigs. None of this is part of the shipped task; it is the
evidence that design candidates were killed by measurement rather than opinion.

| dir | what it measured | outcome |
|---|---|---|
| `screenA`, `screenC`, `screenD` | early difficulty screens over settlement and reachability designs | killed before build |
| `screenE` | cleanroom reimplementation from a Python `.pyc` oracle | invalid: 3/3 agents decompiled it |
| `screenF` | cleanroom from a stripped native binary | killed: 3/3 agents solved by differential probing |
| `minitrial` | reusable 3-agent difficulty screen (public dir + private scorer) | task-specific to the atomic-guard design |
| `screenG` | the durable-outbox v2 rig: regression floor, verifier-bypass probes, and the UNKNOWN/revoke pair gate | shipped; see `results/15`, `results/16` |
| `screenH` | the v3 bounded-idempotency-window gate | candidate killed; see `results/23` |

`screenG/engines/` and `screenH/engines/` hold engine variants used as gate
subjects — the reference, agent-submitted engines, deliberate mutants and two
cheat engines. They exist so the gates can be re-run, not as part of the task.
