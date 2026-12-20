<div align="center">
<img src="docs/images/app_icon.jpg" alt="LaptopWatch emblem" width="96" />

# LaptopWatch

**A permission-first, owner-controlled laptop security companion**

React Native Android/iOS · Tauri + Rust desktop · Python signed gateway

<img src="docs/images/hero_banner.jpg" alt="LaptopWatch product concept" width="100%" />
</div>

> **Engineering checkpoint — NOT APPROVED FOR RELEASE.**
> The former Kotlin Compose controller was retired on **14 November 2026**.
> Current CI has passed the Python/service suites, desktop UI, Rust checks,
> Android release compilation, iOS simulator compilation and unsigned Tauri
> bundle builds for Windows, macOS and Linux. Full npm audits also report zero
> known vulnerabilities in the current locked desktop and mobile graphs.
> These are automated build and source checks, not physical-device, installer,
> signing, penetration-test or operational acceptance. Do not sell or distribute
> this revision as a finished anti-theft product.

## What it does

LaptopWatch lets the person controlling a laptop explicitly pair their phone,
approve/revoke that phone on the laptop, and request signed actions while the
laptop is awake and reachable. Users can arm or disarm visible protection,
lock the OS, sound an alarm, send a spoken warning, request JPEG/MP4 evidence,
view encrypted WebRTC media on the paired local network and examine recorded incidents. The person
detector needs a separately installed, licensed, SHA-256-verified ONNX model;
it is not bundled or active by default.

Opt-in GNSS needs a **real gpsd-compatible receiver**; stored and remotely
retrieved fixes are clearly **LAST SEEN**, not guaranteed live tracking.
An optional owner-hosted HTTPS relay transfers signed, encrypted location and
incident metadata and can deliver Android FCM *hints*, never executable phone
commands or proof of an incident.

**Current connectivity boundary:** phone-to-laptop controls, discovery and live
WebRTC media are currently LAN-only. The native mobile pinned transport accepts
private IPv4 laptop endpoints, and the mobile peer connection has no configured
STUN/TURN servers. The optional location relay does not carry SDP signaling,
video, audio or remote control. Live WAN streaming, WAN intercom and remote WAN
control are **not implemented**; they require additional authenticated mobile/
desktop signaling and ICE/TURN client work as well as provisioned relay
infrastructure. A public relay URL alone does not enable these features.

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
are still required; those are not the retired product. Use only the existing
`perez` branch for development and `main` for integration/release. The tracked
GitHub Actions workflows validate both branches and pull requests.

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
iOS requires macOS, Xcode and CocoaPods (`pod install --deployment` uses the
committed pod lock). The mobile and desktop npm graphs, Cargo graph, CocoaPods
graph and Python service requirements are locked in the repository. Credentials,
signing identities, real hardware and live provider services are not included.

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
production approval. GitHub Actions now checks Python/services, desktop UI, Rust, mobile JavaScript,
Android release compilation, iOS simulator compilation and unsigned
Windows/macOS/Linux Tauri bundles. These workflows are not substitutes for
signed distribution or physical-device acceptance.

**Authoritative commands and stop-ship checklist:**
[build and release runbook](docs/RELEASE_RUNBOOK.md) ·
[release checklist](docs/RELEASE_CHECKLIST.md) ·
[security threat model](docs/THREAT_MODEL.md).

## Development and security policy

- Use short-lived, reviewable branches and pull requests into `main`.
  Keep `main` as the release baseline and require the documented CI workflows
  before release. Repository branch protection/rulesets still need to be
  enabled by an owner; the presence of CI workflows does not enforce a merge
  policy by itself.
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


### Customer identity lifecycle update — 20 December 2026

Self-service customer signup now uses one-time email verification; device enrollment uses a separate high-entropy invitation. Account recovery requires a second offline recovery code and proof from a newly paired phone, revokes previous device keys and rotates the recovery code. The feature fails closed until secure SMTP delivery is configured. This is source integration, not live email-provider or physical-device acceptance.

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


### Customer identity and billing lifecycle

The billing source includes email-verified self-service account registration,
one-use phone enrollment, high-entropy offline recovery codes, and recovery
that revokes old device keys before registering a replacement. The separate
recovery code must be saved outside the phone. Real SMTP delivery and a full
Paddle sandbox acceptance remain required. See
[the billing service runbook](services/billing/README.md).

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
The iOS simulator compile now passes in CI. Physical iPhone installation,
Apple signing, TestFlight/App Store acceptance and background remote
push/APNs remain separate gates; iOS APNs background push is not implemented
in the current client.
