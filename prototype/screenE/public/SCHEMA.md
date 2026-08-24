# Transcript format

A transcript is one JSON object.

```json
{ "provider": "alpha" | "beta" | "gamma",
  "blocks":   [ <block>, ... ],
  "stop":     "ok" | "cut" | "blocked" | "refused" }
```

`blocks` is ordered as the provider emitted it. Five block shapes occur:

| block | fields |
|---|---|
| `{"t":"prose", "text": <string>}` | free text the provider wrote |
| `{"t":"think", "text": <string>}` | the provider's internal reasoning |
| `{"t":"call", "idx": <int>, "argfrag": <string>}` | one fragment of a streamed tool call |
| `{"t":"final", "payload": <object>, "sealed": <bool>}` | a structured result block |
| `{"t":"reviewers", "items": [{"role": <string>, "verdict": <string>}, ...]}` | a reviewer panel |

`payload` and a decoded `argfrag` carry some of:

| field | values |
|---|---|
| the decision field | `"pass"`, `"fail"`, `"hold"` - **the field NAME differs per provider** |
| `conf` | a number, `null`, or absent |
| `ev` | a list of id strings, `[]`, `null`, or absent |

`stop` is the terminal marker the provider ended with.

# Output format

```json
{ "decision":    "PASS" | "FAIL" | "ABSTAIN" | "ERROR",
  "confidence":  <decimal string> | "UNKNOWN",
  "evidence":    [ <id string>, ... ],
  "reason_code": <string> }
```

`confidence` is a string. A number is rendered to at most 4 decimal places with
trailing zeros removed, exactly as Python's `str(round(float(v), 4))` produces.

**This document describes the data, not the decisions.** How a transcript maps to
a normalized result is defined by the behaviour of `./oracle`, which you can run
on any transcript you construct.
