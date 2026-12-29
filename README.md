# SN47 · Fuse: partners who bring paying customers

**Bittensor subnet 47.** [Fuse](https://usefuse.io) is a private AI app. On this subnet, miners are **distribution partners**: each one has a personal link, brings real paying customers to Fuse, and is paid in SN47 alpha for the money those customers actually pay.

| | |
|---|---|
| Miners | share a personal link. They run no server |
| Pay | 30 cents of alpha for every dollar a customer pays (40 cents if you hold the alpha you earn, 5 cents more for founders), for as long as that customer keeps paying |
| Validators | read two public Fuse feeds, recompute pay with a public formula, set weights |
| Not earned | burned through UID 0 |

**Status: shadow mode.** This code computes what each partner would earn and publishes it. It sends 100% of weight to UID 0. Nothing in this repository is live on chain yet, and nothing here has been audited. The two Fuse feeds it reads are still being built. Real pay starts only when a release in [CHANGELOG.md](CHANGELOG.md) says so.

## How a miner earns

1. Register a hotkey on SN47.
2. Sign in at [app.usefuse.io](https://app.usefuse.io), open **Invite friends**, then **Become a partner**. You get a code.
3. Sign the text `Fuse partner <CODE>` with your hotkey and paste the signature.
4. Share your link: `https://app.usefuse.io/?r=<CODE>`.
5. When your customers pay, you earn from the next day. Crypto payments pay in full the next day. Card payments pay half the next day and half after 30 days.

The full steps are in [docs/miner.md](docs/miner.md).

## The rules in one table

| Rule | Value |
|---|---|
| Rate | $0.30 owed per $1 a customer pays, paid in alpha |
| Founders | +$0.05 per $1 for the first 100 partners who buy $100 of alpha with TAO on their hotkey and keep it |
| Holding rate | $0.40 per $1 for a partner who keeps at least 90% of the alpha earned in the last 30 days staked on the hotkey |
| How long | every payment, for as long as the customer keeps paying |
| Crypto payment | all 30 cents the next day |
| Card payment | 15 cents the next day, 15 cents when it clears after 30 days |
| Refund | that money earns nothing. Anything already paid for it is taken off the partner's later earnings |
| Alpha price used | 7-day average, in dollars |
| How much is paid in a day | it follows sales: 30 cents per dollar, nothing more. The only limit is the chain's own miner emission of the day |
| Who is paid | partners with a hotkey registered on SN47 and a valid signature |
| Everything else | burned |

There is no ranking and no top 10. Every cleared dollar earns the same. The full terms, with the fine print, are in [docs/incentive.md](docs/incentive.md).

## Start here

| I want to... | Read |
|---|---|
| earn as a partner (miner) | [docs/miner.md](docs/miner.md) |
| run a validator | [docs/validator.md](docs/validator.md) |
| understand the formula, with an example | [docs/incentive.md](docs/incentive.md) |
| check the numbers myself | [docs/ledger.md](docs/ledger.md) |
| see what is planned | [UPCOMING.md](UPCOMING.md) |
| see what changed | [CHANGELOG.md](CHANGELOG.md) |

## What you should know before trusting it

- **The sales data is Fuse's own payment records.** Validators can check signatures, hashes and the arithmetic. They cannot check that a payment really happened. [docs/incentive.md](docs/incentive.md#what-validators-can-and-cannot-verify) says exactly what is and is not verifiable.
- **Refunds are entered by hand** by the Fuse owner today. There is no automatic refund feed from the card processor yet.
- Miners here do distribution, not AI work. Fuse's AI runs on other subnets.

## Try it without a chain

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest -q
python scripts/run_validator.py --day 2026-12-28 --fixtures tests/fixtures/demo \
  --metagraph tests/fixtures/demo/metagraph.json --price 0.45 --state-dir /tmp/fuse-demo
```

The last command reads sample feeds from `tests/fixtures/demo`, prints the leaderboard for that day and the weight vector. It sends nothing.

## Repository layout

| Path | What it is |
|---|---|
| `fusesn/scoring.py` | the pay formula. Pure functions, no network |
| `fusesn/ledger.py` | sales feed: parsing, row hash, local copy of every day read |
| `fusesn/partners.py`, `fusesn/sig.py` | partner feed and signature check |
| `fusesn/price.py` | 7-day average alpha price in dollars |
| `fusesn/feeds.py` | reads the feeds over HTTPS, or from a folder |
| `fusesn/chain.py` | btcli adapter (metagraph read, `weights set`), plus a mock |
| `fusesn/validator.py` | the loop: read, compute each day once, save, set weights |
| `fusesn/leaderboard.py` | public leaderboard, JSON and markdown |
| `fusesn/config.py` | every number, each with a `FUSE_` env override |
| `scripts/run_validator.py` | the runner |
| `tests/` | tests and JSON fixtures |

Licensed under MIT; see [LICENSE](LICENSE).
