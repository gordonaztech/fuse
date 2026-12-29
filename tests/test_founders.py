"""Founders: bought alpha with TAO on the hotkey, kept it. No network."""
import json

from fusesn.founders import FileTrades, TaoswapTrades, TradesError, advance

H1, H2, H3 = "hotkey1", "hotkey2", "hotkey3"
REG = {H1, H2, H3}
START = "2026-12-30"
RAO = 10**9


def leg(day, hotkey, alpha, side="buy", op=None, block=100, cp_netuid=None, cp_hotkey=None):
    return {"day": day, "block": block, "side": side, "operation": op or ("add" if side == "buy" else "remove"), "hotkey": hotkey,
            "coldkey": "ck_" + hotkey, "alpha": int(alpha * RAO), "counterparty_netuid": cp_netuid, "counterparty_hotkey": cp_hotkey}


def run(day, pool, cfg, prev=None, moves=None, earned=None, price=0.5, reg=REG):
    return advance(prev, day, START, FileTrades(data={"pool": pool, "moves": moves or {}}), price, reg, earned or {}, cfg)


def test_a_100_dollar_buy_makes_a_founder_the_next_day(cfg):
    pool = [leg("2026-12-30", H1, 200)]                                   # 200 alpha at $0.50 = $100
    assert run("2026-12-30", pool, cfg)["founders"] == {}                 # the day is not over yet
    b = run("2026-12-31", pool, cfg)
    assert b["founders"] == {H1: {"since": "2026-12-31", "alpha": 200.0}} and b["need_alpha"] == 200.0
    assert b["nets"][H1] == {"bought": 200.0, "sold": 0.0, "moved_off": 0.0, "earned": 0.0, "net": 200.0}


def test_too_small_a_buy_or_a_buy_before_the_start_does_not_count(cfg):
    assert run("2026-12-31", [leg("2026-12-30", H1, 199)], cfg)["founders"] == {}
    assert run("2026-12-31", [leg("2026-12-29", H1, 500)], cfg)["founders"] == {}
    assert run("2026-12-31", [leg("2026-12-30", "not_registered", 500)], cfg)["founders"] == {}


def test_several_buys_add_up_and_a_swap_in_from_another_subnet_counts(cfg):
    pool = [leg("2026-12-30", H1, 120), leg("2026-12-31", H1, 80, op="swap", cp_netuid=24)]
    assert run("2027-01-01", pool, cfg)["founders"][H1]["since"] == "2027-01-01"


def test_alpha_moved_in_from_another_hotkey_is_not_a_buy(cfg):
    moves = {H1: [leg("2026-12-30", H1, 500, side="buy", op="move", cp_netuid=47, cp_hotkey=H2)]}
    assert run("2026-12-31", [], cfg, moves=moves)["founders"] == {}


def test_the_amount_is_fixed_when_the_price_moves(cfg):
    pool = [leg("2026-12-30", H1, 200)]
    b = run("2026-12-31", pool, cfg)
    later = run("2027-01-05", pool, cfg, prev=b, price=0.25)              # $100 is now 400 alpha
    assert later["need_alpha"] == 400.0 and later["founders"][H1]["alpha"] == 200.0 and later["lost"] == {}


def test_selling_it_ends_founder_status_for_good(cfg):
    pool = [leg("2026-12-30", H1, 200)]
    b = run("2026-12-31", pool, cfg)
    pool += [leg("2027-01-02", H1, 1, side="sell")]
    b = run("2027-01-03", pool, cfg, prev=b)
    assert b["founders"] == {} and b["lost"] == {H1: "2027-01-03"}
    pool += [leg("2027-01-04", H1, 900)]                                  # buying again does not bring it back
    b = run("2027-01-05", pool, cfg, prev=b)
    assert b["founders"] == {} and b["lost"] == {H1: "2027-01-03"}


def test_moving_it_to_another_hotkey_ends_founder_status(cfg):
    pool = [leg("2026-12-30", H1, 200)]
    b = run("2026-12-31", pool, cfg)
    moves = {H1: [leg("2027-01-02", H1, 50, side="sell", op="move", cp_netuid=47, cp_hotkey=H2)]}
    assert run("2027-01-03", pool, cfg, prev=b, moves=moves)["lost"] == {H1: "2027-01-03"}


def test_selling_what_the_subnet_paid_you_is_allowed(cfg):
    pool = [leg("2026-12-30", H1, 200)]
    b = run("2026-12-31", pool, cfg)
    pool += [leg("2027-01-02", H1, 30, side="sell")]
    assert run("2027-01-03", pool, cfg, prev=b, earned={H1: 30.0})["founders"].keys() == {H1}
    assert run("2027-01-03", pool, cfg, prev=b, earned={H1: 29.0})["founders"] == {}


def test_places_are_limited_and_go_to_the_earliest_buyer(cfg):
    cfg.FOUNDER_SLOTS = 2
    pool = [leg("2026-12-30", H3, 200, block=30), leg("2026-12-30", H1, 200, block=10), leg("2026-12-30", H2, 200, block=20)]
    b = run("2026-12-31", pool, cfg)
    assert set(b["founders"]) == {H1, H2}
    pool += [leg("2026-12-31", H1, 200, side="sell")]                     # a place opens again when a founder leaves
    b = run("2027-01-01", pool, cfg, prev=b)
    assert set(b["founders"]) == {H2, H3} and H1 in b["lost"]


def test_founders_can_be_switched_off(cfg):
    cfg.FOUNDER_SLOTS = 0
    assert run("2026-12-31", [leg("2026-12-30", H1, 200)], cfg)["founders"] == {}


def test_taoswap_reader_pages_and_uses_an_exclusive_end_date(cfg):
    seen = []

    def get(url):
        seen.append(url)
        row = {"block": 5, "success": True, "side": "buy", "operation": "add", "hotkey": H1, "coldkey": "c", "alpha": 2 * RAO,
               "counterparty_netuid": None, "counterparty_hotkey": None}
        if "before=" not in url:
            return json.dumps({"results": [row], "pagination": {"has_next": True, "next_before": "5-1"}})
        return json.dumps({"results": [row], "pagination": {"has_next": False, "next_before": None}})

    t = TaoswapTrades(cfg, get=get)
    rows = t.pool(47, "2026-12-30", "2026-12-31")
    assert [r["alpha"] for r in rows] == [2.0, 2.0] and len(seen) == 2
    assert "netuid=47" in seen[0] and "date_from=2026-12-30" in seen[0] and "date_to=2026-12-31" in seen[0] and "success=true" in seen[0]
    t.moves(47, H1, "2026-12-30", "2026-12-31")
    assert "side=move" in seen[-1] and "hotkey=" + H1 in seen[-1]


def test_taoswap_reader_raises_on_a_bad_answer(cfg):
    import pytest
    with pytest.raises(TradesError):
        TaoswapTrades(cfg, get=lambda url: '{"error": true, "message": "no"}').pool(47, "2026-12-30", "2026-12-31")
    with pytest.raises(TradesError):
        TaoswapTrades(cfg, get=lambda url: "not json").pool(47, "2026-12-30", "2026-12-31")
