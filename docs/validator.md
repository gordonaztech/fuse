# Validating on SN47 (Fuse)

A validator does four things:

- reads two public Fuse feeds (partners and sales)
- works out what each partner is owed for the day, with the public formula
- keeps a copy of everything it read, and flags any later change
- sets weights once per tempo. Everything not earned goes to UID 0 and is burned

It does not test miners and it needs no API keys. The formula is in [incentive.md](incentive.md). The feeds are in [ledger.md](ledger.md).

**Status:** shadow mode by default. The validator sends 100% of weight to UID 0 and publishes what partners would earn. This repository's chain calls have not yet been run against the live chain; see section 8.

## 1. What you need

| | Minimum | Notes |
|---|---|---|
| Machine | 1 vCPU, 1 GB RAM, 5 GB disk, no GPU | see [`../min_compute.yml`](../min_compute.yml) |
| Bittensor | a hotkey with a validator permit on SN47 | |
| btcli | 11.x (`pip install "bittensor==11.3.2"`; btcli ships inside it) | the metagraph read and `weights set` calls were written for 11.3.2 |
| Python | 3.10 or newer | |

The validator signs weights with its **hotkey** only. It never loads the coldkey.

## 2. Install

```bash
git clone https://github.com/gordonaztech/fuse.git && cd fuse
python3 -m venv .venv && . .venv/bin/activate
pip install -e . "bittensor==11.3.2"
cp .env.validator.example .env
```

## 3. Run

Start with a dry run. It reads the feeds and the metagraph, prints the leaderboard and the weight vector, and logs the exact btcli command it would run. **It never sends weights.** It does save the days it computes in the state folder; add `--state-dir /tmp/fuse-dry` if you want to keep your real state untouched.

```bash
python scripts/run_validator.py --wallet YOURWALLET --hotkey default --dry-run --once
```

Then run it for real. With the default `FUSE_SHADOW=1` this sets `--uids 0 --weights 1` each tempo:

```bash
python scripts/run_validator.py --wallet YOURWALLET --hotkey default
```

Keep it running with your usual process manager (systemd, PM2, Docker). It is restart-safe: all state is in `FUSE_STATE_DIR`.

| Option | What it does |
|---|---|
| `--dry-run` | never sends weights; prints them |
| `--once` | one pass, then exit |
| `--day YYYY-MM-DD` | recompute one pay day and print it. Sends nothing and saves no result |
| `--state-dir DIR` | where state is kept (default `state`) |
| `--btcli PATH`, `--network NAME` | which btcli, which network |
| `--fixtures DIR` | read the feeds from a folder, not from `FUSE_API` (dry runs only) |
| `--metagraph FILE` | read the metagraph from a JSON file, not the chain (dry runs only) |
| `--price USD` | fixed alpha price in dollars (dry runs only) |

## 4. Shadow mode

| `FUSE_SHADOW` | Weights | Leaderboard |
|---|---|---|
| `1` (default), unset, or anything unclear | 100% to UID 0 | shows what each partner **would** earn |
| `0` | partners are paid; the rest goes to UID 0 | shows what each partner earned |

- Switch to `0` only when a release in [CHANGELOG.md](../CHANGELOG.md) says so. All validators must switch together, or their weights will disagree.
- A pay day computed in shadow mode is never paid later, even if you switch afterwards.
- Balances from shadow days do not carry into live days.

## 5. What happens each day

1. About one hour after 00:00 UTC (`FUSE_SETTLE_HOURS`), the validator starts pay day T.
2. It reads the list of sales days and fetches every day before T that it has not stored. It checks each day's hash.
3. It re-reads the last 50 days (`FUSE_RECHECK_DAYS`) and compares hashes with its stored copies.
4. It reads the partner list and checks every signature.
5. It reads the metagraph to see which hotkeys are registered.
6. It gets the 7-day average alpha price.
7. It computes the day, saves it, and writes the leaderboard.
8. Every tempo (360 blocks) it sets weights from the saved day.

A pay day is computed **once**. After a restart the saved result is used; it is never recomputed with different inputs.

If the validator was off for some days, it computes the missed days in order first, so refunds and balances stay right. Only the newest day's weights are set.

**If a day cannot be computed** (feed down, hash mismatch, no price), the validator writes an alert and sets 100% to UID 0 until it can. It does not reuse yesterday's weights.

## 6. Files it writes

| File | What it holds |
|---|---|
| `state/ledger/<day>.json` | each sales day exactly as first read |
| `state/ledger/index.json` | each day's hash and when it was read |
| `state/days/<pay day>.json` | the inputs and result of each pay day |
| `state/alerts.jsonl` | anything that needs a human |
| `state/weights.jsonl` | every weights call, with the result |
| `state/public/leaderboard.json`, `.md` | the public leaderboard |
| `state/meta.json` | first pay day, last weights block |

Keep `state/` on a disk that survives restarts.

### Alerts

| Alert starts with | Meaning | What to do |
|---|---|---|
| `LEDGER CHANGED` | a day you already read now has a different hash | Ask Fuse why, in public. Your first copy is still used |
| `LEDGER DAY GONE` | a day you read is no longer listed | Same |
| `LEDGER DAY ADDED LATE` | rows appeared for a past day after you computed with it empty | Same |
| `LEDGER RE-READ FAILED` | a re-check could not be read | Usually a network blip. Watch for repeats |
| `PAY DAY NOT COMPUTED` | today could not be computed; weights are 100% burn | Read the reason in the alert |

Alerts are also printed on the leaderboard, so partners see them.

