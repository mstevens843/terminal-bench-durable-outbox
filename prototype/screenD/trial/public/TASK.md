# Task

Three providers return decision transcripts in three different wire formats.
Write a single engine that normalizes any transcript into one canonical decision.

- `SEMANTICS.md` states the decision algebra. It is complete; nothing is withheld.
- `providers.md` states the three wire formats. They are local to this task and
  are not any public API - read the schemas, do not rely on recall.
- `fixtures.json` holds worked examples with their expected output.
- Implement `resolve(transcript)` in `engine.py`.
- `python3 check.py` grades you against the fixtures.

You will be graded on a larger held-out set drawn from the same rules. Every rule
needed for that set is stated in the two spec files; the held-out transcripts
combine those rules, they do not introduce new ones.
