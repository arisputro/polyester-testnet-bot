#!/usr/bin/env python3
"""Polyester testnet daily claim (paper assets) via official REST API.

Docs: https://testnet.polyester.com/docs/developer-docs/getting-started/testnet-funds
  GET  /v1/trading/daily-claim        -> claim status for today (UTC day)
  POST /v1/trading/daily-claim/claim  -> claim to root account (empty body)
Auth: Ed25519 API key (Main Account) with policies READ_DAILY_CLAIMS
and CLAIM_DAILY_REWARD. Subaccount-scoped keys cannot claim.
Root account must have a verified X or Discord account.

Credentials come ONLY from environment variables (never hardcoded):
  POLYESTER_API_KEY_ID       e.g. ak_...
  POLYESTER_API_KEY_PRIVATE  64 hex chars (Ed25519 private key seed)

Usage:
  python3 claim_daily.py status      # show today's claim status
  python3 claim_daily.py claim       # claim if AVAILABLE, then poll to CLAIMED
  python3 claim_daily.py --self-test # verify Ed25519 signing with an ephemeral key
Exit codes: 0 ok / already claimed / payout delayed (auto-retried server-side),
            1 usage or auth/config error, 2 claim unavailable today.
"""
import hashlib
import json
import os
import sys
import time
import urllib.request
import urllib.error

BASE = "https://api.testnet.polyester.com"
STATUS_PATH = "/v1/trading/daily-claim"
CLAIM_PATH = "/v1/trading/daily-claim/claim"


def _load_key():
    key_id = os.environ.get("POLYESTER_API_KEY_ID", "").strip()
    priv_hex = os.environ.get("POLYESTER_API_KEY_PRIVATE", "").strip()
    if not key_id or not priv_hex:
        print("ERROR: set POLYESTER_API_KEY_ID and POLYESTER_API_KEY_PRIVATE",
              file=sys.stderr)
        sys.exit(1)
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import (
            Ed25519PrivateKey)
        priv = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(priv_hex))
    except Exception as exc:  # noqa: BLE001 - config error, report and stop
        print(f"ERROR: bad private key: {exc}", file=sys.stderr)
        sys.exit(1)
    return key_id, priv


def _sign(priv, timestamp_ms, method, path, query, body_bytes):
    """Ed25519 signature (hex) over 5 newline-joined lines."""
    body_hash = hashlib.sha256(body_bytes).hexdigest()
    message = "\n".join([str(timestamp_ms), method, path, query, body_hash])
    return priv.sign(message.encode()).hex()


def _request(key_id, priv, method, path, body_obj=None):
    body_bytes = (json.dumps(body_obj).encode()
                  if body_obj is not None else b"")
    ts = int(time.time() * 1000)
    sig = _sign(priv, ts, method, path, "", body_bytes)
    req = urllib.request.Request(
        BASE + path, data=body_bytes if method == "POST" else None,
        method=method,
        headers={
            "X-API-KEY-ID": key_id,
            "X-API-TIMESTAMP": str(ts),
            "X-API-SIGNATURE": sig,
            "Content-Type": "application/json",
        })
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as exc:
        try:
            payload = json.loads(exc.read() or b"{}")
        except Exception:
            payload = {}
        return exc.code, payload


def _status_text(status):
    if isinstance(status, dict):
        return (status.get("status") or status.get("state") or
                status.get("claimStatus") or "?")
    return "?"


def cmd_status(key_id, priv):
    code, payload = _request(key_id, priv, "GET", STATUS_PATH)
    print(json.dumps(payload, indent=2))
    return 0 if code == 200 else 1


def cmd_claim(key_id, priv):
    code, payload = _request(key_id, priv, "GET", STATUS_PATH)
    if code != 200:
        print(f"ERROR: status check failed HTTP {code}: {payload}",
              file=sys.stderr)
        return 1
    state = _status_text(payload)
    print(f"status: {state}")
    if state in ("CLAIMED", "CLAIM_CLAIMED"):
        print("Already claimed today.")
        return 0
    if state in ("UNAVAILABLE", "CLAIM_UNAVAILABLE"):
        print("No eligible reward today; check resetAt in status.")
        return 2
    if state in ("PROCESSING", "CLAIM_PROCESSING", "PAYOUT_DELAYED",
                 "CLAIM_PAYOUT_DELAYED"):
        print("Claim already in flight/delayed; server retries automatically.")
        return 0
    code, payload = _request(key_id, priv, "POST", CLAIM_PATH, {})
    print(f"claim POST HTTP {code}: {json.dumps(payload)}")
    if code != 200:
        err = payload.get("code", "") if isinstance(payload, dict) else ""
        print(f"ERROR: claim failed ({err}); not retried blindly.",
              file=sys.stderr)
        return 1
    for _ in range(12):  # poll up to ~2 minutes
        time.sleep(10)
        code, payload = _request(key_id, priv, "GET", STATUS_PATH)
        state = _status_text(payload)
        print(f"poll status: {state}")
        if state in ("CLAIMED", "CLAIM_CLAIMED"):
            print("Claim completed.")
            return 0
        if state in ("PAYOUT_DELAYED", "CLAIM_PAYOUT_DELAYED"):
            print("Payout delayed; recorded claim is retried automatically.")
            return 0
    print("Claim still pending after polling; check status later.")
    return 0


def self_test():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey)
    priv = Ed25519PrivateKey.generate()
    pub = priv.public_key()
    sig = _sign(priv, 1234567890000, "GET", STATUS_PATH, "", b"")
    pub.verify(bytes.fromhex(sig),
               "\n".join(["1234567890000", "GET", STATUS_PATH, "",
                          hashlib.sha256(b"").hexdigest()]).encode())
    print("self-test OK: Ed25519 signing + verification round-trip works")
    return 0


def main(argv):
    if argv == ["--self-test"]:
        return self_test()
    if len(argv) != 1 or argv[0] not in ("status", "claim"):
        print(__doc__, file=sys.stderr)
        return 1
    key_id, priv = _load_key()
    return cmd_status(key_id, priv) if argv[0] == "status" else cmd_claim(
        key_id, priv)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
