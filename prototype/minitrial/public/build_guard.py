"""Fill this in. See SPEC.md."""

from svm import (  # noqa: F401
    SYSTEM, TOKEN, POOL, ROUTER, RENT,
    U_SYS, U_ATA, P_ATA, P_SYS, A_SYS, ROUTER_A, POOL_STATE,
    AMOUNT, MIN_OUT, FEE_RANGE, PAYOUT_SLACK, AIRDROP_MAX,
    ASSERTION_KINDS, execute, check, run_guarded, make_world, make_tx,
    simulation_view,
)


def build_guard(pre, tx):
    """Return the list of assertions to append to this transaction.

    Called exactly once with svm.simulation_view(). At most 12 assertions.
    """
    return []
