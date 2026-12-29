# Changelog

Versions follow `MAJOR.MINOR.PATCH`. A change to a pay rule is always listed here, with the env var that carries it.

## 0.4.0 (Dec 29 2026, live)

- **Live on SN47.** The validator pays partners by default (`FUSE_SHADOW` default 1 → 0). Shadow mode stays as a testing switch.

## 0.3.0 (Dec 29 2026, founders)

- **Founders.** The first 100 partners (`FUSE_FOUNDER_SLOTS`) who buy $100 of alpha (`FUSE_FOUNDER_USD`) with TAO on their own hotkey and keep it get 5 cents per dollar (`FUSE_FOUNDER_BONUS`) on top of their rate, for as long as the alpha stays. Checked from the public record of trades (`FUSE_TRADES_URL`), counted from `FUSE_FOUNDER_START`. Selling or moving the founder alpha ends it for that hotkey for good.
- **Cards clear after 7 days**, not 30 (`FUSE_HOLD_CARD_DAYS`). A refund or chargeback after that comes off the partner's later earnings, as before.
- For the holding rate, a founder's stake is counted less the founder amount.
- Day files: `inputs.founders`, `inputs.founder_book`; totals have `founders_paid`. The leaderboard has a `founders` section.
- New command line option `--trades <file>` for dry runs.

## 0.2.0 (Dec 28 2026, pay from day one, shadow mode)

Pay rules changed before anything went live. **Still not live on chain.** A validator moving from 0.1.0 must start with an empty state directory: days saved by 0.1.0 do not replay under these rules.

- **No time limit.** A customer earns for the partner for as long as the customer keeps paying. `FUSE_WINDOW_DAYS` is gone.
- **Crypto clears the next day.** `FUSE_HOLD_CRYPTO_DAYS` 7 → 1.
- **Cards pay half early.** 15 cents per dollar on payment day + 1 (`FUSE_CARD_EARLY_RATE`, `FUSE_HOLD_EARLY_DAYS`), the other 15 when the payment clears.
- **Cards clear after 30 days**, not 45 (`FUSE_HOLD_CARD_DAYS`).
- **Refund after the early share.** On the clearing day the partner is owed 30 cents per dollar that was not refunded, less the early share already paid. If that is below zero it is carried as a negative balance.
- **No daily pot.** Pay follows sales. `FUSE_POT_ALPHA_PER_DAY` is gone. Partners are scaled down only if they are owed more than the whole miner emission of the day (`FUSE_MINER_SLOT_ALPHA_DAY`).
- **Holding rate.** 40 cents per dollar (`FUSE_HOLD_RATE`) for a partner whose hotkey still has at least 90% (`FUSE_HOLD_KEEP`) of the alpha it earned in the last 30 pay days (`FUSE_HOLD_DAYS`) staked on it. Read from the metagraph (`alpha_stake`).
- Day files: `inputs.holders`; `credited` entries carry the `rate` paid; `credited` now also holds `<payment id>:early` entries; totals have `early_sales`, `early_usd` and `alpha_before_scale` (was `alpha_before_pot`); `pot_alpha` is gone.

## 0.1.0 (Dec 28 2026, Links, shadow mode)

First version of the Fuse incentive mechanism for SN47. **Not live on chain.** Shadow mode is the default: the validator computes and publishes what each partner would earn and sends 100% of weight to UID 0.

- **Partners, not servers.** A miner is a partner with a registered hotkey and a personal link. No axon, no jobs.
- **Pay rule.** 30 cents of alpha per net cleared dollar (`FUSE_RATE`), for payments within 365 days of a customer's first payment (`FUSE_WINDOW_DAYS`).
- **Holds.** Card payments clear after 45 days, crypto after 7 (`FUSE_HOLD_CARD_DAYS`, `FUSE_HOLD_CRYPTO_DAYS`).
- **Refunds.** Before clearing: the payment earns nothing. After clearing: deducted from the partner's later earnings, carried as a negative balance.
- **Customer cap.** One customer counts for at most $500 per calendar month (`FUSE_CUSTOMER_CAP_USD`).
- **Price.** Dollars become alpha at the 7-day average alpha price in dollars (Taoswap daily candles × CoinGecko daily TAO price).
- **Pot.** At most 600 alpha a day for all partners (`FUSE_POT_ALPHA_PER_DAY`); above it everyone is scaled by the same factor.
- **Weights.** weight = alpha owed ÷ 2,376 (`FUSE_MINER_SLOT_ALPHA_DAY`); the rest goes to UID 0 and is burned. No ranking curve, no top N.
- **Who is paid.** Only partners whose signature over `Fuse partner <CODE>` verifies and whose hotkey is registered on SN47.
- **Feeds.** `GET /api/partners` and `GET /api/sales?day=`. The validator checks each day's hash, keeps a local copy, and raises an alert if a day it has read later changes.
- **Restart-safe.** Each pay day is computed once and saved with its inputs; `--day` recomputes a saved day and reports whether the answer is the same.
- **Fail closed.** If a feed, a hash or the price cannot be read, the day is not computed and weights are 100% burn.

Not in this version: burn-backed emissions through Gamma, wholesale passes, the builders lane, an on-chain fingerprint of the ledger. See [UPCOMING.md](UPCOMING.md).
