#!/usr/bin/env python3
"""Numerical sanity checks for the engine — run with `python test_engine.py`.

These are deliberately dependency-light (plain asserts, no pytest needed) and
prove the properties that make a backtest trustworthy: no lookahead, correct
cost accounting, and hand-checkable position mechanics.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from quantkit.engine import Signal, backtest, backtest_portfolio
from quantkit.strategies import turn_of_month


def _dates(n):
    return pd.bdate_range("2020-01-01", periods=n)


def test_no_lookahead():
    """A position taken at t must only earn t+1's return — never t's."""
    idx = _dates(5)
    ret = pd.Series([0.10, 0.10, 0.10, 0.10, 0.10], index=idx)   # +10% every day
    # Go long only on the LAST day. It should earn nothing, because there is no
    # next-day return to collect — the payout is always one step ahead.
    pos = pd.Series([0, 0, 0, 0, 1], index=idx, dtype=float)
    res = backtest(Signal(pos, ret), cost_bps=0.0)
    assert abs(res.returns.sum()) < 1e-12, res.returns
    # Go long on day 0..3; each earns the *following* day's +10%.
    pos2 = pd.Series([1, 1, 1, 1, 0], index=idx, dtype=float)
    res2 = backtest(Signal(pos2, ret), cost_bps=0.0)
    # Effective returns land on days 1..4 => four periods of +10%.
    assert abs(res2.returns.sum() - 0.40) < 1e-9, res2.returns
    print("  ok  no-lookahead")


def test_cost_accounting():
    """Turnover cost = |Δposition| * bps, charged once per position change."""
    idx = _dates(4)
    ret = pd.Series(0.0, index=idx)                 # flat market isolates costs
    pos = pd.Series([1, 1, -1, -1], index=idx, dtype=float)
    # Trades: enter +1 at t0 (1 unit), flip +1->-1 at t2 (2 units). Total 3 units.
    res = backtest(Signal(pos, ret), cost_bps=10.0)  # 10 bps = 0.001 per unit
    expected = 3 * 0.001
    assert abs(res.total_costs + res.returns.sum()) < 1e-12  # gross is zero
    assert abs(-res.returns.sum() - expected) < 1e-9, (res.returns.sum(), expected)
    print("  ok  cost accounting")


def test_equity_compounding():
    idx = _dates(3)
    ret = pd.Series([0.0, 0.10, 0.20], index=idx)
    pos = pd.Series([1, 1, 1], index=idx, dtype=float)
    res = backtest(Signal(pos, ret), cost_bps=0.0)
    # eff returns: day1 = +10%, day2 = +20% -> equity 1 * 1.1 * 1.2 = 1.32
    assert abs(res.equity.iloc[-1] - 1.32) < 1e-9, res.equity
    print("  ok  equity compounding")


def test_turn_of_month_exposure():
    """turn_of_month should sit in cash most of the time (low exposure)."""
    idx = _dates(400)
    px = pd.DataFrame(
        {"Open": 100.0, "High": 101.0, "Low": 99.0, "Close": 100.0, "Volume": 1_000_000},
        index=idx,
    )
    sig = turn_of_month(px, require_volume=False)
    exposure = (sig.position.abs() > 0).mean()
    assert 0.10 < exposure < 0.35, exposure   # ~4-5 days a month in market
    print(f"  ok  turn_of_month exposure = {exposure:.1%}")


def test_portfolio_gross_cap():
    """Portfolio gross exposure must never exceed max_gross."""
    idx = _dates(10)
    ret = pd.Series(0.01, index=idx)
    sigs = {f"s{i}": Signal(pd.Series(1.0, index=idx), ret) for i in range(5)}
    res = backtest_portfolio(sigs, cost_bps=0.0, max_gross=1.0)
    assert res.position.max() <= 1.0 + 1e-9, res.position.max()
    print("  ok  portfolio gross cap")


if __name__ == "__main__":
    print("running engine sanity checks:")
    test_no_lookahead()
    test_cost_accounting()
    test_equity_compounding()
    test_turn_of_month_exposure()
    test_portfolio_gross_cap()
    print("all checks passed ✓")
