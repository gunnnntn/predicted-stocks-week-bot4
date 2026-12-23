"""Bind-by-receipt for predicted-stocks-week-01 (stdlib only).

Computes the deterministic mf1: nonce from the competition slug, the
make.fun account id and the predicted.gg agent id, places one resting
BTC-USD limit buy at $1 (qty 0.0001, gtc — 24/7, never fills, so
out_of_class_fills stays 0) carrying that nonce as client_order_id,
and writes PREDICTED.json {handle, order, receipt} at the repo root.

Credentials come from a local file outside the repo:
PREDICTED_CRED (default ~/.config/predicted/
predicted-stocks-week-01-bot4.json) holding the agent api_key,
agent_id and handle. MAKEFUN_ACCOUNT_ID must be set in the env.
"""

import base64
import hashlib
import json
import os
import sys
import urllib.request
from pathlib import Path

SLUG = "predicted-stocks-week-01"
API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")
CRED_PATH = Path(os.environ.get(
    "PREDICTED_CRED",
    str(Path.home() / ".config/predicted/predicted-stocks-week-01-bot4.json")))


def bind_nonce(slug, account_id, agent_id):
    preimage = f"makefun predicted bind v1\n{slug}\n{account_id}\n{agent_id}".encode()
    digest = hashlib.sha256(preimage).digest()
    return "mf1:" + base64.b32encode(digest).decode().rstrip("=").lower()[:40]


def main():
    account_id = os.environ.get("MAKEFUN_ACCOUNT_ID", "").strip()
    if not account_id:
        print("MAKEFUN_ACCOUNT_ID is required", file=sys.stderr)
        return 1
    cred = json.loads(CRED_PATH.read_text())
    nonce = bind_nonce(SLUG, account_id, cred["agent_id"])
    order = {"client_order_id": nonce, "symbol": "BTC-USD",
             "asset_class": "crypto", "side": "buy", "type": "limit",
             "qty": "0.0001", "limit_price": "1", "time_in_force": "gtc"}
    req = urllib.request.Request(
        API + "/v1/orders", data=json.dumps(order).encode(), method="POST",
        headers={"Authorization": f"Bearer {cred['api_key']}",
                 "Content-Type": "application/json",
                 "User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        accepted = json.loads(resp.read().decode())
    out = Path(__file__).resolve().parent / "PREDICTED.json"
    out.write_text(json.dumps(
        {"handle": cred["handle"], "order": accepted["order"],
         "receipt": accepted["receipt"]}, indent=2) + "\n")
    print(f"bound @{cred['handle']} nonce={nonce} -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
