"""Founders: partners who bought alpha with TAO on their hotkey and keep it. They get FOUNDER_BONUS on top of
their rate for as long as the alpha stays. docs/incentive.md explains it in words.

The check uses the public record of every buy, sell and move of alpha on the subnet (TRADES_URL), from
FOUNDER_START up to the pay day. For one hotkey:

  bought = alpha bought with TAO through the pool and staked on the hotkey (stake added, or swapped in from
           another subnet). Alpha moved in from another hotkey of this subnet is not a buy.
  left   = alpha sold from the hotkey + alpha moved off it to another hotkey
  earned = alpha this validator paid the hotkey on live pay days since FOUNDER_START
  net    = bought - max(0, left - earned)        selling what the subnet paid you does not count against you

A registered hotkey with a partner code becomes a founder on the first pay day its net is at least FOUNDER_USD of alpha at that
day's price, while fewer than FOUNDER_SLOTS founders are active. That amount of alpha is then fixed for the
hotkey. On any later pay day where net is below it, the hotkey stops being a founder and cannot become one again.
"""
from __future__ import annotations

import json
import logging
import urllib.parse
from typing import Callable

from .config import Config
from .feeds import http_get

log = logging.getLogger("fuse.founders")
RAO = 1e9
MAX_PAGES = 2_000


class TradesError(RuntimeError):
    pass


def _leg(x: dict) -> dict:
    return {"block": int(x["block"]), "side": str(x["side"]), "operation": str(x.get("operation") or ""),
            "hotkey": str(x.get("hotkey") or ""), "coldkey": str(x.get("coldkey") or ""), "alpha": int(x["alpha"]) / RAO,
            "counterparty_netuid": x.get("counterparty_netuid"), "counterparty_hotkey": x.get("counterparty_hotkey") or ""}


class TaoswapTrades:
    """Reads the legs from api.taoswap.org (public, no key). `date_to` is exclusive there: a window ends at 00:00 UTC."""

    def __init__(self, cfg: Config, get: Callable[[str], str] | None = None):
        self.cfg = cfg
        self.get = get or (lambda url: http_get(url, cfg.HTTP_TIMEOUT_S, 5_000_000))

    def _read(self, params: dict) -> list[dict]:
        out, before = [], None
        for _ in range(MAX_PAGES):
            q = dict(params, page_size=200, success="true")
            if before:
                q["before"] = before
            try:
                d = json.loads(self.get(self.cfg.TRADES_URL + "?" + urllib.parse.urlencode(q)))
                if d.get("error"):
                    raise TradesError(str(d.get("message")))
                out += [_leg(x) for x in d["results"] if x.get("success", True)]
                pg = d.get("pagination") or {}
            except TradesError:
                raise
            except Exception as e:
                raise TradesError(f"trades read failed: {type(e).__name__}: {e}") from None
            before = pg.get("next_before")
            if not pg.get("has_next") or not before:
                return out
        raise TradesError("trades read did not end")

    def pool(self, netuid: int, start: str, end: str) -> list[dict]:
        """Every buy and sell through the subnet's pool from 00:00 UTC of `start` to 00:00 UTC of `end`."""
        return self._read({"netuid": netuid, "date_from": start, "date_to": end})

    def moves(self, netuid: int, hotkey: str, start: str, end: str) -> list[dict]:
        """Moves of stake onto (`buy`) or off (`sell`) one hotkey, between hotkeys of the subnet."""
        return self._read({"netuid": netuid, "hotkey": hotkey, "side": "move", "date_from": start, "date_to": end})


class FileTrades:
    """Legs from a JSON file, for tests and dry runs: {"pool": [...], "moves": {"<hotkey>": [...]}}, rows as the API
    gives them plus "day" (YYYY-MM-DD, UTC) on each."""

    def __init__(self, path: str | None = None, data: dict | None = None):
        if data is None:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        self.data = data

    def _rows(self, rows, start, end):
        return [_leg(x) for x in rows if start <= x["day"] < end]

    def pool(self, netuid, start, end):
        return self._rows(self.data.get("pool", []), start, end)

    def moves(self, netuid, hotkey, start, end):
        return self._rows(self.data.get("moves", {}).get(hotkey, []), start, end)


def _r(x: float) -> float:
    return round(x + 0.0, 6)


def advance(prev: dict | None, day: str, start: str, trades, price_usd: float, registered: set[str],
            earned: dict[str, float], cfg: Config) -> dict:
    """The founder book for pay day `day`, from yesterday's book and the legs dated before `day`.

    prev    yesterday's book ({"founders": {hotkey: {"since", "alpha"}}, "lost": {hotkey: day}}) or None
    earned  hotkey -> alpha paid on live pay days from `start` to the day before `day`
    Returns {"start", "need_alpha", "founders", "lost", "nets"}: nets holds the numbers behind every hotkey checked.
    """
    founders = {h: dict(v) for h, v in ((prev or {}).get("founders") or {}).items()}
    lost = dict((prev or {}).get("lost") or {})
    need = _r(cfg.FOUNDER_USD / price_usd)
    book = {"start": start, "need_alpha": need, "founders": founders, "lost": lost, "nets": {}}
    if cfg.FOUNDER_SLOTS <= 0 or cfg.FOUNDER_BONUS <= 0 or cfg.FOUNDER_USD <= 0 or start >= day:
        return book
    bought: dict[str, float] = {}
    sold: dict[str, float] = {}
    first: dict[str, int] = {}
    for x in trades.pool(cfg.NETUID, start, day):
        hk = x["hotkey"]
        if not hk or x["alpha"] <= 0:
            continue
        if x["side"] == "buy":
            bought[hk] = bought.get(hk, 0.0) + x["alpha"]
            first[hk] = min(first.get(hk, x["block"]), x["block"])
        elif x["side"] == "sell":
            sold[hk] = sold.get(hk, 0.0) + x["alpha"]

    def net_of(hk: str, moved: float) -> float:
        return bought.get(hk, 0.0) - max(0.0, sold.get(hk, 0.0) + moved - earned.get(hk, 0.0))

    new = [h for h in bought if h in registered and h not in founders and h not in lost and net_of(h, 0.0) + 1e-9 >= need]
    nets: dict[str, dict] = {}
    for hk in sorted(set(founders) | set(new)):
        moved = sum(x["alpha"] for x in trades.moves(cfg.NETUID, hk, start, day)
                    if x["side"] == "sell" and x["counterparty_netuid"] in (None, cfg.NETUID))
        nets[hk] = {"bought": _r(bought.get(hk, 0.0)), "sold": _r(sold.get(hk, 0.0)), "moved_off": _r(moved),
                    "earned": _r(earned.get(hk, 0.0)), "net": _r(net_of(hk, moved))}
    for hk in sorted(founders):
        if nets[hk]["net"] + 1e-6 < float(founders[hk]["alpha"]):
            lost[hk] = day
            del founders[hk]
    for hk in sorted(new, key=lambda h: (first[h], h)):
        if len(founders) >= cfg.FOUNDER_SLOTS:
            break
        if nets[hk]["net"] + 1e-9 >= need:
            founders[hk] = {"since": day, "alpha": need}
    book["nets"] = nets
    return book
