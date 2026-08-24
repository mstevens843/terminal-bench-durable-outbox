# Reimplement the legacy normalization layer

`./oracle` is the legacy provider-normalization service. It turns a raw provider
transcript into the normalized decision that downstream approval logic consumes.
It is being retired: it is unmaintained, it exists only as a compiled artifact,
and its source was lost. Before it can be switched off, its behaviour has to be
reproduced exactly, or every approval decision downstream shifts under us.

Your job is to write that replacement, in `engine/normalize.py`:

```python
def normalize(transcript: dict) -> dict: ...
```

What you have:

- `SCHEMA.md` - the transcript format and the output format.
- `examples.json` - worked examples, transcript in and normalized result out.
- `./oracle` - the legacy service itself. Run it on any transcript you like:

      echo '<transcript json>' | ./oracle
      ./oracle some_transcript.json

  It also accepts a JSON array of transcripts and returns an array of results.
- `python3 check.py` - grades you against `examples.json`.

You will be graded on a held-out set of transcripts drawn from the same
distribution, with the oracle removed. Matching the examples is necessary but not
sufficient: the held-out set contains combinations the examples do not.
