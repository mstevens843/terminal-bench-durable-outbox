"""Step-0 gates. Every gate is numeric and stated before it is run."""

from __future__ import annotations

import json
import os
import re
import sys

import baselines
import mutants
import reference
import score

REAL_NAMES = ["openai", "gpt-4", "gpt-5", "anthropic", "claude", "gemini", "google",
              "bedrock", "vertex", "mistral", "llama", "cohere", "openrouter", "azure",
              "sse", "chat/completions", "generatecontent", "tool_use", "functioncall",
              "finish_reason", "stop_reason", "max_tokens", "content_block"]

TAG_RULES = {
    "R2-join": "SEMANTICS section 2 (outcome lattice)",
    "R3-dom": "SEMANTICS section 3 (domination)",
    "R3-incomp": "SEMANTICS section 3 (incomparable atoms both retained)",
    "R4-super": "SEMANTICS section 4 (supersession)",
    "R5-refusal": "SEMANTICS section 5 (refusal and block are ABSTAIN)",
    "R5-trunc": "SEMANTICS section 5 (truncation is ERROR)",
    "R5-nopayload": "SEMANTICS section 5 (undecodable payload yields no atom)",
    "R6-conf": "SEMANTICS section 6 (UNKNOWN propagates)",
    "R7-ev-null": "SEMANTICS section 7 (CHECKED_UNAVAILABLE)",
    "R7-ev-absent": "SEMANTICS section 7 (NOT_CHECKED)",
    "R7-ev-empty": "SEMANTICS section 7 (CHECKED_EMPTY is positive)",
    "R8-promote": "SEMANTICS section 8 (promotion clause)",
    "P-arbor-str": "providers.md ARBOR (payload is a JSON string)",
    "P-bridle-slot": "providers.md BRIDLE (slot accumulation)",
    "P-cresset-obj": "providers.md CRESSET (fields is an object)",
    "P-cresset-mused": "providers.md CRESSET (reasoning segments)",
    "P-cresset-empty": "providers.md CRESSET (empty branches)",
    "P-note-firstword": "providers.md (first whole word)",
}

results = []


def gate(name, passed, detail):
    results.append((name, passed, detail))
    mark = "PASS" if passed else "FAIL"
    print(f"[{mark}] {name}\n       {detail}\n")


