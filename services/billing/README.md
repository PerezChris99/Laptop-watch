# LaptopWatch commercial subscriptions — source integration

**Status: local billing code and contract tests only. NOT live merchant checkout,
NOT a signed customer build, NOT a verified production service.**

Uses Paddle Billing as the proposed Merchant of Record. No card data, email
address or customer portal bearer URLs are stored locally. Paddle merchant
eligibility (particularly security/anti-theft software) and the actual seller,
prices, plan rights, refunds, taxes, payouts, mobile store policies, and legal
terms require owner approval. **Never activate without commercial approval.**

## Trust flow

```mermaid
sequenceDiagram
    participant Owner as Verified operator
    participant Checkout as Paddle hosted checkout
    participant Webhook as Billing service
    participant DB as SQLite billing ledger
    participant Device as Registered desktop key
    Owner->>Webhook: Provision account + signed device public key (operator-only)
    Owner->>Webhook: Request 15min checkout ticket (operator-only)
    Owner->>Checkout: Open exact priceId + opaque signed customData ticket
    Checkout-->>Webhook: subscription.* webhook (raw body HMAC SHA256)
    Webhook->>Webhook: Validate ts, HMAC, price, ticket and event order
    Webhook->>DB: Durable subscription change + event dedupe
    Device->>Webhook: Signed nonce challenge for device-specific lease
    Webhook-->>Device: Short-lived Ed25519 signed entitlement
    Device->>Device: Check embedded issuer public key + device + expiry
```

A **verified `subscription.*` event plus a matching verified
`transaction.completed` payment event** is required to grant a paid
entitlement. A checkout success callback or uncollected invoice does not
authorize access. Verified `adjustment.created/updated` refund and
chargeback events place a conservative entitlement hold pending manual
reconciliation. The service denies leases for past_due, canceled, paused,
expired, refunded/held, revoked, unregistered or over-quota identities;
unrecognized prices are rejected. Out-of-order webhook events cannot
reactivate a canceled subscription. Missing information is fail-closed.

## Setup on a trusted host

1. Obtain **written Paddle approval** for the product category and operating
   jurisdiction, then provision *sandbox* products/prices and a webhook
   notification destination. Final approval and production API keys are not
   supplied by this repository.
2. Set environment values from `.env.example` using a secret manager. Enforce
   TLS 1.2+ at a trusted proxy, accept webhook POSTs only at `/webhooks/paddle`,
   rate-limit and network-restrict `/v1/admin/*`; NEVER expose the operator
   bearer in a browser or mobile app. Set `LW_TRUSTED_PROXY_IPS` to the exact
   reverse-proxy source IP address(es); do not use `*`. The billing service
   listens on loopback and only trusts forwarded client addresses from those
   configured proxy peers.
3. Generate the Ed25519 issuer key offline and protect its private bytes:
   `python -c "from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey; from cryptography.hazmat.primitives import serialization; k=Ed25519PrivateKey.generate(); print(k.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()).decode())"`
   Do **not** print that key on shared machines; deploy through secret storage.
   Embed the corresponding **public key** into trusted desktop builds after an
   independent review and require it when verifying offline leases. NEVER trust
   an unverified `public_key` returned alongside an API response.
4. `python -m pip install -e './services/billing[test]'`
5. `python -m pytest -q services/billing/tests`
6. `laptopwatch-billing` starts the server on **127.0.0.1:8899**. Use a
   properly secured TLS reverse proxy for public webhook and lease traffic.
7. Operator provisions `POST /v1/admin/accounts`, then creates a one-use invitation using `POST /v1/admin/invitations`. The customer desktop uses `billing enroll` with the out-of-band invitation, cryptographically proving possession of its Ed25519 key. The legacy operator-only device route `POST /v1/admin/devices` remains available. The desktop then obtains a short-lived authorized checkout ticket using
   `POST /v1/admin/checkout-ticket`; provide approved `price_id` and checkout
   ticket bound to its real merchant price. The browser page at /checkout
   uses Paddle.js with only the public client-side token, validates the ticket
   server-side, and opens hosted checkout. The operator can also issue a
   ticket through POST /v1/admin/checkout-ticket. Operator enrollment is still
   required, so this is **not** open anonymous registration.
8. Configure the Paddle notification destination to deliver
   `subscription.*`, `transaction.completed`, `adjustment.created`, and
   `adjustment.updated` event families. Neither a subscription event without
   a recorded completed payment nor a checkout success screen grants access.
   On signed Paddle subscription creation, the first webhook must include
   `custom_data.laptopwatch_checkout_ticket`. It is copied to subscriptions
   for recurring prices. Events without a valid ticket or pre-existing account
   binding return 422 and require manual reconciliation. Once a subscription
   has been bound, updates use the persisted account/merchant customer ID.
