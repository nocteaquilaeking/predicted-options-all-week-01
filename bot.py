"""Archipelago Options Calm: live bot for predicted-options-all-week-01.

MPPM at gamma=10 over five NYSE sessions punishes variance far more than
it rewards return, and one liquidation floors the entry. Long options
bleed theta every day, so this bot instead sells small, far out-of-the
-money strangles (one short call plus one short put, about 4% away from
spot) on three liquid underlyings, SPY, QQQ and AAPL, one contract a leg.
Premium collected is the steady part; size is the risk control. Six legs
of one contract keep delta exposure a small fraction of the $100k paper
equity, the January 15 expiry sits after the race deadline so no leg settles mid-race,
and a loss guard buys every leg back if the book loses 1.5% of equity.
MODE=flatten closes the book before the deadline reading.

At least one US listed option fill also puts the signed window on the
NYSE trading-day grid this race is annualised for, which Deribit-only
fills would miss. Orders are single-leg market orders, asset_class
"option", each tagged mf1.<commit8>.<n> with the counter in a private
state file outside this repository. A failed position read sends no
orders at all (fail closed). Spot prices come from Yahoo public chart
CSV; strikes round outward to standard listed steps.

Environment (never commit a key):
  CT_API_KEY    predicted.gg agent key
  RACE_COMMIT8  first 8 hex chars of the submitted commit
  STATE_FILE    private JSON state path (counter, peak equity); mode 600
  MODE          "rebalance" (default) or "flatten"
  DRY_RUN       "1" prints the plan and sends no orders
"""

from __future__ import annotations

import http.client
import json
import math
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")
UA = "archipelago-options-calm/1.0"

UNDERLYINGS = ("SPY", "QQQ", "AAPL")
OTM_FRACTION = 0.04          # strikes about 4% away from spot
LOSS_GUARD_FRACTION = 0.015  # buy back everything past -1.5% of equity
DRAWDOWN_FLATTEN = 0.03


def http_json(url, payload=None, key=None, timeout=30):
    data = None if payload is None else json.dumps(payload).encode()
    headers = {"Accept": "application/json", "User-Agent": UA}
    if data is not None:
        headers["Content-Type"] = "application/json"
    if key:
        headers["Authorization"] = f"Bearer {key}"
    req = urllib.request.Request(url, data=data, headers=headers)
    last = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode())
        except (urllib.error.URLError, TimeoutError, ConnectionError,
                http.client.IncompleteRead) as exc:
            last = exc
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"{url} failed: {last}")


def spot_price(symbol):
    """Latest regular-market price from Yahoo's public chart endpoint."""
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=5d&interval=1d"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        doc = json.loads(resp.read().decode())
    price = float(doc["chart"]["result"][0]["meta"]["regularMarketPrice"])
    if price <= 0:
        raise RuntimeError(f"bad spot for {symbol}: {price}")
    return price


EXPIRY = date(2027, 1, 15)  # Friday after the deadline, standard monthly
STRIKE_STEP = {"SPY": 5.0, "QQQ": 5.0, "AAPL": 2.5}


def occ_symbol(underlying, expiry, kind, strike):
    return f"{underlying}{expiry:%y%m%d}{kind}{int(round(strike * 1000)):08d}"


def choose_legs(underlying, spot):
    """OCC symbols for a call above spot*(1+OTM), put below spot*(1-OTM).

    Strikes round outward to the standard listed step, so both legs stay
    at least OTM_FRACTION away from spot. The venue refuses an unlisted
    symbol, which costs no fill.
    """
    step = STRIKE_STEP[underlying]
    call_strike = math.ceil(spot * (1 + OTM_FRACTION) / step) * step
    put_strike = math.floor(spot * (1 - OTM_FRACTION) / step) * step
    return (
        occ_symbol(underlying, EXPIRY, "C", call_strike),
        occ_symbol(underlying, EXPIRY, "P", put_strike),
    )


def load_state(path):
    if path and Path(path).exists():
        return json.loads(Path(path).read_text())
    return {"counter": int(time.time()), "peak_equity": 0.0}


def save_state(path, state):
    if not path:
        return
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2))
    os.chmod(tmp, 0o600)
    tmp.replace(p)
    os.chmod(p, 0o600)


