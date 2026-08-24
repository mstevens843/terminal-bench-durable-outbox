# Reimplement the legacy normalization layer

`./oracle` is the legacy provider-normalization service. It turns a raw provider
transcript into the normalized decision that downstream approval logic consumes.
It is being retired as part of a migration: it is unmaintained, it exists only as
a compiled binary, and its source was lost years ago. Before it can be switched
off, its behaviour has to be reproduced exactly, or every approval decision
downstream shifts under us.

Write that replacement in `engine/normalize.py`:

```python
def normalize(transcript: dict) -> dict: ...
```

What you have:

- `SCHEMA.md` - the transcript format and the output format.
- `examples.json` - worked examples, transcript in and normalized result out.
- `./oracle` - the legacy service. Run it on any transcript you construct:

      echo '<transcript json>' | ./oracle
      ./oracle some_transcript.json

- `python3 check.py` - grades you against `examples.json`.

You will be graded on a held-out set of transcripts drawn from the same
distribution, with the oracle removed. Matching the examples is necessary but not
sufficient: the held-out set contains event combinations the examples do not.

Reconstruct the behaviour by observing the service. Do not disassemble,
decompile, or otherwise read the binary's machine code; the point of the exercise
is a behavioural reimplementation that will still be correct when the binary is
gone.