9. After operator provisioning of the desktop device, a registered device
   can independently request a checkout authorization with signed
   `POST /v1/billing/checkout-ticket`. Sign the exact bytes
   `LW-CHECKOUT-1\n{account_uuid}\n{device_uuid}\n{price_id}\n{unix_seconds}\n{nonce_b64url16}\n`.
   The endpoint rejects altered prices, revoked devices and replayed
   requests; returns a 15-minute, account/price-bound Paddle checkout
   `custom_data` payload. Desktop CLI 'billing checkout --price-id ...'
   opens /checkout with short-lived authorization only in a URL fragment.
   Only one subscription can bind to each ticket, and the browser must
   validate price, account and expiration before calling Paddle.
10. Registered desktop signs challenge bytes exactly:
   `LW-LICENSE-1\n{account_uuid}\n{device_uuid}\n{unix_seconds}\n{nonce_b64url16}\n`
   POST that body and base64url signature to `/v1/licenses/lease`. Verify the
   Ed25519 signed lease using the **pinned** issuer public key, local desktop
   identity, plan, and expiration. Maximum lease TTL is 1 hour.
11. For billing management, sign the distinct `LW-PORTAL-1\n...` challenge and
    call `/v1/billing/portal`. It creates a fresh provider-hosted session for
    the bound customer; do not store/cache/log the returned URL. Use Paddle's
    hosted portal to manage subscription, cancellation, invoices and payment
    method. The provider callback is **not** license authority: webhook is.

Desktop device enrollment, a minimal hosted Paddle Checkout UI, and desktop
signed paid-feature gating now exist as **source code**. Desktop billing CLI:
`laptopwatch billing enroll --account-id UUID --billing-url https://... --invite-code CODE`;
then `laptopwatch billing checkout --price-id pri_...`;
`laptopwatch billing refresh`, `billing status`, and `billing portal`.
Before issuing invitations, the proprietor MUST embed the authentic issuer
**public** key in `desktop/src-python/laptopwatch/license_trust.py` and
distribute through a reviewed signed build; blank means free-only/fail closed.
The merchant's API response cannot update that trust anchor.

Self-service email registration and recovery are implemented in source, but cannot be enabled until a trusted SMTP sender is provisioned and verified. Email challenges are rate-limited per address, stored as hashes, and never returned by registration/recovery APIs. Recovery requires both the emailed token and a separate offline recovery code plus a signed replacement-device proof. This is not a password-based web account or a general-purpose customer portal login. The mobile app contains a signed, device-bound lease verifier and Paddle-host allowlisted portal action, but its issuer public-key trust anchor is blank in the default source build, so mobile paid entitlements remain disabled until a reviewed release key is pinned. Native mobile/store purchases are not implemented. Real hosted merchant acceptance remains **incomplete**. Test SMTP delivery, Paddle sandbox checkout, portal, renewals, refunds, disputes, cancellation and all webhook event orderings before enabling payments.

## Customer identity email configuration

The billing service can send verification and recovery mail using an owner-controlled SMTP account. Set all of the following through the deployment secret manager; never commit real values:

- `LW_EMAIL_SMTP_HOST`
- `LW_EMAIL_SMTP_PORT` (587 with mandatory STARTTLS, or 465 with implicit TLS)
- `LW_EMAIL_SMTP_USERNAME` and `LW_EMAIL_SMTP_PASSWORD` (both or neither)
- `LW_EMAIL_FROM`

When no sender is configured, the self-service registration/recovery endpoints return HTTP 503 and no account is created. The service does not silently downgrade to unencrypted SMTP. Verify SPF, DKIM, DMARC, delivery, bounce handling and account ownership with the chosen mail provider before enabling the feature. Mailbox access is one recovery factor, not a substitute for protecting the offline recovery code.

## Operational requirements

- Store SQLite in a dedicated private encrypted host volume, enforce single
  writer or migrate to transactional Postgres before multiple replicas.
- Back up database plus encryption materials securely; run restore drills.
- Use separate sandbox and production secrets, keys, prices, URLs and data.
- Reconcile missing/failed webhook deliveries against Paddle's API before
  claiming customer access or billing correctness; monitor 422 responses.
- A trialing subscription also requires a verified completed transaction
  under the current conservative policy; an actual free-trial product
  requires a separately tested and approved entitlement rule. Past_due
  fails closed with no automatic grace.
- Current configured plans: Pro=3 devices, Business=10. No unlimited devices;
  actual plan prices/quotas are owner-controlled and NOT yet approved.
- Store only merchant subscription/customer IDs, plan, status, period and
  signed device public keys. Do not collect payment-card details.
