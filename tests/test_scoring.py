"""The pay formula, rule by rule. No network, no chain, no signature library."""
import pytest

from conftest import ms, pay, refund
from fusesn.scoring import score_day, to_u16, weights

A, B = "hotkeyA", "hotkeyB"
PARTNERS = {"AAAA2222": A, "BBBB3333": B}
REG = {A, B}


def run(day, rows, cfg, price=0.5, carry=None, credited=None, partners=PARTNERS, reg=REG, shadow=False):
    return score_day(day, rows, partners, reg, price, carry or {}, credited or {}, cfg, shadow=shadow)


# ---- clearing holds ----
def test_card_clears_on_day_30_only(cfg):
    rows = [pay(1, 10, "2026-11-28")]
    assert run("2026-12-27", rows, cfg).hotkeys == {}
    r = run("2026-12-28", rows, cfg)
    assert r.codes["AAAA2222"]["owed_usd"] == 3.0           # 30 cents per dollar
    assert r.hotkeys == {A: 6.0}                             # $3.00 at $0.50
    assert run("2026-12-29", rows, cfg).hotkeys == {}        # paid once, never again


def test_crypto_clears_the_next_day_in_full(cfg):
    rows = [pay(1, 10, "2026-12-27", kind="crypto")]
    assert run("2026-12-27", rows, cfg).hotkeys == {}
    assert run("2026-12-28", rows, cfg).hotkeys == {A: 6.0}


def test_unknown_kind_never_clears(cfg):
    rows = [pay(1, 10, "2026-12-21", kind="wire")]
    for d in ("2026-12-22", "2026-12-28", "2027-02-04"):
        assert run(d, rows, cfg).hotkeys == {}


# ---- no time limit ----
def test_a_customer_keeps_counting_for_as_long_as_they_pay(cfg):
    old = pay(1, 10, "2026-11-28", first=ms("2020-01-01"))    # a customer of almost seven years
    assert run("2026-12-28", [old], cfg).hotkeys == {A: 6.0}


# ---- early share of a card payment ----
def test_card_pays_15_cents_the_next_day_and_the_rest_when_it_clears(cfg):
    rows = [pay(1, 10, "2026-12-27")]
    d28 = run("2026-12-28", rows, cfg)
    assert d28.codes["AAAA2222"]["owed_usd"] == 1.5 and d28.hotkeys == {A: 3.0}
    assert d28.credited == {"p1:early": {"code": "AAAA2222", "cents": 1000, "usd": 1.5, "scale": 1.0}}
    assert run("2026-12-29", rows, cfg, credited=d28.credited).hotkeys == {}
    d26 = run("2027-01-26", rows, cfg, credited=d28.credited)
    assert d26.codes["AAAA2222"]["owed_usd"] == 1.5 and d26.hotkeys == {A: 3.0}       # 30 cents per dollar in all
    assert d26.credited["p1"]["cents"] == 1000


def test_refund_after_the_early_share_is_owed_back(cfg):
    rows = [pay(1, 10, "2026-12-27"), refund(1, 1, 10, "2027-01-05")]
    d28 = run("2026-12-28", rows, cfg)
    d26 = run("2027-01-26", rows, cfg, credited=d28.credited)
    assert d26.hotkeys == {} and d26.carry == {"AAAA2222": -1.5} and d26.unpaid[0]["why"] == "refunded before clearing"


def test_partial_refund_after_the_early_share(cfg):
    rows = [pay(1, 10, "2026-12-27"), refund(1, 1, 4, "2027-01-05")]
    d28 = run("2026-12-28", rows, cfg)
    d26 = run("2027-01-26", rows, cfg, credited=d28.credited)
    assert d26.codes["AAAA2222"]["owed_usd"] == pytest.approx(0.3)                     # 30% of $6 less the $1.50 paid early


def test_refund_on_the_payment_day_means_no_early_share(cfg):
    rows = [pay(1, 10, "2026-12-27", hour=9), refund(1, 1, 10, "2026-12-27", hour=15)]
    d28 = run("2026-12-28", rows, cfg)
    assert d28.hotkeys == {} and d28.credited == {}


def test_no_early_share_without_a_registered_partner_then_all_of_it_on_clearing(cfg):
    rows = [pay(1, 10, "2026-12-27")]
    d28 = run("2026-12-28", rows, cfg, reg=set())
    assert d28.hotkeys == {} and d28.credited == {} and d28.unpaid == []
    assert run("2027-01-26", rows, cfg, credited=d28.credited).hotkeys == {A: 6.0}


