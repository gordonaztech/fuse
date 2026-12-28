"""All tunable numbers in one place. Every value can be overridden with an env var named FUSE_<NAME>.

Example: FUSE_SHADOW=0, FUSE_API=https://usefuse.io, FUSE_POT_ALPHA_PER_DAY=600.
All validators must run the same values, or their weights will differ.
"""
from __future__ import annotations

import os
from dataclasses import asdict, dataclass, fields


def _env(name: str, default):
    v = os.environ.get(name)
    if v is None or v == "":
        return default
    t = type(default)
    if t is bool:   # a switch only flips on a clear word; anything else keeps the default (so a typo never turns pay on)
        w = v.strip().lower()
        if w in ("1", "true", "yes", "on"):
            return True
        if w in ("0", "false", "no", "off"):
            return False
        return default
    return t(v)


@dataclass
class Config:
    NETUID: int = 47
    OWNER_UID: int = 0                    # burn target: weight on the owner UID is burned by the chain

    # the two Fuse feeds
    API: str = "https://usefuse.io"       # FUSE_API. /api/partners and /api/sales live under it
    SIGN_MESSAGE: str = "Fuse partner {code}"   # the text a partner signs with the hotkey
    HTTP_TIMEOUT_S: float = 20.0
    MAX_RESPONSE_BYTES: int = 20_000_000

    # pay rules
    RATE: float = 0.30                    # dollars owed (paid in alpha) per net cleared dollar
    MONTHS: int = 12                      # a customer earns for the partner for this long after the first payment
    WINDOW_DAYS: int = 365                # MONTHS in days: only payments within this many days of the first one count
    HOLD_CARD_DAYS: int = 45              # a card payment clears on payment day + 45
    HOLD_CRYPTO_DAYS: int = 7             # a crypto payment clears on payment day + 7
    CUSTOMER_CAP_USD: float = 500.0       # one customer counts for at most this much per calendar month (UTC)
    POT_ALPHA_PER_DAY: float = 600.0      # ceiling on what all partners together are paid per day
    MINER_SLOT_ALPHA_DAY: float = 2376.0  # 33% of 7,200 alpha a day; weight = alpha owed / this

    # price: owed dollars become alpha at the average alpha price in dollars over PRICE_DAYS full UTC days
    PRICE_DAYS: int = 7
    ALPHA_USD: float = 0.0                # > 0 fixes the price (tests and dry runs only; never on a live validator)
    TAOSWAP_URL: str = "https://api.taoswap.org/v1/subnet-price-history/?netuid={netuid}&resolution=D&limit={limit}"
    TAO_USD_URL: str = "https://api.coingecko.com/api/v3/coins/bittensor/market_chart?vs_currency=usd&days={days}&interval=daily"

    # mode
    SHADOW: bool = True                   # True: compute and publish, but send 100% of weight to UID 0. FUSE_SHADOW=0 pays
    START_DAY: str = ""                   # first pay day (YYYY-MM-DD). Empty = the day the validator first runs

    # timing
    SETTLE_HOURS: float = 1.0             # a pay day is computed this long after 00:00 UTC, so yesterday's feed is complete
    RECHECK_DAYS: int = 50                # past ledger days re-read each day to catch a changed hash
    WEIGHTS_INTERVAL_BLOCKS: int = 360    # one tempo
    WEIGHTS_RETRY_BLOCKS: int = 25
    LOOP_S: float = 300.0

    def __post_init__(self):
        for f in fields(self):
            setattr(self, f.name, _env("FUSE_" + f.name, getattr(self, f.name)))

    def hold_days(self, kind: str) -> int | None:
        return {"card": self.HOLD_CARD_DAYS, "crypto": self.HOLD_CRYPTO_DAYS}.get(kind)

    def pay_rules(self) -> dict:
        """The values that decide pay. Saved with each day so a replay uses the rules of that day."""
        keys = ("RATE", "WINDOW_DAYS", "HOLD_CARD_DAYS", "HOLD_CRYPTO_DAYS", "CUSTOMER_CAP_USD",
                "POT_ALPHA_PER_DAY", "MINER_SLOT_ALPHA_DAY", "PRICE_DAYS", "SIGN_MESSAGE")
        d = asdict(self)
        return {k: d[k] for k in keys}


CFG = Config()
