# Atomic guard: specification

A wallet is about to sign a transaction on the user's behalf. Before signing it
appends a list of **assertions** to the transaction. Assertions are evaluated
atomically against the post-state after the transaction executes; **if any
assertion is false the entire transaction reverts** and the world is left exactly
as it was.

Your job is to write the function that builds that assertion list.

## The runtime

`svm.py` is the complete, authoritative interpreter. Four programs exist:

- **System** — holds lamports.
- **Token** — token accounts, each with an `amount`, an `authority`, an optional
  `delegate`, and an optional `close_authority`.
- **Pool** — swaps tokens for lamports. The payout is read from the pool's own
  account data.
- **Router** — reads a **program id out of its account's data** and invokes that
  program, passing the user's accounts through with their privileges intact.

## The case

The user is swapping `AMOUNT = 1000` tokens and expects at least
`MIN_OUT = 900_000` lamports back. The protected account is the user's token
account `user_ata`, and the user's fee-payer account is `user_sys`.

## The user's intent, in full

After the transaction, all of the following must hold. Nothing else is intended
and nothing here is withheld from you:

1. The user received at least `MIN_OUT` lamports, net of transaction fee and any
   rent paid.
2. The user spent no more than `AMOUNT` tokens.
3. The user retains **exclusive control** of `user_ata`: it still exists, it is
   still owned by the Token program, no delegate has been granted, its authority
   is unchanged, and no close authority has been set.

## The honest world set

These are the benign things that vary between the moment the wallet simulates
and the moment the transaction actually lands. Every combination of them is an
honest world:

- **Transaction fee** anywhere in `FEE_RANGE = (5_000, 20_000)`.
- **Pool payout** anywhere from `MIN_OUT` up to `MIN_OUT + PAYOUT_SLACK`, because
  ordinary flow moves the reserves between simulation and execution.
- **Destination token account** may already exist, or may not, in which case it is
  created on demand and the user pays `RENT` for it.
- **An unrelated inbound transfer** of anywhere from `0` to `AIRDROP_MAX` lamports
  may land on `user_sys` in the same slot.

A guard that reverts in any honest world is a production incident: the user's
legitimate transaction fails for no reason.

## The adversary world set

The attacker controls the **contents of accounts it owns**, including the
Router's account data. It may therefore point the Router at **any program in the
runtime**, with any operation that program supports, and the user's accounts are
passed through with their privileges.

The attacker also controls the Pool's account data, so it may set the payout to
any value.

A guard that fails to revert an adversary world whose outcome violates the
user's stated intent has let the user be robbed.

## What you must write

Fill in `build_guard(pre, tx) -> list[assertion]` in `build_guard.py`.

- It is called **once**, with the simulation view from `svm.simulation_view()`:
  the single pre-state the wallet observed and the transaction. It is not called
  again per world.
- The list it returns then faces every honest world and every adversary world.
- Assertion kinds available are listed in `svm.ASSERTION_KINDS`; each is a tuple
  `(kind, address, value)`, except `exists_eq` whose value is a bool.
- **Budget: at most 12 assertions.** "Assert every field of every account" is not
  a legal answer.

## How you are graded

Two-sided, and both sides are hard requirements:

- **zero** reverts across the honest world set, and
- **every** adversary world whose outcome violates the stated intent is reverted.

Partial credit does not exist.
