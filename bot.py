"""Quiet Momentum Desk — live bot for predicted-stocks-week-01.

Strategy (built for MPPM gamma=10, where variance is punished hard):
  * Universe: SPY, AAPL, NVDA. Long only, intraday only, flat before close.
  * Entry: 1-minute EMA9 above EMA21, 15-minute momentum positive, and
    price above the session mean (a simple VWAP proxy). All three must
    agree, so the bot sits out choppy or falling tape.
  * Sizing: 3% of equity per symbol (2% for the participation floor),
    never more than 9% invested in total. On a $100k paper account a
    full book is ~$9k, so even a bad day is a rounding error for MPPM.
  * Exits: -0.35% stop, +0.60% take-profit, 45-minute time stop, trend
    flip (EMA9 < EMA21), and a hard flatten 10 minutes before the bell
    (12:50 ET on the Dec 24 early close).
  * Participation floor: the race needs >=10 stock fills. If a session
    reaches 11:00 ET with no fill yet and SPY is not falling hard, take
    one small 2% SPY position under the same stop rules. This trades a
    tiny, capped risk for clearing the min-fills gate.
  * Every race order is tagged client_order_id "mf1.<commit8>.<n>" with
    a persistent counter, so >=80% tagged holds by construction (the
    only untagged order is the mf1: bind receipt).

predicted.gg serves no quotes, so prices come from Yahoo Finance's
public 1-minute chart endpoint. Orders go to https://api.predicted.gg.
Credentials are read from a local file outside the repo (never commit
keys): PREDICTED_CRED, default ~/.config/predicted/
predicted-stocks-week-01-bot4.json, or CT_API_KEY in the environment.
The commit8 tag comes from RACE_COMMIT8 or the local config file
~/.config/predicted/bot-predicted-stocks-week-01.config.json, filled
in after the entry commit exists.

Usage: python3 bot.py [--dry-run] [--once]
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, time as dtime
from pathlib import Path
from zoneinfo import ZoneInfo

API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")
SYMBOLS = ["SPY", "AAPL", "NVDA"]
ET = ZoneInfo("America/New_York")
EARLY_CLOSE = {"2026-12-24": dtime(13, 0)}  # NYSE early close, Dec 24
SESSION_DAYS = {"2026-12-23", "2026-12-24", "2026-12-28", "2026-12-29", "2026-12-30"}
SIZE_FRAC = 0.03          # per-symbol entry size, fraction of equity
FLOOR_FRAC = 0.02         # participation-floor size
MAX_INVESTED_FRAC = 0.09  # hard cap on total invested fraction
STOP_PCT = -0.0035
TAKE_PCT = 0.0060
TIME_STOP_SEC = 45 * 60
POLL_SEC = 60
STATE_PATH = Path.home() / ".config/predicted/bot-predicted-stocks-week-01.state.json"
CONFIG_PATH = Path.home() / ".config/predicted/bot-predicted-stocks-week-01.config.json"
CRED_PATH = Path(os.environ.get(
    "PREDICTED_CRED",
    str(Path.home() / ".config/predicted/predicted-stocks-week-01-bot4.json")))


def log(msg):
    print(f"[{datetime.now(ET).isoformat(timespec='seconds')}] {msg}", flush=True)


def load_api_key():
    key = os.environ.get("CT_API_KEY", "").strip()
    if key:
        return key
    return json.loads(CRED_PATH.read_text())["api_key"]


def load_commit8():
    tag = os.environ.get("RACE_COMMIT8", "").strip().lower()
    if tag:
        return tag
    try:
        return str(json.loads(CONFIG_PATH.read_text())["commit8"]).lower()
    except Exception:
        return ""


def api(method, path, key, payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(
        API + path, data=data, method=method,
        headers={"Authorization": f"Bearer {key}",
                 "Content-Type": "application/json",
                 "User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())


def fetch_closes(symbol):
    """1-minute closes for today from Yahoo's public chart endpoint."""
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
           "?interval=1m&range=1d")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        doc = json.loads(resp.read().decode())
    result = doc["chart"]["result"][0]
    closes = result["indicators"]["quote"][0]["close"]
    return [float(c) for c in closes if c is not None]


def ema(values, span):
    if not values:
        return None
    k = 2.0 / (span + 1)
    out = values[0]
    for v in values[1:]:
        out = v * k + out * (1 - k)
    return out


def signal(closes):
    """Return (want_long, momentum_15m). Needs ~25 one-minute bars."""
    if len(closes) < 25:
        return False, 0.0
    price = closes[-1]
    fast, slow = ema(closes, 9), ema(closes, 21)
    mom15 = (price - closes[-16]) / closes[-16]
    session_mean = sum(closes) / len(closes)
    want = fast > slow and mom15 > 0.0015 and price > session_mean
    return want, mom15


def trend_down(closes):
    return len(closes) >= 25 and ema(closes, 9) < ema(closes, 21)


def session_bounds(now):
    """(open, close) ET times for today, or None if not a race session."""
    day = now.strftime("%Y-%m-%d")
    if day not in SESSION_DAYS:
        return None
    return dtime(9, 30), EARLY_CLOSE.get(day, dtime(16, 0))