def test_early_share_respects_the_customer_cap(cfg):
    rows = [pay(1, 400, "2026-12-27", cust="big", hour=9), pay(2, 400, "2026-12-27", cust="big", hour=10)]
    assert run("2026-12-28", rows, cfg).codes["AAAA2222"]["early_usd"] == 500


def test_no_early_share_when_the_early_rate_is_off(cfg):
    cfg.CARD_EARLY_RATE = 0.0
    rows = [pay(1, 10, "2026-12-27")]
    assert run("2026-12-28", rows, cfg).hotkeys == {}
    assert run("2027-01-26", rows, cfg).hotkeys == {A: 6.0}


# ---- refunds ----
def test_refund_before_clearing_cancels(cfg):
    rows = [pay(1, 10, "2026-11-28"), refund(1, 1, 10, "2026-12-27")]     # the day before it clears
    r = run("2026-12-28", rows, cfg)
    assert r.hotkeys == {} and r.unpaid[0]["why"] == "refunded before clearing" and r.credited == {}


def test_partial_refund_before_clearing(cfg):
    rows = [pay(1, 10, "2026-11-28"), refund(1, 1, 4, "2026-12-05")]
    assert run("2026-12-28", rows, cfg).codes["AAAA2222"]["counted_usd"] == 6.0


def test_refund_after_clearing_is_deducted_from_later_earnings(cfg):
    rows = [pay(1, 10, "2026-11-28"), refund(1, 1, 10, "2026-12-30"),       # refund 2 days after clearing
            pay(2, 20, "2026-12-01", cust="other")]                          # clears 2026-12-31
    d28 = run("2026-12-28", rows, cfg)
    assert d28.hotkeys == {A: 6.0}                                           # paid in full: the refund is in the future
    d31 = run("2026-12-31", rows, cfg, credited=d28.credited)
    ln = d31.codes["AAAA2222"]
    assert ln["gross_usd"] == 6.0 and ln["deducted_usd"] == 3.0 and ln["owed_usd"] == 3.0
    assert d31.hotkeys == {A: 6.0} and d31.carry == {}


def test_refund_after_clearing_carries_a_negative_balance(cfg):
    rows = [pay(1, 10, "2026-11-28"), refund(1, 1, 10, "2026-12-30"), pay(2, 4, "2026-12-02", cust="x"), pay(3, 20, "2026-12-03", cust="y")]
    d28 = run("2026-12-28", rows, cfg)
    d31 = run("2026-12-31", rows, cfg, credited=d28.credited)               # nothing clears, $3.00 deducted
    assert d31.hotkeys == {} and d31.carry == {"AAAA2222": -3.0}
    d01 = run("2027-01-01", rows, cfg, carry=d31.carry, credited=d28.credited)   # earns $1.20, still owes $1.80
    assert d01.hotkeys == {} and d01.carry == {"AAAA2222": -1.8}
    d02 = run("2027-01-02", rows, cfg, carry=d01.carry, credited=d28.credited)   # earns $6.00, clear of debt
    assert d02.codes["AAAA2222"]["owed_usd"] == 4.2 and d02.carry == {}


def test_refund_cannot_take_back_more_than_was_counted(cfg):
    rows = [pay(1, 10, "2026-11-28"), refund(1, 1, 8, "2026-12-30", hour=1), refund(2, 1, 8, "2026-12-30", hour=2)]
    d28 = run("2026-12-28", rows, cfg)
    assert run("2026-12-31", rows, cfg, credited=d28.credited).carry == {"AAAA2222": -3.0}   # $10 in all, not $16


def test_refund_of_a_payment_that_never_earned_deducts_nothing(cfg):
    rows = [pay(1, 10, "2026-11-28", code="NOBODY22"), refund(1, 1, 10, "2026-12-30")]
    d28 = run("2026-12-28", rows, cfg)
    assert run("2026-12-31", rows, cfg, credited=d28.credited).carry == {}


# ---- customer cap ----
def test_customer_cap_500_per_calendar_month(cfg):
    rows = [pay(1, 300, "2026-11-25", cust="big"), pay(2, 300, "2026-11-28", cust="big"), pay(3, 300, "2026-11-29", cust="big"),
            pay(4, 300, "2026-12-16", cust="big")]
    assert run("2026-12-25", rows, cfg, price=1).codes["AAAA2222"]["counted_usd"] == 300
    assert run("2026-12-28", rows, cfg, price=1).codes["AAAA2222"]["counted_usd"] == 200       # 500 - 300
    r = run("2026-12-29", rows, cfg, price=1)
    assert r.hotkeys == {} and "cap" in r.unpaid[0]["why"]
    assert run("2027-01-15", rows, cfg, price=1).codes["AAAA2222"]["counted_usd"] == 300       # new month, new cap


