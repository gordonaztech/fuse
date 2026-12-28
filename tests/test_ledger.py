"""The sales feed: row hash, parsing, the local copy, and changed-hash detection."""
import hashlib
import json
import os

import pytest

from conftest import DEMO
from fusesn.feeds import FileFeeds
from fusesn.ledger import LedgerError, LedgerStore, parse_day, parse_index, parse_row, rows_hash, to_cents

ROW = {"id": "00000000000000aa", "customer": "00000000000000bb", "code": "AB12CD34", "usd": 9.0, "kind": "card",
       "what": "plus", "at": 1798450000000, "first": 1798450000000, "refund_of": ""}


def body(rows, day="2026-12-28", h=None):
    return json.dumps({"v": 1, "day": day, "rows": rows, "hash": h or rows_hash([parse_row(r) for r in rows]), "hashed": "note"})


def test_hash_is_over_the_canonical_lines_not_the_json():
    line = "00000000000000aa|00000000000000bb|AB12CD34|900|card|plus|1798450000000|1798450000000|"
    refund = dict(ROW, id="00000000000000ab", usd=-9, refund_of="00000000000000aa")
    line2 = "00000000000000ab|00000000000000bb|AB12CD34|-900|card|plus|1798450000000|1798450000000|00000000000000aa"
    assert parse_row(ROW).line() == line and parse_row(refund).line() == line2
    assert rows_hash([parse_row(ROW), parse_row(refund)]) == hashlib.sha256((line + "\n" + line2).encode()).hexdigest()
    assert rows_hash([]) == hashlib.sha256(b"").hexdigest()


def test_number_formatting_does_not_change_the_hash():
    a = parse_row(dict(ROW, usd=9))
    b = parse_row(dict(ROW, usd=9.0))
    c = parse_row(dict(ROW, usd="9.00"))
    assert a.line() == b.line() == c.line()
    assert to_cents(19.99) == 1999 and to_cents(-4.35) == -435 and to_cents(0.29) == 29


def test_parse_day_checks_hash_and_day():
    rows, h = parse_day(body([ROW]), "2026-12-28")
    assert rows[0].cents == 900 and rows[0].refund_of == "" and len(h) == 64
    with pytest.raises(LedgerError, match="hash mismatch"):
        parse_day(body([dict(ROW, usd=90.0)], h=h), "2026-12-28")       # a row was edited, the hash was not
    with pytest.raises(LedgerError, match="asked for"):
        parse_day(body([ROW]), "2026-12-27")
    with pytest.raises(LedgerError):
        parse_day(body([{"id": "x"}], h="00"), "2026-12-28")


def test_row_order_is_part_of_the_hash():
    r2 = dict(ROW, id="00000000000000ac")
    assert rows_hash([parse_row(ROW), parse_row(r2)]) != rows_hash([parse_row(r2), parse_row(ROW)])


def test_index_keeps_only_real_days():
    assert parse_index('{"v":1,"days":["2026-12-28","2026-12-27","junk","2026-13-01"]}') == ["2026-12-27", "2026-12-28"]


def test_fixture_days_all_verify():
    f = FileFeeds(DEMO)
    for day in parse_index(f.sales_days()):
        rows, _ = parse_day(f.sales_day(day), day)
        assert rows


class Feeds:
    def __init__(self, days):
        self.days = days

    def sales_days(self):
        return json.dumps({"v": 1, "days": sorted(self.days)})

    def sales_day(self, day):
        return body(self.days[day], day)


def test_store_keeps_first_copy_and_flags_a_changed_day(tmp_path):
    feeds = Feeds({"2026-12-20": [ROW], "2026-12-21": [dict(ROW, id="00000000000000ad")]})
    store = LedgerStore(str(tmp_path))
    assert store.sync(feeds, "2026-12-28", "2026-11-01", now=1) == []
    assert store.days() == ["2026-12-20", "2026-12-21"] and os.path.exists(tmp_path / "2026-12-20.json")
    first = store.hash("2026-12-20")

    feeds.days["2026-12-20"] = [dict(ROW, usd=900.0)]                    # history rewritten
    alerts = store.sync(feeds, "2026-12-28", "2026-11-01", now=2)
    assert len(alerts) == 1 and alerts[0].startswith("LEDGER CHANGED 2026-12-20")
    assert store.hash("2026-12-20") == first and store.rows("2026-12-20")[0].cents == 900   # first copy still used

    del feeds.days["2026-12-21"]                                         # a day disappears
    assert any(a.startswith("LEDGER DAY GONE 2026-12-21") for a in store.sync(feeds, "2026-12-28", "2026-11-01", now=3))

    again = LedgerStore(str(tmp_path))                                   # survives a restart
    assert again.hash("2026-12-20") == first


def test_store_refuses_a_new_day_with_a_bad_hash(tmp_path):
    class Bad(Feeds):
        def sales_day(self, day):
            return body(self.days[day], day, h="0" * 64)
    store = LedgerStore(str(tmp_path))
    with pytest.raises(LedgerError, match="hash mismatch"):
        store.sync(Bad({"2026-12-20": [ROW]}), "2026-12-28", "2026-11-01", now=1)
    assert store.days() == []


def test_store_notices_a_tampered_local_copy(tmp_path):
    store = LedgerStore(str(tmp_path))
    store.sync(Feeds({"2026-12-20": [ROW]}), "2026-12-28", "2026-11-01", now=1)
    (tmp_path / "2026-12-20.json").write_text(body([dict(ROW, usd=1.0)], "2026-12-20"))
    with pytest.raises(LedgerError, match="local copy"):
        LedgerStore(str(tmp_path)).rows("2026-12-20")


def test_days_on_or_after_the_pay_day_are_not_read(tmp_path):
    store = LedgerStore(str(tmp_path))
    store.sync(Feeds({"2026-12-27": [ROW], "2026-12-28": [ROW]}), "2026-12-28", "2026-11-01", now=1)
    assert store.days() == ["2026-12-27"]