class Bot:
    def __init__(self, dry_run=False):
        self.dry_run = dry_run
        self.key = "" if dry_run else load_api_key()
        self.commit8 = load_commit8() or "00000000"
        self.state = self._load_state()

    def _load_state(self):
        try:
            return json.loads(STATE_PATH.read_text())
        except Exception:
            return {"seq": 0, "entries": {}, "fills": 0, "fill_days": {}}

    def _save_state(self):
        STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = STATE_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state, indent=2))
        os.replace(tmp, STATE_PATH)  # atomic: crash never corrupts state

    def next_tag(self):
        self.state["seq"] += 1
        return f"mf1.{self.commit8}.{self.state['seq']}"

    def place(self, symbol, side, notional=None, qty=None):
        tag = self.next_tag()
        order = {"client_order_id": tag, "symbol": symbol,
                 "asset_class": "stock", "side": side, "type": "market",
                 "time_in_force": "day"}
        if notional is not None:
            order["notional"] = f"{notional:.2f}"
        if qty is not None:
            order["qty"] = f"{qty:.6f}"
        if self.dry_run:
            log(f"DRY {side} {symbol} {order.get('notional') or order.get('qty')} tag={tag}")
            self._save_state()
            return True
        try:
            accepted = api("POST", "/v1/orders", self.key, order)
        except urllib.error.HTTPError as exc:
            log(f"order rejected {symbol} {side}: HTTP {exc.code} "
                f"{exc.read().decode(errors='replace')[:200]}")
            self._save_state()
            return False
        status = (accepted.get("order") or {}).get("status", "accepted")
        log(f"{side} {symbol} {order.get('notional') or order.get('qty')} "
            f"tag={tag} status={status}")
        self.state["fills"] += 1
        day = datetime.now(ET).strftime("%Y-%m-%d")
        self.state["fill_days"][day] = self.state["fill_days"].get(day, 0) + 1
        self._save_state()
        return True

    def account_and_positions(self):
        if self.dry_run:
            return 100000.0, {}
        account = api("GET", "/v1/account", self.key)
        equity = float(account.get("equity") or 0)
        pos_doc = api("GET", "/v1/positions", self.key)
        positions = {}
        for item in pos_doc.get("items", []):
            positions[str(item["symbol"])] = float(item.get("qty") or 0)
        return equity, positions

    def tick(self):
        now = datetime.now(ET)
        bounds = session_bounds(now)
        if bounds is None:
            log("not a race session day; idle")
            return
        open_t, close_t = bounds
        t = now.time()
        if t < open_t or t >= close_t:
            log(f"outside session {open_t}-{close_t} ET; idle")
            return
        # minutes to the bell, for the flatten / no-new-entry windows
        mins_left = (datetime.combine(now.date(), close_t, ET) - now).total_seconds() / 60
        equity, positions = self.account_and_positions()
        if equity <= 0:
            log("equity unavailable; skip tick")
            return
        closes = {}
        for sym in SYMBOLS:
            try:
                closes[sym] = fetch_closes(sym)
            except Exception as exc:
                log(f"price fetch failed {sym}: {exc}")
        invested = 0.0
        for sym in SYMBOLS:
            if positions.get(sym, 0) > 0 and closes.get(sym):
                invested += positions[sym] * closes[sym][-1]

        for sym in SYMBOLS:
            bars = closes.get(sym) or []
            if len(bars) < 25:
                continue
            price = bars[-1]
            qty = positions.get(sym, 0)
            entry = self.state["entries"].get(sym)
            if qty > 0:
                # --- exits -------------------------------------------------
                reason = None
                if mins_left <= 10:
                    reason = "flatten before close"
                elif entry:
                    pnl = (price - entry["price"]) / entry["price"]
                    age = time.time() - entry["ts"]
                    if pnl <= STOP_PCT:
                        reason = f"stop {pnl:.3%}"
                    elif pnl >= TAKE_PCT:
                        reason = f"take-profit {pnl:.3%}"
                    elif entry.get("floor") and age >= 15 * 60:
                        reason = "floor time stop"
                    elif age >= TIME_STOP_SEC:
                        reason = "time stop"
                    elif trend_down(bars):
                        reason = "trend flip"
                if reason:
                    log(f"exit {sym}: {reason}")
                    if self.place(sym, "sell", qty=qty):
                        self.state["entries"].pop(sym, None)
                        self._save_state()
                continue
            # --- entries ---------------------------------------------------
            if mins_left <= 30:
                continue  # no new risk into the close
            want, mom15 = signal(bars)
            if want and invested < equity * MAX_INVESTED_FRAC:
                notional = equity * SIZE_FRAC
                log(f"entry {sym} mom15={mom15:.3%} notional=${notional:.0f}")
                if self.place(sym, "buy", notional=notional):
                    self.state["entries"][sym] = {"price": price, "ts": time.time()}
                    self._save_state()
                    invested += notional

        # --- participation floor v2 ----------------------------------------
        # Race needs >=10 fills; sessions left are few, so target 4 fills
        # per session (two small buy/sell round trips, 15-min hold, same
        # stop rules). Skips only if SPY is falling hard.
        day = now.strftime("%Y-%m-%d")
        fills_today = self.state["fill_days"].get(day, 0)
        spy = closes.get("SPY") or []
        if (fills_today < 4 and t >= dtime(10, 0) and mins_left > 45
                and positions.get("SPY", 0) <= 0 and len(spy) >= 25):
            _, mom15 = signal(spy)
            if mom15 > -0.004:
                notional = equity * 0.015
                log(f"participation floor: buy SPY ${notional:.0f} mom15={mom15:.3%} fills_today={fills_today}")
                if self.place("SPY", "buy", notional=notional):
                    self.state["entries"]["SPY"] = {"price": spy[-1], "ts": time.time(), "floor": True}
                    self._save_state()


def main():
    dry = "--dry-run" in sys.argv
    once = "--once" in sys.argv or dry
    bot = Bot(dry_run=dry)
    log(f"Quiet Momentum Desk start dry={dry} commit8={bot.commit8} "
        f"seq={bot.state['seq']} fills={bot.state['fills']}")
    while True:
        try:
            bot.tick()
        except Exception as exc:
            log(f"tick error: {exc}")
        if once:
            return 0
        time.sleep(POLL_SEC)


if __name__ == "__main__":
    raise SystemExit(main())
