# Upcoming changes

Changes to pay rules are listed here before they ship, so partners and validators can prepare.

**Nothing on this page is built.** Nothing here is live until it appears in [CHANGELOG.md](CHANGELOG.md) with a release tag.

## Next step for what exists

| Step | What changes | Who it affects |
|---|---|---|
| Shadow period | the validator publishes what partners would earn; all weight is burned | everyone (this is the current state of the code) |
| Go live | `FUSE_SHADOW=0` in a release. Partners are paid from weights | all partners and validators |

No date is set for going live.

## Planned

| Plan | What it is | Why |
|---|---|---|
| **Burn-backed emissions through Gamma** | No alpha is paid to a partner unless at least that many dollars of SN47 alpha were bought and burned first. A sale paid through Gamma is recorded on chain, so validators would read sales from the chain, not from Fuse's records | Removes the biggest trust gap: today validators cannot verify that a payment happened |
| **Wholesale passes** | A partner burns their own TAO into SN47 through Gamma and gets the same dollar value in Fuse passes (gift codes for plans or credits) to sell or give away. Emissions rebate part of what they burned | Fully on chain, and no long hold: a burn cannot be charged back |
| **Builders lane** | A partner burns Gamma for Fuse API credits and builds their own product on it (a bot, an extension, a tool for one niche or country). Same rebate as wholesale | Distribution Fuse could not build itself; a lane for technical miners |
| **Daily on-chain fingerprint of the ledger** | Fuse posts each day's sales hash on chain | Then nobody has to rely on validators' own copies to know the feed was not rewritten |
| **Automatic refund rows** | Refunds and chargebacks flow into the sales feed from the payment processor | Today the Fuse owner adds refund rows by hand |

Rates, rebate sizes and dates for these are not decided. The links mechanism in this repository (30 cents per cleared dollar) stays as the lane for partners who do not want to put money in up front.

## Known gaps in the current design

- Validators cannot verify that a payment in the feed is real. See [docs/incentive.md](docs/incentive.md#what-validators-can-and-cannot-verify).
- No bond or collateral: if a partner leaves with a negative balance after late refunds, it is not recovered.
- No identity check for large earners.
- No on-chain record of the ledger.
