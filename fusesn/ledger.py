"""The sales feed: parsing, the row hash, and the validator's local copy of every day it has read.

Feed contract (docs/ledger.md):
  GET /api/sales?day=YYYY-MM-DD -> {"v":1,"day":..., "rows":[...], "hash": sha256 hex}
  GET /api/sales                -> {"v":1,"days":[...]}
The hash is over a canonical text, not the JSON: one line per row in feed order, joined by "\n",
each line  id|customer|code|cents|kind|what|at|first|refund_of  (cents = usd x 100, rounded to an integer).
"""
from __future__ import annotations

import hashlib
import json
import math
import os
from dataclasses import dataclass

from .days import day_of, is_day

KINDS = ("card", "crypto")


@dataclass(frozen=True)
class Row:
    id: str
    customer: str
    code: str
    cents: int          # usd x 100; negative for a refund row
    kind: str
    what: str
    at: int             # ms
    first: int          # ms: this customer's first payment
    refund_of: str      # "" or the id of the payment this row refunds

    @property
    def usd(self) -> float:
        return self.cents / 100

    @property
    def day(self) -> str:
        return day_of(self.at)

    @property
    def is_refund(self) -> bool:
        return bool(self.refund_of) or self.cents < 0

    def line(self) -> str:
        return "|".join([self.id, self.customer, self.code, str(self.cents), self.kind, self.what,
                         str(self.at), str(self.first), self.refund_of])


class LedgerError(ValueError):
    pass


def to_cents(usd) -> int:
    """round(usd * 100) the way JavaScript's Math.round does it (halves go up), so both sides agree."""
    return math.floor(float(usd) * 100 + 0.5)


def parse_row(d: dict) -> Row:
    try:
        return Row(id=str(d["id"]), customer=str(d["customer"]), code=str(d.get("code") or ""), cents=to_cents(d["usd"]),
                   kind=str(d["kind"]), what=str(d.get("what") or ""), at=int(d["at"]), first=int(d.get("first") or 0),
                   refund_of=str(d.get("refund_of") or ""))
    except (KeyError, TypeError, ValueError) as e:
        raise LedgerError(f"bad row {d!r}: {e}") from None


def rows_hash(rows: list[Row]) -> str:
    return hashlib.sha256("\n".join(r.line() for r in rows).encode("utf-8")).hexdigest()


def parse_day(body: str, day: str) -> tuple[list[Row], str]:
    """Parse one day's response. Returns (rows, hash). Raises LedgerError if the hash does not match the rows,
    the day is not the one asked for, or a row is malformed. Unknown fields are ignored."""
    try:
        d = json.loads(body)
    except ValueError as e:
        raise LedgerError(f"{day}: not JSON ({e})") from None
    if not isinstance(d, dict) or not isinstance(d.get("rows"), list):
        raise LedgerError(f"{day}: no rows array")
    if d.get("day") != day:
        raise LedgerError(f"asked for {day}, feed answered for {d.get('day')!r}")
    rows = [parse_row(r) for r in d["rows"]]
    want = str(d.get("hash") or "").lower()
    got = rows_hash(rows)
    if want != got:
        raise LedgerError(f"{day}: hash mismatch, feed says {want[:16]}... but the rows hash to {got[:16]}...")
    return rows, got


def parse_index(body: str) -> list[str]:
    try:
        d = json.loads(body)
        days = d["days"]
    except (ValueError, KeyError, TypeError) as e:
        raise LedgerError(f"bad day list: {e}") from None
    return sorted({x for x in days if is_day(x)})


class LedgerStore:
    """Local copy of each day the validator has read: <dir>/<day>.json (the response as received) and index.json
    (day -> hash and when it was first read). The first copy read is kept; a later different hash is an alert."""

    def __init__(self, path: str):
        self.path = path
        os.makedirs(path, exist_ok=True)
        self._index_path = os.path.join(path, "index.json")
        self.index: dict[str, dict] = {}
        if os.path.exists(self._index_path):
            with open(self._index_path) as f:
                self.index = json.load(f)
        self._cache: dict[str, list[Row]] = {}

    def has(self, day: str) -> bool:
        return day in self.index

    def hash(self, day: str) -> str:
        return self.index[day]["hash"]

    def days(self) -> list[str]:
        return sorted(self.index)

    def put(self, day: str, body: str, h: str, now: float) -> None:
        tmp = os.path.join(self.path, day + ".json.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(body)
        os.replace(tmp, os.path.join(self.path, day + ".json"))
        self.index[day] = {"hash": h, "read_at": int(now)}
        tmp = self._index_path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self.index, f, indent=1, sort_keys=True)
        os.replace(tmp, self._index_path)
        self._cache.pop(day, None)

    def rows(self, day: str) -> list[Row]:
        if day not in self._cache:
            with open(os.path.join(self.path, day + ".json"), encoding="utf-8") as f:
                rows, h = parse_day(f.read(), day)
            if h != self.index[day]["hash"]:
                raise LedgerError(f"{day}: the local copy no longer matches the hash recorded when it was read")
            self._cache[day] = rows
        return self._cache[day]

    def rows_for(self, days) -> list[Row]:
        out: list[Row] = []
        for d in sorted(days):
            out.extend(self.rows(d))
        return out

    def sync(self, feeds, before_day: str, recheck_from: str, now: float) -> list[str]:
        """Read every listed day earlier than before_day that is not stored yet, and re-read stored days from
        recheck_from on to compare hashes. Returns alert texts. Raises LedgerError if a new day cannot be read
        cleanly (then the pay day must not be computed)."""
        alerts: list[str] = []
        listed = [d for d in parse_index(feeds.sales_days()) if d < before_day]
        for day in listed:
            if not self.has(day):
                body = feeds.sales_day(day)
                _, h = parse_day(body, day)
                self.put(day, body, h, now)
            elif day >= recheck_from:
                try:
                    _, h = parse_day(feeds.sales_day(day), day)
                except Exception as e:   # the stored copy stays in use
                    alerts.append(f"LEDGER RE-READ FAILED {day}: {e}")
                    continue
                if h != self.hash(day):
                    alerts.append(f"LEDGER CHANGED {day}: hash was {self.hash(day)[:16]}... when first read, "
                                  f"is {h[:16]}... now. The first copy is still used.")
        for day in self.days():
            if recheck_from <= day < before_day and day not in listed:
                alerts.append(f"LEDGER DAY GONE {day}: it was read before and is no longer listed. The stored copy is still used.")
        return alerts
