<div align="center">
<img src="docs/images/app_icon.jpg" alt="LaptopWatch emblem" width="96" />

# LaptopWatch

**A permission-first, owner-controlled laptop security companion**

React Native Android/iOS · Tauri + Rust desktop · Python signed gateway

<img src="docs/images/hero_banner.jpg" alt="LaptopWatch product concept" width="100%" />
</div>

> **Engineering checkpoint — NOT APPROVED FOR RELEASE.**
> The owner authorized retiring the former Kotlin Compose app on
> **14 November 2026**. Current GitHub Actions on `main` pass Python/service
> tests, desktop UI, Rust checks, Android release compilation, iOS simulator
> compilation, and unsigned Windows/macOS/Linux Tauri bundle builds. The npm
> audit policy passes. These automated checks are not physical-device,
> installer-signing, penetration-test, legal, merchant or operational
> acceptance. Do not sell or distribute this revision as a finished
> anti-theft product.

## What it does

LaptopWatch lets the person controlling a laptop explicitly pair their phone,
approve/revoke that phone on the laptop, and request signed actions while the
laptop is awake and reachable. Users can arm or disarm visible protection,
lock the OS, sound an alarm, send a spoken warning, request JPEG/MP4 evidence,
view encrypted WebRTC media and examine recorded incidents. The person
detector needs a separately installed, licensed, SHA-256-verified ONNX model;
it is not bundled or active by default.

Opt-in GNSS needs a **real gpsd-compatible receiver**; stored and remotely
retrieved fixes are clearly **LAST SEEN**, not guaranteed live tracking.
An optional owner-hosted HTTPS relay transfers signed, encrypted location and
incident metadata and can deliver Android FCM *hints*, never executable phone
commands or proof of an incident.

**Current network scope:** paired phone controls, laptop discovery and live
WebRTC media are currently private-LAN-only. The native phone transports accept
private IPv4 laptop endpoints and the mobile peer connection has no configured
STUN/TURN servers. The optional relay does not carry SDP signalling, video,
audio or remote-control commands. WAN live media, WAN intercom and WAN remote
control are **not implemented**. They require additional authenticated
signalling and mobile/desktop source work, as well as provisioned relay and
TURN services; a public relay URL alone will not enable them.

### Intended flow

```mermaid
flowchart LR
    O[Owner opens desktop] --> I[Initialize private identity]
    I --> Q[Display expiring QR]
    Q --> P[Phone scans QR]
    P --> A{Owner approves phone locally?}
    A -->|No| R[Reject signed control]
    A -->|Yes| S[Store pairing and pin]
    S --> C[Signed HTTPS commands]
    C --> G[Awake laptop gateway]
    G --> E[Visible evidence and audit]
```

### Component and trust boundaries

```mermaid
flowchart TB
    M[React Native Android/iOS JS]
    N[OS Keychain + native pinned TLS]
    T[Tauri 2 React owner UI]
    R[Rust tray and supervised sidecar]
    P[Python FastAPI Ed25519 gateway]
    X[Camera / OS lock / GNSS / signed audit]
    L[Optional private HTTPS relay]
    M --> N
    N -->|QR-pinned signed LAN API| P
    M <-->|DTLS-SRTP with consent| P
    T -->|allowlisted Tauri IPC| R
    R -->|per-launch authenticated health| P
    P --> X
    P -. owner opt-in signed metadata .-> L
    L -. historical reads / generic FCM hints .-> M
```

**Not a surveillance bypass:** pairing and capture require owner approval,
lawful notice, explicit controls and applicable operating-system permissions.
No PIN-in-URL fallback or fabricated biometric identification is part of the
new client. Power off, sleep, disconnected network, blocked hardware and
unprovisioned external services impose real limits.

## Implemented source and verification status

