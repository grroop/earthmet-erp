#!/usr/bin/env python3
"""Command-line backtest runner.

Examples
--------
Offline (no network — synthetic data), compare all strategies on a small book:

    python run_backtest.py --provider synthetic --universe small --strategy all

Live NSE data via yfinance (needs `pip install yfinance` + network):

    python run_backtest.py --provider yfinance --universe nifty50 \\
        --strategy vol_regime_momentum --start 2019-01-01

Single strategy, custom cost, save plot + metrics:

    python run_backtest.py --provider synthetic --strategy turn_of_month \\
        --cost-bps 8 --out results
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from quantkit.metrics import compute_metrics, format_metrics, metrics_frame
from quantkit.plots import plot_results
from quantkit.run import backtest_universe
from quantkit.strategies import REGISTRY
from quantkit.universe import UNIVERSES


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--strategy", default="all",
                   help="strategy name, or 'all'. Options: " + ", ".join(REGISTRY))
    p.add_argument("--universe", default="small", choices=list(UNIVERSES),
                   help="named ticker set (default: small)")
    p.add_argument("--symbols", nargs="*", help="explicit ticker list (overrides --universe)")
    p.add_argument("--provider", default="synthetic",
                   choices=["synthetic", "yfinance", "csv"],
                   help="data source (default: synthetic, runs offline)")
    p.add_argument("--start", default="2018-01-01")
    p.add_argument("--end", default=None)
    p.add_argument("--cost-bps", type=float, default=5.0, help="transaction cost per unit turnover")
    p.add_argument("--max-gross", type=float, default=1.0, help="max gross portfolio exposure")
    p.add_argument("--benchmark", default="^NSEI", help="benchmark symbol ('' to disable)")
    p.add_argument("--out", default="results", help="output directory for plots/CSVs")
    p.add_argument("--seed", type=int, default=7, help="RNG seed for synthetic data")
    return p.parse_args()


def main() -> None:
    args = parse_args()
    symbols = args.symbols or UNIVERSES[args.universe]
    strategies = list(REGISTRY) if args.strategy == "all" else [args.strategy]
    benchmark = args.benchmark or None
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    print(f"\nUniverse: {len(symbols)} symbols | provider={args.provider} | "
          f"{args.start}..{args.end or 'today'} | cost={args.cost_bps}bps\n")

    portfolios = {}
    for strat in strategies:
        print(f"=== {strat} ===")
        run = backtest_universe(
            strategy=strat,
            symbols=symbols,
            start=args.start,
            end=args.end,
            provider=args.provider,
            benchmark_symbol=benchmark,
            cost_bps=args.cost_bps,
            max_gross=args.max_gross,
            seed=args.seed,
        )
        portfolios[strat] = run.portfolio
        stats = compute_metrics(run.portfolio)
        print(format_metrics(stats, title=f"{strat} (portfolio)"))
        print()

        # Save the per-strategy plot with its benchmark.
        plot_results(
            {strat: run.portfolio},
            path=out / f"{strat}.png",
            title=f"{strat} — {args.provider} — {args.start}..{args.end or 'today'}",
            benchmark_equity=run.benchmark_equity,
        )

    # Comparison table + combined plot when running more than one strategy.
    if len(portfolios) > 1:
        table = metrics_frame(portfolios)
        pct = ["CAGR", "AnnVol", "MaxDrawdown", "HitRate", "Exposure", "TotalReturn", "CostDrag"]
        shown = table.copy()
        for col in pct:
            shown[col] = (shown[col] * 100).round(2).astype(str) + "%"
        for col in ["Sharpe", "Sortino", "Calmar", "AvgTurnover"]:
            shown[col] = shown[col].round(2)
        print("=== Comparison (portfolio level) ===")
        with pd.option_context("display.max_columns", None, "display.width", 200):
            print(shown.to_string())
        table.to_csv(out / "comparison.csv")
        plot_results(portfolios, path=out / "all_strategies.png", title="All strategies (portfolio)")
        print(f"\nSaved comparison.csv and plots to {out}/")
    else:
        print(f"Saved plot to {out}/")


if __name__ == "__main__":
    main()
