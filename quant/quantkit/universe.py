"""NSE ticker universes and the benchmark symbol.

yfinance uses the ``.NS`` suffix for NSE cash-market symbols and ``^NSEI`` for
the Nifty 50 index.  These are plain lists — swap in your own watchlist freely.
"""

# Nifty 50 constituents (yfinance symbols). Trim or extend as you like.
NIFTY_50 = [
    "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "ICICIBANK.NS", "INFY.NS",
    "HINDUNILVR.NS", "ITC.NS", "SBIN.NS", "BHARTIARTL.NS", "KOTAKBANK.NS",
    "LT.NS", "AXISBANK.NS", "BAJFINANCE.NS", "ASIANPAINT.NS", "MARUTI.NS",
    "HCLTECH.NS", "SUNPHARMA.NS", "TITAN.NS", "ULTRACEMCO.NS", "WIPRO.NS",
    "NESTLEIND.NS", "ONGC.NS", "NTPC.NS", "POWERGRID.NS", "TATAMOTORS.NS",
    "TATASTEEL.NS", "JSWSTEEL.NS", "M&M.NS", "ADANIENT.NS", "ADANIPORTS.NS",
    "COALINDIA.NS", "GRASIM.NS", "HINDALCO.NS", "DRREDDY.NS", "CIPLA.NS",
    "BAJAJFINSV.NS", "BRITANNIA.NS", "EICHERMOT.NS", "HEROMOTOCO.NS", "DIVISLAB.NS",
    "TECHM.NS", "INDUSINDBK.NS", "APOLLOHOSP.NS", "BPCL.NS", "TATACONSUM.NS",
    "SBILIFE.NS", "HDFCLIFE.NS", "BAJAJ-AUTO.NS", "UPL.NS", "LTIM.NS",
]

# A small liquid subset — handy for quick runs / demos.
NIFTY_SMALL = [
    "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "ICICIBANK.NS", "INFY.NS",
    "ITC.NS", "SBIN.NS", "LT.NS", "MARUTI.NS", "TATASTEEL.NS",
]

BENCHMARK = "^NSEI"  # Nifty 50 index

UNIVERSES = {
    "nifty50": NIFTY_50,
    "small": NIFTY_SMALL,
}
