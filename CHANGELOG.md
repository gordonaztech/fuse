# Changelog

Versions follow `MAJOR.MINOR.PATCH`. A change to a pay rule is always listed here, with the env var that carries it.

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
