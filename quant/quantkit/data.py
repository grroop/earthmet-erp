"""Pluggable price-data layer.

Three providers, chosen with ``provider=``:

* ``yfinance``  — live daily OHLCV for NSE symbols (e.g. ``RELIANCE.NS``).  This
  is the real path you'll use on your own machine.  Requires network access to
  Yahoo Finance; ``pip install yfinance``.
* ``synthetic`` — a deterministic geometric-Brownian-motion generator with a
  shared market factor, so the whole kit runs (and self-tests) with **no network
  at all**.  Great for CI, demos, and locked-down environments.
* ``csv``       — read a previously cached/exported CSV from ``cache_dir``.

Every successful ``yfinance`` pull is written to ``cache_dir`` as CSV, so a
second run is instant and offline.  All providers return a frame indexed by a
``DatetimeIndex`` with columns ``Open, High, Low, Close, Volume`` (``Close`` is
split/dividend adjusted).
"""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pandas as pd

CACHE_DIR = Path(__file__).resolve().parent.parent / "data_cache"
_COLS = ["Open", "High", "Low", "Close", "Volume"]


def _cache_path(symbol: str, cache_dir: Path) -> Path:
    safe = symbol.replace("/", "_").replace("^", "_idx_")
    return cache_dir / f"{safe}.csv"


def _read_csv(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, index_col=0, parse_dates=True)
    return df[[c for c in _COLS if c in df.columns]]


def _load_yfinance(symbol: str, start: str, end: str | None) -> pd.DataFrame:
    try:
        import yfinance as yf
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise RuntimeError(
            "yfinance is not installed. Run `pip install yfinance`, or use "
            "provider='synthetic' to run offline."
        ) from exc

    df = yf.download(
        symbol, start=start, end=end, progress=False, auto_adjust=True
    )
    if df is None or len(df) == 0:
        raise RuntimeError(
            f"No data returned for {symbol!r}. Check the ticker "
            f"(NSE symbols look like 'RELIANCE.NS') and your network access."
        )
    # yfinance may return a MultiIndex column frame for a single ticker.
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df.rename(columns=str.title)
    return df[[c for c in _COLS if c in df.columns]].dropna(how="all")


def _synthetic_panel(
    symbols: list[str],
    start: str,
    end: str | None,
    seed: int = 7,
) -> dict[str, pd.DataFrame]:
    """Generate correlated synthetic OHLCV for a whole universe at once.

    A single latent *market factor* drives a common component of every name's
    daily return; each name adds idiosyncratic noise and its own drift/beta.
    This gives the cross-sectional strategies (index-residual reversion) real
    structure to trade against, deterministically.
    """
    rng = np.random.default_rng(seed)
    end = end or pd.Timestamp.today().strftime("%Y-%m-%d")
    dates = pd.bdate_range(start=start, end=end)
    n = len(dates)
    if n == 0:
        raise ValueError("empty date range for synthetic data")

    # Common market factor: mild upward drift, ~1% daily vol.
    market = rng.normal(0.0004, 0.010, n)

    panel: dict[str, pd.DataFrame] = {}
    for i, sym in enumerate(symbols):
        s = np.random.default_rng(seed + i + 1)
        beta = 0.6 + s.random() * 0.9          # exposure to the market factor
        drift = (s.random() - 0.45) * 0.0006     # small name-specific edge
        idio_vol = 0.008 + s.random() * 0.010
        idio = s.normal(0.0, idio_vol, n)
        rets = drift + beta * market + idio

        close = 100.0 * np.exp(np.cumsum(rets))
        # Build a plausible OHLC around the close path.
        prev_close = np.concatenate([[close[0]], close[:-1]])
        gap = s.normal(0.0, 0.004, n)            # overnight gap
        open_ = prev_close * (1.0 + gap)
        hi_lo = np.abs(s.normal(0.0, 0.006, n)) + 0.001
        high = np.maximum(open_, close) * (1.0 + hi_lo)
        low = np.minimum(open_, close) * (1.0 - hi_lo)
        vol = (s.integers(5_000, 50_000, n) * (1.0 + np.abs(rets) * 20)).astype(int)

        panel[sym] = pd.DataFrame(
            {"Open": open_, "High": high, "Low": low, "Close": close, "Volume": vol},
            index=dates,
        )
    return panel


def load(
    symbol: str,
    start: str = "2018-01-01",
    end: str | None = None,
    provider: str = "yfinance",
    cache_dir: Path | str = CACHE_DIR,
    use_cache: bool = True,
) -> pd.DataFrame:
    """Load daily OHLCV for a single symbol. See module docstring for providers."""
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = _cache_path(symbol, cache_dir)

    if provider == "csv":
        if not path.exists():
            raise FileNotFoundError(f"No cached CSV for {symbol!r} at {path}")
        return _read_csv(path)

    if provider == "synthetic":
        df = _synthetic_panel([symbol], start, end)[symbol]
        df.to_csv(path)
        return df

    if provider == "yfinance":
        if use_cache and path.exists():
            cached = _read_csv(path)
            if len(cached) and str(cached.index.min().date()) <= start:
                return cached
        df = _load_yfinance(symbol, start, end)
        df.to_csv(path)
        return df

    raise ValueError(f"unknown provider {provider!r}")


def load_universe(
    symbols: list[str],
    start: str = "2018-01-01",
    end: str | None = None,
    provider: str = "yfinance",
    cache_dir: Path | str = CACHE_DIR,
    use_cache: bool = True,
    seed: int = 7,
) -> dict[str, pd.DataFrame]:
    """Load many symbols. Synthetic mode builds a *correlated* panel in one shot."""
    if provider == "synthetic":
        cache_dir = Path(cache_dir)
        cache_dir.mkdir(parents=True, exist_ok=True)
        panel = _synthetic_panel(symbols, start, end, seed=seed)
        for sym, df in panel.items():
            df.to_csv(_cache_path(sym, cache_dir))
        return panel

    out: dict[str, pd.DataFrame] = {}
    for sym in symbols:
        try:
            out[sym] = load(sym, start, end, provider, cache_dir, use_cache)
        except Exception as exc:  # noqa: BLE001 - skip a bad symbol, keep going
            print(f"  ! skipping {sym}: {exc}")
    if not out:
        raise RuntimeError("no symbols loaded successfully")
    return out
