# LaptopWatch — separate verified-build and hardware acceptance runbook

**As of 14 November 2026:** owner authorized removing the former Kotlin
controller while still requiring a separate native build, external service,
physical-device, security-review and release acceptance phase. The commands below are **not recorded as passed**.
A GitHub merge or source syntax check is NOT evidence of installed app parity.

## One-command conservative verification report

After a trusted checkout, `python ops/verify_release.py --mode full
--json verification-results.json` executes every locally supported
source/Python/Node/Rust/Android/iOS gate in order and reports missing
locks, SDKs and OS support as **BLOCKED**, not PASS. It intentionally
returns nonzero until all required gates including the manual real-world
release acceptance are completed. `--mode source` runs only the quick
offline source checks; a green source result is **not a release verdict**.

The runner's optional JSON report contains command statuses, not raw
process logs or customer secrets. Carry out physical and legal acceptance
with separately signed, reviewed evidence.

## 0. Clean checkout, source-policy checks

```bash
git clone https://github.com/PerezChris99/Laptop-watch.git
cd Laptop-watch
git fetch origin
git checkout main
python ops/source_preflight.py
python design/generate.py --check
```

Use this full checkout when a trusted host can resolve and reach GitHub.
Source preflight checks exact native contracts, real files, client
JavaScript-only policy, design tokens, Python syntax and installed Node's
non-JSX JavaScript syntax. It does not compile native code.

## 1. Python signed HTTPS gateway and relay

```bash
python -m venv .venv
# macOS/Linux: source .venv/bin/activate
# Windows: .venv\Scripts\Activate.ps1
python -m pip install --require-hashes -r desktop/src-python/requirements.lock
python -m pip install --no-deps -e desktop/src-python
python -m pytest -q desktop/src-python/tests

python -m venv .venv-billing
# activate .venv-billing, then:
python -m pip install --require-hashes -r services/billing/requirements.lock
python -m pip install --no-deps -e services/billing
python -m pytest -q services/billing/tests

python -m venv .venv-relay
# activate .venv-relay, then:
python -m pip install --require-hashes -r services/location-relay/requirements.lock
python -m pip install --no-deps -e services/location-relay
python -m pytest -q services/location-relay/tests

python -m pip install pip-audit
pip-audit
```

Both Python packages now declare explicit `[test]` extras in their
`pyproject.toml` files, and the relay also declares optional `[fcm]` dependencies.
The committed hash-locked requirements are the reproducible install input.
At minimum run the signed gateway, Ed25519 replay, pairing, audit-tamper,
owner-health and signed GNSS history tests. Capture complete non-secret output.

## 1b. Commercial billing contract (pilot, no live merchant deployment)

```bash
python -m pip install -e './services/billing[test]'
python -m pytest -q services/billing/tests
python ops/lock_dependencies.py  # nonzero until authentic locks exist
```

Paddle webhooks require verified `transaction.completed` alongside
subscription state for paid leases. Refund/chargeback adjustments suspend
leases. Email-verified account signup, one-use device enrollment and
dual-factor account recovery are implemented in source and exposed in mobile
Settings. Their email delivery remains **BLOCKED** until a trusted SMTP
provider is provisioned and tested. Live Paddle merchant acceptance,
independently pinned mobile issuer keys, native store billing, accurate
renewal reconciliation and real financial acceptance remain **BLOCKED**. See
[services/billing/README.md](../services/billing/README.md).

## 2. React Native JavaScript mobile

```bash
cd mobile
npm ci --package-lock-only
# REVIEW package-lock.json in the PR, pin transitive packages
npm ci
npm run test:protocol
npm run test:ui
npm run lint
npm run check:js
python ../ops/source_preflight.py
cd android
./gradlew --version
./gradlew assembleDebug test lint
cd ..
npm run android
```

React Native Android/iOS project **source and the official Android 0.88.x
Gradle wrapper are now present**. The tracked wrapper targets Gradle 9.4.1
with an official SHA-256 distribution checksum; the Android build uses
NDK 28.2.13676358, consistent with the React Native 0.88 template.
Toolchain alignment in source is not proof of an executed native build. Native modules are registered. These
commands are still unexecuted because this runner lacks a local checkout,
npm registry dependencies, Android SDK/NDK and devices. Review RN package
versions, Kotlin/Swift API signatures, Gradle plugins, dynamic dependencies
and target SDK before interpreting any build as green. Keep Firebase
compile-time OFF until legitimate owner credentials and relay enrollment.

On a macOS Xcode host:

