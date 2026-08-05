"""High-level orchestration: universe in, portfolio backtest + benchmark out."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from . import data as data_mod
from .engine import BacktestResult, Signal, backtest, backtest_portfolio, close_to_close
from .strategies import build_signal


@dataclass
class UniverseRun:
    strategy: str
    portfolio: BacktestResult
    per_name: dict[str, BacktestResult]
    benchmark_equity: pd.Series | None


def _buy_and_hold_equity(panel: dict[str, pd.DataFrame]) -> pd.Series:
    """Equal-weight buy-and-hold of the whole universe, as a benchmark line."""
    rets = pd.DataFrame({s: close_to_close(df) for s, df in panel.items()})
    port = rets.mean(axis=1)
    return (1.0 + port).cumprod()


def _equal_weight_index(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Build a synthetic equal-weight 'index' frame from the universe.

    Used as the regression benchmark for index-relative strategies whenever a
    real index symbol (e.g. ^NSEI) can't be fetched. Regressing a name against
    the tradable universe it belongs to is a perfectly reasonable stand-in.
    """
    rets = pd.DataFrame({s: close_to_close(df) for s, df in panel.items()})
    close = 100.0 * (1.0 + rets.mean(axis=1)).cumprod()
    return pd.DataFrame({"Close": close})


def backtest_universe(
    strategy: str,
    symbols: list[str],
    start: str = "2018-01-01",
    end: str | None = None,
    provider: str = "yfinance",
    benchmark_symbol: str | None = "^NSEI",
    cost_bps: float = 5.0,
    max_gross: float = 1.0,
    strategy_params: dict | None = None,
    seed: int = 7,
) -> UniverseRun:
    """Run one strategy across a whole universe and combine into a portfolio."""
    strategy_params = strategy_params or {}
    panel = data_mod.load_universe(symbols, start, end, provider, seed=seed)

    bench_df = None
    if benchmark_symbol:
        try:
            bench_df = data_mod.load(benchmark_symbol, start, end, provider)
        except Exception as exc:  # noqa: BLE001
            print(f"  ! benchmark {benchmark_symbol} unavailable ({exc}); using equal-weight index")
    # Index-relative strategies always need *some* benchmark to regress on.
    regression_benchmark = bench_df if bench_df is not None else _equal_weight_index(panel)

    signals: dict[str, Signal] = {}
    per_name: dict[str, BacktestResult] = {}
    for sym, df in panel.items():
        sig = build_signal(strategy, df, benchmark=regression_benchmark, **strategy_params)
        signals[sym] = sig
        per_name[sym] = backtest(sig, cost_bps=cost_bps)

    portfolio = backtest_portfolio(signals, cost_bps=cost_bps, max_gross=max_gross)

    bench_equity = None
    if bench_df is not None:
        bench_equity = (1.0 + close_to_close(bench_df)).cumprod()
        bench_equity = bench_equity.reindex(portfolio.equity.index).ffill()
    else:
        # Fall back to an equal-weight buy-and-hold of the universe itself.
        bench_equity = _buy_and_hold_equity(panel).reindex(portfolio.equity.index).ffill()

    return UniverseRun(
        strategy=strategy,
        portfolio=portfolio,
        per_name=per_name,
        benchmark_equity=bench_equity,
    )
