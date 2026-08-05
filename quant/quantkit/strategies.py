"""Four non-textbook strategies.

These deliberately avoid the usual SMA-crossover / RSI-oversold starter pack.
Each is a plain function ``(prices, **params) -> Signal`` where ``prices`` is an
OHLCV frame from :mod:`quantkit.data`.  Positions are always computed from
information available at the timestamp they are indexed by; the engine handles
the one-period shift, so nothing here peeks at the future.

1. overnight_reversal      — buy the intraday loser, hold only overnight.
2. vol_regime_momentum     — trend, but only in calm vol regimes, vol-targeted.
3. index_residual_reversion — fade a name's move relative to the index (stat-arb).
4. turn_of_month           — the calendar's quietest free lunch, volume-gated.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .engine import Signal, close_to_close, overnight


# --------------------------------------------------------------------------- #
# 1. Overnight reversal
# --------------------------------------------------------------------------- #
def overnight_reversal(prices: pd.DataFrame, **_) -> Signal:
    """Buy names that *fell* intraday and capture the overnight bounce.

    Equity markets carry a well-documented seesaw: a large share of the total
    drift accrues overnight (close -> next open) rather than intraday.  The twist
    here is selectivity — we only take the overnight leg after a *down* intraday
    session (``close_t < open_t``), betting that intraday losers mean-revert
    while the market is shut.  Capital is flat during the day, so exposure and
    market beta are both low.
    """
    intraday_ret = prices["Close"] / prices["Open"] - 1.0
    # Decide at the close of day t; position is held over the t -> t+1 gap.
    position = (intraday_ret < 0).astype(float)
    return Signal(position=position, asset_ret=overnight(prices), name="overnight_reversal")


# --------------------------------------------------------------------------- #
# 2. Volatility-regime momentum
# --------------------------------------------------------------------------- #
def vol_regime_momentum(
    prices: pd.DataFrame,
    lookback: int = 63,
    vol_window: int = 21,
    regime_window: int = 126,
    target_vol: float = 0.15,
    long_only: bool = False,
    max_leverage: float = 1.0,
    **_,
) -> Signal:
    """Trend-follow, but *only when volatility is calm*, and size inversely to vol.

    Two ideas stacked:

    * **Regime gate** — momentum pays far better when realised volatility is
      below its own medium-term median.  When ``vol_window`` realised vol sits
      above its ``regime_window`` median, we stand aside entirely.
    * **Vol targeting** — the raw ``sign(momentum)`` is scaled by
      ``target_vol / realised_vol`` so each position aims at a constant risk
      budget instead of a constant notional.
    """
    close = prices["Close"]
    daily_ret = close.pct_change()

    momentum = close / close.shift(lookback) - 1.0
    realised_vol = daily_ret.rolling(vol_window).std(ddof=0) * np.sqrt(252)
    calm = realised_vol < realised_vol.rolling(regime_window).median()

    direction = np.sign(momentum)
    if long_only:
        direction = direction.clip(lower=0.0)

    size = (target_vol / realised_vol).clip(upper=max_leverage)
    position = (direction * size).where(calm, 0.0)
    position = position.fillna(0.0).clip(-max_leverage, max_leverage)

    return Signal(position=position, asset_ret=close_to_close(prices), name="vol_regime_momentum")


# --------------------------------------------------------------------------- #
# 3. Index-residual mean reversion (single-name stat-arb vs the index)
# --------------------------------------------------------------------------- #
def index_residual_reversion(
    prices: pd.DataFrame,
    benchmark: pd.DataFrame | pd.Series | None = None,
    beta_window: int = 60,
    z_window: int = 5,
    z_cap: float = 2.0,
    **_,
) -> Signal:
    """Fade a name's move *relative to the index it usually tracks*.

    Rolling-regress the stock's daily return on the index's return to get a
    time-varying beta, then strip out the market component:

        residual_t = stock_ret_t - beta_t * index_ret_t

    A run of positive residuals means the name has outrun what its market
    exposure justifies; we short the excess and expect it to revert (and vice
    versa).  Because the market leg is removed, the position is close to
    market-neutral in spirit — a poor-man's pairs trade against the benchmark.

    ``benchmark`` must be supplied (an OHLCV frame or a Close series for the
    index).  The portfolio runner wires this in automatically.
    """
    if benchmark is None:
        raise ValueError(
            "index_residual_reversion needs a benchmark. Pass benchmark=<index frame> "
            "or run it through backtest_universe/run_backtest which supplies ^NSEI."
        )
    idx_close = benchmark["Close"] if isinstance(benchmark, pd.DataFrame) else benchmark

    stock_ret = prices["Close"].pct_change()
    idx_ret = idx_close.reindex(stock_ret.index).ffill().pct_change()

    # Rolling beta = Cov(stock, idx) / Var(idx).
    cov = stock_ret.rolling(beta_window).cov(idx_ret)
    var = idx_ret.rolling(beta_window).var()
    beta = (cov / var).clip(-3.0, 3.0)

    residual = stock_ret - beta * idx_ret
    resid_sum = residual.rolling(z_window).sum()
    mu = resid_sum.rolling(beta_window).mean()
    sd = resid_sum.rolling(beta_window).std(ddof=0)
    z = ((resid_sum - mu) / sd).clip(-z_cap, z_cap)

    # Positive residual -> overextended -> short (mean reversion).
    position = (-z / z_cap).fillna(0.0)
    return Signal(position=position, asset_ret=close_to_close(prices), name="index_residual_reversion")


# --------------------------------------------------------------------------- #
# 4. Turn-of-month, volume-gated
# --------------------------------------------------------------------------- #
def _business_day_ranks(index: pd.DatetimeIndex) -> tuple[pd.Series, pd.Series]:
    """Rank of each date within its calendar month, from the start and from the end.

    Both ranks are derived purely from the calendar (which trading days fall in
    which month), so knowing that a given day is "the last of the month" involves
    no lookahead into prices.
    """
    s = pd.Series(np.arange(len(index)), index=index)
    ym = pd.Index([(d.year, d.month) for d in index])
    from_start = s.groupby(ym).rank(method="first")
    from_end = s.groupby(ym).transform("count") - from_start + 1
    return from_start, from_end


def turn_of_month(
    prices: pd.DataFrame,
    days_before: int = 1,
    days_after: int = 3,
    volume_window: int = 20,
    require_volume: bool = True,
    **_,
) -> Signal:
    """Go long only around the month boundary — the classic turn-of-month effect.

    A disproportionate share of the index's long-run return has historically
    landed in the window spanning the last ``days_before`` trading days of a
    month and the first ``days_after`` of the next.  We hold long there and sit
    in cash the rest of the time.  When ``require_volume`` is set, the position
    is confirmed by above-average participation (volume over its
    ``volume_window`` mean), so we skip listless, low-conviction windows.
    """
    from_start, from_end = _business_day_ranks(prices.index)
    in_window = (from_start <= days_after) | (from_end <= days_before)
    position = in_window.astype(float)

    if require_volume and "Volume" in prices.columns:
        vol_ok = prices["Volume"] > prices["Volume"].rolling(volume_window).mean()
        position = position.where(vol_ok.fillna(False), 0.0)

    return Signal(position=position.fillna(0.0), asset_ret=close_to_close(prices), name="turn_of_month")


# Registry: name -> (function, needs_benchmark)
REGISTRY = {
    "overnight_reversal": (overnight_reversal, False),
    "vol_regime_momentum": (vol_regime_momentum, False),
    "index_residual_reversion": (index_residual_reversion, True),
    "turn_of_month": (turn_of_month, False),
}


def build_signal(name: str, prices: pd.DataFrame, benchmark=None, **params) -> Signal:
    """Look a strategy up by name and build its Signal for one symbol."""
    if name not in REGISTRY:
        raise KeyError(f"unknown strategy {name!r}. Known: {list(REGISTRY)}")
    func, needs_bench = REGISTRY[name]
    if needs_bench:
        params["benchmark"] = benchmark
    return func(prices, **params)