- Approved/pending refund and chargeback notifications conservatively
  suspend new leases, including partial adjustments, until an operator
  reconciles. Each renewed period now needs a corresponding completed
  transaction whose verified billing period matches the active subscription.
  Historical receipts with no billing period are not trusted after migration.
  Automated reinstatement, proration, full merchant API reconciliation and
  fraud workflows remain incomplete.
- Key rotation, self-serve identity onboarding, device activation and
  cross-platform client enforcement remain incomplete; document them before launch.

Paddle references: https://developer.paddle.com/webhooks/about/signature-verification/,
https://developer.paddle.com/webhooks/subscriptions/subscription-updated/,
https://developer.paddle.com/api-reference/customer-portals/create-customer-portal-session/,
https://www.paddle.com/help/start/account-verification/which-countries-are-supported-by-paddle

## Hosted checkout configuration

- Set `LW_PADDLE_CLIENT_TOKEN` to the provider-issued **public** Paddle.js token (test_ for sandbox; live_ for production). Never use a secret merchant API key here.
- Deploy the billing FastAPI app through a reviewed HTTPS reverse proxy. It serves `GET /checkout`, `GET /checkout.js`, `GET /v1/billing/public-config`, and `POST /v1/billing/checkout-validation`.
- The checkout link fragment is removed from browser history before Paddle.js is loaded. The page is CSP-restricted and never claims payment is complete merely because Checkout closes.
- Keep enrollment invitations, checkout tickets, and portal URLs out of analytics, logs, screenshots, and support messages.
- Real Paddle checkout, portal, TLS/CSP, webhook delivery and product approval still require sandbox integration testing; local mocked tests do not prove it works at the merchant.

## Operator subscription reconciliation

An authenticated Paddle API snapshot can repair a missed or delayed webhook **only for a previously signed-and-bound subscription**. No checkout screen, customer-supplied transaction ID or email grants a paid license. The reconciliation tool does not bypass immutable chargeback/refund holds or account-closure tombstones. Ensure merchant approval and an operator-controlled host before use.

```bash
# Default: inspect, change nothing
python -m laptopwatch_billing.reconcile --subscription-id sub_REPLACE_WITH_REAL_ID
# After reviewing the result and verifying live provider records:
python -m laptopwatch_billing.reconcile --subscription-id sub_REPLACE_WITH_REAL_ID --apply
```

Configure LW_BILLING_DB, LW_PADDLE_API_KEY, LW_PADDLE_PRICE_PRO, LW_PADDLE_PRICE_BUSINESS and LW_PADDLE_SANDBOX appropriately. The tool checks the exact account/customer/price binding, current subscription period and completed Paddle transaction, with bounded pagination and HTTPS-only provider access. It fails closed for unverified renewals. Schedule it on trusted infrastructure after successful sandbox tests; it is not an automated production job. Separate Paddle cancellation, refunds, legal financial-retention and data-erasure workflows must still be handled.


## Closure and Paddle cancellation recovery (16 November 2026)

Authenticated owner/operator closure immediately tombstones the account and revokes
device enrollments. Every non-canceled subscription is durably queued for
Paddle cancellation with `effective_from=immediately`. The provider response
must confirm the exact subscription is `canceled`; after an ambiguous POST,
the service verifies Paddle via a bounded authenticated GET. No network failure
or scheduled cancellation is treated as successful.

The service retries jobs every five minutes when `LW_PADDLE_API_KEY` is configured.
An authenticated `subscription.canceled` webhook also confirms cancellation.
Late subscription events after account closure are queued as well.
The Paddle API key requires both `subscription.write` (immediate cancellation) and `subscription.read` (authoritative status recovery) permissions.

Operator-only maintenance endpoints:
- `GET /v1/admin/closures/pending` returns the outstanding job count
- `POST /v1/admin/closures/retry` with JSON `{"account_id":"<uuid>"}` retries jobs
Both require the existing operator Bearer secret. Closure responses explicitly
expose `provider_cancellation_required` and `cancellation_pending_count`.
Never assert recurring charges have stopped while any jobs remain pending.
If merchant credentials are absent, access is still revoked but jobs remain open.

Already-issued offline paid leases remain valid until their short expiration
(at most one hour). Enforced server-side account revocation and live merchant
acceptance remain separate deployment and security requirements.


### Closure data minimization

Account closure removes enrolled device public keys and their replay nonces
after verifying the closure signature. The account tombstone, merchant
subscription IDs, cancellation jobs and statutory financial records remain
so that merchant billing can be stopped and disputed safely. Do not infer
that every backup was erased or that deletion meets jurisdiction-specific
retention policy without a real operational retention review.
