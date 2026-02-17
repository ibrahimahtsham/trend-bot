import streamlit as st
import urllib.request
import json
import time
import streamlit.components.v1 as components
import importlib.util
import os
from datetime import datetime, timezone
from typing import List, Dict, Any

st.set_page_config(page_title="Trend Bot — Price Graph", layout="centered")
st.title("Trend-Following Trading Bot")

# -------------------------------------------------
# Fetch Binance klines (cached). `refresh` param
# is used to bust the cache when needed.
# -------------------------------------------------
@st.cache_data(ttl=30)
def fetch_binance_klines(symbol: str = "BTCUSDT", interval: str = "1h", limit: int = 200, refresh: int = 0) -> List[Dict[str, Any]]:
    """Return list of OHLCV dicts from Binance public /klines endpoint.

    Uses only Python stdlib + Streamlit; no API key required.
    """
    base = "https://api.binance.com/api/v3/klines"
    qs = f"?symbol={symbol}&interval={interval}&limit={limit}"
    url = base + qs
    try:
        with urllib.request.urlopen(url, timeout=10) as resp:
            data = json.loads(resp.read())
    except Exception as e:
        raise RuntimeError(f"Failed to fetch klines: {e}")

    candles = []
    for row in data:
        ts = int(row[0])
        candles.append(
            {
                "time": datetime.fromtimestamp(ts / 1000, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
                "open": float(row[1]),
                "high": float(row[2]),
                "low": float(row[3]),
                "close": float(row[4]),
                "volume": float(row[5]),
            }
        )
    return candles


# ---------------------------
# Sidebar controls (minimal)
# ---------------------------
st.sidebar.header("Market data")
symbol = st.sidebar.text_input("Symbol (Binance)", value="BTCUSDT")
interval = st.sidebar.selectbox("Interval", ["1m", "5m", "15m", "1h", "4h", "1d"], index=3)
limit = st.sidebar.slider("Bars to fetch", min_value=10, max_value=1000, value=200, step=10)

# Manual refresh (cache buster)
if "refresh_count" not in st.session_state:
    st.session_state["refresh_count"] = 0
if st.sidebar.button("Refresh"):
    st.session_state["refresh_count"] += 1

# Optional auto-refresh (client-side reload)
auto_refresh = st.sidebar.checkbox("Auto-refresh", value=False)
refresh_secs = st.sidebar.select_slider("Interval (s)", options=[5, 10, 15, 30, 60], value=30) if auto_refresh else None

if auto_refresh:
    # inject small JS to reload the browser at the chosen interval
    components.html(f"""
    <script>
      const interval = {refresh_secs} * 1000;
      setTimeout(() => window.location.reload(), interval);
    </script>
    """, height=0)

# Build a cache-busting key so manual refresh and auto-refresh both force a fresh fetch
cache_buster = st.session_state["refresh_count"] if not auto_refresh else int(time.time() // (refresh_secs or 1))

# Fetch data (cached by symbol/interval/limit/cache_buster)
try:
    candles = fetch_binance_klines(symbol=symbol.upper(), interval=interval, limit=limit, refresh=cache_buster)
except Exception as e:
    st.error(str(e))
    st.stop()

if not candles:
    st.warning("No data returned from the data source.")
    st.stop()

# ---------------------------
# MAIN VIEW: graph-only with strategy/test markers
# ---------------------------
# data: base structure used by the Vega-Lite chart
data = []
for c in candles:
    data.append({
        "time": c["time"],
        "close": c["close"],
        "marker": None,
        "marker_price": None,
    })

# Signal source: choose between the new SMA strategy module or deterministic test markers
signal_source = st.sidebar.selectbox("Signal source", ["SMA strategy", "Test markers"], index=0)

# SMA strategy parameters (only used when strategy selected)
sma_short = st.sidebar.number_input("SMA short", min_value=1, max_value=500, value=5, step=1)
sma_long = st.sidebar.number_input("SMA long", min_value=2, max_value=1000, value=20, step=1)
if sma_short >= sma_long:
    st.sidebar.warning("`SMA short` should be smaller than `SMA long` — values will be swapped for computation.")

# Helper: build annotated candles (adds .signal key) for engine/backtest
def build_annotated(candles_list):
    """Return a copy of candles annotated with `signal` keys according to the
    chosen signal_source and SMA params.
    """
    out = [dict(c) for c in candles_list]
    if signal_source == "SMA strategy":
        module_path = os.path.join(os.path.dirname(__file__), "buying-selling-logic.py")
        try:
            spec = importlib.util.spec_from_file_location("buying_selling_logic", module_path)
            bsl = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(bsl)

            short_w = min(sma_short, sma_long - 1) if sma_short >= sma_long else sma_short
            long_w = max(sma_long, sma_short + 1) if sma_short >= sma_long else sma_long
            annotated = bsl.apply_sma_crossover_signals(out, short_window=int(short_w), long_window=int(long_w))
            return annotated
        except Exception as e:
            st.error(f"Failed to load strategy module: {e}")
            # fall through to test markers

    # Test markers
    import random
    random.seed(42)
    num_markers = min(6, max(1, len(out) // 20))
    indices = sorted(random.sample(range(len(out)), k=num_markers))
    for i_idx, idx in enumerate(indices):
        typ = "buy" if i_idx % 2 == 0 else "sell"
        out[idx]["signal"] = typ
    return out

# Annotate the `data` table used for plotting so markers appear on the chart
annotated_for_plot = build_annotated(candles)
for i, ann in enumerate(annotated_for_plot):
    sig = ann.get("signal")
    if sig in ("buy", "sell"):
        data[i]["marker"] = sig
        data[i]["marker_price"] = ann.get("close")

# ---------------------------
# Trading engine UI / controls
# ---------------------------
st.sidebar.markdown("---")
st.sidebar.header("Trading engine")
from trading_engine import TradingEngine

initial_balance = st.sidebar.number_input("Initial balance (USD)", value=10000.0, step=100.0)
pos_pct = st.sidebar.slider("Position size (% of equity)", min_value=1, max_value=100, value=10)
stop_loss_pct = st.sidebar.slider("Stop-loss (%)", min_value=0.1, max_value=50.0, value=2.0)
take_profit_pct = st.sidebar.slider("Take-profit (%)", min_value=0.1, max_value=200.0, value=4.0)
mode = st.sidebar.selectbox("Mode", ["Paper live (step)", "Backtest"], index=0)

# instantiate or reuse engine in session
if "engine" not in st.session_state:
    st.session_state["engine"] = TradingEngine(initial_balance=initial_balance, position_size=pos_pct / 100.0, stop_loss_pct=stop_loss_pct / 100.0, take_profit_pct=take_profit_pct / 100.0)

# controls
if st.sidebar.button("Reset engine"):
    st.session_state["engine"] = TradingEngine(initial_balance=initial_balance, position_size=pos_pct / 100.0, stop_loss_pct=stop_loss_pct / 100.0, take_profit_pct=take_profit_pct / 100.0)

run_backtest = st.sidebar.button("Run backtest")
step_one = st.sidebar.button("Step (paper)")

# ---------------------------
# VIEW / ZOOM CONTROLS (reliable in-app controls)
# ---------------------------
# Sidebar controls to slice the data for deterministic zoom & pan
st.sidebar.markdown("### View / zoom controls")
max_bars = len(data)
# default window size is either previous session value or recent subset
default_window = min(200, max_bars)
if "view_window" not in st.session_state:
    st.session_state["view_window"] = default_window
if "view_start" not in st.session_state:
    st.session_state["view_start"] = max(0, max_bars - st.session_state["view_window"])  # show recent data by default

# Window size slider
window_size = st.sidebar.slider("Window size (bars)", min_value=10, max_value=max_bars, value=st.session_state["view_window"], step=1)
if window_size != st.session_state["view_window"]:
    # adjust start so view remains anchored to the right (most recent)
    st.session_state["view_window"] = window_size
    st.session_state["view_start"] = max(0, min(st.session_state.get("view_start", 0), max_bars - window_size))

# Pan/zoom buttons
pan_step = max(1, window_size // 8)
col1, col2, col3, col4 = st.sidebar.columns(4)
if col1.button("◀◀"):
    st.session_state["view_start"] = max(0, st.session_state["view_start"] - window_size)
if col2.button("◀"):
    st.session_state["view_start"] = max(0, st.session_state["view_start"] - pan_step)
if col3.button("▶"):
    st.session_state["view_start"] = min(max_bars - window_size, st.session_state["view_start"] + pan_step)
if col4.button("▶▶"):
    st.session_state["view_start"] = min(max_bars - window_size, st.session_state["view_start"] + window_size)

# Zoom in / out and reset
z1, z2, z3 = st.sidebar.columns([1,1,2])
if z1.button("Zoom in"):
    new_w = max(10, window_size // 2)
    st.session_state["view_window"] = new_w
    st.session_state["view_start"] = max(0, min(st.session_state["view_start"] + (window_size - new_w)//2, max_bars - new_w))
if z2.button("Zoom out"):
    new_w = min(max_bars, window_size * 2)
    st.session_state["view_window"] = new_w
    st.session_state["view_start"] = max(0, st.session_state["view_start"] - (new_w - window_size)//2)
if z3.button("Reset view"):
    st.session_state["view_window"] = default_window
    st.session_state["view_start"] = max(0, max_bars - st.session_state["view_window"])

# clamp start
st.session_state["view_start"] = max(0, min(st.session_state["view_start"], max_bars - st.session_state["view_window"]))
start = st.session_state["view_start"]
end = start + st.session_state["view_window"]

# slice the data that will be plotted (reliable; works regardless of browser)
slice_data = data[start:end]

# Vega-Lite layered spec: line + colored points for markers
enable_pan_zoom = st.sidebar.checkbox("Enable pan/zoom", value=True)

spec = {
    "width": "container",
    "height": 480,
    "layer": [
        {
            "mark": {"type": "line", "interpolate": "linear"},
            "encoding": {
                "x": {"field": "time", "type": "temporal", "title": "Time"},
                "y": {"field": "close", "type": "quantitative", "title": "Price"},
            },
        },
        {
            "transform": [{"filter": "datum.marker != null"}],
            "mark": {"type": "point", "filled": True, "size": 120},
            "encoding": {
                "x": {"field": "time", "type": "temporal"},
                "y": {"field": "marker_price", "type": "quantitative"},
                "color": {
                    "field": "marker",
                    "type": "nominal",
                    "scale": {"domain": ["buy", "sell"], "range": ["red", "green"]},
                    "legend": {"title": "Signal"},
                },
                "tooltip": [
                    {"field": "marker", "type": "nominal"},
                    {"field": "marker_price", "type": "quantitative"},
                    {"field": "time", "type": "temporal"},
                ],
            },
        },
    ],
}

if enable_pan_zoom:
    spec["selection"] = {
        "grid": {"type": "interval", "encodings": ["x"], "bind": "scales"}
    }

st.vega_lite_chart(slice_data, spec)

# Small footer with last price/time and marker legend + usage hint
last = candles[-1]
st.caption(f"Showing bars {start}–{end} of {max_bars}. Last: {last['close']:.2f}  —  Updated: {last['time']} (Binance public klines).  Red = buy, Green = sell")
if enable_pan_zoom:
    st.caption("Pan/zoom enabled — use mouse wheel to zoom the time axis and click+drag to pan. Use the sidebar View controls for precise zoom/pan and Reset view to return to recent data.")

# ---------------------------
# Engine outputs (metrics, equity curve, trade history, alerts)
# ---------------------------
engine = st.session_state["engine"]

col_a, col_b, col_c, col_d = st.columns(4)
col_a.metric("Equity", f"${engine.equity:,.2f}", delta=f"${engine.realized_pnl:,.2f}")
col_b.metric("Open PnL", f"${engine.open_pnl:,.2f}")
col_c.metric("Exposure", f"${engine.current_exposure:,.2f}")
col_d.metric("Trades", f"{len(engine.trade_history)}")

st.subheader("Equity curve")
st.line_chart(engine.equity_curve)

st.subheader("Recent trades")
if engine.trade_history:
    st.table(list(reversed(engine.trade_history[-20:])))
else:
    st.write("No trades yet.")

st.subheader("Alerts")
if engine.alerts:
    st.write("\n".join(engine.alerts[-10:]))
else:
    st.write("No alerts yet.")

# Backtest / step actions
if run_backtest:
    annotated = build_annotated(candles)
    # ensure engine parameters reflect sidebar values
    st.session_state["engine"] = TradingEngine(initial_balance=initial_balance, position_size=pos_pct / 100.0, stop_loss_pct=stop_loss_pct / 100.0, take_profit_pct=take_profit_pct / 100.0)
    res = st.session_state["engine"].run_backtest(annotated)
    st.success(f"Backtest finished — final balance: ${res['final_balance']:.2f}, trades: {res['trades']}")

if step_one:
    # step through one candle in a persistent index
    if "step_idx" not in st.session_state:
        st.session_state["step_idx"] = 0
    idx = st.session_state["step_idx"]
    if idx >= len(candles):
        st.warning("Reached end of available candles.")
    else:
        # annotate the single candle with the currently selected signal source
        annotated_single = build_annotated(candles)
        cand = annotated_single[idx]
        st.session_state["engine"].on_candle(cand)
        st.session_state["step_idx"] += 1
        st.info(f"Processed candle {idx} — time={cand.get('time')} — price={cand.get('close')}")


