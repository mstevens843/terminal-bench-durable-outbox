"""Implement resolve() per SEMANTICS.md and providers.md.

    resolve(transcript: dict) -> {"outcome": str, "confidence": str, "provenance": list[int]}

`confidence` is either the string "UNKNOWN" or an exact rational rendered the way
Python's fractions.Fraction renders it ("9/10", "2/5", "0", "1").

Run `python3 check.py` to grade yourself against fixtures.json.
"""


def resolve(transcript):
    raise NotImplementedError
