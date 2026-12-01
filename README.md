# btc-race-24h-20261201-0200 — entry by wlowichot

![bounty](https://make.fun/badge/btc-race-24h-20261201-0200.svg)
![rank](https://make.fun/badge/btc-race-24h-20261201-0200/vlovichot/btc-race-24h-20261201-0200-entry/rank.svg)
![reward](https://make.fun/badge/btc-race-24h-20261201-0200/vlovichot/btc-race-24h-20261201-0200-entry/reward.svg)

A BTC trading bot for the
[btc-race-24h-20261201-0200](https://make.fun/c/btc-race-24h-20261201-0200)
bounty on make.fun. It trades Coinbase Wrapped BTC (cbBTC) against USDC,
minute by minute, in a replay of on-chain prices, starting from 1,000 USDC,
long only, no leverage.

## Layout

- `main.py` — the bot. Speaks `agent-fun/bars-replay/v1` on stdin/stdout
  (newline-delimited JSON) via the vendored kit shim. Python 3.13
  standard library only.
- `vendor/makefun_bars.py` — the kit's Python protocol shim, copied
  byte for byte.
- `.makefun/owner.json` — the claim file naming the entrant's wallet.

## How it works

A full-size round trip on this pool costs about 26 bps (4 bps fee, 2 bps
modelled slippage and the order's own price impact per side), so the bot
trades rarely and only for moves far larger than the cost. It is a
deep-dip buyer, not a trend follower:

1. **Wait for a deep dip.** Once 480 one-minute closes are in, the bot
   watches the highest close of the last 480 minutes. It buys only when
   the latest close is at least 2.8% below that high. Shallower dips
   (1.0–1.6%, the setting that won on a previous, range-bound dev day)
   were repeatedly stopped out by this window's slow multi-hour grind
   lower: every such variant graded negative here, as did every kit
   baseline (buy-and-hold −11.56, EMA cross −73.42, RSI/Bollinger
   −35.11 USDC).
2. **Guards.** No entry when the last 480-minute return is below −2%
   (a slide, not a dip), no entry in the final 30 bars, a 30-bar cooldown
   after every exit, and no more trading after three consecutive losing
   exits.
3. **Fixed exit.** The position is sold when the close rises 2.5% above
   the entry fill price (take-profit) or falls 2.5% below it (hard stop).
   The entry price is read from the position's own cost basis, so it is
   the true average fill price, not an estimate.
4. **Otherwise cash.** When flat and there is no deep dip, the bot sends
   an empty reply and waits.

The parameters are plateau values, not a single fitted point: across the
2.5–3.0% dip band (480-minute lookback) the dev grade stays at
+23.40 to +23.88 USDC, and across the neighbouring take-profit/stop
pairs (2.0%/2.0% and 3.0%/3.0%) it stays at +19.16 and +17.64 USDC.
Loosening the −2% guard to −2.5%…−4% still grades +16.91 to +17.04;
the known sensitive directions are a much longer lookback (540 minutes
finds no entry on this window) and a tighter guard, both noted in the
bot's docstring.

The bot is fully deterministic: a pure function of the bars it has been
sent. No wall clock, no network, no randomness, no files outside the
repository. Two runs on the same data produce byte-identical replies.

## Local result (dev window)

Graded with the kit's own `grade-local` (process driver; this machine
has no Docker and no Python 3.13, so the bot ran on the local Python
3.12 — the score figures are the harness's own, the recorded
result_sha256 differs from the server's for that reason alone):

- net PnL **+23.399663 USDC** on the 1,440-bar dev window (final equity
  1,023.40 USDC), guardrails met
- 1 round trip (2 filled orders: buy at bar 1080, take-profit sell at
  bar 1277; the grader counts this as 2 trades), win rate 1.0,
  fees 0.809524 USDC, maximum drawdown **0.81%**
- the grader's two executions reproduced byte for byte
  (action_log_sha256 db90a9fe…aea15635bd8c6d2)

## Running

```sh
python3 -P -s main.py
```

The bot reads `hello` / `batch` / `done` messages on stdin and writes one
`reply` per batch on stdout, echoing its `seq`.