def test_cap_is_per_customer_not_per_partner(cfg):
    rows = [pay(i, 400, "2026-11-28", cust=f"c{i}") for i in range(3)]
    assert run("2026-12-28", rows, cfg, price=10).codes["AAAA2222"]["counted_usd"] == 1200


# ---- the only ceiling is the miner emission ----
def test_pay_follows_sales_with_no_daily_pot(cfg):
    rows = [pay(i, 500, "2026-11-28", code="AAAA2222") for i in range(6)] + [pay(9, 500, "2026-11-28", code="BBBB3333")]
    r = run("2026-12-28", rows, cfg, price=0.5)       # owed $900 + $150 = 2,100 alpha: paid in full
    assert r.scale == 1.0 and r.hotkeys == {A: 1800.0, B: 300.0}
    w = weights(r, {A: 1, B: 2}, 0, cfg, shadow=False)
    assert w[0] == pytest.approx(1 - 2100 / 2376) and sum(w.values()) == pytest.approx(1)


def test_above_the_miner_emission_everyone_is_scaled_by_the_same_factor(cfg):
    rows = [pay(i, 500, "2026-11-28", code="AAAA2222") for i in range(8)] + [pay(i, 500, "2026-11-28", code="BBBB3333") for i in (8, 9)]
    r = run("2026-12-28", rows, cfg, price=0.5)       # owed $1,200 + $300 = 3,000 alpha, miner emission 2,376
    assert r.scale == pytest.approx(2376 / 3000)
    assert r.hotkeys[A] == pytest.approx(2376 * 0.8, abs=1e-4) and r.hotkeys[B] == pytest.approx(2376 * 0.2, abs=1e-4)
    w = weights(r, {A: 1, B: 2}, 0, cfg, shadow=False)
    assert w[0] == pytest.approx(0, abs=1e-6) and sum(w.values()) == pytest.approx(1)


def test_under_the_ceiling_nobody_is_scaled(cfg):
    r = run("2026-12-28", [pay(1, 100, "2026-11-28")], cfg)
    assert r.scale == 1.0 and r.hotkeys == {A: 60.0}


# ---- who is paid ----
def test_unregistered_hotkey_is_burned(cfg):
    r = run("2026-12-28", [pay(1, 10, "2026-11-28")], cfg, reg={B})
    assert r.hotkeys == {} and "not registered" in r.unpaid[0]["why"]
    assert weights(r, {B: 2}, 0, cfg, shadow=False) == {0: 1.0}


def test_code_without_partner_earns_nothing(cfg):
    r = run("2026-12-28", [pay(1, 10, "2026-11-28", code="ZZZZ9999"), pay(2, 10, "2026-11-28", code="")], cfg)
    assert r.hotkeys == {} and len(r.unpaid) == 2


def test_hotkey_with_several_codes_gets_them_all(cfg):
    r = run("2026-12-28", [pay(1, 10, "2026-11-28"), pay(2, 10, "2026-11-28", code="BBBB3333")], cfg,
            partners={"AAAA2222": A, "BBBB3333": A})
    assert r.hotkeys == {A: 12.0}


def test_hotkey_deregistered_after_the_day_was_computed_is_burned(cfg):
    r = run("2026-12-28", [pay(1, 10, "2026-11-28")], cfg)
    assert weights(r, {}, 0, cfg, shadow=False) == {0: 1.0}


# ---- weights ----
def test_weight_is_alpha_over_slot_and_rest_is_burned(cfg):
    r = run("2026-12-28", [pay(1, 100, "2026-11-28")], cfg)          # 60 alpha
    w = weights(r, {A: 5}, 0, cfg, shadow=False)
    assert w[5] == pytest.approx(60 / 2376) and w[0] == pytest.approx(1 - 60 / 2376)
    uids, vals = to_u16(w, 0)
    assert uids == [0, 5] and sum(vals) == 65535 and vals[1] == int(60 / 2376 * 65535)


def test_shadow_sends_everything_to_uid_0(cfg):
    r = run("2026-12-28", [pay(1, 100, "2026-11-28")], cfg, shadow=True)
    assert r.hotkeys == {A: 60.0}                                    # the leaderboard still shows what would be earned
    assert weights(r, {A: 5}, 0, cfg, shadow=True) == {0: 1.0}
    assert weights(r, {A: 5}, 0, cfg, shadow=False) == {0: 1.0}      # a shadow day is never paid, whatever the flag
    assert weights(None, {A: 5}, 0, cfg, shadow=False) == {0: 1.0}


