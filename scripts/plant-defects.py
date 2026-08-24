#!/usr/bin/env python3
"""RETIRED. Kept only so older notes that mention it are not dangling.

This belonged to the first design, where the engine the agent started from was
the reference engine with six defects planted into it, and this script did the
planting so the two trees could be diffed.

That design was solved by claude-opus-5 on the first trial in 55 of its 120
minutes. See results/02-run-trials.md.

In the current design there are no planted defects. The engine the agent starts
from is correct: it passes every correctness invariant and simply rebuilds its
view of the world from every stored frame on every delivery, which is quadratic
in the length of the feed. The reference engine in solution/files/ is a separate,
incremental implementation, not a patched copy, so there is nothing to derive
and nothing to keep in sync.

Nothing in the repository runs this. Safe to delete.
"""

import sys

sys.exit(
    "plant-defects.py is retired; the current design plants no defects. "
    "See DESIGN.md."
)
