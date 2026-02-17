"""
trading_engine.py

A minimal, dependency-free trading engine (paper trader) designed to be
clear and easy to extend. Features:
- SMA-strategy integration (consumes candles annotated with `signal`)
- Position sizing (fraction of equity)
- Stop-loss and take-profit management
- Single active position at a time (simple model)
- Tracks balance, equity curve, open/realized PnL, trade history, alerts

This engine is intentionally synchronous and deterministic so it can be
used for backtests and simple live/paper simulations inside Streamlit.
"""
from typing import List, Dict, Any, Optional


class TradingEngine:
    def __init__(
        self,
        initial_balance: float = 10000.0,
        position_size: float = 0.1,
        stop_loss_pct: float = 0.02,
        take_profit_pct: float = 0.04,
    ) -> None:
        self.initial_balance = float(initial_balance)
        self.balance = float(initial_balance)  # cash + realized pnl
        self.position_size = float(position_size)  # fraction of equity to allocate per trade
        self.stop_loss_pct = float(stop_loss_pct)
        self.take_profit_pct = float(take_profit_pct)

        # runtime state
        self.position: Optional[Dict[str, Any]] = None
        self.trade_history: List[Dict[str, Any]] = []
        self.alerts: List[str] = []
        self.equity_curve: List[float] = [self.balance]

    # ---- utility properties ----
    @property
    def realized_pnl(self) -> float:
        return self.balance - self.initial_balance

    @property
    def open_pnl(self) -> float:
        if not self.position:
            return 0.0
        side = self.position["side"]
        entry = self.position["entry_price"]
        qty = self.position["qty"]
        mark = self.position.get("mark_price", entry)
        if side == "long":
            return (mark - entry) * qty
        else:
            return (entry - mark) * qty

    @property
    def equity(self) -> float:
        return self.balance + self.open_pnl

    @property
    def current_exposure(self) -> float:
        if not self.position:
            return 0.0
        return abs(self.position.get("qty", 0) * self.position.get("entry_price", 0))

    # ---- core methods ----
    def reset(self) -> None:
        self.balance = float(self.initial_balance)
        self.position = None
        self.trade_history = []
        self.alerts = []
        self.equity_curve = [self.balance]

    def _enter_position(self, side: str, price: float, timestamp: str) -> None:
        # determine size in base units from fraction of equity
        allocation = self.equity * self.position_size
        qty = allocation / price if price > 0 else 0.0
        self.position = {
            "side": side,
            "entry_price": float(price),
            "qty": float(qty),
            "entry_time": timestamp,
            # stop/tp prices (computed from entry)
            "stop_price": float(price) * (1 - self.stop_loss_pct) if side == "long" else float(price) * (1 + self.stop_loss_pct),
            "tp_price": float(price) * (1 + self.take_profit_pct) if side == "long" else float(price) * (1 - self.take_profit_pct),
            "mark_price": float(price),
        }
        self.alerts.append(f"ENTER {side.upper()} @ {price:.4f} (qty={qty:.6f}) at {timestamp}")

    def _exit_position(self, price: float, timestamp: str, reason: str = "exit") -> None:
        if not self.position:
            return
        side = self.position["side"]
        entry = self.position["entry_price"]
        qty = self.position["qty"]
        if side == "long":
            pnl = (price - entry) * qty
        else:
            pnl = (entry - price) * qty
        # realize pnl
        self.balance += pnl
        trade = {
            "entry_time": self.position.get("entry_time"),
            "exit_time": timestamp,
            "side": side,
            "entry_price": entry,
            "exit_price": price,
            "qty": qty,
            "pnl": pnl,
            "reason": reason,
        }
        self.trade_history.append(trade)
        self.alerts.append(f"EXIT {side.upper()} @ {price:.4f} (pnl={pnl:.2f}) reason={reason} at {timestamp}")
        self.position = None

    def _update_mark(self, price: float) -> None:
        if self.position:
            self.position["mark_price"] = float(price)

    def run_backtest(self, annotated_candles: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Run a simple backtest over candles that may contain `signal` keys.

        The function iterates through annotated_candles and executes entries/exits
        based on the `signal` value plus stop-loss / take-profit intrabar checks.

        Returns a small summary dict; detailed results live on the instance.
        """
        self.reset()
        for c in annotated_candles:
            time = c.get("time")
            price = float(c.get("close"))
            high = float(c.get("high", price))
            low = float(c.get("low", price))

            # check open position for SL/TP (intrabar)
            if self.position:
                side = self.position["side"]
                # long: stop if low <= stop_price, take-profit if high >= tp_price
                if side == "long":
                    if low <= self.position["stop_price"]:
                        self._exit_position(self.position["stop_price"], time, reason="stop_loss")
                    elif high >= self.position["tp_price"]:
                        self._exit_position(self.position["tp_price"], time, reason="take_profit")
                else:  # short
                    if high >= self.position["stop_price"]:
                        self._exit_position(self.position["stop_price"], time, reason="stop_loss")
                    elif low <= self.position["tp_price"]:
                        self._exit_position(self.position["tp_price"], time, reason="take_profit")

            # if no position, respond to entry signals
            sig = c.get("signal")
            if not self.position and sig in ("buy", "sell"):
                side = "long" if sig == "buy" else "short"
                self._enter_position(side, price, time)

            # update mark price and equity curve
            self._update_mark(price)
            self.equity_curve.append(self.equity)

        return {
            "final_balance": self.balance,
            "realized_pnl": self.realized_pnl,
            "trades": len(self.trade_history),
        }

    def on_candle(self, candle: Dict[str, Any]) -> None:
        """Process a single candle (use for live/paper stepping).

        Candle may optionally include `signal` key.
        """
        time = candle.get("time")
        price = float(candle.get("close"))
        high = float(candle.get("high", price))
        low = float(candle.get("low", price))

        # first check stops/take-profits
        if self.position:
            side = self.position["side"]
            if side == "long":
                if low <= self.position["stop_price"]:
                    self._exit_position(self.position["stop_price"], time, reason="stop_loss")
                elif high >= self.position["tp_price"]:
                    self._exit_position(self.position["tp_price"], time, reason="take_profit")
            else:
                if high >= self.position["stop_price"]:
                    self._exit_position(self.position["stop_price"], time, reason="stop_loss")
                elif low <= self.position["tp_price"]:
                    self._exit_position(self.position["tp_price"], time, reason="take_profit")

        # then handle signal
        sig = candle.get("signal")
        if not self.position and sig in ("buy", "sell"):
            side = "long" if sig == "buy" else "short"
            self._enter_position(side, price, time)
        elif self.position and sig in ("buy", "sell"):
            # if opposite signal, flip position
            side = "long" if sig == "buy" else "short"
            if side != self.position["side"]:
                # close existing at current price, then enter new
                self._exit_position(price, time, reason="signal_flip")
                self._enter_position(side, price, time)

        # update marks and equity curve
        self._update_mark(price)
        self.equity_curve.append(self.equity)


# End of file
