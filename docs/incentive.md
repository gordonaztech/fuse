# How pay is worked out

This page gives the full formula, a worked example, and an honest list of what a validator can and cannot check.

**Status:** shadow mode. The numbers are computed and published. Nothing is paid yet.

## The idea

A partner brings a customer to Fuse. The customer pays Fuse. The partner is owed **30 cents for each dollar**, paid in SN47 alpha. Emissions that nobody earned are burned.

A partner can never get more than 30 cents per dollar. So buying your own plan through your own link always loses money.

## The rules

| Name in the code | Default | Meaning |
|---|---|---|
| `RATE` | 0.30 | dollars owed per dollar paid |
| `MONTHS` / `WINDOW_DAYS` | 12 / 365 | a payment counts if it was made within 365 days of that customer's first payment |
| `HOLD_CARD_DAYS` | 45 | a card payment clears on payment day + 45 |
| `HOLD_CRYPTO_DAYS` | 7 | a crypto payment clears on payment day + 7 |
| `CUSTOMER_CAP_USD` | 500 | one customer counts for at most $500 per calendar month |
| `PRICE_DAYS` | 7 | dollars become alpha at the 7-day average alpha price |
| `POT_ALPHA_PER_DAY` | 600 | the most all partners together can be paid in a day |
| `MINER_SLOT_ALPHA_DAY` | 2,376 | the miner share of emissions: 33% of 7,200 alpha a day |
| `SHADOW` | 1 | 1 = publish only, burn everything. 0 = pay |

All days are UTC days.

## The formula, step by step

For pay day **T**, the validator uses only sales rows dated **before T**. So everything it needs is complete when T starts.

1. **Find the payments that clear today.** A payment clears on its payment day plus the hold. A card payment made on Nov 13 clears on Dec 28. A crypto payment made on Dec 21 clears on Dec 28.
2. **Take off refunds made before today.** If the whole payment was refunded, it earns nothing.
3. **Check the 12-month window.** The payment must fall within 365 days of that customer's first payment.
4. **Apply the customer cap.** Add up what this customer already paid earlier in the same calendar month (less refunds). Only the part that fits under $500 counts.
5. **Check the partner.** The row's code must belong to a partner whose signature is valid and whose hotkey is registered on SN47 today. If not, the sale earns nothing and stays burned.
6. **Work out dollars owed.** Counted dollars × 0.30. Then subtract:
   - refunds that arrived **yesterday** for payments that had already cleared and been credited, and
   - any negative balance carried over from earlier days.

   If the result is below zero, the partner gets nothing today and the negative balance is carried to tomorrow.
7. **Convert to alpha.** Dollars owed ÷ the 7-day average alpha price in dollars.
8. **Apply the pot.** If all partners together are owed more than 600 alpha, everyone is multiplied by the same factor so the total is exactly 600.
9. **Set weights.** A partner's weight is their alpha ÷ 2,376. UID 0 gets 1 minus the sum of all partner weights. The chain burns what goes to UID 0.

These weights stay in place for the 24 hours of pay day T. The next day is computed about one hour after 00:00 UTC (`SETTLE_HOURS`).

## Worked example

Alpha price (7-day average): **$0.45**. Pay day: **Dec 28 2026**. This is the sample data in `tests/fixtures/demo`; you can run it yourself (see [ledger.md](ledger.md)).

| Sale | Paid on | Kind | Amount | What happens on Dec 28 | Counted |
|---|---|---|---|---|---|
| 1, Alice's link | Nov 13 | card | $19 | clears (day 45) | $19 |
| 2, Alice's link | Nov 13 | card | $9 | refunded on Nov 20, before clearing | $0 |
| 3, Bob's link | Nov 13 | card | $600 | over the $500 customer cap | $500 |
| 4, Charlie's link | Nov 13 | card | $9 | Charlie's hotkey is not registered on SN47 | $0, burned |
| 5, Dave's link | Nov 13 | card | $9 | Dave's signature does not verify | $0, burned |
| 6, Bob's link | Nov 13 | card | $19 | customer first paid more than 365 days earlier | $0 |
| 7, Bob's second link | Dec 21 | crypto | $50 | clears (day 7) | $50 |

| Partner | Counted | Owed (× 0.30) | Alpha (÷ $0.45) | Weight (÷ 2,376) |
|---|---|---|---|---|
| Alice | $19 | $5.70 | 12.67 | 0.0053 |
| Bob (two codes) | $550 | $165.00 | 366.67 | 0.1543 |
| **All partners** | **$569** | **$170.70** | **379.33** | **0.1597** |
| UID 0 (burned) | | | 1,996.67 | 0.8403 |

379.33 alpha is under the 600 pot, so nobody is scaled down.

**A refund after clearing.** Alice also had a $9 card sale that cleared and paid on Dec 27 ($2.70). The customer was refunded on Dec 28. On pay day Dec 29 Alice has no new sales, so her balance becomes **−$2.70**. On Dec 30 a $19 sale clears: $5.70 − $2.70 = **$3.00** owed, 6.67 alpha.

**If the pot is exceeded.** Suppose partners are owed 2,100 alpha in one day. The factor is 600 ÷ 2,100 = 0.2857. A partner owed 1,800 gets 514.29. A partner owed 300 gets 85.71. The amount cut is not carried forward.

## Details that matter

- **Refund timing.** A refund dated before the clearing day cancels the payment (in part or in full). A refund dated on or after the clearing day is taken off later earnings, on the pay day after the refund's date.
- **A refund never takes back more than was counted.** If only $500 of a $600 payment counted, at most $500 × 0.30 can be taken back.
- **Balances are kept per code.** A negative balance stays with the code until that code's earnings cover it.
- **The cap follows the customer**, across all partners, in time order within the calendar month. Refunded money does not use up the cap.
- **Several codes on one hotkey** all count, and are added together for the weight.
- **Small amounts.** The chain stores weights in steps of 1/65,535. One step is about 0.036 alpha a day. An amount smaller than one step rounds down to zero for that day.
- **Missed days.** If no validator computes a pay day, that day's earnings are not paid later. Each day's weights only reflect that day.
- **Shadow and live are separate.** Balances and credits from shadow days do not carry into live days.
- **If something cannot be read** (a feed is down, a hash does not match, no price), the validator does not guess. It burns 100% until the day can be computed.

## What validators can and cannot verify

This is an affiliate programme paid in emissions. **The sales data is Fuse's own payment records.** Read this table before you decide how much to trust it.

| Thing | Can anyone verify it? |
|---|---|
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
- Validators here do bookkeeping. They do not test miners.

The planned fix for the largest gap is burn-backed pay, where a sale is an on-chain fact. It is not built. See [UPCOMING.md](../UPCOMING.md).

## Fraud rules that are not in the code

These are enforced by Fuse before a row enters the feed, or by removing a partner. The validator cannot see them.

- No self-referral.
- No ads on the Fuse brand name.
- No spam and no false claims.
- Partners must say they are paid.

See [miner.md](miner.md#rules).
