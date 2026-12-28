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
def test_card_clears_on_day_45_only(cfg):
    rows = [pay(1, 10, "2026-11-13")]
    assert run("2026-12-27", rows, cfg).hotkeys == {}
    r = run("2026-12-28", rows, cfg)
    assert r.codes["AAAA2222"]["owed_usd"] == 3.0           # 30 cents per dollar
    assert r.hotkeys == {A: 6.0}                             # $3.00 at $0.50
    assert run("2026-12-29", rows, cfg).hotkeys == {}        # paid once, never again


def test_crypto_clears_on_day_7(cfg):
    rows = [pay(1, 10, "2026-12-21", kind="crypto")]
    assert run("2026-12-27", rows, cfg).hotkeys == {}
    assert run("2026-12-28", rows, cfg).hotkeys == {A: 6.0}


def test_unknown_kind_never_clears(cfg):
    rows = [pay(1, 10, "2026-12-21", kind="wire")]
    for d in ("2026-12-22", "2026-12-28", "2027-02-04"):
        assert run(d, rows, cfg).hotkeys == {}


# ---- 12-month window ----
def test_window_365_days_from_first_payment(cfg):
    first = ms("2025-11-13")
    inside = pay(1, 10, "2026-11-13", first=first)           # exactly 365 days later: counts
    outside = pay(2, 10, "2026-11-14", first=first)          # 366 days later: does not
    assert run("2026-12-28", [inside, outside], cfg).hotkeys == {A: 6.0}
    r = run("2026-12-29", [inside, outside], cfg)
    assert r.hotkeys == {} and "365 days" in r.unpaid[0]["why"]


# ---- refunds ----
def test_refund_before_clearing_cancels(cfg):
    rows = [pay(1, 10, "2026-11-13"), refund(1, 1, 10, "2026-12-27")]     # the day before it clears
    r = run("2026-12-28", rows, cfg)
    assert r.hotkeys == {} and r.unpaid[0]["why"] == "refunded before clearing" and r.credited == {}


def test_partial_refund_before_clearing(cfg):
    rows = [pay(1, 10, "2026-11-13"), refund(1, 1, 4, "2026-11-20")]
    assert run("2026-12-28", rows, cfg).codes["AAAA2222"]["counted_usd"] == 6.0


def test_refund_after_clearing_is_deducted_from_later_earnings(cfg):
    rows = [pay(1, 10, "2026-11-13"), refund(1, 1, 10, "2026-12-30"),       # refund 2 days after clearing
            pay(2, 20, "2026-11-16", cust="other")]                          # clears 2026-12-31
    d28 = run("2026-12-28", rows, cfg)
    assert d28.hotkeys == {A: 6.0}                                           # paid in full: the refund is in the future
    d31 = run("2026-12-31", rows, cfg, credited=d28.credited)
    ln = d31.codes["AAAA2222"]
    assert ln["gross_usd"] == 6.0 and ln["deducted_usd"] == 3.0 and ln["owed_usd"] == 3.0
    assert d31.hotkeys == {A: 6.0} and d31.carry == {}


def test_refund_after_clearing_carries_a_negative_balance(cfg):
    rows = [pay(1, 10, "2026-11-13"), refund(1, 1, 10, "2026-12-30"), pay(2, 4, "2026-11-17", cust="x"), pay(3, 20, "2026-11-18", cust="y")]
    d28 = run("2026-12-28", rows, cfg)
    d31 = run("2026-12-31", rows, cfg, credited=d28.credited)               # nothing clears, $3.00 deducted
    assert d31.hotkeys == {} and d31.carry == {"AAAA2222": -3.0}
    d01 = run("2027-01-01", rows, cfg, carry=d31.carry, credited=d28.credited)   # earns $1.20, still owes $1.80
    assert d01.hotkeys == {} and d01.carry == {"AAAA2222": -1.8}
    d02 = run("2027-01-02", rows, cfg, carry=d01.carry, credited=d28.credited)   # earns $6.00, clear of debt
    assert d02.codes["AAAA2222"]["owed_usd"] == 4.2 and d02.carry == {}


def test_refund_cannot_take_back_more_than_was_counted(cfg):
    rows = [pay(1, 10, "2026-11-13"), refund(1, 1, 8, "2026-12-30", hour=1), refund(2, 1, 8, "2026-12-30", hour=2)]
    d28 = run("2026-12-28", rows, cfg)
    assert run("2026-12-31", rows, cfg, credited=d28.credited).carry == {"AAAA2222": -3.0}   # $10 in all, not $16


def test_refund_of_a_payment_that_never_earned_deducts_nothing(cfg):
    rows = [pay(1, 10, "2026-11-13", code="NOBODY22"), refund(1, 1, 10, "2026-12-30")]
    d28 = run("2026-12-28", rows, cfg)
    assert run("2026-12-31", rows, cfg, credited=d28.credited).carry == {}


