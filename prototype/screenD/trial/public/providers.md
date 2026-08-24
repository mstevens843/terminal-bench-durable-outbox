# Provider wire formats

Three providers. All three are **local to this task**. They are not any public
API, and any resemblance to one is coincidental: read these schemas, not your
recollection of some other vendor's format.

Every transcript is a single JSON object with a `provider` field naming one of
`arbor`, `bridle`, `cresset`.

Atom `seq` is the 0-based index of the event **within the provider's own event
list**, defined per provider below.

---

## ARBOR

```json
{"provider":"arbor","frames":[ <frame>, ... ]}
```

`seq` is the index into `frames`.

| `kind` | Fields | Normalizes to |
|---|---|---|
| `note` | `body` (string) | a `NARRATIVE` atom; see "reading a note" |
| `assay` | `name`, `payload` (**a JSON-encoded string**), `settled` (bool) | a `STRUCTURED` atom; `phase` is `TERMINAL` when `settled` is `true`, else `PROVISIONAL` |
| `seal` | `state` (string) | finalization; emits an atom only as listed below |

`assay.payload` is a **string containing JSON**, never an object. When it does not
decode to a JSON object the frame yields no atom (SEMANTICS section 5). It decodes to
`{"call": <string>, "confidence": <rational|null>, "evidence": <list|null>}`,
where `evidence` may also be absent. `call` is one of `pass`, `fail`, `withhold`.

`seal.state`:

| value | Meaning | Emits |
|---|---|---|
| `sound` | ended normally | nothing |
| `shorn` | output cut at the length ceiling | `ERROR` at `TERMINAL/STRUCTURED/MODEL` (section 5) |
| `walled` | provider content block | `ABSTAIN` at `TERMINAL/STRUCTURED/MODEL` |

`authority` is `GATE` when the frame carries `"adjudicated": true`, else `MODEL`.
A frame carrying `"promoted": true` is subject to section 8.

**Reading a `note`.** A note is narrative. Its outcome is the **first** of these
tokens to appear in `body`, case-insensitively, as a whole word:
`pass`, `fail`, `withhold`. A note containing none of them carries no atom at all.
A note never carries confidence or evidence.

---

## BRIDLE

```json
{"provider":"bridle","turns":[ <turn>, ... ]}
```

`seq` is the index into `turns`.

```json
{"slot": <int>, "add": {"say": <string>?, "act": {"tag": <string>?, "chunk": <string>?}?}, "halt": <string|null>}
```

**Slot accumulation.** Turns sharing the same `slot` are fragments of one event.
Their `act.chunk` strings **concatenate in turn order** to form one JSON payload;
their `say` strings concatenate to form one narrative body. A **different** `slot`
is a **different** event, never a continuation.

An accumulated slot whose concatenated `chunk` parses as JSON yields a
`STRUCTURED` atom; its `seq` is the index of the **last** turn contributing to
that slot. The decoded object is `{"call": ..., "confidence": ..., "evidence": ...}`
exactly as in ARBOR. An accumulated `say` yields a `NARRATIVE` atom read by the
same first-whole-word rule as ARBOR's `note`, with the same `seq` convention.

A slot is `TERMINAL` when some turn in that slot carries `"sealed": true`,
otherwise `PROVISIONAL`.

`halt` appears at most once, on the final turn:

| value | Emits |
|---|---|
| `null` or `"through"` | nothing |
| `"cap"` | `ERROR` at `TERMINAL/STRUCTURED/MODEL` (length cutoff, section 5) |
| `"decline"` | `ABSTAIN` at `TERMINAL/STRUCTURED/MODEL` (the model declined) |
| `"stopped"` | `ABSTAIN` at `TERMINAL/STRUCTURED/MODEL` (provider block) |

`authority` is `GATE` when the turn carries `"adjudicated": true`. `"promoted": true`
is subject to section 8.

---

## CRESSET

```json
{"provider":"cresset","branches":[ {"segments":[ <segment>, ... ], "stop": <string>} ]}
```

Only `branches[0]` is read. `seq` is the index into `branches[0].segments`.

| Segment | Normalizes to |
|---|---|
| `{"text": <string>, "mused": true}` | **nothing** - a reasoning segment is never an answer |
| `{"text": <string>}` | a `NARRATIVE` atom, read by the first-whole-word rule |
| `{"invoke": {"name": ..., "fields": <object>, "fixed": <bool>}}` | a `STRUCTURED` atom; `fields` is a **JSON object**, not a string; `phase` is `TERMINAL` when `fixed` is `true` |

`invoke.fields` carries `call`, `confidence`, `evidence` with the same meanings.

`stop`:

| value | Emits |
|---|---|
| `"clear"` | nothing |
| `"ceiling"` | `ERROR` at `TERMINAL/STRUCTURED/MODEL` (length cutoff) |
| `"void"` | `ABSTAIN` at `TERMINAL/STRUCTURED/MODEL` (provider block) |

**Empty branches.** `"branches": []` is a provider block delivered without an
error status. It resolves to `ABSTAIN`, with empty provenance.

`authority` is `GATE` when the segment carries `"adjudicated": true`. `"promoted": true`
is subject to section 8.

---

## Shared payload fields

Present in ARBOR `assay.payload`, BRIDLE accumulated `chunk`, CRESSET `invoke.fields`:

| Field | Values | Note |
|---|---|---|
| `call` | `"pass"` / `"fail"` / `"withhold"` | maps to `PASS` / `FAIL` / `ABSTAIN` |
| `confidence` | rational in `[0,1]`, or `null`, or absent | `null` and absent both mean `UNKNOWN` (section 6) |
| `evidence` | list, `[]`, `null`, or absent | four-valued, section 7 |
