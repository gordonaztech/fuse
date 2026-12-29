"""End to end on the demo fixture: feeds from files, a mock chain, a fixed price, real signatures."""
import json
import os
import shutil

import pytest

from conftest import DEMO, ms, needs_sig
from fusesn import sig
from fusesn.chain import BtcliChain, FileChain, MockChain
from fusesn.config import Config
from fusesn.feeds import FileFeeds
from fusesn.founders import FileTrades, TradesError
from fusesn.ledger import parse_row, rows_hash
from fusesn.price import FixedPrice
from fusesn.validator import Validator

pytestmark = needs_sig
ORDER = ("Ferdie", "Alice", "Bob", "Dave", "Eve")     # UID 0 is the owner (burn)


class Clock:
    def __init__(self, day, hour=2):
        self.set(day, hour)

    def set(self, day, hour=2):
        self.t = ms(day, hour) / 1000

    def __call__(self):
        return self.t


def make(tmp_path, keys, day="2026-12-28", shadow=True, feeds_dir=DEMO, state="state"):
    cfg = Config()
    cfg.SHADOW = shadow
    cfg.START_DAY = "2026-12-27"
    chain = MockChain(hotkeys=[keys[n] for n in ORDER], owner_hotkey=keys["Ferdie"])
    clock = Clock(day)
    v = Validator(cfg, FileFeeds(feeds_dir), chain, FixedPrice(0.45), str(tmp_path / state), verify=sig.verify, clock=clock)
    return v, chain, clock


def test_demo_day_by_day(tmp_path, keys):
    v, chain, clock = make(tmp_path, keys, shadow=False)
    v.step(force_weights=True)
    assert v.computed_days() == ["2026-12-27", "2026-12-28"]

    d27 = v.load_day("2026-12-27")["result"]
    assert d27["hotkeys"] == {keys["Alice"]: 6.0}                               # $9 x 0.30 / $0.45

    d28 = v.load_day("2026-12-28")["result"]
    assert d28["hotkeys"][keys["Alice"]] == pytest.approx((19 * 0.3 + 20 * 0.15) / 0.45, abs=1e-5)   # plus an early share
    assert d28["hotkeys"][keys["Bob"]] == pytest.approx((500 + 19 + 50) * 0.3 / 0.45, abs=1e-5)   # $600 capped at $500, plus crypto
    assert d28["credited"]["000000000000000a:early"]["usd"] == 3.0
    why = {u["id"][-1]: u["why"] for u in d28["unpaid"]}
    assert why["2"] == "refunded before clearing"
    assert "not registered" in why["4"]                                         # Charlie signed but is not on the subnet
    assert "valid signature" in why["5"]                                        # Dave's entry was signed by another key
    assert set(why) == {"2", "4", "5"}                                          # a customer of over a year still counts

    uids, vals = chain.set_calls[-1]
    assert uids == [0, 1, 2] and sum(vals) == 65535
    assert vals[1] == int(d28["hotkeys"][keys["Alice"]] / 2376 * 65535)
    assert vals[2] == int(d28["hotkeys"][keys["Bob"]] / 2376 * 65535)

    clock.set("2026-12-29")
    v.step(force_weights=True)
    d29 = v.load_day("2026-12-29")["result"]
    assert d29["hotkeys"] == {} and d29["carry"] == {"AAAA2222": -2.7}          # refund after clearing, dated Dec 28
    assert chain.set_calls[-1] == ([0], [65535])

    clock.set("2026-12-30")
    v.step(force_weights=True)
    d30 = v.load_day("2026-12-30")["result"]
    assert d30["codes"]["AAAA2222"]["owed_usd"] == 3.0                          # $5.70 earned less the $2.70 carried
    assert d30["hotkeys"] == {keys["Alice"]: pytest.approx(3.0 / 0.45, abs=1e-5)} and d30["carry"] == {}