```bash
cd mobile
npm ci
npm run preios
cd ios
pod install --deployment --repo-update
xcodebuild -list -project LaptopWatchMobile.xcodeproj
xcodebuild -workspace LaptopWatchMobile.xcworkspace \
  -scheme LaptopWatchMobile -configuration Debug \
  -destination 'generic/platform=iOS Simulator' build
```

Validate iOS camera/local-network permission prompts, Keychain, evidence
exports and native TLS pinning on a real handset; a simulator alone is not
sufficient. iOS does not claim Android NSD/connectedDevice FGS parity.

## 3. Tauri/Rust desktop UI, supervision and sidecar

```bash
cd desktop
npm install --package-lock-only
# REVIEW desktop/package-lock.json
npm ci
npm run check:tokens
npm run test:ui
npm run lint
npm run check:js
npm run build
python scripts/prepare_sidecar.py
cd src-tauri
cargo build --locked
cargo test --locked
```

Test Tauri tray, single-instance, autostart opt-in, running sidecar without
displayed window, crash backoff (five in 60 seconds), clean stop, restart,
Windows SmartScreen/firewall and OS shutdown. Probe owner-only loopback
health with the random per-launch bearer, verify no unauthenticated owner
control routes, no secret logs, and valid phone signed LAN HTTPS controls.

## 4. Physical feature parity

- Scan a newly signed QR on a real phone and approve on the actual laptop;
  reject expired QR, replay, unapproved phone, wrong TLS fingerprint and
  revoked pairing.
- Execute arm/disarm, lock, alarm, TTS warning, camera still JPEG, MP4,
  evidence list/pinned download/preview/owner export/local deletion.
- Negotiate verified encrypted WebRTC, stop/restart, wrong SDP/ICE and
  interrupted network; test silent default, consented laptop listening
  and optional duplex mic under permission deny/allow.
- Supply a licensed, SHA256-verified person detection model and consented
  scene; measure precision, false alarms and audio/record triggers.
- Test Android NSD rediscovery after laptop Wi-Fi IP changes and forged mDNS.
- Supply actual gpsd receiver; test on-demand LIVE (30s), stale LAST SEEN,
  bounded signed history, offline and owner relay location/incident queries.
- Configure real Firebase, FCM delivery, app foreground/background,
  security of signed relay enrollment/revocation, notifications and Android
  8–current foreground policy; test power off/Doze/reboot/battery.
- Perform actual 24-hour reliability soak and measure installer bytes,
  CPU/RSS, start latency, p95 signed action, audio/video latency and recovery
  using labeled hardware. Do not invent numbers.

Existing reviewable source files `mobile/e2e/` contain starter Maestro
flows, not proven acceptance tests; expand and run them on real hardware.

## 5. Security, supply chain, commercial signoff

- Lock dependencies and reproduce from a clean separate machine; audit
  pip/npm/Cargo/Gradle/Pods and create reviewed SBOM.
- Exercise incorrect TLS cert, signed nonce persistence, forgery/replay,
  user revocation, OS Keychain encryption loss, SQLCipher migration and
  incorrect native private evidence export path.
- Independent privacy/security review; verify signed audit events are
  integrity checked before display. Confirm all personal data retention,
  encrypted backup/deletion and no simulated evidence.
- Complete installer and notarization tasks in
  `docs/SIGNING_AND_NOTARIZATION.md`.
- Owner must supply legal/privacy/EULA/license, domain/relay/Firebase and
  signing accounts, store compliance and support procedures.
- Owner has **explicitly authorized and executed** retirement of the Kotlin
  `app/` before native acceptance. Historical source is available in Git.
  This authorization **does not waive** logged physical feature parity,
  signing, security or commercial release gates.

Current authoring did **not** execute these build, native, security or
hardware commands. Log real successes and failures in `docs/DEFECTS.md`.

## Customer email identity and recovery acceptance

The source includes `POST /v1/accounts/register`,
`POST /v1/accounts/verify-email`, `POST /v1/accounts/recover` and
`POST /v1/accounts/complete-recovery`. Configure a real SMTP sender with
STARTTLS or implicit TLS; confirm delivery, DMARC alignment, bounce handling
and abuse response. Verify token expiry and single use, per-address mail
limits, recovery's requirement for both emailed token and offline recovery
code, replacement-device signature, revocation of all old device keys and
rotation of the recovery code. Confirm account closure erases customer email
identity and challenges while retaining only necessary billing tombstones.
Source-level tests do not constitute acceptance of the actual email provider
or handset workflow.

## Production commercial issuer pin (new)

Before making a **paid** desktop or mobile build, obtain the Ed25519 issuer **public** key through an independently verified operator channel and put its canonical base64url 32-byte representation in a file outside source control. The provisioning command writes the same public pin into both desktop and mobile source files:

```bash
python ops/provision_license_issuer.py --public-key-file /safe/issuer-public-key.b64url
python ops/provision_license_issuer.py --verify-only
LW_COMMERCIAL_BUILD=1 python desktop/scripts/prepare_sidecar.py
```

For paid Android builds, from `mobile/android` run
`./gradlew :app:bundleRelease -PlaptopwatchCommercialBuild=true`. The Gradle
pre-build task verifies both pins and rejects blank, malformed or mismatched
keys. For paid iOS builds, pass `LW_COMMERCIAL_BUILD=1` to the
`xcodebuild` invocation; the Xcode build phase performs the same check.
Ordinary CI/free builds do not set these paid-build flags and retain the
blank/free-only trust anchors. Sign and notarize the exact packaged binaries.
Neither the billing HTTP response nor an end user's environment variable is
authoritative for a license signing key. This does **not** mean the merchant
API, subscription lifecycle or signed installers have been independently
verified.


## Commercial issuer preflight — mandatory for paid builds

The billing service signs device-bound leases with the authorized merchant
issuer key. **Do not** use a key supplied by the billing API response as
the trust anchor: obtain the PUBLIC issuer key through an independent
operator-authenticated channel. Never commit the private signing key.

After provisioning the independently approved public key into both
`desktop/src-python/laptopwatch/license_trust.py` and
`mobile/src/licensing/trust.js`:

```bash
python ops/provision_license_issuer.py --verify-only
LW_COMMERCIAL_BUILD=1 python ops/verify_release.py --mode source
```

The commands must fail for blank, invalid or mismatched pins. They do not
prove a live merchant checkout or secure binary. Run full verification
with `LW_COMMERCIAL_BUILD=1 python ops/verify_release.py --mode full`
before signing any paid desktop/mobile binary; complete the
hardware/legal/manual gates separately. On Windows PowerShell use
`$env:LW_COMMERCIAL_BUILD = "1"` before invoking Python.

The Android/iOS native projects are source-integrated only until their
actual release builds, correct issuer pin, signed entitlements, network
recovery and store policies pass on devices.


## 16 November 2026 — reproducible and attestable product release tooling

For a single maintained operator runbook covering dependency lock
generation/validation, genuine packaging, independent sign-off and encrypted
SQLite recovery, see [Product release operations](PRODUCT_RELEASE_OPERATIONS.md).
The full verifier now has an explicit `--acceptance-manifest` option; without
an independently signed manifest from an audited approver it remains BLOCKED.
The manifest must match the exact clean Git revision, include all eight
hashed evidence reports, and remain within its limited validity.

Seven genuine registry/tool-generated npm, Cargo, CocoaPods and SHA-256 Python lockfiles are tracked and consumed by clean CI installs. The dependency audit workflow runs on pushes to `main` and `perez`, and pull requests into `main`. This is reproducible dependency resolution and a vulnerability policy gate, not a completed supplier-license, provenance or independent security audit.


## 20 December 2026 — branch and CI policy

Use only the existing `perez` branch for development. `main` is the
integration/release baseline and receives validated work through pull
requests. Do not create additional feature or audit branches. Historical
branches may remain in Git history; they are not active development targets.

The seven dependency lockfiles are present. CI action references are pinned
to immutable SHAs, Rust is pinned, Python service tests use isolated
hash-locked environments, formatting checks are non-mutating, and the
unsigned Tauri build matrix covers Windows, macOS and Linux. The dependency
audit enforces a high-severity full-tree threshold and a moderate-severity
production-dependency threshold.

The final full CI run must be performed after the formatting-only commit.
Do not mark the Android release, iOS simulator, Rust, Tauri platform builds
or native runtime as passed until the final commit's individual jobs report
success. Physical device, signing, provider, legal and independent security
acceptance remain separate release gates.


## 20 December 2026 — dependency/security and network capability update

Use `npm ci` for both JavaScript projects; do not regenerate locks during a
normal build. The current locked dependency graphs were regenerated on a
network-connected GitHub runner using npm 11.21.1 and validated by the
repository's lock validator. A dedicated remediation run passed mobile and
desktop clean installs, tests, lint, formatting, type checks and desktop
production build. Its full and production npm audits reported zero findings
for both graphs. Re-run the audit workflow on each release candidate.

Current phone control and live WebRTC media are LAN-only. The optional owner
relay carries signed encrypted location/incident metadata and Android FCM
hints only. It does not relay SDP, live video, audio or control commands.
WAN live media/intercom/remote control requires additional source implementation
for authenticated signaling, WAN peer connectivity and TURN credentials, plus
the separately provisioned remote services. Do not treat that feature as
"infrastructure only".
