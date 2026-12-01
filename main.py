"""BTC 24h race bot: deep-dip buying with fixed take-profit and hard stop.

Own design. The replay charges about 26 bps per full-size round trip
(4 bps fee + 2 bps slippage + pool price impact each way), so the bot
trades rarely and only for moves far larger than the cost: it buys only
after the price has fallen far below its 8-hour high, sells at a fixed
take-profit or a fixed hard stop, and otherwise stays in cash.

Why deep dips: on this dev window the shallower 1.0-1.6% dip entries of a
plain range strategy were repeatedly stopped out by a slow multi-hour
grind lower (every such variant graded negative, as did every kit
baseline), while entries at 2.5-3.0% below the 480-minute high sit on a
broad plateau (+23.4 to +23.9 USDC across that whole dip band, and
+17.6 to +23.4 across the neighbouring take-profit / stop pairs).
The chosen parameters sit inside that plateau, not on a single fitted
point. Guards space re-entries out, stop the bot after consecutive
losing trades, and keep it out of a slide (no entry when the last
480-minute return is below -2%; loosening that guard to -2.5%..-4%
still grades +16.9 to +17.0, tightening it past the entry region's
own 480-minute return would block the entry altogether).

Deterministic: a pure function of the bars seen; no clock, no network, no
randomness. All arithmetic on integer bar prices; floats only for ratios.

Protocol: agent-fun/bars-replay/v1, via the vendored kit shim (stdlib only).
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"

# --- strategy parameters (plateau values, see the docstring) ---
LOOKBACK = 480        # minutes: the high the dip is measured against
DIP = 0.028           # buy when the close is 2.8% below the 480-min high
TAKE_PROFIT = 0.025   # sell 2.5% above the entry fill price
HARD_STOP = 0.025     # sell 2.5% below the entry fill price
MIN_BARS = 240        # seq floor for entries; the full 480-close lookback
                      # is enforced separately by the n <= LOOKBACK check
LAST_ENTRY_SEQ = 1409  # do not open a new position in the final 30 bars
COOLDOWN = 30         # bars to wait after an exit before re-entering
GUARD_RET = -0.02     # no entry when the last 480-min return is below -2%
MAX_LOSS_STREAK = 3   # stop trading after this many consecutive losing exits
MAX_SLIP_BPS = 50     # cap on fill move vs latest close


class DipBot:
    def __init__(self):
        self.closes = []
        self.entry_px = None   # entry fill price, integer at price_scale 5
        self.cooldown_until = -1
        self.loss_streak = 0
        self.last_exit_win = None

    def _entry_price(self, state):
        """Average fill price of the held position, from its cost basis."""
        holding = state.positions.get(SYMBOL)
        if holding is None or holding.qty == 0:
            return None
        # value(qty, p) = qty * p * 10^6 / 10^13 ; cost = value at fill price
        # -> p = cost * 10^7 / qty  (integer, truncated)
        return holding.cost * 10**7 // holding.qty

    def on_batch(self, state, batch):
        bar = None
        for b in batch["bars"]:
            if b["symbol"] == SYMBOL:
                bar = b
                break
        if bar is None or state.warming_up:
            return []
        close = int(bar["c"])
        self.closes.append(close)

        holding = state.positions.get(SYMBOL)
        qty = holding.qty if holding is not None else 0

        if qty > 0:
            entry = self.entry_px
            if entry is None:
                entry = self._entry_price(state)
                self.entry_px = entry
            if entry is not None:
                if close > entry * (1.0 + TAKE_PROFIT):
                    self.last_exit_win = True
                    self.loss_streak = 0
                    self.entry_px = None
                    self.cooldown_until = state.seq + COOLDOWN
                    return [{"side": "sell", "symbol": SYMBOL, "qty": qty,
                             "max_slippage_bps": MAX_SLIP_BPS}]
                if close < entry * (1.0 - HARD_STOP):
                    self.last_exit_win = False
                    self.loss_streak += 1
                    self.entry_px = None
                    self.cooldown_until = state.seq + COOLDOWN
                    return [{"side": "sell", "symbol": SYMBOL, "qty": qty,
                             "max_slippage_bps": MAX_SLIP_BPS}]
            return []

        # flat: look for a deep-dip entry
        if state.seq < MIN_BARS or state.seq > LAST_ENTRY_SEQ:
            return []
        if state.seq <= self.cooldown_until:
            return []
        if self.loss_streak >= MAX_LOSS_STREAK:
            return []
        n = len(self.closes)
        if n <= LOOKBACK:
            return []
        high = max(self.closes[-LOOKBACK:])
        if close >= high * (1.0 - DIP):
            return []
        if close / self.closes[-LOOKBACK - 1] - 1.0 < GUARD_RET:
            return []
        cash = state.cash
        if cash < 1_000_000:  # below the 1 USDC minimum notional
            return []
        return [{"side": "buy", "symbol": SYMBOL, "notional_quote_units": cash,
                 "max_slippage_bps": MAX_SLIP_BPS}]


def on_batch(state, batch):
    return BOT.on_batch(state, batch)


BOT = DipBot()
makefun_bars.run(on_batch)