| Capability | Present in source | Not yet proven |
|---|---|---|
| Phone pairing, signed commands and private evidence | JS client, Android/iOS native bridges, Python signed API | Cross-platform device and attack testing |
| Desktop background supervision | Tauri tray, single instance, restart budget, HMAC-proven owner health | Installed OS restart, sleep and soak |
| Photo, recording, camera/WebRTC and opt-in audio | Python media adapter and RN viewer | Physical camera, codecs and end-to-end latency |
| Verified person incidents | Model-gated local guard and signed incident metadata | Licensed weights, accuracy and false positives |
| GNSS/recovery | Real gpsd last-seen history, opt-in signed encrypted relay | Receiver, network outage and field testing |
| Push/notifications | Android owner-gated FCM source + relay token rotation | Firebase provisioning, delivery and Doze |
| Private local storage | Phone Keychain seed + SQLCipher cache; AndroidKeyStore and iOS Keychain chunked AES-GCM evidence vault source; desktop OS-keyring identity and encrypted evidence | Native builds, media migration/recovery, SQLCipher, reinstall, tamper, key loss/rotation and at-rest acceptance |
| Commercial distribution | Proprietary source license; Paddle signed billing service; operator invitations; mobile signed-lease verifier, account closure and validated customer portal source | Pinned mobile issuer key, public signup/recovery, merchant acceptance, full locks, builds/signing/legal acceptance |

**Source implementation is not equivalent to a passing build.**
The original Kotlin app was retired at the owner's direction, not because
physical feature parity had been established. See
[the retirement decision](docs/KOTLIN_RETIREMENT.md),
[the parity matrix](docs/PARITY.md) and [the release gates](docs/STATUS.md).

## Technology stack

| Component | Technology |
|---|---|
| Shared phone UX | React Native 0.88, React 19, **JavaScript/JSX** |
| Android native adapters | Gradle, Kotlin, OkHttp, Android NsdManager, foreground service, optional Firebase |
| iOS native adapters | Xcode/Swift, URLSession leaf-certificate pinning, Keychain, share sheet |
| Mobile private data | React Native Keychain, OP-SQLite with SQLCipher option |
| Desktop UI | React, Vite, CSS, Tauri 2 |
| Desktop native process | Rust, Tauri shell/autostart/single instance, rusqlite |
| Laptop engine | Python 3.11+, FastAPI, Uvicorn, Pydantic |
| Cryptography | Ed25519 signed requests, nonce replay defense, TLS pinning, SHA-256, AES-GCM |
| Media/detection | OpenCV, PyAV, aiortc/WebRTC, sounddevice, optional owner-provided ONNX model |
| GNSS/discovery/relay | gpsd, Zeroconf, SQLite, FastAPI, Caddy, Docker Compose, opt-in FCM |
| Validation | pytest, Node test runner, Jest, Vitest, ESLint, JS check, Cargo, Gradle, Xcode |

## Repository layout

```text
mobile/
  src/          Shared JavaScript/JSX owner app, signed APIs, privacy
  android/      ONLY maintained Android native application
  ios/          ONLY maintained iOS native application
desktop/
  src-ui/       White-paper React/Vite desktop experience
  src-tauri/    Rust native shell, tray, supervised sidecar
  src-python/   Python authenticated service, tests, capture and GNSS
services/location-relay/    Optional encrypted owner metadata service
services/billing/           Paddle webhooks, subscriptions, signed licenses (pilot only)
design/                     Shared paper/blue/yellow/gold design tokens
shared/protocol-vectors/    Cross-language signing fixtures
ops/source_preflight.py     Offline source-contract preflight
docs/                       Architecture, parity, threat model, release runbooks
```

The deleted Kotlin Compose app and root Gradle build remain recoverable from
Git history. Android **Kotlin native adapters inside the React Native app**
are still required; those are not the retired product. No additional branches
or GitHub Actions workflows are used.

## Development and verification

Start from a trusted full clone with the documented toolchains. Examples:

```bash
python ops/source_preflight.py
python design/generate.py --check

python -m pip install -e './desktop/src-python[test,media,discovery]'
python -m pytest -q desktop/src-python/tests

cd mobile
npm ci
npm run test:protocol
npm run test:ui
npm run lint
npm run check:js
cd android
./gradlew assembleDebug test lint
```

Desktop builds need Rust/Tauri prerequisites and the packaged Python sidecar;
iOS requires macOS, Xcode and CocoaPods. Use the committed npm/Cargo/Pod locks
(`npm ci`, `cargo --locked`, and `pod install --deployment`) for reproducible
builds. Credentials, signing identities, real hardware and live provider
services are not included.

### Strict local verification launcher

The included standard-library runner reports **PASS**, **FAIL** or
**BLOCKED** without inventing output. Run it on a machine with the actual
checkout and compatible toolchains:

```bash
python ops/verify_release.py --mode source
python ops/verify_release.py --mode full --json verification-results.json
```