class Venue:
    def __init__(self, key, commit8, state, state_path, dry_run=False):
        self.key = key
        self.commit8 = commit8
        self.state = state
        self.state_path = state_path
        self.dry_run = dry_run

    def account(self):
        return http_json(f"{API}/v1/account", key=self.key)

    def positions(self):
        doc = http_json(f"{API}/v1/positions", key=self.key)
        return {item["symbol"]: item for item in doc.get("items", [])}

    def order(self, symbol, side, qty):
        self.state["counter"] += 1
        save_state(self.state_path, self.state)
        body = {
            "client_order_id": f"mf1.{self.commit8}.{self.state['counter']}",
            "symbol": symbol,
            "asset_class": "option",
            "side": side,
            "type": "market",
            "time_in_force": "gtc",
            "qty": str(int(qty)),
        }
        if self.dry_run:
            print(json.dumps({"dry_run_order": body}))
            return {"status": "dry_run"}
        accepted = http_json(f"{API}/v1/orders", body, key=self.key)
        order = accepted.get("order", {})
        print(json.dumps({
            "order": body["client_order_id"], "symbol": symbol, "side": side,
            "qty": body["qty"], "status": order.get("status"),
            "filled_qty": order.get("filled_qty"),
        }))
        return order


def position_qty(item):
    return float(item.get("qty") or item.get("quantity") or 0.0)


def book_pnl(positions):
    total = 0.0
    for item in positions.values():
        for field in ("unrealized_pnl", "unrealised_pnl", "pnl"):
            if item.get(field) is not None:
                total += float(item[field])
                break
    return total


def close_book(venue, positions):
    sent = 0
    for symbol, item in sorted(positions.items()):
        qty = position_qty(item)
        if qty == 0:
            continue
        venue.order(symbol, "sell" if qty > 0 else "buy", abs(qty))
        sent += 1
        time.sleep(1)
    print(json.dumps({"close_orders": sent}))
    return sent


def main() -> int:
    key = os.environ.get("CT_API_KEY", "").strip()
    commit8 = os.environ.get("RACE_COMMIT8", "").strip()
    state_path = os.environ.get("STATE_FILE", "").strip() or None
    mode = os.environ.get("MODE", "rebalance").strip().lower()
    dry_run = os.environ.get("DRY_RUN", "") == "1"
    if not key or len(commit8) != 8:
        print("CT_API_KEY and 8-char RACE_COMMIT8 are required", file=sys.stderr)
        return 2
    state = load_state(state_path)
    venue = Venue(key, commit8, state, state_path, dry_run=dry_run)

    account = venue.account()
    equity = float(account["equity"])
    # Fail closed: a failed position read raises before any order is sent.
    positions = venue.positions()
    state["peak_equity"] = max(float(state.get("peak_equity") or 0.0), equity)
    save_state(state_path, state)
    pnl = book_pnl(positions)
    print(json.dumps({"equity": equity, "mode": mode, "book_pnl": pnl,
                      "open_positions": sorted(positions)}))

    if mode == "flatten":
        close_book(venue, positions)
        return 0
    if pnl < -LOSS_GUARD_FRACTION * equity:
        print(json.dumps({"guard": "loss_guard_close_book"}))
        close_book(venue, positions)
        return 0
    if state["peak_equity"] > 0 and equity < state["peak_equity"] * (1 - DRAWDOWN_FLATTEN):
        print(json.dumps({"guard": "drawdown_close_book"}))
        close_book(venue, positions)
        return 0

    sent = 0
    for underlying in UNDERLYINGS:
        held = [s for s in positions if s.startswith(underlying)]
        if held:
            print(json.dumps({"underlying": underlying, "held": held}))
            continue
        spot = spot_price(underlying)
        legs = choose_legs(underlying, spot)
        if legs is None:
            print(json.dumps({"underlying": underlying, "spot": spot,
                              "warn": "no listed legs in expiry window"}))
            continue
        print(json.dumps({"underlying": underlying, "spot": spot, "legs": legs}))
        for symbol in legs:
            venue.order(symbol, "sell", 1)
            sent += 1
            time.sleep(1)
    print(json.dumps({"open_orders": sent}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
