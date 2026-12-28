# The two feeds, and how to recompute

Everything the validator uses from Fuse comes from two public feeds. No login, no key. This page describes each field and shows how anyone can check the numbers.

**Be clear about what these feeds are.** They are Fuse's own records. The sales feed is built from Fuse's payment data. **Refund rows are currently added by hand by the Fuse owner**; there is no automatic refund feed from the card processor yet. You can verify that the feed is internally consistent and that pay follows from it. You cannot verify from the feed alone that a payment really happened.

The base address is `https://usefuse.io` (`FUSE_API` in the validator).

**Status, Dec 28 2026:** the two addresses below are being built and did not answer yet when this page was written. The validator code is tested against sample files in `tests/fixtures/demo` that follow this format.

## 1. Partners: `GET /api/partners`

Which code belongs to which hotkey.

```json
{
  "v": 1,
  "netuid": 47,
  "message": "Fuse partner {code}",
  "partners": [
    {"code": "AB12CD34", "hotkey": "5F…", "sig": "0x…", "at": 1798450000000}
  ]
}
```

| Field | Meaning |
|---|---|
| `v` | feed version, `1` |
| `netuid` | the subnet, `47` |
| `message` | the text partners sign, with `{code}` as a placeholder |
| `partners[].code` | the partner code: 8 characters from A-Z and 2-9. It is the `r=` value in the link `https://app.usefuse.io/?r=<CODE>` |
| `partners[].hotkey` | the partner's hotkey address (SS58) |
| `partners[].sig` | the hotkey's sr25519 signature, in hex, over the UTF-8 text `Fuse partner <CODE>` |
| `partners[].at` | when the entry was made, in milliseconds since 1970 (UTC) |

How the validator reads it:

- An entry counts only if the signature verifies. The plain text and the `<Bytes>Fuse partner <CODE></Bytes>` form (used by browser wallets) are both accepted.
- The validator always checks the text `Fuse partner <CODE>`, whatever the `message` field says.
- One hotkey may have several codes. All of them count.
- If a code is listed more than once, the earliest valid entry (lowest `at`) holds it.
- The hotkey must also be registered on SN47. That is read from the chain, not from this feed.

## 2. Sales: `GET /api/sales?day=YYYY-MM-DD`

One UTC day of payments and refunds.

```json
{
  "v": 1,
  "day": "2026-12-28",
  "rows": [
    {"id": "9f2c41d07a3b5e18", "customer": "4b1d9e0c7f3a2256", "code": "AB12CD34", "usd": 9.0,
     "kind": "card", "what": "plus", "at": 1798450000000, "first": 1798450000000, "refund_of": ""}
  ],
  "hash": "…sha256 hex…",
  "hashed": "a note describing how the hash is made"
}
```

| Field | Meaning |
|---|---|
| `day` | the UTC day these rows belong to |
| `rows[].id` | row ID, 16 hex characters |
| `rows[].customer` | a scrambled customer ID, 16 hex characters. The same customer always gets the same ID. No name, no email |
| `rows[].code` | the partner code credited with this customer. Empty if none |
| `rows[].usd` | dollars paid. **Negative for a refund row** |
| `rows[].kind` | `card` or `crypto`. Decides when it pays: card 15 cents per dollar the next day and the rest after 30 days, crypto all of it the next day |
| `rows[].what` | what was bought: `plus`, `pro`, `max` or `credits`. Not used in the formula |
| `rows[].at` | when the payment or refund happened, in milliseconds (UTC) |
| `rows[].first` | when this customer first paid, in milliseconds. Not used by the pay formula since 0.2.0 (there is no time limit) |
| `rows[].refund_of` | for a refund row, the `id` of the payment it refunds. Otherwise empty |
| `hash` | fingerprint of the rows (below) |
| `hashed` | a human note. Ignored by the validator, like any unknown field |

Rows whose `code` belongs to no partner earn nothing.

