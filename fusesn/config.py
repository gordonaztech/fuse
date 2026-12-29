"""All tunable numbers in one place. Every value can be overridden with an env var named FUSE_<NAME>.

Example: FUSE_SHADOW=0, FUSE_API=https://usefuse.io, FUSE_HOLD_CARD_DAYS=30.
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
    HOLD_RATE: float = 0.40               # the rate for a partner who still holds the alpha they earned (see HOLD_KEEP)
    HOLD_KEEP: float = 0.90               # holding = alpha staked on the hotkey >= this share of what it earned in HOLD_DAYS
    HOLD_DAYS: int = 30                   # earnings of this many past pay days are compared with the stake
    FOUNDER_BONUS: float = 0.05           # added to the rate of a founder, on top of RATE or HOLD_RATE (see founders.py)
    FOUNDER_USD: float = 100.0            # a founder bought this many dollars of alpha with TAO on the hotkey, and keeps it
    FOUNDER_SLOTS: int = 100              # at most this many founders at one time. 0 switches founders off
    FOUNDER_START: str = ""               # buys count from 00:00 UTC of this day (YYYY-MM-DD). Empty = the first pay day
    CARD_EARLY_RATE: float = 0.15         # the part of RATE paid early on a card payment; the rest is paid when it clears
    HOLD_EARLY_DAYS: int = 1              # the early share of a card payment is paid on payment day + 1
    HOLD_CARD_DAYS: int = 30              # a card payment clears on payment day + 30
    HOLD_CRYPTO_DAYS: int = 1             # a crypto payment cannot be charged back: it clears on payment day + 1
    CUSTOMER_CAP_USD: float = 500.0       # one customer counts for at most this much per calendar month (UTC)
    MINER_SLOT_ALPHA_DAY: float = 2376.0  # the miner emission: 33% of 7,200 alpha a day. weight = alpha owed / this

    # price: owed dollars become alpha at the average alpha price in dollars over PRICE_DAYS full UTC days
    PRICE_DAYS: int = 7
    ALPHA_USD: float = 0.0                # > 0 fixes the price (tests and dry runs only; never on a live validator)
    TAOSWAP_URL: str = "https://api.taoswap.org/v1/subnet-price-history/?netuid={netuid}&resolution=D&limit={limit}"
    TRADES_URL: str = "https://api.taoswap.org/v1/trades/"    # every buy, sell and move of alpha, for the founder check
    TAO_USD_URL: str = "https://api.coingecko.com/api/v3/coins/bittensor/market_chart?vs_currency=usd&days={days}&interval=daily"

    # mode
    SHADOW: bool = True                   # True: compute and publish, but send 100% of weight to UID 0. FUSE_SHADOW=0 pays
    START_DAY: str = ""                   # first pay day (YYYY-MM-DD). Empty = the day the validator first runs

    # timing
    SETTLE_HOURS: float = 1.0             # a pay day is computed this long after 00:00 UTC, so yesterday's feed is complete
    RECHECK_DAYS: int = 35                # past ledger days re-read each day to catch a changed hash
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
        keys = ("RATE", "HOLD_RATE", "HOLD_KEEP", "HOLD_DAYS", "FOUNDER_BONUS", "FOUNDER_USD", "FOUNDER_SLOTS", "FOUNDER_START", "CARD_EARLY_RATE", "HOLD_EARLY_DAYS", "HOLD_CARD_DAYS", "HOLD_CRYPTO_DAYS", "CUSTOMER_CAP_USD",
                "MINER_SLOT_ALPHA_DAY", "PRICE_DAYS", "SIGN_MESSAGE")
        d = asdict(self)
        return {k: d[k] for k in keys}


CFG = Config()
