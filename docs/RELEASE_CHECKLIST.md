# LaptopWatch — verified-release checklist

**Updated 20 December 2026: engineering completion branch only; NOT a signed or sale-ready release.**

## Source implementation

- [x] QR Ed25519 pairing, mobile Keystore, certificate fingerprint verification
- [x] Scoped signed HTTPS control and nonce replay/identity revocation
- [x] Consent-gated JPEG/MP4, WebRTC media and permission-gated microphone
- [x] Tauri/Rust/React native owner dashboard, device list and evidence folder
- [x] Optional person classifier with SHA256-verified externally installed ONNX
- [x] Local owner-armed person incident events with bounded photo/MP4/siren
- [x] Signed incident delivery, AES-GCM encrypted relay, FCM token and retry
- [x] Android FCM opt-in, network-retry registration and foreground signed sync
- [x] Validated GNSS/gpsd, durable offline last-seen, signed HTTPS receipt queue
- [x] Deprecated unsafe legacy PIN/HTTP transport and one-click installer
- [x] README original imagery, technical stack, café/restroom and recovery docs
- [x] Python incident/relay/push regression test source

## Stop-ship gates, not automatically passed

- [ ] Integrated Python, Android, Rust, React and relay build/tests verified
- [ ] Official Gradle wrapper jar/scripts and reviewed Node/Cargo locks
- [ ] Real Windows/Mac/Linux bundles, release signatures and installers
- [ ] Actual Android and laptop pairing/photo/video/audio/lock/siren trials
- [ ] Licensed verified person model, real scenes, false positives, resource soak
- [ ] Real Firebase project and FCM alert/refresh/offline/reboot delivery
- [ ] Real GNSS receiver, cloud TLS, encrypted backup and recovery simulation
- [x] Source: desktop audit/TLS private-key wrapping through the native OS credential store
- [x] Source: authenticated chunked AES-GCM desktop evidence vault and legacy-media migration
- [ ] Execute supported-OS keyring, encrypted-evidence, rotation, deletion and forensic acceptance
- [ ] Secure media WAN/ICE/TURN and user-accessible key revocation verified
- [x] Proprietary LICENSE for original source (not permission to commercially distribute)
- [x] Isolated Paddle payment/subscription/adjustment/backend tests (21 passed locally)
- [x] Source-only desktop license verification and gated paid remote services; hosted Paddle.js checkout launcher source
- [ ] Native desktop checkout acceptance, Android/iOS paid entitlement enforcement and full customer account lifecycle
- [ ] Merchant sandbox integration, subscription renewals, refunds/disputes and customer registration
- [ ] Privacy/EULA, third-party licenses, live commerce, store policies and support approval
- [ ] Long reliability, security and recovery testing; no open critical defects

Merge to main as an engineering checkpoint only. No production semver release
or statement of 100% security unless all gates are independently evidenced.

## Current migration checkpoint — 2026-11-14

All phases remain **BLOCKED**, not DELIVERED, because the new Rust/React
Native changes lack fresh-checkout native builds, full lint/checkJs and
hardware acceptance. Earlier checked source capabilities refer to the
**historical Kotlin/Python reference in Git**, not a verified React Native distribution.
Do not interpret them as a passing feature-parity matrix.

- [ ] Confirm full checkout is available through network or a local mounted ZIP.
- [ ] Review and commit genuine `desktop/package-lock.json`,
      `mobile/package-lock.json`, `desktop/src-tauri/Cargo.lock`,
      reproducible Python resolution and official pinned Gradle wrapper.
- [ ] Execute all component build, lint, `checkJs`, unit and E2E tests;
      attach real logs rather than guessing.
- [ ] Verify Rust supervisor on OS, five restart cap, tray, autostart consent,
      graceful Quit, signed health and independent owner admin channel.
- [ ] Integrate RN Android/iOS scaffolds, pinned module, native Keychain,
      camera QR scanner, foreground service and optional push behind flag.
- [ ] Validate WebRTC/video/mic opt-in, real camera, evidence lifecycle,
      person alerts, GNSS last-seen and offline action denial on hardware.
- [ ] Approve commercial/legal/OS key management, release signing, storage
      encryption, installation, security scans, SBOM and 24-hour soak.
- [x] Owner explicitly authorized and executed deletion of frozen Kotlin
      `app/`; reference source is recoverable from Git history.
- [ ] Document **verified** runtime Android/iOS parity separately using
      actual builds, devices and signed gateway evidence.

## Superseding source checkout inventory — after PR #14

