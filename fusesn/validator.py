"""The validator: read the two feeds, compute each pay day once, keep the result, set weights.

State directory layout:
  ledger/<day>.json, ledger/index.json   the sales feed exactly as first read, with each day's hash
  days/<pay day>.json                    inputs and result of each pay day (never rewritten)
  alerts.jsonl                           anything that needs a human: changed ledger, failed reads
  weights.jsonl                          every weights call
  public/leaderboard.json, .md           what each partner earned (or would earn, in shadow mode)
  meta.json                              first pay day, last weights block
"""
from __future__ import annotations

import copy
import json
import logging
import os
import time
from typing import Callable

from . import __version__, founders as founders_mod, leaderboard, sig
from .config import Config
from .days import add_days, day_of, is_day
from .ledger import LedgerStore
from .partners import parse_partners
from .scoring import DayResult, score_day, to_u16, weights

log = logging.getLogger("fuse.validator")
MAX_CATCH_UP_DAYS = 400


def _write_json(path: str, obj) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1, sort_keys=True)
    os.replace(tmp, path)


class Validator:
    def __init__(self, cfg: Config, feeds, chain, price, state_dir: str = "state",
                 verify: Callable[[str, str, str], bool] = sig.verify, clock: Callable[[], float] = time.time, trades=None):
        self.cfg, self.feeds, self.chain, self.price, self.verify, self.clock = cfg, feeds, chain, price, verify, clock
        self.trades = trades              # the record of alpha buys and sells (founders.py). None = no founders
        self.state_dir = state_dir
        self.days_dir = os.path.join(state_dir, "days")
        self.public_dir = os.path.join(state_dir, "public")
        for d in (self.days_dir, self.public_dir):
            os.makedirs(d, exist_ok=True)
        self.store = LedgerStore(os.path.join(state_dir, "ledger"))
        self.meta_path = os.path.join(state_dir, "meta.json")
        self.meta: dict = {}
        if os.path.exists(self.meta_path):
            with open(self.meta_path) as f:
                self.meta = json.load(f)
        self._last_weights_try = -10**9

    # ---------------- state ----------------
    def alert(self, text: str, day: str = "") -> None:
        log.error("ALERT %s", text)
        with open(os.path.join(self.state_dir, "alerts.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": int(self.clock()), "day": day, "text": text}) + "\n")

    def alerts(self, n: int = 20) -> list[dict]:
        path = os.path.join(self.state_dir, "alerts.jsonl")
        if not os.path.exists(path):
            return []
        with open(path, encoding="utf-8") as f:
            return [json.loads(x) for x in f.read().splitlines()[-n:] if x.strip()]

    def computed_days(self) -> list[str]:
        return sorted(f[:-5] for f in os.listdir(self.days_dir) if f.endswith(".json") and is_day(f[:-5]))

    def load_day(self, day: str) -> dict | None:
        path = os.path.join(self.days_dir, day + ".json")
        if not os.path.exists(path):
            return None
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    def ready_day(self) -> str:
        """The newest pay day that may be computed: today (UTC) once SETTLE_HOURS have passed since midnight."""
        return day_of(int((self.clock() - self.cfg.SETTLE_HOURS * 3600) * 1000))

    def history(self, day: str, shadow: bool) -> tuple[dict[str, float], dict[str, dict]]:
        """(carry_in, credited_before) for `day`, from earlier day files of the same mode. Shadow results are a
        simulation: nothing from a shadow day carries into a live day, and the other way round."""
        carry: dict[str, float] = {}
        credited: dict[str, dict] = {}
        earlier = [d for d in self.computed_days() if d < day]
        for d in earlier:
            res = self.load_day(d)["result"]
            if bool(res["shadow"]) != shadow:
                continue
            credited.update(res["credited"])
        if earlier:
            last = self.load_day(earlier[-1])["result"]
            if bool(last["shadow"]) == shadow:
                carry = dict(last["carry"])
        return carry, credited

    def earned(self, first: str, day: str) -> dict[str, float]:
        """hotkey -> alpha paid on live pay days from `first` up to the day before `day`."""
        out: dict[str, float] = {}
        for d in self.computed_days():
            if first <= d < day:
                res = self.load_day(d)["result"]
                if not res["shadow"]:
                    for hk, a in res["hotkeys"].items():
                        out[hk] = out.get(hk, 0.0) + float(a)
        return out

    def founder_book(self, day: str, price_usd: float, registered: set[str]) -> dict:
        """The founder book for `day` (see founders.py), built on the book saved with the pay day before it.
        If the record of trades cannot be read, yesterday's founders are kept and an alert is written."""
        earlier = [d for d in self.computed_days() if d < day]
        prev = self.load_day(earlier[-1])["inputs"].get("founder_book") if earlier else None
        start = self.cfg.FOUNDER_START if is_day(self.cfg.FOUNDER_START) else self.meta.get("start_day", day)
        keep = {"start": start, "need_alpha": round(self.cfg.FOUNDER_USD / price_usd, 6), "nets": {},
                "founders": dict((prev or {}).get("founders") or {}), "lost": dict((prev or {}).get("lost") or {})}
        if self.trades is None:
            return keep
        try:
            return founders_mod.advance(prev, day, start, self.trades, price_usd, registered, self.earned(start, day), self.cfg)
        except founders_mod.TradesError as e:
            self.alert(f"FOUNDERS NOT CHECKED {day}: {e}. Yesterday's founders are kept.", day)
            return dict(keep, error=str(e))

    def holders(self, day: str, snap, shadow: bool, reserve: dict[str, float] | None = None) -> list[str]:
        """Hotkeys paid at HOLD_RATE on `day`: those whose alpha stake is at least HOLD_KEEP of the alpha they were
        paid on live pay days in the HOLD_DAYS before `day`. A partner who has earned nothing yet is a holder.
        Shadow days pay nothing, so they are not counted. No stake data = no holders.
        `reserve` is alpha that does not count as held earnings: a founder's own buy."""
        stake = snap.stake_of()
        if stake is None or self.cfg.HOLD_RATE <= self.cfg.RATE:
            return []
        earned = {} if shadow else self.earned(add_days(day, -self.cfg.HOLD_DAYS), day)
        reserve = reserve or {}
        return sorted(hk for hk, s in stake.items() if s - reserve.get(hk, 0.0) + 1e-9 >= self.cfg.HOLD_KEEP * earned.get(hk, 0.0))

    def burn_uid(self, snap) -> int | None:
        """UID that receives the burn: the subnet owner's hotkey. None if the chain names an owner hotkey that is
        not registered, because then OWNER_UID could belong to someone else."""
        if not snap.owner_hotkey:
            return self.cfg.OWNER_UID
        uid = snap.uid_of().get(snap.owner_hotkey)
        if uid is None:
            log.error("owner hotkey %s is not registered on netuid %s: weights are not set", snap.owner_hotkey, self.cfg.NETUID)
        elif uid != self.cfg.OWNER_UID:
            log.warning("owner hotkey is UID %s, not FUSE_OWNER_UID %s; burning to UID %s", uid, self.cfg.OWNER_UID, uid)
        return uid

    # ---------------- one pay day ----------------
    def compute(self, day: str, snap, save: bool = True) -> dict:
        """Compute pay day `day` from the feeds as they are now. A day that is already saved is returned as is:
        a pay day is computed once."""
        old = self.load_day(day)
        if old is not None:
            return old
        now = self.clock()
        known = set(self.store.days())
        done = self.computed_days()
        for a in self.store.sync(self.feeds, before_day=day, recheck_from=add_days(day, -self.cfg.RECHECK_DAYS), now=now):
            self.alert(a, day)
        if done:
            for late in sorted(d for d in set(self.store.days()) - known if d < done[-1]):
                self.alert(f"LEDGER DAY ADDED LATE {late}: it was not listed when pay day {done[-1]} was computed.", day)
        pl = parse_partners(self.feeds.partners(), self.verify, self.cfg.SIGN_MESSAGE, self.cfg.NETUID)
        price_usd, price_detail = self.price.usd_avg(day)
        burn = self.burn_uid(snap)
        registered = sorted(h for u, h in enumerate(snap.hotkeys) if h and u != burn)
        ledger_days = [d for d in self.store.days() if d < day]
        carry_in, credited = self.history(day, self.cfg.SHADOW)
        book = self.founder_book(day, price_usd, set(registered) & set(pl.by_code.values()))   # only partners can become founders
        founders = sorted(h for h in book["founders"] if h in set(registered))
        reserve = {h: float(v["alpha"]) for h, v in book["founders"].items()}
        holders = [h for h in self.holders(day, snap, self.cfg.SHADOW, reserve) if h in set(registered)]
        inputs = {"rules": self.cfg.pay_rules(), "shadow": self.cfg.SHADOW, "price_usd": price_usd, "price": price_detail,
                  "partners": pl.by_code, "partner_rejects": pl.rejected, "partner_notes": pl.notes,
                  "registered": registered, "holders": holders, "founders": founders, "founder_book": book, "block": snap.block, "carry_in": carry_in,
                  "ledger": {d: self.store.hash(d) for d in ledger_days}}
        res = score_day(day, self.store.rows_for(ledger_days), pl.by_code, set(registered), price_usd, carry_in,
                        credited, self.cfg, shadow=self.cfg.SHADOW, holders=set(holders), founders=set(founders))
        rec = {"v": 1, "day": day, "version": __version__, "computed_at": int(now), "inputs": inputs, "result": res.to_json()}
        if save:
            _write_json(os.path.join(self.days_dir, day + ".json"), rec)
            self.publish(rec, snap)
        log.info("pay day %s: %s sales, $%.2f counted, %.4f alpha to %s hotkeys, scale %.4f, shadow=%s", day,
                 res.totals["sales"], res.totals["counted_usd"], res.totals["alpha"], len(res.hotkeys), res.scale, res.shadow)
        return rec

    def replay(self, day: str) -> tuple[dict, dict, bool]:
        """Recompute a saved pay day from its saved inputs and the local ledger copy. No network, no chain.
        Returns (saved result, recomputed result, same?)."""
        rec = self.load_day(day)
        if rec is None:
            raise KeyError(f"pay day {day} has not been computed in {self.state_dir}")
        inp = rec["inputs"]
        cfg = copy.copy(self.cfg)
        for k, v in inp["rules"].items():
            setattr(cfg, k, v)
        for d, h in inp["ledger"].items():
            if self.store.hash(d) != h:
                raise ValueError(f"local ledger copy of {d} has a different hash than when {day} was computed")
        _, credited = self.history(day, bool(inp["shadow"]))
        res = score_day(day, self.store.rows_for(inp["ledger"]), inp["partners"], set(inp["registered"]), inp["price_usd"],
                        inp["carry_in"], credited, cfg, shadow=bool(inp["shadow"]), holders=set(inp.get("holders", [])),
                        founders=set(inp.get("founders", []))).to_json()
        return rec["result"], res, json.dumps(res, sort_keys=True) == json.dumps(rec["result"], sort_keys=True)

    def catch_up(self, snap) -> dict | None:
        """Compute every pay day not yet computed, oldest first, up to the ready day. Returns the newest record."""
        ready = self.ready_day()
        done = self.computed_days()
        if "start_day" not in self.meta:
            self.meta["start_day"] = self.cfg.START_DAY if is_day(self.cfg.START_DAY) else ready
            _write_json(self.meta_path, self.meta)
        nxt = max(self.meta["start_day"], self.cfg.START_DAY if is_day(self.cfg.START_DAY) else "")
        if done:
            nxt = max(nxt, add_days(done[-1], 1))
        n = 0
        while nxt <= ready and n < MAX_CATCH_UP_DAYS:
            try:
                self.compute(nxt, snap)
            except Exception as e:
                self.alert(f"PAY DAY NOT COMPUTED {nxt}: {type(e).__name__}: {e}. Weights burn 100% until it is.", nxt)
                break
            nxt, n = add_days(nxt, 1), n + 1
        done = self.computed_days()
        return self.load_day(done[-1]) if done else None

    # ---------------- weights ----------------
    def current_weights(self, snap) -> tuple[dict[int, float], str]:
        burn = self.burn_uid(snap)
        if burn is None:
            return {}, "owner hotkey not registered"
        ready, done = self.ready_day(), self.computed_days()
        if self.cfg.SHADOW:
            return {burn: 1.0}, "shadow mode: 100% to the burn UID"
        if not done or done[-1] != ready:
            return {burn: 1.0}, f"pay day {ready} is not computed: 100% to the burn UID"
        res = DayResult.from_json(self.load_day(ready)["result"])
        if res.shadow:
            return {burn: 1.0}, f"pay day {ready} was computed in shadow mode: 100% to the burn UID"
        return weights(res, snap.uid_of(), burn, self.cfg, shadow=False), f"pay day {ready}"

    def maybe_set_weights(self, snap, force: bool = False) -> bool:
        last = int(self.meta.get("last_weights_block", -10**9))
        if not force and snap.block - last < self.cfg.WEIGHTS_INTERVAL_BLOCKS:
            return False
        if not force and snap.block - self._last_weights_try < self.cfg.WEIGHTS_RETRY_BLOCKS:
            return False
        w, note = self.current_weights(snap)
        if not w:
            return False
        self._last_weights_try = snap.block
        uids, vals = to_u16(w, self.burn_uid(snap))
        try:
            ok, msg = self.chain.set_weights(uids, vals)
        except Exception as e:   # btcli timeout or crash: log, retry after WEIGHTS_RETRY_BLOCKS
            ok, msg = False, f"set_weights raised {type(e).__name__}: {e}"
        with open(os.path.join(self.state_dir, "weights.jsonl"), "a") as f:
            f.write(json.dumps({"t": int(self.clock()), "block": snap.block, "uids": uids, "weights": vals, "ok": ok,
                                "shadow": self.cfg.SHADOW, "note": note, "msg": msg[-300:]}) + "\n")
        log.info("weights at block %s (%s): %s uids, burn %.4f, ok=%s", snap.block, note, len(uids),
                 w.get(self.burn_uid(snap), 0.0), ok)
        if ok:
            self.meta["last_weights_block"] = snap.block
            _write_json(self.meta_path, self.meta)
        return ok

    def publish(self, rec: dict, snap) -> None:
        try:
            board = leaderboard.build(rec, snap.uid_of(), self.cfg, self.alerts())
            _write_json(os.path.join(self.public_dir, "leaderboard.json"), board)
            with open(os.path.join(self.public_dir, "leaderboard.md"), "w", encoding="utf-8") as f:
                f.write(leaderboard.markdown(board))
        except Exception as e:   # never let the leaderboard stop the weights loop
            log.warning("leaderboard not written: %r", e)

    # ---------------- loop ----------------
    def step(self, force_weights: bool = False) -> bool:
        snap = self.chain.snapshot()
        rec = self.catch_up(snap)
        if rec is not None:
            self.publish(rec, snap)   # refresh alerts on the leaderboard
        return self.maybe_set_weights(snap, force=force_weights)

    def run(self) -> None:
        log.info("Fuse SN%s validator %s, shadow=%s, feeds %s", self.cfg.NETUID, __version__, self.cfg.SHADOW, self.cfg.API)
        while True:
            try:
                self.step()
            except Exception as e:
                log.error("step failed: %s: %s", type(e).__name__, e)
            time.sleep(self.cfg.LOOP_S)
