"""Lookahead-safe vectorized backtest engine.

The whole kit revolves around one small idea: a *strategy* turns an OHLCV price
frame into a :class:`Signal` — a target position series plus the per-period asset
return that position earns.  The :func:`backtest` function then applies the
standard, no-lookahead accounting:

    pnl_t = position_{t-1} * ret_t  -  turnover_{t-1} * cost

Because the position is shifted one period before it is multiplied by the return,
a decision made using information available at the close of day ``t-1`` can only
ever be paid out on the move into day ``t``.  This holds for both close-to-close
strategies (``ret_t = close_t / close_{t-1} - 1``) and the overnight strategy
(``ret_t = open_t / close_{t-1} - 1``); each strategy simply supplies the return
stream that matches the trade it is actually making.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

TRADING_DAYS = 252


@dataclass
class Signal:
    """What a strategy hands back to the engine.

    Parameters
    ----------
    position:
        Target exposure per day, indexed by *decision date*.  ``+1`` means fully
        long, ``-1`` fully short, ``0`` flat.  Fractional values are allowed and
        are how the vol-targeting strategies size their bets.  The engine shifts
        this by one period, so ``position`` may freely use everything known up to
        and including its own timestamp without leaking the future.
    asset_ret:
        The return the asset delivers over each period, aligned so that
        ``asset_ret_t`` is the return earned *into* day ``t``.  Use
        :func:`close_to_close` / :func:`overnight` to build it.
    name:
        Human-readable label carried into results and plots.
    """

    position: pd.Series
    asset_ret: pd.Series
    name: str = "strategy"

    def __post_init__(self) -> None:
        # Align the two series on their shared dates so downstream math is safe.
        idx = self.position.index.union(self.asset_ret.index)
        self.position = self.position.reindex(idx).fillna(0.0)
        self.asset_ret = self.asset_ret.reindex(idx).fillna(0.0)


def close_to_close(prices: pd.DataFrame) -> pd.Series:
    """Return series for a strategy that holds from one close to the next."""
    return prices["Close"].pct_change().fillna(0.0)


def overnight(prices: pd.DataFrame) -> pd.Series:
    """Return series for a strategy that holds only over the overnight gap.

    ``ret_t = open_t / close_{t-1} - 1`` — earned into day ``t`` from a position
    entered at the close of ``t-1``.
    """
    return (prices["Open"] / prices["Close"].shift(1) - 1.0).fillna(0.0)


@dataclass
class BacktestResult:
    name: str
    returns: pd.Series          # net per-period strategy return
    equity: pd.Series           # cumulative growth of 1.0
    gross_returns: pd.Series     # before costs
    position: pd.Series          # the shifted (effective) position
    turnover: pd.Series          # |Δposition| per period
    cost_bps: float

    @property
    def total_costs(self) -> float:
        """Total return dragged away by transaction costs over the whole run."""
        return float((self.gross_returns - self.returns).sum())


def backtest(
    signal: Signal,
    cost_bps: float = 5.0,
    slippage_bps: float = 0.0,
    init_equity: float = 1.0,
) -> BacktestResult:
    """Run a single-asset backtest.

    Parameters
    ----------
    signal:
        The strategy output.
    cost_bps:
        Round-trip-agnostic cost charged on *traded notional*.  A move from a
        position of ``0`` to ``1`` is one unit of turnover and costs
        ``cost_bps`` basis points; a ``-1`` to ``+1`` flip is two units.
        NSE reality (brokerage + STT + exchange + GST + slippage) lands roughly
        in the 3–15 bps range for liquid large caps — 5 is a sane default.
    slippage_bps:
        Extra per-turnover cost folded in on top of ``cost_bps``.
    """
    pos = signal.position.astype(float)
    ret = signal.asset_ret.astype(float)

    # Effective position pays out on the *next* period's return (no lookahead).
    eff_pos = pos.shift(1).fillna(0.0)
    gross = eff_pos * ret

    # Turnover is charged when the position actually changes.  The trade that
    # establishes eff_pos_t happened at the close of t-1, so the cost lands on
    # the same period the position starts earning.
    turnover = pos.diff().abs().fillna(pos.abs()).shift(1).fillna(0.0)
    per_unit_cost = (cost_bps + slippage_bps) / 1e4
    costs = turnover * per_unit_cost

    net = gross - costs
    equity = init_equity * (1.0 + net).cumprod()

    return BacktestResult(
        name=signal.name,
        returns=net,
        equity=equity,
        gross_returns=gross,
        position=eff_pos,
        turnover=turnover,
        cost_bps=cost_bps,
    )


def backtest_portfolio(
    signals: dict[str, Signal],
    cost_bps: float = 5.0,
    slippage_bps: float = 0.0,
    max_gross: float = 1.0,
    init_equity: float = 1.0,
) -> BacktestResult:
    """Combine per-name signals into one cross-sectional portfolio.

    Each day the raw per-name positions are collected into a weight vector.  If
    the gross exposure (sum of absolute weights) exceeds ``max_gross`` the whole
    vector is scaled down so leverage is capped — when only a couple of names
    fire, the book is simply under-invested rather than over-concentrated.

    Costs are charged on the *portfolio* turnover (the L1 change of the weight
    vector), which correctly nets off names rotating against each other.
    """
    if not signals:
        raise ValueError("no signals given to backtest_portfolio")

    # Union of all dates so every name lines up on one calendar.
    all_dates = None
    for sig in signals.values():
        idx = sig.position.index
        all_dates = idx if all_dates is None else all_dates.union(idx)

    pos_df = pd.DataFrame(index=all_dates)
    ret_df = pd.DataFrame(index=all_dates)
    for name, sig in signals.items():
        pos_df[name] = sig.position.reindex(all_dates).fillna(0.0)
        ret_df[name] = sig.asset_ret.reindex(all_dates).fillna(0.0)

    # Scale each row so gross exposure <= max_gross.
    gross_exposure = pos_df.abs().sum(axis=1)
    scale = np.where(gross_exposure > max_gross, max_gross / gross_exposure, 1.0)
    weights = pos_df.mul(pd.Series(scale, index=pos_df.index), axis=0)

    eff_w = weights.shift(1).fillna(0.0)
    gross = (eff_w * ret_df).sum(axis=1)

    turnover = weights.diff().abs().sum(axis=1).fillna(weights.abs().sum(axis=1))
    turnover = turnover.shift(1).fillna(0.0)
    per_unit_cost = (cost_bps + slippage_bps) / 1e4
    costs = turnover * per_unit_cost

    net = gross - costs
    equity = init_equity * (1.0 + net).cumprod()

    return BacktestResult(
        name="portfolio",
        returns=net,
        equity=equity,
        gross_returns=gross,
        position=eff_w.abs().sum(axis=1),  # gross exposure over time
        turnover=turnover,
        cost_bps=cost_bps,
    )
