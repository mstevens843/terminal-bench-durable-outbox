# Transcript format

A transcript is one JSON object.

```json
{ "provider": "alpha" | "beta" | "gamma",
  "events":   [ <event>, ... ] }
```

`events` is in the order the provider emitted them. Order, repetition and
interleaving are all meaningful. Seven event kinds occur:

| `k` | fields | meaning |
|---|---|---|
| `say` | `text` | free text the provider wrote |
| `mull` | `text` | the provider's internal reasoning |
| `frag` | `sid` (int), `part` (string) | one chunk of a streamed structured result; chunks for the same `sid` belong to one stream |
| `seal` | `sid` (int) | the provider marked that stream finished |
| `panel` | `items`: `[{"role": <string>, "v": <string>}, ...]` | a reviewer panel |
| `evid` | `add`: `[<id>, ...]` and/or `drop`: `[<prefix>, ...]` | evidence ids being added or removed |
| `halt` | `how`: `"ok" \| "cut" \| "blocked" \| "refused"` | how the transcript ended |

A stream's `part` chunks concatenate into a JSON object carrying some of:

| field | values |
|---|---|
| the decision field | `"pass"`, `"fail"`, `"hold"` - **the field NAME differs per provider** |
| `conf` | a number, or absent |

A transcript may contain any number of streams, any number of `panel` and `evid`
events, and chunks may be split at any point.

# Output format

```json
{ "decision":    "PASS" | "FAIL" | "ABSTAIN" | "ERROR",
  "confidence":  <decimal string> | "UNKNOWN",
  "evidence":    [ <id string>, ... ],
  "reason_code": <string> }
```

**This document describes the data, not the decisions.** How a transcript maps to
a normalized result is defined by the behaviour of `./oracle`, which you may run
on any transcript you construct.
