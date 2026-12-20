# LaptopWatch — authoritative implementation status

**Updated:** 20 December 2026  
**Repository state:** owner-authorized React Native migration is complete.
The current `main` has reproducible dependency locks, green automated Python,
desktop, Rust, Android and iOS simulator checks, and unsigned Windows/macOS/Linux
Tauri bundle builds. **Release remains STOP-SHIP** pending physical, signing,
commercial, legal and operational acceptance.

This is a source inventory, not a test certificate. PR #53 consolidated the
dependency locks and CI security gate into `main`. The current commercial
readiness work is being implemented on the existing `perez` development
branch and will be merged to `main` only after review and CI. See Git history
and [the retirement record](KOTLIN_RETIREMENT.md).

| Surface | Tracked implementation | Required independent verification |
|---|---|---|
| Android phone | RN JavaScript UX; Kotlin pinned HTTP, camera QR, evidence, mDNS, consented connectedDevice FGS; optional owner-gated FCM | Gradle build/test/lint, Android 8–current devices, policy and real Wi-Fi |
| iOS phone | RN JavaScript UX; Swift pinned URLSession, private evidence, Keychain, consent and signed public-CA relay | Xcode/CocoaPods, physical iOS permission/network/media tests, signing |
| Desktop UI | React/Vite, Tauri/Rust tray, autostart opt-in, single instance, bounded restarts, challenge-proven health | Rust + JS builds, signed installers, Windows/macOS/Linux lifecycle and soak |
| Desktop engine | Python FastAPI signed pairing/commands, camera, incident model gate, audit, GNSS and chunked AES-GCM evidence vault | Complete pytest, keyring/evidence migration, webcam/MP4/WebRTC/audio, adversarial network and OS |
| Relay/FCM | Owner-provisionable encrypted HTTPS metadata relay; Android FCM registration + rotation | DNS/HTTPS, identity/FCM credentials, delivery, backups, Doze/outage |
| Persistence | SQLite nonce/replay/history; Keychain phone seeds + SQLCipher mobile cache; configurable local desktop GNSS/incident retention worker and independently configurable relay retention | Key-loss/reinstall, migration, evidence purge, backup rotation/deletion and tamper tests |
| Legal/commercial | Proprietary source LICENSE; Paddle billing backend, signed device leases, self-service email-verified signup, one-use device enrollment, dual-proof account recovery, account closure, mobile customer UI, SMTP adapter, configurable relay retention | Live SMTP/Paddle acceptance, release issuer pin, installed paid mobile entitlement proof, APNs, signed distribution, independent security/legal approval, stores/support |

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

- [ ] Real merchant-sandbox checkout, verified SMTP delivery, mobile paid entitlement enforcement in an independently pinned release, account deletion and dispute/refund reconciliation. Self-service signup, email verification, one-time device enrollment and dual-factor recovery now exist in source; real provider acceptance is not done.
- [x] Tracked mobile/desktop npm, Cargo, CocoaPods and Python dependency locks are present and consumed by CI.
- [ ] Independent dependency provenance, third-party license and SBOM review; reproducibility from a clean clone.
- [ ] Executed `python ops/source_preflight.py`, full Python + relay pytest,
      protocol/JS tests, Jest, lint, JS check and desktop Vitest on that commit.
- [ ] Cargo build/test and packaged Tauri sidecar on Windows/macOS/Linux.
- [ ] Gradle build/unit/instrumentation tests and Android OEM/Doze/FGS testing.
- [ ] macOS Xcode/CocoaPods build; real iOS Keychain/local-network/media UX.
- [ ] Correct cert pin, wrong-key, replay, clock skew, key revocation,
      non-owner API attempts, real phone pairing and all signed controls.
- [ ] Physical camera/MP4/WebRTC/optional mic, ICE/TURN, network handoff and
      24-hour thermal, battery and process stability benchmarks.
- [ ] Genuine GNSS receiver, opt-in relay DNS/TLS/backups, actual configurable retention and deletion acceptance, real Firebase FCM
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



## Commercial identity source update — 20 December 2026

The billing service now includes self-service email-verified registration and
account recovery. Registration creates an account only after a short-lived,
one-use email token is presented. It returns a one-use device enrollment
invitation plus a high-entropy offline recovery code. Recovery requires a
separate one-use email token, the offline recovery code and a signature from
the newly paired phone's private key; successful recovery revokes every old
device key and rotates the recovery code. Account closure erases the customer
email identity and outstanding email challenges while preserving the minimum
billing tombstones needed for provider cancellation and statutory records.

The mobile Settings screen exposes these flows. Mail delivery uses an
owner-configured SMTP adapter with STARTTLS or implicit TLS; with no sender
configured, signup and recovery fail closed with HTTP 503. These changes are
source implementation only. Delivery/bounce handling, provider reliability,
mobile native build and physical account lifecycle acceptance are still
BLOCKED. The default mobile and desktop issuer trust anchors remain blank:
paid features remain disabled until an independently approved public key is
pinned in both reviewed release builds.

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

**Engineering baseline:** the owner merged the readiness work to `main`.
The dependency-security follow-up is being completed on
`fix/dependency-security-2026-12-20` before its review/merge.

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

**Remaining STOP-SHIP gates:** physical Android/iOS/laptop acceptance;
signed/notarised installers and store submissions; actual Paddle sandbox and
production acceptance; external relay, Firebase, TURN and GNSS provisioning;
independently provisioned issuer/release-approver keys; public account
registration/recovery decision; independent security/privacy review; legal
approval; recovery drills; performance/24-hour soak evidence. WAN live media
and WAN remote control are additional source features, not merely deployment
tasks, and are not part of the current LAN-only implementation.

This checkpoint does not authorize sale, store submission or distribution.


## 20 December 2026 — dependency security and scope checkpoint

The owner has merged the initial reproducible-build and CI hardening work to
`main`. The dependency-security follow-up branch upgrades the affected direct
packages and regenerates both npm lockfiles from clean registry resolution.
It retains compatible Jest/React Native preset components and uses npm 11.21.1
for lock generation because the previous npm 10 resolver hit an Arborist
peer-graph crash.

The remediation workflow passed:
- Clean mobile and desktop `npm ci` installations.
- Mobile protocol/UI tests, lint, checkJs and formatting.
- Desktop UI tests, lint, checkJs, formatting and production bundle.
- Genuine npm lock validation.
- Full and production-only npm audit for both projects.

**Observed npm audit result:** zero low/moderate/high/critical findings in
both complete locked graphs (mobile and desktop), and zero in both production
graphs. The lock/audit report is retained as a GitHub Actions artifact.

This does not certify Python/Cargo/Gradle/Pods as vulnerability-free; their
separate lock and supply-chain audits remain required. CI on the exact final
dependency commit must complete before the dependency remediation is accepted.

The shipped network scope is also clarified: paired phone controls and live
WebRTC media remain private-LAN-only. The optional relay handles signed
encrypted location/incident metadata and Android FCM hints; it does not
provide WAN signalling, video, audio or remote control.
