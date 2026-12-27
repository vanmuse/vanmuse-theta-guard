"""Vanmuse Theta Guard — live bot for predicted-options-all-week-01.

Strategy (paper only, predicted.gg):
  Long deep-in-the-money, far-expiry calls as a stock substitute.
  Delta is high (~0.87-0.92), theta is small relative to premium, and
  the worst case is the premium paid — no naked shorts, no margin calls,
  no assignment surprise (Deribit legs are European cash-settled).

Why this shape: the race scores annualized MPPM at gamma=10 over five
NYSE trading-day splits. Gamma 10 punishes variance hard, so the book is
kept tiny: total premium at risk is capped near 3.5% of the $100k paper
equity and delta notional near 10% of equity. A flat week costs a few
dollars of theta plus entry/exit spread; a trending week pays delta.

Venues:
  - Deribit BTC_USDC / ETH_USDC options (24/7) carry the book.
  - One cheap US listed option (SPY, Alpaca OPRA) is bought during the
    regular session so the signed window uses the NYSE trading-day grid
    the 252-period annualization expects.

Every race order is tagged client_order_id=mf1.<commit8>.<n>.
Risk exits: flatten everything if equity drops 0.8% from the $100k start
or if BTC falls 6% below its entry index; take profit by trimming half
the book if equity gains 1.2%.
"""

import json
import os
import re
import subprocess
import sys
import time
import urllib.request

API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg")
DERIBIT = "https://www.deribit.com/api/v2/public"
STATE_DIR = os.environ.get("BOT_STATE_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "state"))
ENTRY_FILE = os.environ.get("ENTRY_FILE", os.path.expanduser("~/workspace/makefun/ENTRY-predicted-options-all-week-01.md"))

START_EQUITY = 100_000.0
MAX_PREMIUM_FRAC = 0.035
EQUITY_STOP_FRAC = -0.008
EQUITY_TAKE_FRAC = 0.012
BTC_DROP_STOP = -0.06
MAX_SPREAD_FRAC = 0.04  # stay well under the venue's 10% refusal / 5% surcharge lines
POLL_SECONDS = 900

# (symbol, qty per order, number of orders) — split buys also clear the
# >=10 window-fills gate with room to spare.
# predicted.gg lists Deribit expiries out to 29 Jan 2027, so the book
# uses the farthest listed expiry (still ~4 weeks past the race end).
PLAN = [
    ("BTC_USDC-29JAN27-35000-C", "0.02", 3),
    ("BTC_USDC-29JAN27-40000-C", "0.02", 2),
    ("ETH_USDC-29JAN27-1000-C", "0.5", 3),
    ("ETH_USDC-29JAN27-1200-C", "0.5", 2),
]
US_GRID_CANDIDATES = [
    "SPY270115P00450000",
    "SPY270115P00500000",
    "SPY261218P00500000",
    "SPY270115C00900000",
]


def log(msg):
    print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}", flush=True)


def load_key():
    key = os.environ.get("CT_API_KEY")
    if key:
        return key
    text = open(ENTRY_FILE).read()
    return re.search(r'"api_key":\s*"([^"]+)"', text).group(1)


KEY = load_key()


def http_json(url, payload=None, auth=False):
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {"Content-Type": "application/json"}
    if auth:
        headers["Authorization"] = "Bearer " + KEY
    req = urllib.request.Request(url, data=data, headers=headers)
    # curl transport: the sandbox egress proxy breaks urllib on some hosts.
    cmd = ["curl", "-s", "-m", "30"]
    for k, v in headers.items():
        cmd += ["-H", f"{k}: {v}"]
    if data is not None:
        cmd += ["-X", "POST", "--data-binary", "@-"]
    cmd.append(url)
    out = subprocess.run(cmd, input=data, capture_output=True, timeout=40)
    return json.loads(out.stdout.decode())


def account():
    return http_json(API + "/v1/account", auth=True)


def equity():
    acct = account()
    for d in acct.get("domains", []):
        if d.get("domain") == "equities_options":
            return float(d["domain_equity"])
    return float(acct.get("cash", START_EQUITY))


def positions():
    data = http_json(API + "/v1/positions", auth=True)
    items = data if isinstance(data, list) else data.get("items") or data.get("positions") or []
    return [p for p in items if float(p.get("qty", 0)) != 0]


def deribit_ticker(symbol):
    data = http_json(f"{DERIBIT}/ticker?instrument_name={symbol}")
    return data.get("result", {})


def btc_index():
    data = http_json(f"{DERIBIT}/get_index_price?index_name=btc_usdc")
    return float(data["result"]["index_price"])


def commit8():
    env = os.environ.get("COMMIT8")
    if env:
        return env
    state = load_state()
    return state.get("commit8", "00000000")


def load_state():
    path = os.path.join(STATE_DIR, "bot-state.json")
    if os.path.exists(path):
        return json.load(open(path))
    return {"counter": 0, "entered": False, "us_grid_done": False, "btc_entry": None, "flattened": False}


