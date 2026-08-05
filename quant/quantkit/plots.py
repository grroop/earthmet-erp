"""Matplotlib helpers — equity curves and drawdown, saved to PNG.

Uses the non-interactive ``Agg`` backend so it works headless (CI, servers).
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from .engine import BacktestResult  # noqa: E402


def _drawdown(equity):
    return equity / equity.cummax() - 1.0


def plot_results(
    results: dict[str, BacktestResult],
    path: str | Path,
    title: str = "Backtest",
    benchmark_equity=None,
) -> Path:
    """Two stacked panels: equity curves (log) on top, drawdowns below."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    fig, (ax1, ax2) = plt.subplots(
        2, 1, figsize=(11, 7), sharex=True, gridspec_kw={"height_ratios": [3, 1]}
    )

    for name, res in results.items():
        ax1.plot(res.equity.index, res.equity.values, label=name, linewidth=1.4)
        ax2.fill_between(res.equity.index, _drawdown(res.equity).values, 0, alpha=0.3)

    if benchmark_equity is not None:
        ax1.plot(
            benchmark_equity.index,
            benchmark_equity.values,
            label="benchmark (buy & hold)",
            color="black",
            linewidth=1.1,
            linestyle="--",
        )

    ax1.set_yscale("log")
    ax1.set_ylabel("Growth of 1 (log)")
    ax1.set_title(title)
    ax1.legend(loc="upper left", fontsize=8)
    ax1.grid(True, which="both", alpha=0.25)

    ax2.set_ylabel("Drawdown")
    ax2.grid(True, alpha=0.25)

    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path
