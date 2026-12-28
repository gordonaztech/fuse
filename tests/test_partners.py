"""The partner feed: signatures, duplicate codes, several codes per hotkey."""
import json

from conftest import DEMO, needs_sig
from fusesn import sig
from fusesn.feeds import FileFeeds
from fusesn.partners import parse_partners


def feed(entries, **extra):
    return json.dumps({"v": 1, "netuid": 47, "message": "Fuse partner {code}", "partners": entries, **extra})


def fake_verify(hotkey, message, s):
    return s == f"ok:{hotkey}:{message}"


def entry(code, hotkey, at, good=True):
    return {"code": code, "hotkey": hotkey, "sig": f"ok:{hotkey}:Fuse partner {code}" if good else "0xdead", "at": at}


def test_bad_signature_is_ignored():
    pl = parse_partners(feed([entry("AAAA2222", "hkA", 1), entry("BBBB3333", "hkB", 1, good=False)]), fake_verify)
    assert pl.by_code == {"AAAA2222": "hkA"}
    assert pl.rejected == [{"code": "BBBB3333", "hotkey": "hkB", "why": "signature does not verify"}]


def test_signature_for_another_code_does_not_count():
    e = entry("AAAA2222", "hkA", 1)
    e["code"] = "CCCC4444"
    assert parse_partners(feed([e]), fake_verify).by_code == {}


def test_earliest_entry_wins_a_duplicate_code():
    pl = parse_partners(feed([entry("AAAA2222", "hkLate", 20), entry("AAAA2222", "hkEarly", 10)]), fake_verify)
    assert pl.by_code == {"AAAA2222": "hkEarly"}
    assert pl.rejected[0]["hotkey"] == "hkLate"


def test_an_invalid_earlier_entry_cannot_block_a_code():
    pl = parse_partners(feed([entry("AAAA2222", "hkFake", 1, good=False), entry("AAAA2222", "hkReal", 10)]), fake_verify)
    assert pl.by_code == {"AAAA2222": "hkReal"}


def test_one_hotkey_many_codes():
    pl = parse_partners(feed([entry("AAAA2222", "hk", 1), entry("BBBB3333", "hk", 2)]), fake_verify)
    assert pl.by_code == {"AAAA2222": "hk", "BBBB3333": "hk"}


def test_malformed_entries_and_codes_are_rejected_not_fatal():
    pl = parse_partners(feed([{"code": "AAAA2222"}, entry("abc", "hk", 1), entry("AAAA2222", "hk", 1)], extra_field=1), fake_verify)
    assert pl.by_code == {"AAAA2222": "hk"} and len(pl.rejected) == 2


def test_wrong_netuid_or_message_is_noted():
    body = json.dumps({"v": 1, "netuid": 12, "message": "Other {code}", "partners": []})
    assert len(parse_partners(body, fake_verify).notes) == 2


@needs_sig
def test_real_sr25519_signatures_from_the_fixture(keys):
    pl = parse_partners(FileFeeds(DEMO).partners(), sig.verify)
    assert pl.by_code == {"AAAA2222": keys["Alice"], "BBBB3333": keys["Bob"], "BBBB4444": keys["Bob"],   # BBBB4444: <Bytes> form
                          "CCCC5555": keys["Charlie"]}
    why = {(r["code"], r["hotkey"]): r["why"] for r in pl.rejected}
    assert why[("DDDD6666", keys["Dave"])] == "signature does not verify"
    assert "earlier entry" in why[("AAAA2222", keys["Eve"])]


@needs_sig
def test_verify_never_raises_on_junk(keys):
    assert sig.verify(keys["Alice"], "Fuse partner AAAA2222", "0x1234") is False
    assert sig.verify("not-an-address", "x", "0x" + "00" * 64) is False
    assert sig.verify(keys["Alice"], "x", "zz") is False
