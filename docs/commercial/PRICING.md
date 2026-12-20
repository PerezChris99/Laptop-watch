# LaptopWatch — proposed commercial pricing and entitlements

**Pricing proposal only. A tested, operator-provisioned Paddle webhook/transaction/adjustment/entitlement backend now exists under `services/billing/`; desktop/mobile signed entitlement source and checkout source now exist, but no live checkout, merchant approval, signed release or purchased entitlement is active.**

| Plan | Suggested price | Devices | Media/network | Evidence |
|---|---|---|---|---|
| Free | $0 | Proposed 1 laptop | Proposed local-LAN feature set | No tier-specific retention promise; local retention policy remains to be approved |
| Pro | $4.99/mo or $39/year (proposal only) | Proposed 3 laptops | Proposed WAN/relay feature set | No live entitlement or tier-based retention commitment |
| Business | $14.99/mo or $129/year (proposal only) | Proposed 10 licensed devices | SSO and priority relay are not currently accepted product capabilities | No live SLA, priority support, invoice or retention commitment |

**Do not publish these as live promises.** Prices and tiers have not been activated with the Merchant of Record. Relay location and incident retention are currently owner-configured independently (1–365 days, 30-day default); there is no verified tier-specific retention scheduler. Every tier still needs entitlement enforcement, billing/renewal acceptance, retention design, support processes and quota tests. Business "unlimited" plus relay has significant unbounded abuse/cost risk; establish fair-use concurrent streams/GB, SSO capability and SLA before activating that tier.

## Checkout architecture (source implemented; provider acceptance pending)

Paddle integration source exists, but live merchant onboarding, sandbox checkout and acceptance remain outstanding. Confirm merchant eligibility, tax coverage, refund terms, payout availability in the operating country and app-store policy before activating any price or plan. Store only signed license entitlements/metadata; card data stays with the merchant. Graceful offline-verifiable signed license lease; revalidation on renewal and device change. One entitlement should unlock Android and desktop for an authorized device allocation. No hand-built card processor or unbounded TURN relay service.

## Pricing operational checks

Measure actual relay egress GB/user/month; calculate monthly gross margin after TURN hosting, storage, merchant fees, refunds and taxes. Confirm budget for free users (LAN-only). Validate refund/suspension and account deletion workflows, receipts, billing contact, chargeback procedures, country pricing and mobile-store linking rules with current policies.

**Business approval required:** legal seller, currency, regional taxes, support capacity, device limits and exact prices.