- [x] React Native Android project and official Gradle wrapper source
- [x] React Native iOS Xcode/Podfile source
- [x] Android pinned TLS/FGS/evidence/relay/FCM/discovery registrations
- [x] iOS strict pinned LAN + signed public-CA relay + user evidence exports
- [x] JavaScript signed control/pairing, GNSS history, mDNS verification
- [x] Explicit WebRTC two-way consent/OS permission and track cleanup source
- [x] Encrypted OP-SQLite SQLCipher cache with independent OS Keychain key
- [x] Bounded redacted incident CSV/text and local media export/deletion source
- [x] Owner-only authenticated loopback health and audit-history source
- [x] Feature-by-feature migration parity and security-source preflight
- [ ] **Run** source preflight and all native/installed dependency tests on
      an accessible checkout; these checks are not recorded as passing.
- [ ] Create and review real npm/Cargo locks; run integrated tests.
- [ ] Verify full hardware/OS/native behavior and legal/release gates.
- [x] Owner separately approved Kotlin `app/` removal on 14 November 2026.
      This is independent of device acceptance and store certification.

Earlier lines suggesting native project scaffolds or registered modules are
missing describe an older checkpoint and no longer match the source tree.
Current authoritative record: `docs/PARITY.md`,
`docs/RELEASE_RUNBOOK.md` and new `Warning.txt`.


## 16 November code checkpoint — stop-ship remains

- [x] Source: persisted merchant-cancellation obligations and retries
- [x] Source: mobile signed permanent account closure confirmation
- [ ] Live Paddle sandbox subscription, cancellation, refund and retry tests
- [x] Genuine generated npm/Cargo/Pod and SHA-256 Python dependency locks committed on the engineering branch; lock validators passed
- [ ] Full integrated builds using those locks
- [ ] Physical Android/iOS/laptop acceptance, pen test and signed installers
- [ ] GNSS/FCM/TURN infrastructure, performance and legal approvals

Do not sell, tag or distribute an uncertified consumer build.


## 16 November 2026 — product hardening follow-up

- [x] Source: do not overwrite a completed MP4 before explicit finalization
- [x] Source: serialized photo quota/write, remove corrupt partial JPEGs
- [x] Source: audible-alarm player-result checks and cleanup
- [x] Source: account closure erases enrolled device keys and replay nonces
- [ ] Run all new regressions against a complete integrated repository checkout
- [ ] Real audio outputs, camera/MP4 decode, thermal/power and fallback drivers
- [ ] Complete all native builds, manufacturer/device matrix and storefront gates

Source changes alone never satisfy final production-release acceptance.


## Source-release operations completed — 16 November 2026

- [x] Release lock verification checks actual dependency manifests and hashes
- [x] Desktop Python release extra declares required PyInstaller and Pillow bundling dependencies
- [x] Operator scripts can resolve real npm/Cargo/Pod/Python locks once registries/tools are available
- [x] Full verifier requires Tauri installer, Android APK/AAB and iOS archive builds
- [x] Real-world acceptance uses an independently signed exact-commit report set
- [x] Recovery CLI creates encrypted consistent SQLite backups and refuses destructive restore
- [x] Focused local tool tests: 31 passed (not a complete checkout)
- [x] Generate and validate authentic npm, Cargo, CocoaPods and Python dependency locks on connected toolchains
- [ ] Execute all integrated tests, build native release packages and install on devices
- [ ] Conduct backup/restore drills on actual live datasets and size profiles
- [ ] Provision independently approved signing/issuer identities and providers
- [ ] Obtain human-reviewed physical/security/legal/payments/soak evidence
- [ ] Run `verify_release.py --mode full --acceptance-manifest ...` on a clean tagged candidate

**No release certification is implied by source changes.**


## iPhone code-level gates — 30 November 2026

- [x] React Native iPhone native Swift entrypoint and pinned HTTPS are present
- [x] Remove dangling Xcode native test-target reference
- [x] Include iOS privacy manifest in application resource bundle
- [x] Prepare branded opaque 1024px Xcode icon during iOS builds
- [x] Safe-area provider and explicit iPhone-only notification controls
- [x] Consent-only local sound for newly signed incidents while app is open
- [x] Source tests detect icon/bridge/scheme and Android-only setting drift
- [x] Fix stale Node push-policy test import and isolate policy logic
- [x] Generate and review genuine mobile npm and CocoaPods lockfiles
- [ ] Run Xcode 26+ simulator and physical iPhone builds/tests
- [ ] Validate QR, pin mismatch, storage, media, notifications, relay and privacy
- [ ] Provision Apple Developer team, sign, TestFlight, store privacy approval
- [ ] Configure approved iOS APNs and owner relay if background remote push is required

The iPhone project is **source-integrated**, NOT certified installable.