# ---- customer cap ----
def test_customer_cap_500_per_calendar_month(cfg):
    rows = [pay(1, 300, "2026-11-10", cust="big"), pay(2, 300, "2026-11-13", cust="big"), pay(3, 300, "2026-11-14", cust="big"),
            pay(4, 300, "2026-12-01", cust="big")]
    assert run("2026-12-25", rows, cfg, price=1).codes["AAAA2222"]["counted_usd"] == 300
    assert run("2026-12-28", rows, cfg, price=1).codes["AAAA2222"]["counted_usd"] == 200       # 500 - 300
    r = run("2026-12-29", rows, cfg, price=1)
    assert r.hotkeys == {} and "cap" in r.unpaid[0]["why"]
    assert run("2027-01-15", rows, cfg, price=1).codes["AAAA2222"]["counted_usd"] == 300       # new month, new cap


def test_cap_is_per_customer_not_per_partner(cfg):
    rows = [pay(i, 400, "2026-11-13", cust=f"c{i}") for i in range(3)]
    assert run("2026-12-28", rows, cfg, price=10).codes["AAAA2222"]["counted_usd"] == 1200


# ---- pot ceiling ----
def test_pot_scales_everyone_by_the_same_factor(cfg):
    rows = [pay(i, 500, "2026-11-13", code="AAAA2222") for i in range(6)] + [pay(9, 500, "2026-11-13", code="BBBB3333")]
    r = run("2026-12-28", rows, cfg, price=0.5)       # owed $900 + $150 = 2,100 alpha, pot 600
    assert r.scale == pytest.approx(600 / 2100)
    assert r.hotkeys[A] == pytest.approx(600 * 6 / 7, abs=1e-4) and r.hotkeys[B] == pytest.approx(600 / 7, abs=1e-4)
    assert sum(r.hotkeys.values()) == pytest.approx(600, abs=1e-4)
    w = weights(r, {A: 1, B: 2}, 0, cfg, shadow=False)
    assert w[0] == pytest.approx(1 - 600 / 2376) and sum(w.values()) == pytest.approx(1)


def test_under_the_pot_nobody_is_scaled(cfg):
    r = run("2026-12-28", [pay(1, 100, "2026-11-13")], cfg)
    assert r.scale == 1.0 and r.hotkeys == {A: 60.0}


# ---- who is paid ----
def test_unregistered_hotkey_is_burned(cfg):
    r = run("2026-12-28", [pay(1, 10, "2026-11-13")], cfg, reg={B})
    assert r.hotkeys == {} and "not registered" in r.unpaid[0]["why"]
    assert weights(r, {B: 2}, 0, cfg, shadow=False) == {0: 1.0}


def test_code_without_partner_earns_nothing(cfg):
    r = run("2026-12-28", [pay(1, 10, "2026-11-13", code="ZZZZ9999"), pay(2, 10, "2026-11-13", code="")], cfg)
    assert r.hotkeys == {} and len(r.unpaid) == 2


def test_hotkey_with_several_codes_gets_them_all(cfg):
    r = run("2026-12-28", [pay(1, 10, "2026-11-13"), pay(2, 10, "2026-11-13", code="BBBB3333")], cfg,
            partners={"AAAA2222": A, "BBBB3333": A})
    assert r.hotkeys == {A: 12.0}


def test_hotkey_deregistered_after_the_day_was_computed_is_burned(cfg):
    r = run("2026-12-28", [pay(1, 10, "2026-11-13")], cfg)
    assert weights(r, {}, 0, cfg, shadow=False) == {0: 1.0}


# ---- weights ----
def test_weight_is_alpha_over_slot_and_rest_is_burned(cfg):
    r = run("2026-12-28", [pay(1, 100, "2026-11-13")], cfg)          # 60 alpha
    w = weights(r, {A: 5}, 0, cfg, shadow=False)
    assert w[5] == pytest.approx(60 / 2376) and w[0] == pytest.approx(1 - 60 / 2376)
    uids, vals = to_u16(w, 0)
    assert uids == [0, 5] and sum(vals) == 65535 and vals[1] == int(60 / 2376 * 65535)


def test_shadow_sends_everything_to_uid_0(cfg):
    r = run("2026-12-28", [pay(1, 100, "2026-11-13")], cfg, shadow=True)
    assert r.hotkeys == {A: 60.0}                                    # the leaderboard still shows what would be earned
    assert weights(r, {A: 5}, 0, cfg, shadow=True) == {0: 1.0}
    assert weights(r, {A: 5}, 0, cfg, shadow=False) == {0: 1.0}      # a shadow day is never paid, whatever the flag
    assert weights(None, {A: 5}, 0, cfg, shadow=False) == {0: 1.0}


def test_same_inputs_same_answer_in_any_row_order(cfg):
    rows = [pay(1, 10, "2026-11-13"), pay(2, 300, "2026-11-13", cust="c1", hour=13), pay(3, 300, "2026-11-13", cust="c1", hour=14),
            refund(1, 1, 2, "2026-11-20"), pay(4, 7, "2026-12-21", kind="crypto", code="BBBB3333")]
    a = run("2026-12-28", rows, cfg).to_json()
    assert a == run("2026-12-28", list(reversed(rows)), cfg).to_json()
    assert a == run("2026-12-28", rows + [pay(99, 50, "2026-12-28")], cfg).to_json()     # later rows change nothing
