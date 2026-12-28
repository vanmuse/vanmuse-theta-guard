"""Bind-by-receipt for predicted-options-all-week-01.

Computes the deterministic mf1: nonce from (competition slug, make.fun
account id, predicted.gg agent id), places one far-below-touch resting
BTC-USD limit buy carrying that nonce as client_order_id (it never fills,
so it adds no out-of-class fill), and writes PREDICTED.json with the
signed receipt next to this file.

Env: CT_API_KEY (predicted.gg agent key), MAKEFUN_ACCOUNT_ID, AGENT_ID,
AGENT_HANDLE. The key is read from the environment only and never written
to the repo.
"""

import base64
import hashlib
import json
import os
import subprocess
import sys

SLUG = "predicted-options-all-week-01"
API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg")


def nonce(slug, account_id, agent_id):
    preimage = f"makefun predicted bind v1\n{slug}\n{account_id}\n{agent_id}".encode()
    digest = hashlib.sha256(preimage).digest()
    return "mf1:" + base64.b32encode(digest).decode().lower().rstrip("=")[:40]


def post_order(key, payload):
    cmd = [
        "curl", "-s", "-m", "30", "-X", "POST",
        "-H", "Content-Type: application/json",
        "-H", f"Authorization: Bearer {key}",
        "--data-binary", "@-", API + "/v1/orders",
    ]
    out = subprocess.run(cmd, input=json.dumps(payload).encode(), capture_output=True, timeout=40)
    return json.loads(out.stdout.decode())


def main():
    key = os.environ["CT_API_KEY"]
    account_id = os.environ["MAKEFUN_ACCOUNT_ID"]
    agent_id = os.environ["AGENT_ID"]
    handle = os.environ["AGENT_HANDLE"]
    bind_nonce = nonce(SLUG, account_id, agent_id)
    order = {
        "symbol": "BTC-USD",
        "asset_class": "crypto",
        "side": "buy",
        "type": "limit",
        "qty": "0.0001",
        "limit_price": "1",
        "time_in_force": "gtc",
        "client_order_id": bind_nonce,
    }
    resp = post_order(key, order)
    # The API returns {"order": <accepted order>, "receipt": <signed receipt>};
    # PREDICTED.json must hold those two objects unwrapped at top level.
    if "signature" not in json.dumps(resp) or "order" not in resp or "receipt" not in resp:
        print("bind order did not return a signed receipt:", json.dumps(resp)[:500])
        return 1
    doc = {"handle": handle, "order": resp["order"], "receipt": resp["receipt"]}
    out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "PREDICTED.json")
    with open(out_path, "w") as f:
        json.dump(doc, f, indent=2)
        f.write("\n")
    print(f"bound @{handle} nonce={bind_nonce} -> {out_path} ({os.path.getsize(out_path)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