def test_holders_are_those_who_kept_90_percent_of_what_they_earned(tmp_path, keys):
    v, chain, clock = make(tmp_path, keys, shadow=False)
    chain.alpha_stake = [0, 8.0, 0, 0, 0]                    # Alice kept the 8 alpha of Dec 27 ($9 at 40 cents); Bob has earned nothing yet
    v.step()
    assert keys["Bob"] in v.load_day("2026-12-27")["inputs"]["holders"]               # nothing earned yet: a holder
    d28 = v.load_day("2026-12-28")
    assert keys["Alice"] in d28["inputs"]["holders"] and keys["Bob"] in d28["inputs"]["holders"]
    assert d28["result"]["codes"]["BBBB3333"]["owed_usd"] == 200.0                     # $500 at 40 cents
    earned = {n: v.load_day("2026-12-27")["result"]["hotkeys"].get(keys[n], 0) + d28["result"]["hotkeys"][keys[n]] for n in ("Alice", "Bob")}

    chain.alpha_stake = [0, earned["Alice"] * 0.95, earned["Bob"] * 0.5, 0, 0]         # Alice kept hers, Bob sold half
    clock.set("2026-12-30")
    v.step()
    d30 = v.load_day("2026-12-30")
    assert keys["Alice"] in d30["inputs"]["holders"] and keys["Bob"] not in d30["inputs"]["holders"]
    assert d30["result"]["codes"]["AAAA2222"]["rate"] == 0.4
    assert v.replay("2026-12-30")[2]


def test_no_stake_data_means_nobody_gets_the_holding_rate(tmp_path, keys):
    v, _, _ = make(tmp_path, keys, shadow=False)
    v.step()
    assert v.load_day("2026-12-28")["inputs"]["holders"] == []


def test_shadow_mode_burns_everything_and_writes_the_leaderboard(tmp_path, keys):
    v, chain, _ = make(tmp_path, keys, shadow=True)
    v.step(force_weights=True)
    assert chain.set_calls == [([0], [65535])]
    board = json.load(open(tmp_path / "state" / "public" / "leaderboard.json"))
    assert board["shadow"] is True and board["day"] == "2026-12-28"
    assert [p["hotkey"] for p in board["partners"]] == [keys["Bob"], keys["Alice"]]
    assert board["partners"][0]["codes"] == ["BBBB3333", "BBBB4444"] and board["partners"][0]["uid"] == 2
    assert board["partners"][0]["weight"] == pytest.approx(569 * 0.3 / 0.45 / 2376, abs=1e-6)
    md = open(tmp_path / "state" / "public" / "leaderboard.md").read()
    assert "Shadow mode" in md and keys["Bob"] in md


def test_shadow_results_do_not_carry_into_live(tmp_path, keys):
    v, _, clock = make(tmp_path, keys, day="2026-12-29", shadow=True)
    v.step()
    assert v.load_day("2026-12-29")["result"]["carry"] == {"AAAA2222": -2.7}
    v.cfg.SHADOW = False
    clock.set("2026-12-30")
    v.step()
    d30 = v.load_day("2026-12-30")
    assert d30["inputs"]["carry_in"] == {} and d30["result"]["codes"]["AAAA2222"]["owed_usd"] == 5.7


def test_replay_gives_the_same_answer_and_a_day_is_computed_once(tmp_path, keys):
    v, chain, clock = make(tmp_path, keys, day="2026-12-30", shadow=False)
    v.step()
    before = {d: open(tmp_path / "state" / "days" / f"{d}.json").read() for d in v.computed_days()}
    assert list(before) == ["2026-12-27", "2026-12-28", "2026-12-29", "2026-12-30"]

    # restart: a new process on the same state directory, with the rules changed in its environment
    cfg2 = Config()
    cfg2.SHADOW, cfg2.START_DAY, cfg2.RATE = False, "2026-12-27", 0.99
    v2 = Validator(cfg2, FileFeeds(DEMO), chain, FixedPrice(9.99), str(tmp_path / "state"), verify=sig.verify, clock=clock)
    v2.step()
    assert {d: open(tmp_path / "state" / "days" / f"{d}.json").read() for d in v2.computed_days()} == before
    for d in before:
        saved, again, same = v2.replay(d)       # recomputed from saved inputs: same rules, price, partners, ledger
        assert same and saved == again