To accept a changed day after you are satisfied with the reason, stop the validator, delete `state/ledger/<day>.json` and that day's entry in `state/ledger/index.json`, and start again. Saved pay days are not changed by this.

## 7. Configuration

Every number in `fusesn/config.py` can be set with a `FUSE_` env var, in the environment or in `.env`.

| Variable | Default | What it does |
|---|---|---|
| `FUSE_SHADOW` | `1` | shadow mode (section 4) |
| `FUSE_API` | `https://usefuse.io` | where the feeds live |
| `FUSE_STATE_DIR` | `state` | state folder |
| `FUSE_START_DAY` | empty | first pay day to compute. Empty = the day of the first run |
| `FUSE_SETTLE_HOURS` | `1` | wait after 00:00 UTC before computing the day |
| `FUSE_RECHECK_DAYS` | `50` | how many past days are re-read each day |
| `FUSE_HOLD_RATE`, `FUSE_HOLD_KEEP`, `FUSE_HOLD_DAYS` | `0.40`, `0.90`, `30` | the holding rate |
| `FUSE_FOUNDER_BONUS`, `FUSE_FOUNDER_USD`, `FUSE_FOUNDER_SLOTS` | `0.05`, `100`, `100` | founders. `FUSE_FOUNDER_SLOTS=0` switches them off |
| `FUSE_FOUNDER_START` | empty | founder buys count from 00:00 UTC of this day. Empty = the first pay day |
| `FUSE_TRADES_URL` | `https://api.taoswap.org/v1/trades/` | the public record of alpha buys, sells and moves, read once a day for the founder check |
| `FUSE_RATE`, `FUSE_CARD_EARLY_RATE`, `FUSE_HOLD_EARLY_DAYS`, `FUSE_HOLD_CARD_DAYS`, `FUSE_HOLD_CRYPTO_DAYS`, `FUSE_CUSTOMER_CAP_USD`, `FUSE_MINER_SLOT_ALPHA_DAY`, `FUSE_PRICE_DAYS` | `0.30`, `0.15`, `1`, `30`, `1`, `500`, `2376`, `7` | the pay rules |
| `FUSE_ALPHA_USD` | `0` | above 0 fixes the price. Tests only. Never on a live validator |
| `FUSE_WEIGHTS_INTERVAL_BLOCKS` | `360` | blocks between weights calls |
| `BTCLI`, `FUSE_NETWORK` | `btcli`, `finney` | which btcli, which network |

**All validators must run the same pay rules.** Weights that differ from the others lose you vtrust. Only change them when a release changes them.

## 8. Re-check a day by hand

**Recompute a saved day from its saved inputs.** No network needed:

```bash
python scripts/run_validator.py --day 2026-12-28 --metagraph tests/fixtures/demo/metagraph.json
```

It prints `SAME RESULT` or `DIFFERENT RESULT`, then the leaderboard and the weight vector for that day. (`--metagraph` just avoids a chain read; any metagraph file works for a saved day.)

**Compute a day from the live feeds, saving nothing:**

```bash
python scripts/run_validator.py --day 2026-12-28 --state-dir /tmp/fuse-check
```

**Check one sale with a calculator:**

1. Open `state/ledger/<payment day>.json` and find the row.
2. Clearing day = payment day + 30 (card) or + 1 (crypto). A card payment also pays an early share on payment day + 1.
3. Counted dollars = the amount, less refunds dated before that day, limited by the $500 customer cap.
4. Owed = counted × 0.15 on the early day. On the clearing day: counted × 0.30 (× 0.40 if the hotkey is in `inputs.holders` of that day, plus 0.05 if it is in `inputs.founders`), less the early share already paid (`credited` in the early day's file, key `<id>:early`).
5. Alpha = owed ÷ `price_usd` in `state/days/<clearing day>.json`.
6. Weight = alpha ÷ 2,376.

Compare with the `codes` and `hotkeys` sections of the same day file. [ledger.md](ledger.md) shows how to check a day's hash and a partner's signature.

## 9. What is not yet proven

Be aware of these before you rely on this code.

- **The btcli calls have not been run from this repository.** The metagraph read (`btcli --json subnets metagraph 47`) and the weights call (`btcli weights set --netuid 47 --uids … --weights … --yes`) are copied from the previous SN47 validator, where they worked with btcli 11.3.2. Do a `--dry-run` and read the logged command first.
- **The price sources are third parties.** Alpha price in TAO comes from Taoswap daily candles; TAO in dollars comes from CoinGecko's daily series. Two validators should get the same numbers for finished days, but this has not been tested across machines.
- **The founder check reads a third party.** Alpha buys, sells and moves come from api.taoswap.org. If it cannot be read, yesterday's founders are kept and an alert `FOUNDERS NOT CHECKED` is written. The reader was tried on real SN47 trades on Dec 29 2026; it has not run inside a live validator yet.
- **The hash covers each day separately.** There is no on-chain fingerprint yet, so "the feed did not change" rests on validators' own copies.
- The feeds are served by Fuse. See [incentive.md](incentive.md#what-validators-can-and-cannot-verify).

## 10. Safety checklist

- [ ] Keep the hotkey on the validator machine and the coldkey somewhere else.
- [ ] First run with `--dry-run --once`. Read the printed weight vector and the btcli command.
- [ ] Stop any older weights setter for this hotkey first. Two setters hit the rate limit.
- [ ] Leave `FUSE_SHADOW=1` until a release says otherwise.
- [ ] Watch `state/alerts.jsonl` and `state/weights.jsonl` for `"ok": false`. A validator that sets no weights for too long loses its standing.
