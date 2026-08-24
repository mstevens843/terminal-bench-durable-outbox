# Static checks

Checks are fetched from `harbor-framework/terminal-bench@main` at run time by
`scripts/fetch-upstream-checks.sh`, so this is the live CI check set, not a
vendored snapshot.

```bash
scripts/fetch-upstream-checks.sh
scripts/run-checks.sh
```

## Result

```
22 passed, 0 failed
```

## Notes

`check-dockerfile-sanity` greps a 20-line window below each package-install step
for `word=<digits>.<digits>` to catch apt version pins. `PGHOST=127.0.0.1` in an
`ENV` block matches that pattern, and so does any comment containing the literal
words it greps for. Both Dockerfiles declare `ENV` above the package layer and
avoid the trigger words in comments.
