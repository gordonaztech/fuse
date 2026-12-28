"""The pay formula. Pure functions: no network, no chain, no clock. docs/incentive.md explains it in words.

Pay day T uses only ledger rows dated before T, so every input is complete when T starts.

  1. A payment clears on payment day + hold (card 45 days, crypto 7). Payments clearing on T are the day's sales.
  2. Refunds of that payment dated before T come off it. Nothing left = nothing earned.
  3. It counts only if it was made within 365 days of the customer's first payment.
  4. One customer counts for at most $500 per calendar month.
  5. Its code must belong to a partner whose signature verifies and whose hotkey is registered. If not: burned.
  6. The partner is owed RATE x the counted dollars, less refunds that arrived after clearing (those dated T-1),
     less any negative balance carried from earlier days.
  7. Dollars become alpha at the 7-day average alpha price.
  8. If all partners together are owed more than the pot, everyone is scaled down by the same factor.
  9. weight = alpha / miner slot. Everything else goes to UID 0 and is burned.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from .config import Config
from .days import DAY_MS, add_days, month_of
from .ledger import KINDS, Row


@dataclass
class DayResult:
    day: str
    shadow: bool
    price_usd: float
    scale: float = 1.0                                           # 1.0 unless the pot was exceeded
    codes: dict[str, dict] = field(default_factory=dict)         # code -> the per-code line (see score_day)
    hotkeys: dict[str, float] = field(default_factory=dict)      # hotkey -> alpha owed for the day, after scaling
    credited: dict[str, dict] = field(default_factory=dict)      # payment id -> {"code", "cents", "scale"}
    carry: dict[str, float] = field(default_factory=dict)        # code -> negative dollar balance carried forward
    unpaid: list[dict] = field(default_factory=list)             # cleared sales that earned nothing, with the reason
    notes: list[str] = field(default_factory=list)
    totals: dict = field(default_factory=dict)

    def to_json(self) -> dict:
        return {"day": self.day, "shadow": self.shadow, "price_usd": self.price_usd, "scale": self.scale,
                "codes": self.codes, "hotkeys": self.hotkeys, "credited": self.credited, "carry": self.carry,
                "unpaid": self.unpaid, "notes": self.notes, "totals": self.totals}

    @classmethod
    def from_json(cls, d: dict) -> "DayResult":
        return cls(**{k: d[k] for k in ("day", "shadow", "price_usd", "scale", "codes", "hotkeys", "credited", "carry",
                                        "unpaid", "notes", "totals")})


def _r(x: float, n: int = 6) -> float:
    return round(x + 0.0, n)


def score_day(day: str, rows: list[Row], partners: dict[str, str], registered: set[str], price_usd: float,
              carry_in: dict[str, float], credited_before: dict[str, dict], cfg: Config, shadow: bool = True) -> DayResult:
    """Compute pay day `day`.

    rows            every ledger row dated before `day` (later rows are ignored)
    partners        code -> hotkey, signatures already verified
    registered      hotkeys registered on the subnet
    price_usd       the 7-day average alpha price in dollars
    carry_in        code -> negative dollar balance from the previous pay day
    credited_before payment id -> {"code", "cents", "scale"} for payments credited on earlier pay days
    """
    if price_usd <= 0:
        raise ValueError("price_usd must be positive")
    res = DayResult(day=day, shadow=shadow, price_usd=price_usd)
    prev = add_days(day, -1)
    cap_cents = round(cfg.CUSTOMER_CAP_USD * 100)

    rows = sorted((r for r in rows if r.day < day), key=lambda r: (r.at, r.id))
    payments: dict[str, Row] = {}
    refunds: dict[str, list[Row]] = defaultdict(list)
    for r in rows:
        if r.is_refund:
            continue
        if r.id in payments:
            if r.day == prev:
                res.notes.append(f"row id {r.id} appears twice; the first is used")
            continue
        payments[r.id] = r
    for r in rows:
        if not r.is_refund:
            continue
        if r.refund_of not in payments or r.cents >= 0:
            if r.day == prev:
                res.notes.append(f"refund row {r.id} ignored: " + ("it is not negative" if r.cents >= 0 else f"no payment {r.refund_of!r}"))
            continue
        refunds[r.refund_of].append(r)

    def clear_day(p: Row) -> str | None:
        hold = cfg.hold_days(p.kind)
        return None if hold is None else add_days(p.day, hold)

    def refunded_cents(p: Row) -> int:      # every refund of p seen so far
        return sum(-x.cents for x in refunds.get(p.id, []))

    by_customer_month: dict[tuple[str, str], list[Row]] = defaultdict(list)
    for p in payments.values():
        by_customer_month[(p.customer, month_of(p.at))].append(p)

    # 1-5: sales clearing today
    gross_cents: dict[str, int] = defaultdict(int)       # code -> counted cents
    lines: dict[str, dict] = {}

    def line(code: str) -> dict:
        if code not in lines:
            lines[code] = {"hotkey": partners.get(code, ""), "sales": 0, "counted_usd": 0.0, "gross_usd": 0.0,
                           "deducted_usd": 0.0, "carry_in_usd": 0.0, "owed_usd": 0.0, "carry_out_usd": 0.0, "alpha": 0.0}
        return lines[code]

    for p in payments.values():
        cd = clear_day(p)
        if cd is None:
            if p.kind not in KINDS and add_days(p.day, 1) == day:
                res.notes.append(f"payment {p.id} has unknown kind {p.kind!r}; it never clears")
            continue
        if cd != day:
            continue
        net = max(0, p.cents - refunded_cents(p))
        why = ""
        counted = net
        if net == 0:
            why = "refunded before clearing"
        elif p.first and p.at - p.first > cfg.WINDOW_DAYS * DAY_MS:
            why, counted = f"more than {cfg.WINDOW_DAYS} days after the customer's first payment", 0
        else:
            earlier = sum(max(0, q.cents - refunded_cents(q)) for q in by_customer_month[(p.customer, month_of(p.at))]
                          if (q.at, q.id) < (p.at, p.id))
            counted = min(net, max(0, cap_cents - earlier))
            if counted == 0:
                why = f"customer is over the ${cfg.CUSTOMER_CAP_USD:g} monthly cap"
        hotkey = partners.get(p.code, "")
        if not why:
            if not p.code:
                why = "no partner code"
            elif not hotkey:
                why = "code has no partner with a valid signature"
            elif hotkey not in registered:
                why = "partner hotkey is not registered on the subnet"
        if why:
            res.unpaid.append({"id": p.id, "code": p.code, "usd": p.usd, "why": why})
            continue
        gross_cents[p.code] += counted
        ln = line(p.code)
        ln["sales"] += 1
        res.credited[p.id] = {"code": p.code, "cents": counted}
        if counted < net:
            res.notes.append(f"payment {p.id}: ${counted / 100:.2f} of ${net / 100:.2f} counted (customer monthly cap)")

    # 6: refunds that arrived yesterday for payments that had already cleared
    deducted: dict[str, float] = defaultdict(float)
    for pid, rs in refunds.items():
        for r in rs:
            if r.day != prev:
                continue
            p = payments[pid]
            cd = clear_day(p)
            if cd is None or cd > prev:
                continue                     # not cleared yet: handled as a refund before clearing
            c = credited_before.get(pid)
            if not c:
                continue                     # that payment never earned anything
            earlier = sum(-x.cents for x in rs if x.day >= cd and (x.at, x.id) < (r.at, r.id))
            take = min(-r.cents, max(0, int(c["cents"]) - earlier))
            if take > 0:
                deducted[c["code"]] += cfg.RATE * take / 100 * float(c.get("scale", 1.0))

    # balances per code
    owed: dict[str, float] = {}
    for code in sorted(set(gross_cents) | set(deducted) | set(carry_in)):
        ln = line(code)
        gross = cfg.RATE * gross_cents.get(code, 0) / 100
        net = gross + min(0.0, carry_in.get(code, 0.0)) - deducted.get(code, 0.0)
        ln.update(counted_usd=_r(gross_cents.get(code, 0) / 100), gross_usd=_r(gross), deducted_usd=_r(deducted.get(code, 0.0)),
                  carry_in_usd=_r(min(0.0, carry_in.get(code, 0.0))), owed_usd=_r(max(0.0, net)), carry_out_usd=_r(min(0.0, net)))
        owed[code] = max(0.0, net)
        if net < -1e-9:
            res.carry[code] = _r(net)

    # 7-8: dollars to alpha, then the pot ceiling
    total_alpha = sum(owed.values()) / price_usd
    pot = min(cfg.POT_ALPHA_PER_DAY, cfg.MINER_SLOT_ALPHA_DAY)
    res.scale = _r(pot / total_alpha, 9) if total_alpha > pot else 1.0
    for code, usd in owed.items():
        a = usd / price_usd * res.scale
        lines[code]["alpha"] = _r(a)
        hk = partners.get(code, "")
        if a > 0 and hk:
            res.hotkeys[hk] = _r(res.hotkeys.get(hk, 0.0) + a)
    for c in res.credited.values():
        c["scale"] = res.scale
    res.codes = {k: lines[k] for k in sorted(lines)}
    paid = sum(res.hotkeys.values())
    res.totals = {"sales": sum(ln["sales"] for ln in lines.values()), "counted_usd": _r(sum(gross_cents.values()) / 100),
                  "owed_usd": _r(sum(owed.values())), "alpha_before_pot": _r(total_alpha), "alpha": _r(paid),
                  "pot_alpha": pot, "burned_alpha": _r(cfg.MINER_SLOT_ALPHA_DAY - paid),
                  "unpaid_sales": len(res.unpaid), "unpaid_usd": _r(sum(u["usd"] for u in res.unpaid), 2)}
    return res


def weights(res: DayResult | None, uid_of: dict[str, int], burn_uid: int, cfg: Config, shadow: bool) -> dict[int, float]:
    """uid -> weight, summing to 1. In shadow mode, or with no result, everything goes to the burn UID."""
    w: dict[int, float] = {}
    if res is not None and not shadow and not res.shadow:
        for hk, alpha in sorted(res.hotkeys.items()):
            uid = uid_of.get(hk)
            if uid is None or uid == burn_uid or alpha <= 0:
                continue                     # deregistered since the day was computed: burned
            w[uid] = w.get(uid, 0.0) + alpha / cfg.MINER_SLOT_ALPHA_DAY
        total = sum(w.values())
        if total > 1.0:                      # cannot happen while the pot is below the slot; never pay more than all
            w = {u: v / total for u, v in w.items()}
    w[burn_uid] = max(0.0, 1.0 - sum(w.values()))
    return w


def to_u16(w: dict[int, float], burn_uid: int) -> tuple[list[int], list[int]]:
    """Integer weights that sum to 65535. Partner weights are rounded down; the burn UID takes the remainder."""
    vals = {u: int(v * 65535) for u, v in w.items() if u != burn_uid}
    vals = {u: v for u, v in vals.items() if v > 0}
    vals[burn_uid] = 65535 - sum(vals.values())
    uids = sorted(vals)
    return uids, [vals[u] for u in uids]
