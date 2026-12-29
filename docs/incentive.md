# How pay is worked out

This page gives the full formula, a worked example, and an honest list of what a validator can and cannot check.

**Status:** shadow mode. The numbers are computed and published. Nothing is paid yet.

## The idea

A partner brings a customer to Fuse. The customer pays Fuse. The partner is owed **30 cents for each dollar**, paid in SN47 alpha, for as long as that customer keeps paying. Emissions that nobody earned are burned.

Pay follows sales. There is no fixed daily pot: on a day with more sales more alpha is paid and less is burned, and on a day with fewer sales more is burned.

**Holding rate.** A partner who keeps the alpha they earn is owed **40 cents for each dollar** instead of 30.

A partner can never get more than 45 cents per dollar (40 for holding, plus 5 for a founder). So buying your own plan through your own link always loses money.

## The rules

| Name in the code | Default | Meaning |
|---|---|---|
| `RATE` | 0.30 | dollars owed per dollar paid |
| `HOLD_RATE` | 0.40 | dollars owed per dollar paid to a partner who is holding |
| `HOLD_KEEP` / `HOLD_DAYS` | 0.90 / 30 | holding = the alpha staked on the hotkey is at least 90% of what it earned in the last 30 pay days |
| `FOUNDER_BONUS` | 0.05 | added to either rate for a [founder](#founders) |
| `FOUNDER_USD` / `FOUNDER_SLOTS` | 100 / 100 | a founder bought $100 of alpha with TAO on the hotkey and keeps it; 100 places |
| `HOLD_CRYPTO_DAYS` | 1 | a crypto payment clears on payment day + 1 and pays all 30 cents then |
| `CARD_EARLY_RATE` | 0.15 | the part of the 30 cents a card payment pays early |
| `HOLD_EARLY_DAYS` | 1 | the early share is paid on payment day + 1 |
| `HOLD_CARD_DAYS` | 7 | a card payment clears on payment day + 7 and pays the rest then |
| `PRICE_DAYS` | 7 | dollars become alpha at the 7-day average alpha price |
| `MINER_SLOT_ALPHA_DAY` | 2,376 | the miner share of emissions: 33% of 7,200 alpha a day |
| `SHADOW` | 1 | 1 = publish only, burn everything. 0 = pay |

Two limits are in the [fine print](#fine-print). All days are UTC days.

## The formula, step by step

For pay day **T**, the validator uses only sales rows dated **before T**. So everything it needs is complete when T starts.

1. **Find the payments that pay today.** A crypto payment made on Dec 27 clears on Dec 28. A card payment made on Dec 27 gets its early share on Dec 28 and clears on Jan 3. A card payment made on Dec 21 clears on Dec 28.
2. **Take off refunds made before today.** If the whole payment was refunded, it earns nothing.
3. **Apply the customer limit** (see the fine print).
4. **Check the partner.** The row's code must belong to a partner whose signature is valid and whose hotkey is registered on SN47 today. If not, the sale earns nothing and stays burned.
5. **Work out dollars owed.**
   - Early share of a card payment: counted dollars × 0.15.
   - A payment that clears today: counted dollars × 0.30, or × 0.40 if the partner is holding today, less the early share already paid for it.
   - Then subtract refunds that arrived **yesterday** for payments that had already cleared, and any negative balance carried over from earlier days.

   If the result is below zero, the partner gets nothing today and the negative balance is carried to tomorrow.
6. **Convert to alpha.** Dollars owed ÷ the 7-day average alpha price in dollars.
7. **Set weights.** A partner's weight is their alpha ÷ 2,376. UID 0 gets 1 minus the sum of all partner weights. The chain burns what goes to UID 0.

These weights stay in place for the 24 hours of pay day T. The next day is computed about one hour after 00:00 UTC (`SETTLE_HOURS`).

## Worked example

Alpha price (7-day average): **$0.45**. Pay day: **Dec 28 2026**. This is the sample data in `tests/fixtures/demo`; you can run it yourself (see [ledger.md](ledger.md)). In the sample the validator starts on Dec 27, so the card payments made a week earlier had no early share and pay all 30 cents when they clear.

| Sale | Paid on | Kind | Amount | What happens on Dec 28 | Counted |
|---|---|---|---|---|---|
| 1, Alice's link | Dec 21 | card | $19 | clears (day 7) | $19 at 30 cents |
| 2, Alice's link | Dec 21 | card | $9 | refunded on Dec 24, before clearing | $0 |
| 3, Bob's link | Dec 21 | card | $600 | clears, over the customer limit | $500 at 30 cents |
| 4, Charlie's link | Dec 21 | card | $9 | Charlie's hotkey is not registered on SN47 | $0, burned |
| 5, Dave's link | Dec 21 | card | $9 | Dave's signature does not verify | $0, burned |
| 6, Bob's second link | Dec 21 | card | $19 | clears. The customer first paid over a year ago and still counts | $19 at 30 cents |
| 7, Bob's second link | Dec 27 | crypto | $50 | clears (day 1) | $50 at 30 cents |
| 10, Alice's link | Dec 27 | card | $20 | early share (day 1). The rest is paid on Jan 3 | $20 at 15 cents |

| Partner | Owed | Alpha (÷ $0.45) | Weight (÷ 2,376) |
|---|---|---|---|
| Alice | $19 × 0.30 + $20 × 0.15 = $8.70 | 19.33 | 0.0081 |
| Bob (two codes) | $569 × 0.30 = $170.70 | 379.33 | 0.1597 |
| **All partners** | **$179.40** | **398.67** | **0.1678** |
| UID 0 (burned) | | 1,977.33 | 0.8322 |

**A refund after clearing.** Alice also had a $9 card sale that cleared and paid on Dec 27 ($2.70). The customer was refunded on Dec 28. On pay day Dec 29 Alice has no new sales, so her balance becomes **−$2.70**. On Dec 30 a $19 sale clears: $5.70 − $2.70 = **$3.00** owed, 6.67 alpha.

**A refund after the early share.** A customer pays $10 by card on Dec 27. On Dec 28 the partner is paid the early $1.50. The customer is refunded on Dec 30. On Jan 3, when the payment would have cleared, the partner is owed $0 less the $1.50 already paid: the balance becomes **−$1.50** and comes off later earnings. With a refund of $4 instead: $6 × 0.30 − $1.50 = **$0.30** owed.

## The holding rate

Each pay day the validator reads the alpha staked on every hotkey from the chain. It adds up the alpha the hotkey was paid on the pay days of the last 30 days. If the stake is at least 90% of that sum, the partner is **holding** and payments that clear today earn 40 cents per dollar.

- A new partner has earned nothing yet, so they start at 40 cents.
- Sell or move more than 10% of the last 30 days of earnings off the hotkey and the rate is 30 cents, from the next pay day until the stake is back above the line.
- The early share of a card payment is 15 cents for everyone. A holder gets the other 25 cents when it clears.
- Alpha that other people stake on the hotkey counts as stake. Alpha moved to another hotkey does not.
- The list of holders used for a day is saved in that day's file (`inputs.holders`), so anyone can check it against the chain.
- The sample data has no stakes, so the worked example above is at 30 cents.

## Founders

The first 100 partners who **buy $100 of alpha with TAO on their own hotkey, and keep it there**, get 5 cents per dollar on top of their rate: 35 cents, or 45 cents while holding. It lasts for as long as the alpha stays.

The validator checks it from the public record of every buy, sell and move of alpha on the subnet (`TRADES_URL`, api.taoswap.org), counted from `FOUNDER_START`. For one hotkey:

```
bought = alpha bought with TAO through the pool and staked on the hotkey
left   = alpha sold from the hotkey + alpha moved off it to another hotkey
earned = alpha the hotkey was paid by this mechanism since FOUNDER_START
net    = bought − max(0, left − earned)
```

- **Becoming a founder.** On the first pay day where `net` is at least $100 of alpha at that day's 7-day price, and a place is free, the hotkey is a founder from that pay day. The hotkey must be registered and linked to a partner code. That amount of alpha is then fixed for the hotkey: a later price change does not move it. Buy a little more than $100 to be safe.
- **Only real buys count.** Alpha you already own, moved in from another hotkey, is not a buy. A swap in from another subnet is, because it goes through the pool. Stake added by anyone on your hotkey counts, so stake it on your own hotkey, not on a validator.
- **Keeping it.** You may sell what the subnet paid you. On the first pay day where `net` is below your fixed amount, you stop being a founder and the hotkey cannot become one again. The place opens for someone else.
- **Holding is counted on top.** For the [holding rate](#the-holding-rate), a founder's stake is counted less the founder amount.
- **Places.** If more hotkeys qualify on one day than there are places, the earliest first buy wins.
- Everything is saved in the day's file: `inputs.founders` and `inputs.founder_book` (the founders, the hotkeys that lost it, and the numbers behind each).
- If the record of trades cannot be read on a day, yesterday's founders are kept and an alert is written.

## Fine print

- **One customer counts for at most $500 per calendar month** (`CUSTOMER_CAP_USD`). The validator adds up what the customer already paid earlier in the same month, less refunds, across all partners and in time order. Only the part that fits under $500 counts. Refunded money does not use up the limit.
- **A day can never pay more than the miner emission of that day**, 2,376 alpha. If all partners together are owed more, everyone is multiplied by the same factor. The amount cut is not carried forward. At $0.45 per alpha this needs more than about $3,500 of counted sales in one day.
- **A card payment can still be refunded or charged back after it has paid in full** (day 7). The amount paid for it is then taken off the partner's later earnings; a balance below zero is carried forward until it is cleared.
- **The early share is an advance.** If a card payment is refunded or charged back, the advance is taken off the partner's later earnings.
- **These rules can change.** A change is listed in [CHANGELOG.md](../CHANGELOG.md) with the version that carries it. Payments that have already been paid out are not recomputed.

## Details that matter

- **Refund timing.** A refund dated before a pay day reduces what that payment earns on that day. A refund dated on or after the clearing day is taken off later earnings, on the pay day after the refund's date.
- **A refund never takes back more than was counted.** If only $500 of a $600 payment counted, at most $500 × 0.30 can be taken back.
- **Balances are kept per code.** A negative balance stays with the code until that code's earnings cover it.
- **Several codes on one hotkey** all count, and are added together for the weight.
- **Small amounts.** The chain stores weights in steps of 1/65,535. One step is about 0.036 alpha a day. An amount smaller than one step rounds down to zero for that day.
- **Missed days.** If no validator computes a pay day, that day's earnings are not paid later. Each day's weights only reflect that day. A card payment whose early day was missed pays all 30 cents when it clears.
- **Registration.** The hotkey must be registered on each day a payment pays. If it is not registered on the early day, the whole 30 cents is paid on the clearing day, if it is registered then.
- **Shadow and live are separate.** Balances and credits from shadow days do not carry into live days.
- **If something cannot be read** (a feed is down, a hash does not match, no price), the validator does not guess. It burns 100% until the day can be computed.

## What validators can and cannot verify

This is an affiliate programme paid in emissions. **The sales data is Fuse's own payment records.** Read this table before you decide how much to trust it.

| Thing | Can anyone verify it? |
|---|---|
| A partner is holding | **Yes.** Stakes are on chain; earnings are in the validator's day files |
| A hotkey owns a code | **Yes.** The signature is public and checked with the hotkey's public key |
| The hotkey is registered on SN47 | **Yes.** Read from the chain |
| The feed was not changed after it was read | **Partly.** Each validator keeps its own copy of every day and flags any later change. There is no on-chain fingerprint yet (see [UPCOMING.md](../UPCOMING.md)) |
| The weights match the feeds and the formula | **Yes.** Anyone can recompute them with this code |
| The alpha price used | **Yes**, against public price sources |
| A payment in the feed really happened | **No.** Only Fuse and its payment processor know |
| The customer is a real, separate person | **No.** Fuse's own fraud checks only |
| All real refunds are in the feed | **No.** Refund rows are added by hand by the Fuse owner today. There is no automatic refund feed from the card processor yet |
| A partner's real sales are all in the feed | **Only by that partner**, who knows their own customers |

What this means in plain words:

- Fuse writes the ledger and Fuse receives the money being counted. A dishonest ledger could not be caught by validators alone.
- Nothing technical stops the owner from buying plans through a friendly link. The 30% rate, the burn of everything unearned, and public feeds limit the damage. They do not remove the risk.
- The early share adds one more risk: a card payment that is later charged back has already paid 15 cents per dollar, and that is recovered only from the partner's later earnings.
- Validators here do bookkeeping. They do not test miners.

The planned fix for the largest gap is burn-backed pay, where a sale is an on-chain fact. It is not built. See [UPCOMING.md](../UPCOMING.md).

## Fraud rules that are not in the code

These are enforced by Fuse before a row enters the feed, or by removing a partner. The validator cannot see them.

- No self-referral.
- No ads on the Fuse brand name.
- No spam and no false claims.
- Partners must say they are paid.

See [miner.md](miner.md#rules).
