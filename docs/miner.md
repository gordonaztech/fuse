# Become a Fuse partner (mining on SN47)

A miner on SN47 is a **partner**: someone who brings paying customers to [Fuse](https://usefuse.io) through a personal link. You are paid in SN47 alpha for the money your customers pay.

**You do not run a server.** No machine to keep online, no GPU, no API keys.

**Status:** shadow mode. You can sign up and share your link today. The public leaderboard shows what you would earn. Real pay starts when a release in [CHANGELOG.md](../CHANGELOG.md) says so.

## What you earn

- **30 cents of alpha for every dollar** your customer pays Fuse.
- For **as long as that customer keeps paying**. There is no time limit.
- You start earning **the day after** a customer pays. A crypto payment pays all 30 cents the next day. A card payment pays **15 cents the next day** and the other **15 cents after 30 days**, when it clears.
- **Hold and earn 40 cents.** Keep at least 90% of the alpha you earned in the last 30 days staked on your hotkey and you are paid 40 cents per dollar instead of 30. New partners start at 40.
- **Founders earn 5 cents more, for good.** The first 100 partners who buy $100 of alpha with TAO on their own hotkey, and keep it there, are paid 35 cents per dollar, or 45 while holding. See [Become a founder](#become-a-founder).
- Pay follows sales. There is no fixed daily pot to share.
- There is no ranking. Five customers earn exactly five customers' worth.

The formula and a worked example are in [incentive.md](incentive.md).

## Set up, step by step

### 1. Get a hotkey registered on SN47

You need a Bittensor wallet with a hotkey, and that hotkey must be registered on subnet 47. Registration costs TAO; the prompt shows the price before you confirm.

```bash
btcli wallet create --wallet-name mywallet --hotkey partner1
btcli subnets register --netuid 47 --wallet-name mywallet --hotkey partner1 --network finney
```

Flag names change between btcli versions. Check with `btcli subnets register --help`. Write your seed phrases down offline. Nobody at Fuse will ever ask for them.

### 2. Get your partner code

1. Sign in at [app.usefuse.io](https://app.usefuse.io).
2. Open **Invite friends**.
3. Choose **Become a partner**.
4. You are shown a code. It is 8 characters, letters A-Z and digits 2-9. Example: `AB12CD34`.

### 3. Sign the text with your hotkey

Sign exactly this text, with your own code in place of `<CODE>`:

```
Fuse partner <CODE>
```

With btcli:

```bash
btcli wallet sign --wallet mywallet --wallet-hotkey partner1 --use-hotkey --message "Fuse partner AB12CD34"
```

- `--use-hotkey` matters. Sign with the **hotkey**, not the coldkey.
- The text must match exactly: capital F, one space between words, your code in capitals, no full stop.
- Option names differ between btcli versions. Run `btcli wallet sign --help` first and use the names it shows.

btcli prints a signature: a long string of letters and digits.

### 4. Paste your hotkey and signature

On the same partner page, paste:

- your hotkey address (starts with `5`), and
- the signature.

Fuse adds you to the public partner list. Validators check your signature themselves. If it does not verify, you are not paid.

### 5. Share your link

```
https://app.usefuse.io/?r=<CODE>
```

Anyone who signs up through it and pays is your customer.

## Become a founder

There are 100 places. Link your hotkey first (steps 1 to 4 above).

1. Buy at least $100 of SN47 alpha **with TAO**, staked on **your own partner hotkey** (not on a validator). With btcli: `btcli stake add --netuid 47 --hotkey <your hotkey address> --amount <TAO>`. Buy a little more than $100, because the amount is checked at the 7-day average price.
2. The next pay day (after 01:00 UTC) the leaderboard lists you as a founder.
3. Keep it there. You may sell the alpha the subnet pays you. If you sell or move any of the founder alpha, you stop being a founder and that hotkey cannot become one again.

Only alpha bought after the start date counts. Alpha you already own, moved in from another hotkey, does not. Alpha staked on your own hotkey earns no validator dividends. The exact rule is in [incentive.md](incentive.md#founders).

## When pay arrives

| Day | What happens |
|---|---|
| 0 | your customer pays by card |
| 1 | about 01:00 UTC, validators add the early half (15 cents per dollar) to that day's weights. The chain pays your hotkey during those 24 hours, a little each tempo (about every 72 minutes) |
| 30 | the payment clears. The other half is paid the same way |

A crypto payment cannot be charged back, so all 30 cents are paid on day 1.

Pay arrives as SN47 alpha staked on your hotkey. You can see it with `btcli wallet overview --netuid 47`.

Things that change what you get:

- **A refund**: refunded money earns nothing. If you were already paid for it (the early half, or a refund after day 30), the amount is taken off your later earnings.
- **Your hotkey is not registered on a day a payment pays**: that part earns nothing, and it is not paid later. Keep your hotkey registered.
- **Fine print**: the full terms, including the limits on a single customer and on a single day, are in [incentive.md](incentive.md#fine-print).
- **The alpha price**: dollars are turned into alpha at the 7-day average price. If the price falls after you are paid, your alpha is worth less.

## Check your own numbers

- The public partner list: `https://usefuse.io/api/partners`. Find your code and hotkey.
- The public sales list: `https://usefuse.io/api/sales?day=YYYY-MM-DD`. Rows with your code are your sales. Customers appear as scrambled IDs, never names or emails.
- The validator's leaderboard shows what each partner earned, or would earn in shadow mode.

If a customer you know paid and no row shows your code, tell Fuse. See [ledger.md](ledger.md) to recompute a day yourself.

## Rules

Break these and your code is removed.

1. **No self-referral.** Do not buy through your own link, and do not have someone in your household do it. It loses money anyway: you pay $1 to get 30 cents.
2. **No brand-bidding ads.** Do not run ads on the word "Fuse", "usefuse" or close spellings.
3. **No spam.** No bulk unsolicited messages, no fake reviews, no bots.
4. **Say you are paid.** Wherever you share your link, make clear you earn from it.
5. **No false claims** about what Fuse does, especially about privacy.

## Honest notes

- The sales list is **Fuse's own payment records**. Validators check signatures and arithmetic. They cannot check that a payment happened. You can check your own rows.
- **Refunds are entered by hand** by the Fuse owner today.
- Pay is in alpha, not dollars. Its price moves.
- Paying commission in a token may have tax consequences where you live. That is yours to check.

## Questions

**Can one hotkey have several codes?** Yes. They are added together.

**Can two hotkeys share a code?** No. The earliest valid entry holds the code.

**Do I need to keep btcli or a computer running?** No. You need btcli once to register and once to sign.

**I used a browser wallet to sign. Does that work?** Yes. Browser wallets wrap the text in `<Bytes>…</Bytes>` before signing. Validators accept both forms.