`GET /api/sales` with no `day` lists the days that have rows:

```json
{"v": 1, "days": ["2026-12-27", "2026-12-28"]}
```

### The hash

The hash is **not** taken over the JSON text, because programs print numbers differently. It is taken over a plain text built from the rows:

- one line per row, in the order the feed gives them
- lines joined by a newline character, with no newline at the end
- each line is `id|customer|code|cents|kind|what|at|first|refund_of`
- `cents` is `usd × 100` rounded to a whole number (negative for refunds)
- `at` and `first` are the whole millisecond numbers
- `refund_of` is empty when there is none, so a payment's line ends with `|`
- a day with no rows hashes the empty text

`hash` is the SHA-256 of that text, in hex.

Example line for the row above:

```
9f2c41d07a3b5e18|4b1d9e0c7f3a2256|AB12CD34|900|card|plus|1798450000000|1798450000000|
```

### What the validator does with the hash

- It recomputes the hash of every day it reads. If it does not match, the day is refused and the pay day is not computed (100% burn until fixed).
- It keeps a local copy of each day, with the hash.
- Each day it re-reads the last 50 days. If a hash differs from its stored copy, it raises a loud alert in its log and on the public leaderboard. It keeps using its first copy.

Because of this, **Fuse must not add or change rows in a past day**. A refund is a new row on the day the refund happens. It never edits the original payment.

## 3. Recompute it yourself

You need Python 3.10+ and this repository.

```bash
git clone https://github.com/gordonaztech/fuse.git && cd fuse
python3 -m venv .venv && . .venv/bin/activate
pip install -e .
```

**The whole day, from the live feeds.** Saves no result and sends nothing. It needs a metagraph: either btcli on your machine, or a JSON file you make yourself (`{"block": 0, "owner_hotkey": "", "hotkeys": ["5…", "5…"]}`, position = UID).

```bash
python scripts/run_validator.py --day 2026-12-28 --state-dir /tmp/fuse-check
```

**The sample data, offline:**

```bash
python scripts/run_validator.py --day 2026-12-28 --fixtures tests/fixtures/demo \
  --metagraph tests/fixtures/demo/metagraph.json --price 0.45 --state-dir /tmp/fuse-demo
```

**One day's hash:**

```bash
curl -s "https://usefuse.io/api/sales?day=2026-12-28" -o day.json
python - <<'PY'
import json
from fusesn.ledger import parse_day
body = open("day.json").read()
rows, h = parse_day(body, json.loads(body)["day"])   # raises if the hash does not match
print(len(rows), "rows, hash ok:", h)
PY
```

**One partner's signature:**

```bash
python - <<'PY'
from fusesn.sig import verify
print(verify("5F…hotkey", "Fuse partner AB12CD34", "0x…signature"))
PY
```

**By hand**, for one payment:

| Step | Do this |
|---|---|
| 1 | clearing day = day of `at` + 30 (card) or + 1 (crypto). A card payment also has an early day: day of `at` + 1 |
| 2 | subtract refund rows for this `id` dated before the day you are checking |
| 3 | add this customer's earlier payments in the same calendar month (less refunds). Only what fits under $500 counts |
| 4 | on the early day, owed = counted × 0.15 |
| 5 | on the clearing day, owed = counted × 0.30, less what was paid on the early day |
| 6 | alpha = owed ÷ the 7-day average alpha price in dollars |
| 7 | weight = alpha ÷ 2,376 |

The 7-day average for pay day T is the mean, over days T−7 to T−1, of (alpha's daily closing price in TAO × the TAO price in dollars at the end of that day).

## 4. If you find a problem

- **A row of yours is missing, or a hash changed:** say so publicly and tell Fuse. Validators' alerts appear on the leaderboard.
- **The validator's result differs from yours:** compare `state/days/<day>.json` on the validator (it lists every input: partners, registered hotkeys, price, ledger hashes) with your own inputs.
