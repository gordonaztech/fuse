"""The 7-day average price, offline."""
import json

import pytest

from conftest import ms
from fusesn.config import Config
from fusesn.days import add_days
from fusesn.price import FixedPrice, PriceError, TaoswapPrice, average


def test_average_uses_the_seven_days_before_the_pay_day():
    alpha = {add_days("2026-12-28", -i): 0.002 for i in range(1, 8)}
    tao = {add_days("2026-12-28", -i): 100.0 + i for i in range(1, 8)}      # 101..107
    alpha["2026-12-28"], tao["2026-12-28"] = 9.0, 9.0                        # the pay day itself is never used
    p, detail = average("2026-12-28", alpha, tao)
    assert p == pytest.approx(0.002 * 104) and len(detail["days"]) == 7 and "2026-12-28" not in detail["days"]


def test_a_missing_day_is_an_error_not_a_guess():
    alpha = {add_days("2026-12-28", -i): 0.002 for i in range(1, 7)}
    with pytest.raises(PriceError):
        average("2026-12-28", alpha, {d: 100.0 for d in alpha})


def test_taoswap_and_coingecko_shapes():
    candles = {"netuid": 47, "resolution": "D", "results": [
        {"time": ms(add_days("2026-12-28", -i), 0) // 1000, "open": 1, "high": 1, "low": 1, "close": 0.0025, "volume": 1} for i in range(0, 10)]}
    # CoinGecko: a point at 00:00 of day D+1 is the end of day D; the last point is "now" and is skipped
    pts = {"prices": [[ms(add_days("2026-12-28", -i), 0), 160.0] for i in range(9, -1, -1)] + [[ms("2026-12-28", 3) + 5000, 999.0]]}
    seen = []

    def get(url):
        seen.append(url)
        return json.dumps(candles if "taoswap" in url else pts)
    p, _ = TaoswapPrice(Config(), get=get, clock=lambda: ms("2026-12-28", 2) / 1000).usd_avg("2026-12-28")
    assert p == pytest.approx(0.4) and "netuid=47" in seen[0] and "limit=12" in seen[0]


def test_source_failure_is_a_price_error():
    def get(url):
        raise OSError("down")
    with pytest.raises(PriceError):
        TaoswapPrice(Config(), get=get).usd_avg("2026-12-28")


def test_fixed_price():
    assert FixedPrice(0.45).usd_avg("2026-12-28")[0] == 0.45
    with pytest.raises(PriceError):
        FixedPrice(0)
