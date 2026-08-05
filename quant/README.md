# quantkit — a small, readable NSE backtesting kit

A from-scratch, pandas/numpy backtester for trying **out-of-the-box quant
strategies** on Indian (NSE) stocks. No heavyweight framework — the whole engine
is ~150 lines you can read in one sitting, and it's honest about the things that
usually make backtests lie (lookahead and costs).

It ships with four **non-textbook** strategies (no MA-crossover / RSI-oversold
here) and runs **fully offline** on a synthetic data generator, so you can try
everything before wiring up live data.

---

## Quick start

```bash
cd quant
pip install -r requirements.txt

# Runs offline on synthetic data — no network, no API keys:
python run_backtest.py --provider synthetic --universe small --strategy all

# Prove the engine is honest (no-lookahead + cost accounting):
python test_engine.py
```

Outputs land in `results/`: a PNG per strategy (equity curve on log scale +
drawdown panel), an `all_strategies.png` comparison, and `comparison.csv`.

### Live NSE data

Live prices come from Yahoo Finance via `yfinance`. On your own machine:

```bash
python run_backtest.py --provider yfinance --universe nifty50 \
    --strategy vol_regime_momentum --start 2019-01-01 --cost-bps 8
```

Every pull is cached to `data_cache/*.csv`, so reruns are instant and offline.
(NSE symbols use the `.NS` suffix, e.g. `RELIANCE.NS`; the index is `^NSEI`.)

> **Note:** this repo's cloud sandbox blocks outbound access to Yahoo/Stooq, so
> the strategies here were validated on synthetic data. `provider=yfinance`
> works out of the box the moment you run it on a machine with normal internet.

---

## The strategies

All four are "out-of-box" in the sense of being simple and rules-based, but
none is the usual starter-kit fare. Each lives in `quantkit/strategies.py`.

| Strategy | Idea | Style |
|---|---|---|
| **overnight_reversal** | Equity returns famously accrue *overnight*. We buy only names that **fell intraday** (`close < open`) and hold just over the close→open gap, betting intraday losers bounce while the market is shut. Flat all day → low beta. | Anomaly / low-exposure |
| **vol_regime_momentum** | Momentum, but gated by **regime**: only trade when realised vol is below its own medium-term median, and **vol-target** each position (`target_vol / realised_vol`) instead of using constant notional. | Trend + risk control |
| **index_residual_reversion** | Rolling-regress each name on the index to get a live beta, strip the market out (`resid = stock_ret − β·index_ret`), and **fade the residual's z-score** — a poor-man's pairs trade against the benchmark. | Stat-arb / market-relative |
| **turn_of_month** | Hold long only in the window around the month boundary (last day + first few), where a lopsided share of the index's long-run return has historically landed — **volume-gated** to skip listless windows. | Calendar / seasonal |

Add your own by writing a `(prices, **params) -> Signal` function and dropping it
into the `REGISTRY` at the bottom of `strategies.py`.

---

## How the engine stays honest

The core (`quantkit/engine.py`) is one accounting identity:

```
pnl_t = position_{t-1} · ret_t  −  turnover_{t-1} · cost
```

- **No lookahead.** A strategy produces a `position` series indexed by the day
  it *decides*; the engine shifts it one period before multiplying by the
  return. A signal computed from the close of day *t* can only ever be paid on
  the move into *t+1*. `test_engine.py` asserts this numerically.
- **Costs are real.** Turnover (`|Δposition|`) is charged `cost_bps` on the
  period the trade happens. The default 5 bps is a reasonable all-in figure
  (brokerage + STT + exchange + GST + slippage) for liquid NSE large caps; raise
  `--cost-bps` to stress it. High-churn strategies visibly bleed here — as they
  should.
- **Both accounting conventions supported.** Close-to-close strategies use
  `close.pct_change()`; the overnight strategy uses `open_t / close_{t-1} − 1`.
  Each strategy declares the return stream that matches the trade it makes.

Portfolio mode (`backtest_portfolio`) equal-combines per-name signals and caps
**gross exposure** at `--max-gross`, so leverage is bounded and the book simply
sits under-invested when few names fire.

---

## Metrics

`compute_metrics` reports CAGR, annualised vol, **Sharpe**, **Sortino**, max
drawdown, **Calmar**, hit rate, average exposure, average turnover, total return,
and cumulative cost drag. `metrics_frame` lays several strategies side by side.

---

## Layout

```
quant/
├── run_backtest.py          # CLI entry point
├── test_engine.py           # dependency-light sanity checks
├── requirements.txt
└── quantkit/
    ├── engine.py            # Signal + vectorized backtest + portfolio
    ├── strategies.py        # the four strategies + registry
    ├── data.py              # yfinance / synthetic / csv providers + caching
    ├── metrics.py           # performance stats
    ├── plots.py             # equity + drawdown PNGs
    ├── universe.py          # Nifty-50 ticker lists + benchmark
    └── run.py               # universe -> portfolio orchestration
```

---

## Honest caveats

- **Synthetic ≠ real edge.** The offline generator is geometric Brownian motion
  with a shared market factor. It has *no* overnight drift, *no* turn-of-month
  effect, and *random* residuals — so strategies (correctly) show no alpha on
  it and lose to costs. It validates *mechanics*, not profitability. Judge the
  strategies only on real data.
- **No survivorship-bias handling.** The Nifty-50 list is today's constituents;
  a rigorous study would use point-in-time membership.
- **Daily bars only**, long-biased cost model, no borrow cost on shorts, no
  position-level risk limits beyond gross cap. This is a clean starting point to
  extend, not a production trading system.
