"""
buying-selling-logic.py

A tiny, dependency-free module that converts OHLCV candle data into
buy/sell/none signals using a simple SMA-crossover algorithm.

NOTE on filename: you requested a hyphenated filename; Python module names
cannot contain hyphens, so the dashboard loads this file dynamically by
path (no change required for you to import it manually).

Functions
- apply_sma_crossover_signals(candles, short_window=5, long_window=20)

The function returns a new list of candle dicts where each dict has the
original keys plus: `sma_short`, `sma_long`, and `signal` ("buy"/"sell"/None).

This file intentionally uses only Python stdlib so it is easy to run on a
VPS without extra packages.
"""
from typing import List, Dict, Any, Optional


def simple_sma(values: List[float], window: int) -> List[Optional[float]]:
    """Compute a simple moving average (SMA) for the provided list.

    Returns a list of the same length where SMA is None until enough values
    are available to compute the windowed average.
    """
    if window <= 0:
        raise ValueError("window must be > 0")
    out: List[Optional[float]] = [None] * len(values)
    if len(values) < window:
        return out
    # rolling sum for efficiency
    roll = sum(values[0:window])
    out[window - 1] = roll / window
    for i in range(window, len(values)):
        roll += values[i] - values[i - window]
        out[i] = roll / window
    return out


def apply_sma_crossover_signals(candles: List[Dict[str, Any]], short_window: int = 5, long_window: int = 20) -> List[Dict[str, Any]]:
    """Annotate candles with SMA values and buy/sell signals using SMA crossover.

    Rules (simple educational example):
    - "buy" when short_sma crosses above long_sma (previous short <= previous long)
    - "sell" when short_sma crosses below long_sma (previous short >= previous long)
    - otherwise signal is None

    Returns a NEW list (does not mutate the input) where each candle dict has
    additional keys: `sma_short`, `sma_long`, `signal`.
    """
    if short_window <= 0 or long_window <= 0:
        raise ValueError("short_window and long_window must be > 0")
    if short_window >= long_window:
        # strategy requires short < long; raise to make the caller correct this
        raise ValueError("short_window should be smaller than long_window for SMA crossover")

    closes = [float(c["close"]) for c in candles]
    sma_short = simple_sma(closes, short_window)
    sma_long = simple_sma(closes, long_window)

    out: List[Dict[str, Any]] = []
    prev_short: Optional[float] = None
    prev_long: Optional[float] = None

    for i, c in enumerate(candles):
        s_short = sma_short[i]
        s_long = sma_long[i]
        signal: Optional[str] = None

        # detect cross only when both current and previous SMAs are available
        if i > 0 and s_short is not None and s_long is not None and prev_short is not None and prev_long is not None:
            # previous short <= previous long AND current short > current long => buy
            if prev_short <= prev_long and s_short > s_long:
                signal = "buy"
            # previous short >= previous long AND current short < current long => sell
            elif prev_short >= prev_long and s_short < s_long:
                signal = "sell"

        # build annotated candle
        new_c = dict(c)  # shallow copy
        new_c["sma_short"] = s_short
        new_c["sma_long"] = s_long
        new_c["signal"] = signal
        out.append(new_c)

        prev_short = s_short
        prev_long = s_long

    return out


# Lightweight test when run directly
if __name__ == "__main__":
    sample = [{"time": "t", "open": 1, "high": 1, "low": 1, "close": i, "volume": 1} for i in range(1, 31)]
    res = apply_sma_crossover_signals(sample, short_window=3, long_window=7)
    for r in res[-10:]:
        print(r["time"], r["close"], r["sma_short"], r["sma_long"], r["signal"])