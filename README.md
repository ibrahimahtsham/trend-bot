# Trend Bot — Streamlit trend-following demo

A compact, client-ready prototype: a Python paper-trading engine plus a lightweight Streamlit dashboard that demonstrates trend-following signals, position sizing, and risk controls.

- Paper-only by default (no live orders).
- Minimal dependencies (Streamlit only for the UI).

---

## Quickstart (Windows)

1. Open PowerShell in the project folder (`C:\Users\siamax\Desktop\trend-bot`).
2. Run:

   ```powershell
   .\run.bat
   ```

3. Open your browser at http://localhost:8501 and use the sidebar to select symbol/strategy and run the backtest or step through candles.

---

## What you get (high level)

- Streamlit dashboard with real-time metrics: `Equity`, `Open PnL`, `Exposure`, `Equity curve`, trade history, and alerts.
- SMA crossover demo strategy (`buying-selling-logic.py`) with configurable `SMA short` / `SMA long`.
- Pure‑Python paper trading engine (`trading_engine.py`) supporting position sizing, stop‑loss and take‑profit, backtest and step modes.
- Sample config (`config_sample.json`) and a `Dockerfile` for container deployment.

---

## How to use (recommended flow)

1. Launch the app with `run.bat`.
2. In the sidebar choose `Signal source` (SMA strategy or Test markers).
3. Set `SMA short` / `SMA long`, `Initial balance`, `Position size`, `Stop-loss` and `Take-profit`.
4. Click **Run backtest** to evaluate historical performance or **Step (paper)** to simulate live candle-by-candle.

Notes: the engine is a paper simulator — it updates in-memory state only.

---

## Key files

- `main.py` — Streamlit UI and wiring
- `buying-selling-logic.py` — SMA crossover signal generator
- `trading_engine.py` — paper trading engine (position sizing, SL/TP, equity curve)
- `config_sample.json` — template for API keys / sizing / alerts
- `run.bat` — Windows startup script
- `Dockerfile` — container image for deployment

---

## Next options (available on request)

- CCXT live-execution adapter (Binance recommended)
- Alert delivery (Telegram / email / SMS)
- Additional indicators, performance reports, or CSV export

---

If you want this packaged for production (VPS deployment, Docker image and a CCXT adapter for Binance), tell me which integration to prioritize and I will prepare it.