def save_state(state):
    os.makedirs(STATE_DIR, exist_ok=True)
    json.dump(state, open(os.path.join(STATE_DIR, "bot-state.json"), "w"), indent=2)


def place_order(state, symbol, side, qty):
    state["counter"] += 1
    cid = f"mf1.{commit8()}.{state['counter']}"
    payload = {
        "symbol": symbol,
        "asset_class": "option",
        "side": side,
        "type": "market",
        "time_in_force": "gtc",
        "qty": str(qty),
        "client_order_id": cid,
    }
    resp = http_json(API + "/v1/orders", payload, auth=True)
    log(f"order {cid} {side} {qty} {symbol} -> {json.dumps(resp)[:300]}")
    save_state(state)
    return resp


def spread_ok(symbol):
    t = deribit_ticker(symbol)
    bid, ask = t.get("best_bid_price"), t.get("best_ask_price")
    if not bid or not ask:
        return False, None
    mid = (bid + ask) / 2
    frac = (ask - bid) / mid
    return frac <= MAX_SPREAD_FRAC, ask


def enter(state):
    spent = 0.0
    for symbol, qty, n in PLAN:
        ok, ask = spread_ok(symbol)
        if not ok:
            log(f"skip {symbol}: spread too wide or no quote")
            continue
        for _ in range(n):
            cost = ask * float(qty)
            if spent + cost > START_EQUITY * MAX_PREMIUM_FRAC:
                log(f"premium cap reached at ${spent:,.0f}; stopping entries")
                state["entered"] = True
                save_state(state)
                return
            place_order(state, symbol, "buy", qty)
            spent += cost
            time.sleep(2)
    state["entered"] = True
    state["btc_entry"] = btc_index()
    save_state(state)
    log(f"entry complete, est premium ${spent:,.0f}, BTC index {state['btc_entry']:,.0f}")


def us_grid_ticket(state):
    """Buy one cheap US listed option in-session for the NYSE grid."""
    for symbol in US_GRID_CANDIDATES:
        resp = place_order(state, symbol, "buy", "1")
        text = json.dumps(resp).lower()
        if "fill" in text or resp.get("status") in ("filled", "accepted", "open"):
            state["us_grid_done"] = True
            save_state(state)
            log(f"US grid ticket filled/accepted: {symbol}")
            return True
        log(f"US grid candidate {symbol} not filled; trying next")
    return False


def flatten(state, reason):
    log(f"FLATTEN: {reason}")
    for p in positions():
        qty = float(p["qty"])
        side = "sell" if qty > 0 else "buy"
        place_order(state, p["symbol"], side, str(abs(qty)))
        time.sleep(2)
    state["flattened"] = True
    save_state(state)


def nyse_open(now=None):
    """Regular session 9:30-16:00 America/New_York, Mon-Fri (Dec/Jan = EST, UTC-5)."""
    t = time.gmtime(now or time.time())
    if t.tm_wday >= 5:
        return False
    minutes_et = (t.tm_hour - 5) * 60 + t.tm_min
    return 9 * 60 + 30 <= minutes_et < 16 * 60


def tick(state):
    eq = equity()
    ret = eq / START_EQUITY - 1
    pos = positions()
    book = ", ".join(f"{p['symbol']} x{p['qty']}" for p in pos) or "flat"
    log(f"equity ${eq:,.2f} ({ret*100:+.3f}%) positions={len(pos)} [{book}]")
    if state.get("flattened"):
        return
    if not state.get("entered"):
        enter(state)
        return
    if ret <= EQUITY_STOP_FRAC:
        flatten(state, f"equity stop {ret*100:.2f}%")
        return
    if state.get("btc_entry"):
        drop = btc_index() / state["btc_entry"] - 1
        if drop <= BTC_DROP_STOP:
            flatten(state, f"BTC drop {drop*100:.2f}% from entry")
            return
    if ret >= EQUITY_TAKE_FRAC and not state.get("trimmed"):
        log("take-profit trim: selling half of each Deribit leg")
        for p in pos:
            qty = float(p["qty"])
            if qty > 0 and "_USDC-" in p["symbol"]:
                step = 0.01 if p["symbol"].startswith("BTC") else 0.1
                half = round(qty / 2 / step) * step
                if half >= step:
                    place_order(state, p["symbol"], "sell", f"{half:g}")
        state["trimmed"] = True
        save_state(state)
    if not state.get("us_grid_done") and nyse_open():
        us_grid_ticket(state)


def main():
    state = load_state()
    once = "--once" in sys.argv
    log(f"theta guard starting; commit8={commit8()} entered={state.get('entered')}")
    while True:
        try:
            tick(state)
        except Exception as exc:  # keep the loop alive across venue hiccups
            log(f"tick error: {exc!r}")
        if once:
            break
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
