"""Rebuild tests/fixtures/demo. Needs bittensor-wallet. Keys are the public Substrate development keys
(//Alice, //Bob, ...), which everyone knows: never use them for anything real.

    python tests/make_fixtures.py
"""
import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from bittensor_wallet import Keypair

from fusesn.ledger import parse_row, rows_hash

OUT = os.path.join(os.path.dirname(__file__), "fixtures", "demo")
K = {n: Keypair.create_from_uri("//" + n) for n in ("Alice", "Bob", "Charlie", "Dave", "Eve", "Ferdie")}


def ms(day: str, hour: int = 12) -> int:
    return int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc, hour=hour).timestamp() * 1000)


def sign(name: str, code: str, wrap: bool = False) -> str:
    text = f"Fuse partner {code}".encode()
    return "0x" + K[name].sign(b"<Bytes>" + text + b"</Bytes>" if wrap else text).hex()


def partner(name, code, at, signer=None, wrap=False):
    return {"code": code, "hotkey": K[name].ss58_address, "sig": sign(signer or name, code, wrap), "at": at}


def row(i, cust, code, usd, kind, what, day, first=None, refund_of=""):
    return {"id": f"{i:016x}", "customer": f"{cust:016x}", "code": code, "usd": usd, "kind": kind, "what": what,
            "at": ms(day), "first": first if first is not None else ms(day), "refund_of": refund_of and f"{refund_of:016x}"}


partners = {"v": 1, "netuid": 47, "message": "Fuse partner {code}", "partners": [
    partner("Alice", "AAAA2222", ms("2026-11-01")),
    partner("Bob", "BBBB3333", ms("2026-11-01")),
    partner("Bob", "BBBB4444", ms("2026-11-02"), wrap=True),          # second code, browser-wallet style signature
    partner("Charlie", "CCCC5555", ms("2026-11-01")),                 # valid signature, hotkey not registered
    partner("Dave", "DDDD6666", ms("2026-11-01"), signer="Eve"),      # signature by the wrong key
    partner("Eve", "AAAA2222", ms("2026-11-05")),                     # code already taken by Alice
]}

days = {
    "2026-12-20": [row(8, 8, "AAAA2222", 9.0, "card", "plus", "2026-12-20")],
    "2026-12-21": [
        row(1, 1, "AAAA2222", 19.0, "card", "pro", "2026-12-21"),
        row(2, 2, "AAAA2222", 9.0, "card", "plus", "2026-12-21"),                        # refunded before clearing
        row(3, 3, "BBBB3333", 600.0, "card", "credits", "2026-12-21"),                   # over the $500 cap
        row(4, 4, "CCCC5555", 9.0, "card", "plus", "2026-12-21"),                        # unregistered hotkey
        row(5, 5, "DDDD6666", 9.0, "card", "plus", "2026-12-21"),                        # bad signature
        row(6, 6, "BBBB4444", 19.0, "card", "pro", "2026-12-21", first=ms("2025-10-01")),  # a customer of over a year: still counts
    ],
    "2026-12-23": [row(9, 9, "AAAA2222", 19.0, "card", "pro", "2026-12-23")],
    "2026-12-24": [row(102, 2, "AAAA2222", -9.0, "card", "plus", "2026-12-24", first=ms("2026-12-21"), refund_of=2)],
    "2026-12-27": [
        row(7, 7, "BBBB4444", 50.0, "crypto", "credits", "2026-12-27"),                  # crypto: clears the next day
        row(10, 10, "AAAA2222", 20.0, "card", "credits", "2026-12-27"),                  # card: early share the next day
    ],
    "2026-12-28": [row(108, 8, "AAAA2222", -9.0, "card", "plus", "2026-12-28", first=ms("2026-12-20"), refund_of=8)],  # after clearing
}

os.makedirs(os.path.join(OUT, "sales"), exist_ok=True)
with open(os.path.join(OUT, "partners.json"), "w") as f:
    json.dump(partners, f, indent=1)
with open(os.path.join(OUT, "sales", "index.json"), "w") as f:
    json.dump({"v": 1, "days": sorted(days)}, f)
for day, rows in days.items():
    body = {"v": 1, "day": day, "rows": rows, "hash": rows_hash([parse_row(r) for r in rows]),
            "hashed": "sha256 of one line per row: id|customer|code|cents|kind|what|at|first|refund_of, joined by newlines"}
    with open(os.path.join(OUT, "sales", day + ".json"), "w") as f:
        json.dump(body, f, indent=1)
with open(os.path.join(OUT, "metagraph.json"), "w") as f:
    json.dump({"block": 9_700_000, "owner_hotkey": K["Ferdie"].ss58_address,
               "hotkeys": [K[n].ss58_address for n in ("Ferdie", "Alice", "Bob", "Dave", "Eve")]}, f, indent=1)
with open(os.path.join(OUT, "keys.json"), "w") as f:
    json.dump({n: k.ss58_address for n, k in K.items()}, f, indent=1)
print("wrote", OUT)