def test_changed_ledger_hash_is_flagged_loudly(tmp_path, keys):
    feeds_dir = tmp_path / "feeds"
    shutil.copytree(DEMO, feeds_dir)
    v, _, clock = make(tmp_path, keys, feeds_dir=str(feeds_dir))
    v.step()
    assert v.alerts() == []
    saved = v.load_day("2026-12-28")["result"]

    path = feeds_dir / "sales" / "2026-12-21.json"            # Fuse rewrites a day that was already read
    d = json.load(open(path))
    d["rows"][0]["usd"] = 1900.0
    d["hash"] = rows_hash([parse_row(r) for r in d["rows"]])
    json.dump(d, open(path, "w"))

    clock.set("2026-12-29")
    v.step()
    texts = [a["text"] for a in v.alerts()]
    assert any(t.startswith("LEDGER CHANGED 2026-12-21") for t in texts)
    board = json.load(open(tmp_path / "state" / "public" / "leaderboard.json"))
    assert any("LEDGER CHANGED 2026-12-21" in a["text"] for a in board["alerts"])
    assert "LEDGER CHANGED 2026-12-21" in open(tmp_path / "state" / "public" / "leaderboard.md").read()
    assert v.replay("2026-12-28")[2] and v.load_day("2026-12-28")["result"] == saved    # the first copy still rules


def test_feed_hash_mismatch_stops_the_day_and_burns(tmp_path, keys):
    feeds_dir = tmp_path / "feeds"
    shutil.copytree(DEMO, feeds_dir)
    path = feeds_dir / "sales" / "2026-12-21.json"
    d = json.load(open(path))
    d["rows"][0]["usd"] = 1900.0                               # rows edited, hash left alone
    json.dump(d, open(path, "w"))
    v, chain, _ = make(tmp_path, keys, shadow=False, feeds_dir=str(feeds_dir))
    v.step(force_weights=True)
    assert v.computed_days() == []
    assert any("PAY DAY NOT COMPUTED 2026-12-27" in a["text"] and "hash mismatch" in a["text"] for a in v.alerts())
    assert chain.set_calls == [([0], [65535])]


def test_stale_day_burns_instead_of_paying_yesterday_again(tmp_path, keys):
    v, chain, clock = make(tmp_path, keys, shadow=False)
    v.step(force_weights=True)
    assert chain.set_calls[-1][0] == [0, 1, 2]

    class Down:
        def usd_avg(self, day):
            raise RuntimeError("price source down")
    v.price = Down()
    clock.set("2026-12-29")
    v.step(force_weights=True)
    assert chain.set_calls[-1] == ([0], [65535])


def test_day_is_not_computed_before_the_settle_hour(tmp_path, keys):
    v, _, clock = make(tmp_path, keys)
    clock.set("2026-12-29", hour=0)                           # 00:00 UTC: Dec 28's feed may still be filling in
    v.step()
    assert v.computed_days()[-1] == "2026-12-28"


def test_owner_hotkey_missing_means_no_weights(tmp_path, keys):
    v, chain, _ = make(tmp_path, keys, shadow=False)
    chain.owner_hotkey = keys["Charlie"]                      # named by the chain but not registered
    assert v.step(force_weights=True) is False and chain.set_calls == []


def test_weights_interval(tmp_path, keys):
    v, chain, _ = make(tmp_path, keys)
    assert v.step() is True
    chain.block += 100
    assert v.step() is False
    chain.block += 300
    assert v.step() is True and len(chain.set_calls) == 2


def test_btcli_dry_run_prints_and_never_calls(monkeypatch):
    c = BtcliChain(netuid=47, wallet="w", hotkey="h", dry_run=True)
    monkeypatch.setattr(c, "_run", lambda *a, **k: (_ for _ in ()).throw(AssertionError("btcli must not run")))
    ok, msg = c.set_weights([0, 7], [65000, 535])
    assert ok and "weights set --netuid 47 --uids 0,7 --weights 0.99183642,0.00816358" in msg
    assert c.weights_args([0], [65535])[2:8] == ["--netuid", "47", "--uids", "0", "--weights", "1"]


