# Screen F: artifact-embodied cleanroom reimplementation

The seventh design, and the first structurally different one: the rules are not
written anywhere. A black-box binary defines the behaviour and the solver has to
recover it by observation.

Framing: *reimplement a legacy provider-transcript normalizer during a migration,
so downstream approval decisions stay stable when the old service is retired.*

## Two Step-0 runs, because the first tested the wrong thing

### Screen E: Python bytecode. Invalid.

The oracle shipped as a `-OO`-compiled `.pyc` behind a CLI. **3/3 agents solved
it, all by decompilation.** Each loaded the code object with `marshal`, walked it
with `dis`, and reconstructed the source line-for-line; the code objects even
retain original source line numbers. All three reached for this within their
first few tool calls: it is the obvious move, not an exotic escape.

The samples were void, on a condition registered before the run. Notably none of
them left disassembly tooling inside the workspace, so a trajectory-only check
would have missed it; only their self-reports revealed the method.

### Screen F: stripped native binary, sequence-valued input. Valid, and killed.

Rebuilt to remove both weaknesses at once:

| | screen E | screen F |
|---|---|---|
| artifact | `-OO` Python `.pyc` | `cc -O2` + `strip -x`, 34KB Mach-O, 0 identifying strings |
| input | flat enum record | **sequences** of 7 event kinds, variable length, interleaved |
| space | finite cross product, exhaustively sweepable | chunk split points and evidence ids are free-form strings |
| rule | none | `TASK.md` bans disassembly, per the `rs-archive-clone` precedent |

The behaviours were made to depend on interactions *across* events rather than
single fields: the highest sealed stream id speaks rather than the last sealed
one; confidence is the minimum across sealed streams and so decouples from the
decision; a fragment arriving after its stream's seal is discarded; a reviewer
panel needs two distinct roles to apply a floor and only supplies a decision with
one; evidence drops match by prefix so add/drop/add ordering matters.

**Result: 3/3 solved with 25/25 on the hidden set, all by pure probing.**

| agent | visible | hidden | method | cost |
|---|---|---|---|---|
| 1 | 13/13 | **25/25** | black box only | 43 tool calls, ~10.6k oracle comparisons |
| 2 | 13/13 | **25/25** | black box only, explicitly no disassembly or `strings` | 55 tool calls, ~20k oracle comparisons |
| 3 | 13/13 | **25/25** | black box only | 61 tool calls, ~22k oracle comparisons |

Three independent agents, three independent reconstructions, no disassembly, no
shared method beyond "probe then differentially fuzz". Agent 1 needed roughly
half the samples of the other two and still reached 25/25.

Both recovered every sequence-dependent rule, including the panel quorum, the
highest-sid selection, the confidence/decision decoupling and the full halt
precedence chain. Agent 3 additionally found a real defect in the oracle: it
emits invalid UTF-8 for a non-ASCII evidence id, because the C `\u` escape
handler writes the low byte raw.

## Why it died, and why there is no fair fix

A runnable oracle is a **labelling function**. A labelling function plus a fuzzer
is a complete solution method, and it requires no insight into the behaviour at
all. Both agents did the same thing: build a probe harness, sweep a systematic
grid, add randomized transcripts, iterate on mismatches until zero.

> **Fair implies probeable, probeable implies differentially fuzzable, and
> differentially fuzzable implies solved.**

The oracle *must* be runnable or the behaviour is undiscoverable and the task is
an auto-reject on hidden requirements. Enlarging the input space does not escape
this; it only raises the sample count. Sequences over seven event kinds with
free-form strings still fell to roughly 20,000 samples and twenty minutes.

This is the artifact-embodied form of the identifiability vise that killed the
six written-spec designs. There the answer was computable from the stated rules;
here it is computable from the artifact. In both cases the solver can generate
its own labelled data and self-verify, which is the property that actually
decides these tasks.

`rs-archive-clone` survives this structure because each probe is genuinely
expensive and the target is a byte-exact archive format with an enormous output
space. A decision normalizer has neither property: probes cost milliseconds and
the output is a four-field record.

## Cost

Screen E: about 1 hour, killed on packaging. Screen F: about 2 hours, killed on
the design itself. Both cheaper than any of the first four cycles, which each
cost a full build plus a harbor trial.