def test_same_inputs_same_answer_in_any_row_order(cfg):
    rows = [pay(1, 10, "2026-11-28"), pay(2, 300, "2026-11-28", cust="c1", hour=13), pay(3, 300, "2026-11-28", cust="c1", hour=14),
            refund(1, 1, 2, "2026-12-05"), pay(4, 7, "2026-12-27", kind="crypto", code="BBBB3333")]
    a = run("2026-12-28", rows, cfg).to_json()
    assert a == run("2026-12-28", list(reversed(rows)), cfg).to_json()
    assert a == run("2026-12-28", rows + [pay(99, 50, "2026-12-28")], cfg).to_json()     # later rows change nothing


# ---- holding rate ----
def hrun(day, rows, cfg, holders, **kw):
    return score_day(day, rows, PARTNERS, REG, 0.5, kw.get("carry") or {}, kw.get("credited") or {}, cfg, shadow=False, holders=holders)


def test_a_holder_is_paid_40_cents_and_others_30(cfg):
    rows = [pay(1, 10, "2026-12-27", kind="crypto"), pay(2, 10, "2026-12-27", kind="crypto", code="BBBB3333")]
    r = hrun("2026-12-28", rows, cfg, {A})
    assert r.codes["AAAA2222"]["owed_usd"] == 4.0 and r.codes["BBBB3333"]["owed_usd"] == 3.0
    assert r.codes["AAAA2222"]["rate"] == 0.4 and r.credited["p1"]["rate"] == 0.4 and r.totals["holders_paid"] == 1


def test_holding_rate_on_a_card_comes_when_it_clears(cfg):
    rows = [pay(1, 10, "2026-12-27")]
    d28 = hrun("2026-12-28", rows, cfg, {A})
    assert d28.codes["AAAA2222"]["owed_usd"] == 1.5                                    # the early share is 15 cents for all
    d26 = hrun("2027-01-26", rows, cfg, {A}, credited=d28.credited)
    assert d26.codes["AAAA2222"]["owed_usd"] == 2.5                                    # 40 cents in all
    assert hrun("2027-01-26", rows, cfg, set(), credited=d28.credited).codes["AAAA2222"]["owed_usd"] == 1.5   # sold: 30 in all


def test_refund_after_clearing_takes_back_the_rate_that_was_paid(cfg):
    rows = [pay(1, 10, "2026-12-27", kind="crypto"), refund(1, 1, 10, "2026-12-30")]
    d28 = hrun("2026-12-28", rows, cfg, {A})
    assert hrun("2026-12-31", rows, cfg, set(), credited=d28.credited).carry == {"AAAA2222": -4.0}


def test_holding_rate_can_be_switched_off(cfg):
    cfg.HOLD_RATE = 0.0
    assert hrun("2026-12-28", [pay(1, 10, "2026-12-27", kind="crypto")], cfg, {A}).codes["AAAA2222"]["owed_usd"] == 3.0


# ---- founders ----
def frun(day, rows, cfg, holders, founders, **kw):
    return score_day(day, rows, PARTNERS, REG, 0.5, kw.get("carry") or {}, kw.get("credited") or {}, cfg, shadow=False,
                     holders=holders, founders=founders)


def test_a_founder_gets_5_cents_on_top_of_either_rate(cfg):
    rows = [pay(1, 10, "2026-12-27", kind="crypto"), pay(2, 10, "2026-12-27", kind="crypto", code="BBBB3333")]
    r = frun("2026-12-28", rows, cfg, {A}, {A, B})
    assert r.codes["AAAA2222"]["owed_usd"] == 4.5 and r.codes["BBBB3333"]["owed_usd"] == 3.5      # holding, not holding
    assert r.codes["AAAA2222"]["rate"] == 0.45 and r.credited["p2"]["rate"] == 0.35 and r.totals["founders_paid"] == 2


def test_founder_bonus_on_a_card_comes_when_it_clears(cfg):
    rows = [pay(1, 10, "2026-12-27")]
    d28 = frun("2026-12-28", rows, cfg, set(), {A})
    assert d28.codes["AAAA2222"]["owed_usd"] == 1.5                                    # the early share is 15 cents for all
    assert frun("2027-01-26", rows, cfg, set(), {A}, credited=d28.credited).codes["AAAA2222"]["owed_usd"] == 2.0   # 35 in all


def test_founder_bonus_can_be_switched_off(cfg):
    cfg.FOUNDER_BONUS = 0.0
    assert frun("2026-12-28", [pay(1, 10, "2026-12-27", kind="crypto")], cfg, set(), {A}).codes["AAAA2222"]["owed_usd"] == 3.0