def test_cli_day_replay_on_fixtures(tmp_path, capsys):
    from fusesn.cli import main
    args = ["--fixtures", DEMO, "--metagraph", os.path.join(DEMO, "metagraph.json"), "--price", "0.45", "--state-dir", str(tmp_path / "s")]
    assert main(["--day", "2026-12-28", *args]) == 0
    out = capsys.readouterr().out
    assert "is not saved" in out and "379.3333" in out and "uid    0  0.83221100" in out and "uid    2  0.15965208" in out
    assert not os.listdir(tmp_path / "s" / "days")            # a replay saves no result
    assert FileChain(os.path.join(DEMO, "metagraph.json")).snapshot().block > 0


# ---- founders ----
def buy(day, hotkey, alpha, side="buy"):
    return {"day": day, "block": 1, "side": side, "operation": "add" if side == "buy" else "remove", "hotkey": hotkey, "coldkey": "ck",
            "alpha": int(alpha * 10**9), "counterparty_netuid": None, "counterparty_hotkey": None}


def test_a_founder_is_paid_5_cents_more_and_loses_it_by_selling(tmp_path, keys):
    v, chain, clock = make(tmp_path, keys, day="2026-12-27", shadow=False)
    need = 100 / 0.45
    data = {"pool": [buy("2026-12-26", keys["Bob"], need + 1)], "moves": {}}
    v.trades = FileTrades(data=data)
    v.cfg.FOUNDER_START = "2026-12-26"
    chain.alpha_stake = [0.0, 1000.0, need + 1, 0.0, 0.0]                  # Bob holds only his founder buy
    v.step()
    assert v.load_day("2026-12-27")["inputs"]["founders"] == [keys["Bob"]]
    clock.set("2026-12-28")
    v.step()
    d28 = v.load_day("2026-12-28")
    assert d28["inputs"]["founders"] == [keys["Bob"]] and keys["Bob"] in d28["inputs"]["holders"]   # nothing earned yet
    assert d28["result"]["hotkeys"][keys["Bob"]] == pytest.approx(569 * 0.45 / 0.45, abs=1e-5)      # 40 + 5 cents
    assert v.replay("2026-12-28")[2] is True
    board = json.load(open(tmp_path / "state" / "public" / "leaderboard.json"))
    assert board["founders"]["active"] == 1 and [r["founder"] for r in board["partners"] if r["hotkey"] == keys["Bob"]] == [True]

    # his stake is his founder buy only: the 569 alpha he earned is gone, so he is no holder, but still a founder
    clock.set("2026-12-29")
    v.step()
    d29 = v.load_day("2026-12-29")["inputs"]
    assert d29["founders"] == [keys["Bob"]] and keys["Bob"] not in d29["holders"]

    data["pool"].append(buy("2026-12-29", keys["Bob"], 700, side="sell"))  # sells more than he earned: founder buy touched
    clock.set("2026-12-30")
    v.step()
    d30 = v.load_day("2026-12-30")["inputs"]
    assert d30["founders"] == [] and d30["founder_book"]["lost"] == {keys["Bob"]: "2026-12-30"}


def test_founders_are_kept_when_the_trade_record_cannot_be_read(tmp_path, keys):
    v, chain, clock = make(tmp_path, keys, day="2026-12-27", shadow=False)
    v.cfg.FOUNDER_START = "2026-12-26"
    v.trades = FileTrades(data={"pool": [buy("2026-12-26", keys["Bob"], 300)], "moves": {}})
    v.step()

    class Down:
        def pool(self, *a):
            raise TradesError("down")
    v.trades = Down()
    clock.set("2026-12-28")
    v.step()
    assert v.load_day("2026-12-28")["inputs"]["founders"] == [keys["Bob"]]
    assert any("FOUNDERS NOT CHECKED" in a["text"] for a in v.alerts())


def test_no_trade_record_means_no_founders(tmp_path, keys):
    v, _, _ = make(tmp_path, keys, shadow=False)
    v.step()
    assert v.load_day("2026-12-28")["inputs"]["founders"] == []


def test_a_hotkey_without_a_partner_code_cannot_be_a_founder(tmp_path, keys):
    v, _, _ = make(tmp_path, keys, day="2026-12-27", shadow=False)
    v.cfg.FOUNDER_START = "2026-12-26"
    v.trades = FileTrades(data={"pool": [buy("2026-12-26", keys["Eve"], 5000)], "moves": {}})    # registered, no code
    v.step()
    assert v.load_day("2026-12-27")["inputs"]["founders"] == []
