# LaptopWatch — authoritative implementation status

**Updated:** 20 December 2026  
**Repository state:** owner-authorized React Native migration is complete.
The current `main` has reproducible dependency locks, green automated Python,
desktop, Rust, Android and iOS simulator checks, and unsigned Windows/macOS/Linux
Tauri bundle builds. **Release remains STOP-SHIP** pending physical, signing,
commercial, legal and operational acceptance.

This is a source inventory, not a test certificate. Latest code-level
overhaul changes include PR #19 (authenticated desktop health response)
and PR #20 (legacy Kotlin app/build retirement). See Git history and
[retirement record](KOTLIN_RETIREMENT.md).

| Surface | Tracked implementation | Required independent verification |
|---|---|---|
| Android phone | RN JavaScript UX; Kotlin pinned HTTP, camera QR, evidence, mDNS, consented connectedDevice FGS; optional owner-gated FCM | Gradle build/test/lint, Android 8–current devices, policy and real Wi-Fi |
| iOS phone | RN JavaScript UX; Swift pinned URLSession, private evidence, Keychain, consent and signed public-CA relay | Xcode/CocoaPods, physical iOS permission/network/media tests, signing |
| Desktop UI | React/Vite, Tauri/Rust tray, autostart opt-in, single instance, bounded restarts, challenge-proven health | Rust + JS builds, signed installers, Windows/macOS/Linux lifecycle and soak |
| Desktop engine | Python FastAPI signed pairing/commands, camera, incident model gate, audit, GNSS and chunked AES-GCM evidence vault | Complete pytest, keyring/evidence migration, webcam/MP4/WebRTC/audio, adversarial network and OS |
| Relay/FCM | Owner-provisionable encrypted HTTPS metadata relay; Android FCM registration + rotation | DNS/HTTPS, identity/FCM credentials, delivery, backups, Doze/outage |
| Persistence | SQLite nonce/replay/history; Keychain phone seeds + SQLCipher mobile cache | Key-loss/reinstall, migration, retention, deletion, backup and tamper tests |
| Legal/commercial | Proprietary source LICENSE; Paddle-backed billing, operator-invite enrollment, source checkout UI and desktop signed lease enforcement; 21 passing isolated billing tests plus 3 standalone client tests; draft website/privacy/EULA | Actual merchant approval, mobile entitlement/store billing, customer recovery, full checkout sandbox and refund/dispute operations, stores, support |

## What was removed

The owner expressly authorized deleting the deprecated Kotlin Compose
`app/` with old root Gradle build and the obsolete duplicate adapter.
**The maintained mobile source is now `mobile/android` + `mobile/ios` + `mobile/src`.**
The old project is still in Git history, not an installable companion app.
Its synthetic biometrics, virtual unlock, fake geographic data and old PIN/HTTP
implementation are not present as real security features in the replacement.
This is not an assertion of verified Kotlin feature parity.

## Executable local verification

Use `python ops/verify_release.py --mode full --json verification-results.json`
on a real checkout to obtain an explicit FAIL/BLOCKED/PASS ledger.
The runner cannot sign installers, provision Firebase/GNSS/relay, perform
independent penetration tests, or certify physical-device behavior.

## STOP-SHIP: concrete unexecuted checks

- [ ] Real merchant-sandbox checkout, mobile paid entitlement enforcement, full self-service signup/recovery, account deletion and dispute/refund reconciliation. Source-only desktop signed gating and operator invitations are present.
- [ ] Fully materialized clean checkout; exact reviewed mobile/desktop npm,
      Cargo, Pod and transitive dependency locks and supply-chain audits.
- [ ] Executed `python ops/source_preflight.py`, full Python + relay pytest,
      protocol/JS tests, Jest, lint, JS check and desktop Vitest on that commit.
- [ ] Cargo build/test and packaged Tauri sidecar on Windows/macOS/Linux.
- [ ] Gradle build/unit/instrumentation tests and Android OEM/Doze/FGS testing.
- [ ] macOS Xcode/CocoaPods build; real iOS Keychain/local-network/media UX.
- [ ] Correct cert pin, wrong-key, replay, clock skew, key revocation,
      non-owner API attempts, real phone pairing and all signed controls.
- [ ] Physical camera/MP4/WebRTC/optional mic, ICE/TURN, network handoff and
      24-hour thermal, battery and process stability benchmarks.
- [ ] Genuine GNSS receiver, opt-in relay DNS/TLS/backups, real Firebase FCM
      and permitted model weights with measured false-positive accuracy.
- [ ] Commercial issuer public key provisioned and verified signed installer; execute and review desktop OS credential-store protection and encrypted-evidence migration on Windows/macOS/Linux, independent privacy/security assessment, approved signing/updater and recovery strategy.
- [ ] Owner-approved licensing/legal terms, privacy, disclosure, payment,
      stores and customer support with final distribution sign-off.

The current runner cannot clone GitHub (DNS resolution failure) and lacks
Cargo, Android SDK, Xcode, installed native dependencies and physical devices.
GitHub repository operations do not supply a full test environment. No tests
or performance measurements are invented as passing. The stop-ship checklist
remains binding regardless of the source retirement approval.