## 19 December 2026 — encrypted mobile vault and CI source checkpoint

- [x] Android source: AndroidKeyStore AES-GCM evidence vault, authenticated chunked files, encrypted stream downloads, legacy plaintext migration, offline reopen, explicit export, local delete and unpair purge.
- [x] iOS source: Keychain device-only AES-GCM evidence vault using the desktop-compatible LWEV1 chunk format, authenticated migration, protected temporary previews, export, deletion and unpair key erasure.
- [x] Native bridge source and JavaScript lifecycle wiring for preview cleanup; source-level regression tests added.
- [x] React Native mobile signed-lease verifier and customer portal URL allowlist; signed device-bound subscription portal access and owner-confirmed account closure.
- [x] GitHub Actions workflows added for Python/service tests, mobile JS/lint/type tests, Android compilation/unit tests, iOS simulator compilation, desktop UI and Rust test/clippy checks.
- [ ] Complete CI green on the final formatted branch head; earlier Python and formatter jobs passed, but the native and installer matrix is not yet accepted.
- [ ] Kotlin/Swift compiled builds, device tests, crash/power-loss tests, backup/restore, key loss/rotation and at-rest forensic review.
- [x] Genuine npm, Cargo, CocoaPods and Python lockfiles generated on supported registry/toolchain hosts, validated and committed to the engineering branch.
- [ ] APNs/iOS background push is not implemented or configured. iOS only has owner-enabled local alerts from signed foreground incident checks.
- [ ] Account onboarding remains operator-invitation based; public email-verified registration and cross-device account recovery are not implemented.
- [ ] Mobile issuer trust anchor remains deliberately blank until the release issuer public key is independently verified and pinned in the customer build.
- [ ] Paddle sandbox/production approval, merchant webhook acceptance, account/renewal/refund/cancellation acceptance, privacy/legal review and support operations.
- [ ] Independent penetration test, performance/soak benchmarks, real Windows/macOS/Linux installer acceptance and signed release attestation.

This checkpoint records source changes only. It does not supersede STOP-SHIP.


## 20 December 2026 — reproducible build checkpoint

- [x] Seven authentic dependency lockfiles generated on a network-connected
  macOS runner and accepted by the repository's lock validators.
- [x] CI definitions updated to use npm ci, locked CocoaPods, Cargo --locked,
  and hash-locked Python requirements in separate service environments.
- [x] GitHub Actions action references pinned to immutable SHAs; Rust
  toolchain pinned to 1.100.1.
- [x] Desktop and mobile Prettier repairs completed and verified; normal
  formatting checks remain read-only.
- [x] iOS storyboard source preflight and regression tests added.
- [x] Cross-platform unsigned desktop Tauri bundle matrix added.
- [ ] Fresh full CI pass on the final formatted revision, including Android
  release, iOS simulator, Rust, desktop UI and Windows/macOS/Linux bundles.
- [ ] Install, update, uninstall, physical device, camera/media, replay,
  recovery, security, performance and 24-hour soak acceptance.
- [ ] Signed installers, verified issuer/release-approver pins, merchant
  approval, external services, privacy/legal approval and release attestation.

**Release remains STOP-SHIP.** Lockfile validation and passing source tests
do not certify compiled native apps, shipped installers or real-world safety.


## 20 December 2026 — updated engineering evidence

- [x] Python desktop, billing and relay tests pass in isolated hash-locked environments.
- [x] Desktop UI tests, lint, JavaScript checks, formatting and Vite production build pass.
- [x] Rust formatting, unit tests, Clippy and Linux compile pass.
- [x] Android release APK compilation and unit tests pass in GitHub Actions.
- [x] iOS simulator compilation and standalone storyboard compilation pass in GitHub Actions.
- [x] Unsigned Tauri bundle builds pass on Windows, macOS and Linux.
- [x] Seven genuine npm/Cargo/Pod/Python lockfiles are committed and validated.
- [x] Mobile and desktop full npm audits report zero known vulnerabilities after dependency remediation.
- [ ] Physical Android/iOS/laptop installation and end-to-end security/media/recovery tests.
- [ ] Signed/notarised installers, Apple/Google store acceptance and update/uninstall tests.
- [ ] Live Paddle sandbox, customer registration/recovery and merchant operations.
- [ ] External owner relay, Firebase, GNSS hardware and licensed model deployment.
- [ ] Independent penetration/privacy review, legal approval and 24-hour performance soak.
- [ ] WAN live media, WAN intercom and WAN remote controls are not current features;
      these require additional source work as well as infrastructure.

**Release remains STOP-SHIP.** Automated build/test success is not a substitute
for physical acceptance, trusted signing, provider approval or legal review.
