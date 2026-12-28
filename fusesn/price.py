"""The alpha price in dollars, averaged over the 7 full UTC days before the pay day.

Every validator must get the same number for the same pay day, so only finished days are used:
for pay day T the days are T-7 .. T-1. Each day's value is the alpha close in TAO (Taoswap daily candle)
times the TAO price in dollars at the end of that day (CoinGecko daily series). The source is pluggable:
anything with usd_avg(day) -> (price, detail) works.
"""
from __future__ import annotations

import json
import time
from typing import Callable

from .config import Config
from .days import add_days, day_of, day_start_s
from .feeds import http_get


class PriceError(RuntimeError):
    pass


class FixedPrice:
    def __init__(self, usd: float):
        if usd <= 0:
            raise PriceError("fixed price must be positive")
        self.usd = float(usd)

    def usd_avg(self, day: str) -> tuple[float, dict]:
        return self.usd, {"source": "fixed"}


def average(day: str, alpha_tao: dict[str, float], tao_usd: dict[str, float], n: int = 7) -> tuple[float, dict]:
    """alpha_tao: day -> alpha close in TAO. tao_usd: day -> TAO price in dollars at the END of that day.
    Raises PriceError if any of the n days before `day` is missing: no guessing."""
    per_day = {}
    for i in range(n, 0, -1):
        d = add_days(day, -i)
        a, t = alpha_tao.get(d), tao_usd.get(d)
        if not a or not t or a <= 0 or t <= 0:
            raise PriceError(f"no price for {d} (alpha/TAO {a}, TAO/USD {t})")
        per_day[d] = round(a * t, 8)
    return round(sum(per_day.values()) / n, 8), {"source": "taoswap x coingecko", "days": per_day}


class TaoswapPrice:
    """Taoswap daily candles for the alpha price in TAO, CoinGecko daily points for TAO in dollars."""

    def __init__(self, cfg: Config, get: Callable[[str], str] | None = None, clock: Callable[[], float] = time.time):
        self.cfg, self.clock = cfg, clock
        self.get = get or (lambda url: http_get(url, cfg.HTTP_TIMEOUT_S, 5_000_000))

    def usd_avg(self, day: str) -> tuple[float, dict]:
        n = self.cfg.PRICE_DAYS
        back = max(0, int((self.clock() - day_start_s(day)) // 86_400)) + n + 5    # far enough back for a late replay
        try:
            candles = json.loads(self.get(self.cfg.TAOSWAP_URL.format(netuid=self.cfg.NETUID, limit=back)))["results"]
            alpha_tao = {day_of(int(c["time"]) * 1000): float(c["close"]) for c in candles}
            pts = json.loads(self.get(self.cfg.TAO_USD_URL.format(days=back)))["prices"]
        except PriceError:
            raise
        except Exception as e:
            raise PriceError(f"price read failed: {type(e).__name__}: {e}") from None
        # a CoinGecko daily point stamped 00:00 UTC of day D+1 is the TAO price at the end of day D
        tao_usd = {}
        for ms, usd in pts:
            d = day_of(int(ms))
            if abs(int(ms) / 1000 - day_start_s(d)) < 1:
                tao_usd[add_days(d, -1)] = float(usd)
        return average(day, alpha_tao, tao_usd, n)


def from_config(cfg: Config):
    return FixedPrice(cfg.ALPHA_USD) if cfg.ALPHA_USD > 0 else TaoswapPrice(cfg)