See [RELEASE_RUNBOOK.md](RELEASE_RUNBOOK.md),
[PARITY.md](PARITY.md), [DEFECTS.md](DEFECTS.md) and
[THREAT_MODEL.md](THREAT_MODEL.md).


## 16 November 2026 additional source checkpoint

The commercial backend now queues and retries Paddle cancellation after
authenticated account closure, reports unconfirmed merchant cancellation,
and provides operator-only pending/retry endpoints. The React Native mobile
Settings source now has typed-confirmation signed account closure as well.

**Verification boundary:** Isolated tests of the bounded Paddle cancellation
provider passed (8 of 8). These tests do not constitute integrated builds,
real Paddle sandbox acceptance or device tests. Full Android/iOS, desktop,
media, performance, security and operational sign-off remain STOP-SHIP.
Previously issued one-hour offline signed leases may survive closure briefly.


## Product-hardening checkpoint — 16 November 2026

Additional source defects repaired on the integration branch:
- MP4 sessions that reach their worker limit can no longer be silently
  replaced before their completed evidence is finalized.
- JPEG quota reservation and durable file writing now occur under the same
  recorder lock, and failed writes discard partial JPEG files.
- Camera/encoder opening failures clean up resources before reporting failure.
- The OS alarm waits for the playback result, correctly reports failure,
  cleans up the generated WAV, and supports PipeWire/PulseAudio/ALSA on Linux.
- Commercial account closure now deletes enrolled device public keys and
  their replay nonces while preserving billing tombstones and cancellation jobs.

New regression tests were committed for alarm handling, evidence lifecycle,
and privacy data minimization. An isolated local alarm/Paddle harness passed
14 tests; this is NOT a test of the integrated repository. Native builds and
physical-device/merchant/security acceptance remain BLOCKED and STOP-SHIP.
No final consumer release or paid production launch is authorized.


## Product-level operations hardening — 16 November 2026

Code-level release tooling added: required desktop release-sidecar dependencies,
strict real dependency-lock authenticity
checks (npm integrity, Cargo/Pods checksums, Python hash locks), native
installer/archive build gates, runnable operations regression tests,
cryptographically signed commit-bound acceptance with eight independently
reviewed evidence categories and explicit offline approver provisioning.
An operator-only authenticated SQLite backup/restore utility covers databases
up to 128 MiB, with fail-closed decryption and no overwrites.

A local focused run passed **31 tests** covering release/SQLite utilities
and previously staged isolated cancellation/alarm modules. This is not a
complete checkout, cannot prove Android/iOS/Tauri native builds, and did not
exercise production hardware, service providers, signing or penetration
testing. No consumer binary or live merchant approval was produced.

**STOP-SHIP remains:** genuine dependency resolution and installation, full
integrated suite and real device acceptance, signed installers/archives,
trusted owner issuer/release approver keys, merchant/relay/FCM/GNSS
provisioning, security/legal reviews and long-running reliability checks.
Product readiness must be reassessed after those real runs reveal defects.


## 30 November 2026 — iPhone installability source audit

Implemented source-level iOS fixes for Xcode test scheme, packaged privacy
manifest, generated opaque App Store icon, safe-area navigation, explicit
iPhone consented foreground incident notifications, and Android-only
UI separation. Added static iPhone project/preflight checks plus
Node/Jest/Python regression sources; fixed one stale mobile Node-test import
and added a pure push-enrollment policy module.

These are reviewed/committed sources only. **No valid dependency locks,
Xcode/iPhone installation, real Apple signing, APNs background push,
hardware media or complete integrated tests were executed here.**
Product release remains BLOCKED until real acceptance.


## 19 December 2026 — mobile evidence and automated-check source checkpoint

The working branch now includes:
- AndroidKeyStore-backed, chunked AES-GCM evidence storage with a single
  noBackupFilesDir/evidence location for download, reopen, export, local
  deletion and unpair purge. Downloads are encrypted directly from the
  signed response stream. Previous app-private plaintext media is migrated
  with authenticated read-back/hash comparison before its original is removed.
- iOS Keychain device-only AES-GCM evidence storage, compatible with the
  desktop/Android LWEV1 chunk and AAD format. Legacy photos/videos are
  encrypted and verified before deletion; previews use complete file
  protection, are cleaned on close and have an age-based reap.
- JS lifecycle wiring and source-level regression tests for both native
  implementations. The export paths decrypt only into short-lived private
  previews; exports are explicit owner actions.
- Mobile billing portal calls use a signed device challenge and accept only
  HTTPS URLs on the two official Paddle customer-portal hostnames.
- Four GitHub Actions workflow definitions cover Python, desktop UI, Rust,
  mobile JavaScript, Android and iOS compilation.

Not verified: no actions run has been observed yet; the test suites and
native builds have not been executed here. Genuine dependency lockfiles are
still absent. This branch must not be described as green until its workflow
runs complete successfully.

