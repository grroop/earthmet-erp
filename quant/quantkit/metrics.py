"""Performance statistics computed from a per-period return series."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .engine import TRADING_DAYS, BacktestResult


def _ann_return(returns: pd.Series) -> float:
    """Geometric annualised (CAGR) return."""
    r = returns.dropna()
    if len(r) == 0:
        return 0.0
    growth = float((1.0 + r).prod())
    if growth <= 0:
        return -1.0
    years = len(r) / TRADING_DAYS
    if years <= 0:
        return 0.0
    return growth ** (1.0 / years) - 1.0


def _ann_vol(returns: pd.Series) -> float:
    return float(returns.dropna().std(ddof=0) * np.sqrt(TRADING_DAYS))


def _sharpe(returns: pd.Series, rf: float = 0.0) -> float:
    r = returns.dropna()
    excess = r - rf / TRADING_DAYS
    sd = excess.std(ddof=0)
    if sd == 0:
        return 0.0
    return float(excess.mean() / sd * np.sqrt(TRADING_DAYS))


def _sortino(returns: pd.Series, rf: float = 0.0) -> float:
    r = returns.dropna()
    excess = r - rf / TRADING_DAYS
    downside = excess[excess < 0]
    dd = downside.std(ddof=0)
    if dd == 0:
        return 0.0
    return float(excess.mean() / dd * np.sqrt(TRADING_DAYS))


def _max_drawdown(equity: pd.Series) -> float:
    if len(equity) == 0:
        return 0.0
    peak = equity.cummax()
    dd = equity / peak - 1.0
    return float(dd.min())


def _hit_rate(returns: pd.Series) -> float:
    r = returns[returns != 0]
    if len(r) == 0:
        return 0.0
    return float((r > 0).mean())


def _exposure(position: pd.Series) -> float:
    """Average fraction of time capital is actually deployed."""
    if len(position) == 0:
        return 0.0
    return float((position.abs() > 1e-9).mean())


def compute_metrics(result: BacktestResult, rf: float = 0.0) -> dict:
    """Return a dict of headline stats for a completed backtest."""
    r = result.returns
    equity = result.equity
    cagr = _ann_return(r)
    mdd = _max_drawdown(equity)
    stats = {
        "CAGR": cagr,
        "AnnVol": _ann_vol(r),
        "Sharpe": _sharpe(r, rf),
        "Sortino": _sortino(r, rf),
        "MaxDrawdown": mdd,
        "Calmar": (cagr / abs(mdd)) if mdd < 0 else float("nan"),
        "HitRate": _hit_rate(r),
        "Exposure": _exposure(result.position),
        "AvgTurnover": float(result.turnover.mean()),
        "TotalReturn": float(equity.iloc[-1] / equity.iloc[0] - 1.0) if len(equity) else 0.0,
        "CostDrag": result.total_costs,
        "Periods": int(len(r)),
    }
    return stats


_PCT_KEYS = {"CAGR", "AnnVol", "MaxDrawdown", "HitRate", "Exposure", "TotalReturn", "CostDrag"}


def format_metrics(stats: dict, title: str = "") -> str:
    """Pretty one-column table for terminal output."""
    lines = []
    if title:
        lines.append(title)
        lines.append("-" * max(len(title), 32))
    for k, v in stats.items():
        if k in _PCT_KEYS:
            lines.append(f"  {k:<14} {v * 100:>10.2f}%")
        elif k in {"Sharpe", "Sortino", "Calmar", "AvgTurnover"}:
            lines.append(f"  {k:<14} {v:>11.2f}")
        else:
            lines.append(f"  {k:<14} {v:>11}")
    return "\n".join(lines)


def metrics_frame(results: dict[str, BacktestResult], rf: float = 0.0) -> pd.DataFrame:
    """Side-by-side comparison table for several strategies."""
    rows = {name: compute_metrics(res, rf) for name, res in results.items()}
    return pd.DataFrame(rows).T