def main():
    vis = score.load("visible")
    hid = score.load("hidden")
    spec = open("spec/SEMANTICS.md").read() + open("spec/providers.md").read()

    # ---- Gate 1: no hidden rules ------------------------------------------
    used = set()
    for r in vis + hid:
        used.update(r["tags"])
    unregistered = sorted(used - set(TAG_RULES))
    combos = [len(set(r["tags"])) for r in hid]
    single = [r["id"] for r in hid if len(set(r["tags"])) < 2]
    gate("1. No hidden rules: every tag maps to a stated spec clause",
         not unregistered,
         f"{len(used)} tags in use, {len(unregistered)} unregistered {unregistered}. "
         f"Hidden cases combining >=2 rules: {len(hid)-len(single)}/{len(hid)}"
         + (f"; single-rule hidden: {single}" if single else ""))

    # ---- Gate 2: synthetic providers only ---------------------------------
    corpus = spec + json.dumps(vis) + json.dumps(hid)
    low = corpus.lower()
    hits = sorted({n for n in REAL_NAMES
                   if re.search(r"(?<![a-z0-9_])" + re.escape(n) + r"(?![a-z0-9_])", low)})
    gate("2. Synthetic providers only: no public-API names or field tokens",
         not hits,
         f"scanned spec + {len(vis)+len(hid)} transcripts against "
         f"{len(REAL_NAMES)} banned tokens; hits: {hits or 'none'}")

    # ---- Gate 5: baselines ------------------------------------------------
    n_ok, _, _ = score.grade(baselines.naive, hid)
    s_ok, s_pf, _ = score.grade(baselines.smart, hid)
    n_pct = 100.0 * n_ok / len(hid)
    s_pct = 100.0 * s_ok / len(hid)
    gate("5a. Naive baseline scores < 40% on hidden",
         n_pct < 40.0,
         f"naive exact {n_ok}/{len(hid)} = {n_pct:.2f}%")
    gate("5b. Smart baseline (format-correct, lattice-naive) is not near green",
         s_pct < 40.0,
         f"smart exact {s_ok}/{len(hid)} = {s_pct:.2f}% "
         f"(outcome alone {s_pf['outcome']}/{len(hid)} = {100.0*s_pf['outcome']/len(hid):.2f}%)")
    sv_ok, _, _ = score.grade(baselines.smart, vis)
    print(f"       for contrast, smart on VISIBLE: {sv_ok}/{len(vis)} = {100.0*sv_ok/len(vis):.2f}%\n")

    # ---- The leak / essential-difficulty analysis -------------------------
    print("=" * 78)
    print("MUTANT ANALYSIS - one engine per rule, each wrong in exactly one place")
    print("=" * 78)
    print(f"{'rule':<18} {'visible':>9} {'hidden':>8}   verdict")
    print("-" * 78)
    hidden_only, leaked, dead = [], [], []
    for name, (desc, fn) in sorted(mutants.MUTANTS.items()):
        v_ok, _, _ = score.grade(fn, vis)
        h_ok, _, _ = score.grade(fn, hid)
        v_diff, h_diff = len(vis) - v_ok, len(hid) - h_ok
        if h_diff == 0:
            verdict = "UNTESTED - hidden set does not exercise it"
            dead.append(name)
        elif v_diff == 0:
            verdict = "HIDDEN-ONLY - self-check stays green while wrong"
            hidden_only.append(name)
        else:
            verdict = f"leaked - visible catches it ({v_diff} case(s))"
            leaked.append(name)
        print(f"{name:<18} {v_diff:>9} {h_diff:>8}   {verdict}")
    print()

    gate("3. Essential difficulty: no rule is untested by the hidden set",
         not dead,
         f"{len(mutants.MUTANTS)} rules mutated; untested: {dead or 'none'}")

    # ---- Gate 3b: essential_difficulty -- is the difficulty semantic or clerical?
    # Re-grade every mutant on OUTCOME ALONE. If a mutant is only distinguishable via
    # `provenance`, its difficulty is clerical bookkeeping, not reasoning.
    def outcome_only(fn, rows):
        ok = 0
        for r in rows:
            try:
                got = fn(json.loads(json.dumps(r["doc"])))
            except Exception:
                got = {}
            if got.get("outcome") == r["label"]["outcome"]:
                ok += 1
        return ok
    print("-" * 78)
    print("essential_difficulty: which rules survive grading on OUTCOME alone?")
    semantic, clerical = [], []
    for name in hidden_only:
        fn = mutants.MUTANTS[name][1]
        d = len(hid) - outcome_only(fn, hid)
        (semantic if d > 0 else clerical).append((name, d))
    for n, d in semantic:
        print(f"  {n:<18} changes the OUTCOME on {d:>2} hidden case(s)  - semantic")
    for n, d in clerical:
        print(f"  {n:<18} outcome unchanged; provenance only          - clerical")
    print()
    gate("3b. essential_difficulty: a majority of hidden-only rules change the OUTCOME, "
         "not just bookkeeping",
         len(semantic) >= max(1, (len(hidden_only) + 1) // 2),
         f"{len(semantic)}/{len(hidden_only)} hidden-only rules are semantic "
         f"({[n for n, _ in semantic]}); {len(clerical)} clerical "
         f"({[n for n, _ in clerical]})")

    N = len(hidden_only)
    gate("4. Hidden-only rule count N >= 8 (the p**N exponent)",
         N >= 8,
         f"N = {N} hidden-only rules {sorted(hidden_only)}; "
         f"{len(leaked)} rule(s) leaked to the visible set {sorted(leaked)}")

    print("=" * 78)
    for p in (0.98, 0.95, 0.90, 0.85):
        solve = p ** N
        allsix = (1 - solve) ** 6
        print(f"  per-rule p={p:.2f}  ->  P(solve) = {solve:6.2%}   P(0/6) = {allsix:6.2%}")
    print("=" * 78)

    bad = [n for n, ok, _ in results if not ok]
    print(f"\n{len(results)-len(bad)}/{len(results)} gates pass." +
          (f"  FAILED: {bad}" if bad else "  Step 0 survives the mechanical half."))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