Still incomplete: public email-verified account registration and cross-
device account recovery; the mobile license issuer trust anchor is blank by
default and must be securely pinned in a signed build; iOS APNs/background
push is not implemented/configured; external Paddle/relay/Firebase/GNSS
provisioning; native handset/laptop acceptance; signed installers; independent
security/privacy assessment, performance/soak tests and release approval.

The assistant workspace could not clone GitHub because DNS resolution failed.
No tests, build results or performance data are claimed as passed.


## 20 December 2026 — reproducible-build and CI hardening checkpoint

**Active engineering branch:** `work/prod-readiness-2026-12-20`. The `main`
release baseline has not been modified.

Source/build-system changes now include:
- Seven registry/tool-generated dependency locks committed on the engineering
  branch: mobile and desktop npm, iOS CocoaPods, Rust Cargo, and three
  SHA-256-hashed Python requirement sets. The repository's lock validators
  accepted all seven resolutions (1,076 mobile npm packages, 411 desktop
  npm packages, 478 Cargo packages, 97 Pod entries, and 60/26/32 Python
  resolved dependencies respectively). These counts describe lock contents,
  not a vulnerability or supplier trust audit.
- CI installs mobile and desktop JavaScript dependencies with `npm ci`,
  iOS pods with deployment lock enforcement, Rust with `--locked`, and
  Python test dependencies with `--require-hashes` in isolated desktop,
  billing and relay environments.
- GitHub Actions dependencies are pinned to immutable commit SHAs;
  the Rust toolchain is pinned to 1.100.1.
- Formatting checks are non-mutating. One-time formatting repair was run
  against desktop and mobile UI sources; both formatter verification steps
  passed. The temporary repair workflow was then removed.
- Android WebRTC was upgraded from 155.0.1 to 155.0.2 to use the upstream
  Android consumer rules addressing the missing R8 optional WebRTC class.
- The iOS launch storyboard was simplified, and the iOS source audit now
  validates its XML, initial controller, unique object IDs, root view and
  constraint references before Xcode runs.
- A separate unsigned Tauri packaging matrix was added for Windows, macOS
  and Linux. Its completed platform results are still required.

**Observed verification:** the hash-locked Python engine, billing and relay
test suites, Python syntax compilation, iOS static source/privacy audit and
cross-project source preflight passed in GitHub Actions on the pre-format
source revision. The desktop/mobile Prettier verification steps passed in
the dedicated formatter job. These are distinct checks; a fresh complete CI
run on the final formatted branch head is still required.

**Still STOP-SHIP:** no current, final-revision green result is yet recorded
for Android release compilation, iOS simulator compilation, Rust tests and
clippy, complete desktop UI checks and the three-platform Tauri installer
matrix. Physical device acceptance, actual signed installers, merchant
sandbox, external relay/FCM/TURN/GNSS provisioning, trusted issuer and
release-approver keys, independent security review, legal approvals and
performance/soak evidence remain outstanding.

This checkpoint does not authorize sale, store submission or distribution.


## 20 December 2026 — current main verification and remaining gates

The repository owner merged PR #53, which synchronised the patched npm
manifests and lockfiles and enabled a permanent npm dependency audit workflow
on `main` and `perez`.

**Observed GitHub Actions results on the current main revision:**
- Python desktop, billing, relay and release-operations tests: PASS.
- Desktop UI tests, lint, JavaScript checks, formatting and Vite build: PASS.
- Rust formatting, unit tests, Clippy and Linux compile: PASS.
- Android release compilation and unit tests: PASS.
- iOS simulator compilation: PASS.
- Unsigned Tauri bundle builds: Windows, macOS and Linux PASS.
- npm security policy: PASS.

**npm audit detail:** the desktop full dependency graph and production graph
report zero findings. The mobile production graph reports zero findings;
the mobile full graph reports 19 moderate advisories in development/test
dependencies, principally the current React Native Jest preset and its Jest
transform/coverage chain. The policy currently blocks high/critical full-tree
issues and moderate-or-higher production issues. Do not describe the entire
mobile development graph as vulnerability-free.

**Source/product gaps still outstanding:**
- WAN live media, WAN intercom and WAN remote control are not implemented.
  The native mobile control path is private-LAN-only and the mobile peer
  connection has no STUN/TURN configuration. The optional location/incident
  relay carries metadata and Android FCM hints only. WAN needs additional
  application code as well as provisioned infrastructure.
- iOS background APNs push is not implemented; iOS notifications are
  foreground-only local alerts after verified incidents.
- Commercial account creation and device enrollment remain operator-invitation
  based; self-service registration, email verification and account recovery
  are not implemented.
- The mobile trusted licence issuer key remains blank until an independently
  verified public key is pinned in a signed customer build.

**Remaining external and acceptance gates:** physical Android/iOS/laptop
testing; install/update/uninstall and recovery drills; signed/notarised
installers and store acceptance; real Paddle sandbox/production acceptance;
owner relay, Firebase, GNSS hardware and licensed detection model provisioning;
independent penetration/privacy assessment; legal and data-retention approval;
24-hour performance/battery/thermal measurements. The performance register
still marks physical measurements as NOT MEASURED.
