import json
import os
from datetime import datetime, timezone

import pytest

# tests must not pick up a developer's own settings
for k in [k for k in os.environ if k.startswith("FUSE_")]:
    del os.environ[k]

from fusesn import sig  # noqa: E402
from fusesn.config import Config  # noqa: E402
from fusesn.ledger import Row  # noqa: E402

DEMO = os.path.join(os.path.dirname(__file__), "fixtures", "demo")
needs_sig = pytest.mark.skipif(not sig.available(), reason="no sr25519 library installed (bittensor-wallet)")


def ms(day: str, hour: int = 12) -> int:
    return int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc, hour=hour).timestamp() * 1000)


def pay(i, usd, day, code="AAAA2222", kind="card", cust=None, first=None, hour=12) -> Row:
    return Row(id=f"p{i}", customer=cust or f"c{i}", code=code, cents=round(usd * 100), kind=kind, what="plus",
               at=ms(day, hour), first=first if first is not None else ms(day, hour), refund_of="")


def refund(i, of, usd, day, kind="card", hour=12) -> Row:
    return Row(id=f"r{i}", customer="", code="", cents=-round(usd * 100), kind=kind, what="plus", at=ms(day, hour),
               first=0, refund_of=f"p{of}")


@pytest.fixture
def cfg():
    return Config()


@pytest.fixture
def keys():
    with open(os.path.join(DEMO, "keys.json")) as f:
        return json.load(f)
