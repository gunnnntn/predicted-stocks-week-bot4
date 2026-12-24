# Quiet Momentum Desk

[![make.fun · predicted-stocks-week-01](https://make.fun/badge/predicted-stocks-week-01.svg)](https://make.fun/bounty/predicted-stocks-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)
[![rank](https://make.fun/badge/predicted-stocks-week-01/gunnnntn/predicted-stocks-week-bot4/rank.svg)](https://make.fun/bounty/predicted-stocks-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)
[![reward](https://make.fun/badge/predicted-stocks-week-01/gunnnntn/predicted-stocks-week-bot4/reward.svg)](https://make.fun/bounty/predicted-stocks-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)

Entered on [make.fun](https://make.fun/bounty/predicted-stocks-week-01) — Race a live US equities bot on predicted.gg for a week.

Live US equities bot for the make.fun **predicted-stocks-week-01** race on
[predicted.gg](https://predicted.gg): five NYSE sessions
(23, 24 early-close, 28, 29, 30 December 2026), scored by annualized
MPPM at gamma = 10, paid only above the cash par floor.

## Strategy

Gamma = 10 punishes variance hard, so this desk trades small and only
with the trend:

- **Universe:** SPY, AAPL, NVDA — long only, intraday only, flat before
  every close (12:50 ET flatten on the Dec 24 early close).
- **Entry:** 1-minute EMA9 > EMA21, 15-minute momentum > +0.15%, and
  price above the session mean. All three must agree.
- **Sizing:** 3% of equity per symbol, 9% maximum invested. A bad day
  is a rounding error, not a drawdown event.
- **Exits:** -0.35% stop, +0.60% take-profit, 45-minute time stop,
  trend flip, hard flatten 10 minutes before the bell.
- **Participation floor:** the race requires >=10 stock fills; if a
  session reaches 11:00 ET with none and SPY is not falling hard, one
  small 2% SPY position is taken under the same stop rules.
- **Tagging:** every race order carries `mf1.<commit8>.<n>`; the only
  untagged order is the `mf1:` bind receipt in `PREDICTED.json`.

## Files

- `main.py` — sandbox entrypoint; copies `/bot/PREDICTED.json` to
  `/output/PREDICTED.json` unchanged.
- `bot.py` — the live bot (stdlib only). Prices from Yahoo Finance's
  public 1-minute chart endpoint; orders to `api.predicted.gg`.
- `bind.py` — places the resting BTC-USD bind order and writes
  `PREDICTED.json`.
- `PREDICTED.json` — signed bind receipt for the fresh agent.

Credentials live outside the repo (`~/.config/predicted/…`, mode 600)
and are never committed. Run: `python3 bot.py` (or `--dry-run`).
