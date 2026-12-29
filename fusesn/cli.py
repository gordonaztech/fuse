"""Command line for the Fuse SN47 validator. See docs/validator.md.

  python scripts/run_validator.py --wallet W --hotkey H            run (pays partners; FUSE_SHADOW=1 only computes and publishes)
  python scripts/run_validator.py --wallet W --hotkey H --dry-run  same, but never sends weights; prints them
  python scripts/run_validator.py --day 2026-12-28                 recompute one pay day and print it; sends nothing

Settings are read from the environment or a .env file in the working directory.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import tempfile


def _load_dotenv(path: str = ".env") -> None:
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip().strip('"').strip("'")
            if k and v and not os.environ.get(k):
                os.environ[k] = v


def _print_day(rec: dict, w: dict[int, float], note: str, uid_of: dict[str, int], cfg, burn: int | None) -> None:
    from . import leaderboard
    from .scoring import to_u16
    print(leaderboard.markdown(leaderboard.build(rec, uid_of, cfg)))
    print(f"Weight vector ({note}):")
    for uid in sorted(w):
        print(f"  uid {uid:>4}  {w[uid]:.8f}")
    if w and burn is not None:
        uids, vals = to_u16(w, burn)
        print("  as u16:", dict(zip(uids, vals)))


def main(argv: list[str] | None = None) -> int:
    _load_dotenv()
    ap = argparse.ArgumentParser(prog="run_validator.py", description="Fuse SN47 validator")
    ap.add_argument("--wallet", help="wallet name (the hotkey signs; the coldkey is never loaded)")
    ap.add_argument("--hotkey", help="hotkey name")
    ap.add_argument("--wallet-path")
    ap.add_argument("--btcli", default=os.environ.get("BTCLI", "btcli") or "btcli")
    ap.add_argument("--network", default=os.environ.get("FUSE_NETWORK", "finney") or "finney")
    ap.add_argument("--state-dir", default=os.environ.get("FUSE_STATE_DIR", "state") or "state")
    ap.add_argument("--dry-run", action="store_true", help="never send weights; print the weight vector")
    ap.add_argument("--once", action="store_true", help="one pass, then exit")
    ap.add_argument("--day", help="recompute this pay day (YYYY-MM-DD) and print it. Sends nothing, saves no result")
    ap.add_argument("--fixtures", help="read the feeds from this folder instead of FUSE_API (partners.json, sales/)")
    ap.add_argument("--metagraph", help="read the metagraph from this JSON file instead of the chain")
    ap.add_argument("--trades", help="read alpha buys and sells from this JSON file instead of the public record (founders)")
    ap.add_argument("--price", type=float, help="fixed alpha price in dollars (tests and dry runs)")
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if a.verbose else logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

    from . import price as price_mod
    from . import sig
    from .chain import BtcliChain, FileChain
    from .config import Config
    from .days import is_day
    from .feeds import FileFeeds, HttpFeeds
    from .founders import FileTrades, TaoswapTrades
    from .scoring import DayResult, weights
    from .validator import Validator

    cfg = Config()
    dry = a.dry_run or bool(a.day)
    feeds = FileFeeds(a.fixtures) if a.fixtures else HttpFeeds(cfg.API, cfg.HTTP_TIMEOUT_S, cfg.MAX_RESPONSE_BYTES)
    if a.metagraph:
        chain = FileChain(a.metagraph)
        dry = True
    else:
        chain = BtcliChain(netuid=cfg.NETUID, btcli=a.btcli, network=a.network, wallet=a.wallet, hotkey=a.hotkey,
                           wallet_path=a.wallet_path, dry_run=dry)
    if not dry and not (a.wallet and a.hotkey):
        ap.error("--wallet and --hotkey are needed to set weights (or use --dry-run)")
    if not dry and (a.fixtures or a.price or a.trades):
        ap.error("--fixtures, --trades and --price are for --dry-run and --day only")
    if not sig.available():
        print('No sr25519 library found. Install it: pip install "bittensor-wallet>=4.0,<5"', file=sys.stderr)
        return 2
    px = price_mod.FixedPrice(a.price) if a.price else price_mod.from_config(cfg)
    trades = FileTrades(a.trades) if a.trades else (None if a.fixtures else TaoswapTrades(cfg))
    v = Validator(cfg, feeds, chain, px, a.state_dir, trades=trades)

    if a.day:
        if not is_day(a.day):
            ap.error("--day must be YYYY-MM-DD")
        snap = chain.snapshot()
        burn = v.burn_uid(snap)
        if v.load_day(a.day) is not None:
            saved, again, same = v.replay(a.day)
            rec = v.load_day(a.day)
            print(f"Pay day {a.day} is saved in {a.state_dir}. Recomputed from the saved inputs: "
                  + ("SAME RESULT" if same else "DIFFERENT RESULT (see below)"))
            if not same:
                print(json.dumps({"saved": saved, "recomputed": again}, indent=1, sort_keys=True))
        else:
            # fresh: use a scratch copy of the state so nothing is saved as the day's result
            print(f"Pay day {a.day} is not saved in {a.state_dir}: computing it from the feeds as they are now.")
            with tempfile.TemporaryDirectory() as tmp:
                scratch = Validator(cfg, feeds, chain, px, tmp, trades=trades)
                scratch.days_dir, scratch.store, scratch.meta = v.days_dir, v.store, dict(v.meta)   # read earlier days, keep the ledger copy
                rec = scratch.compute(a.day, snap, save=False)
            same = True
        res = DayResult.from_json(rec["result"])
        w = weights(res, snap.uid_of(), burn if burn is not None else cfg.OWNER_UID, cfg, shadow=res.shadow)
        _print_day(rec, w, "shadow: 100% burned" if res.shadow else "what this day pays", snap.uid_of(), cfg, burn)
        return 0 if same else 1

    if a.once or dry:
        snap = chain.snapshot()
        rec = v.catch_up(snap)
        w, note = v.current_weights(snap)
        if rec is not None:
            v.publish(rec, snap)
            _print_day(rec, w, note, snap.uid_of(), cfg, v.burn_uid(snap))
        else:
            print("No pay day computed. See", os.path.join(a.state_dir, "alerts.jsonl"))
        ok = v.maybe_set_weights(snap, force=True)
        if a.once or a.metagraph:
            return 0 if ok else 1
    v.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