The full mode requires the committed dependency locks, Android SDK, Rust and
Xcode on macOS, and still marks physical/security/commercial sign-off as
BLOCKED pending actual evidence. A source-only green result is never
production approval. GitHub Actions currently exercises the Python/service,
desktop UI, Rust, Android release, iOS simulator and unsigned desktop bundle
paths. The separate npm audit workflow enforces high/critical full-tree and
moderate-or-higher production findings.

**Authoritative commands and stop-ship checklist:**
[build and release runbook](docs/RELEASE_RUNBOOK.md) ·
[release checklist](docs/RELEASE_CHECKLIST.md) ·
[security threat model](docs/THREAT_MODEL.md).

## Development and security policy

- The current owner-managed workflow uses `perez` as the integration branch
  and pull requests into `main`. Require CI and review before release. Branch
  protection and required-review rules must be explicitly enabled by a
  repository owner; workflows alone do not enforce those rules.
- Never commit identity files, Firebase configuration, signing keys, actual
  evidence, model weights or customer data. No unsafe certificate bypass,
  unauthenticated owner routes or automatic offline lock/alarm queue.
- User-mode software cannot protect a laptop while power is unavailable,
  impersonate real GPS/identity evidence, guarantee capture in sleep or
  provide independent theft-recovery hardware.
- Installer signing, package audits, physical acceptance, privacy/consent,
  commercial license and any store approvals are mandatory before sale.
  **The original source has a proprietary LICENSE, but the product EULA,
  third-party commercial rights and merchant acceptance need approval.**

See [scenarios](docs/SCENARIOS.md), [architecture](docs/ARCHITECTURE.md),
[status](docs/STATUS.md) and [commercial policy drafts](docs/commercial/).


### 16 November 2026 engineering update

Account closure now has a persisted merchant cancellation queue,
Paddle response confirmation and retry logic, and mobile/desktop
pending-cancellation feedback. This is source integration, not a certified
Paddle deployment or signed consumer build. The trusted commercial issuer
pin still requires approved release provisioning. **No production release
is authorized.** See `docs/STATUS.md` and `services/billing/README.md`.


### Additional reliability hardening (16 November 2026)

The recording lifecycle now preserves completed MP4s pending explicit
finalization; JPEG quota/write operations are serialized and partial failed
writes are discarded. The alarm reports actual playback process failure
instead of treating asynchronous thread creation as a successful deterrent.
Commercial account closure erases enrolled device signing keys and replay
nonces while retaining required financial cancellation records. Commercial
release preflight checks the same independently verified issuer key in the
desktop and mobile clients. These are source changes, not proof of a
successful native build or tested physical-device release.


### Operator release and recovery

The release tooling validates authentic npm, Cargo, CocoaPods and Python
dependency locks, attempts native distribution builds, and supports
commit-bound independent sign-off and encrypted SQLite recovery.
See [product release operations](docs/PRODUCT_RELEASE_OPERATIONS.md).
Until native build, real hardware, merchant, security and legal checks
are completed, this repository remains **not approved for release**.


### iPhone application — 30 November 2026

The same React Native mobile application now includes strengthened iPhone
Xcode packaging, automatic icon generation from the tracked brand artwork,
privacy manifest bundling, notched-display safe areas, foreground-only
opt-in signed-incident sounds and dedicated iOS source checks. iOS 15.1+
is the current deployment target. **No iPhone build/install was executed**.
For exact Mac, iPhone, and Apple release steps see
[iPhone installation and acceptance](docs/IOS_IPHONE_INSTALLATION.md).
Apple signing, actual dependency locks, physical-device tests and
background remote push/APNs remain separate production gates.


### Current automated verification — 20 December 2026

The current `main` commit has passed the Python/service, desktop UI, Rust,
Android release, iOS simulator and unsigned Windows/macOS/Linux Tauri bundle
workflows. The Node audit policy also passes. Its detailed report records
zero findings in the full desktop graph and zero production findings in
mobile; the mobile development/test graph still reports 19 moderate
React Native Jest-preset/tooling advisories. The audit gate does not claim
those development advisories are absent.

Automated native compilation does not establish installation, update,
uninstall, camera/media, key recovery, physical security, latency or 24-hour
reliability. Release remains STOP-SHIP pending those acceptance activities,
signing, merchant, legal and provider gates.

Current product limits are also material: WAN live streaming/intercom/control
and iOS background APNs notifications are not implemented. Commercial
customer activation remains operator-invitation based, and the mobile
commercial issuer public key remains unprovisioned. These are product/source
or release-provisioning gaps, not proof that production operation is ready.
