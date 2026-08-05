"""quantkit — a tiny, readable NSE backtesting kit.

Public surface:

    from quantkit import data, strategies, engine, metrics, plots
    from quantkit.run import backtest_universe

See the package README for a walkthrough.
"""

from . import data, engine, metrics, plots, strategies, universe
from .engine import Signal, backtest, backtest_portfolio
from .metrics import compute_metrics, format_metrics, metrics_frame
from .run import backtest_universe

__all__ = [
    "data",
    "engine",
    "metrics",
    "plots",
    "strategies",
    "universe",
    "Signal",
    "backtest",
    "backtest_portfolio",
    "backtest_universe",
    "compute_metrics",
    "format_metrics",
    "metrics_frame",
]
