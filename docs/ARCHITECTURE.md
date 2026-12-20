# LaptopWatch — architecture decision records

**Historical baseline:** 2026-09-20 `7a0c23d`. **Current canonical product:**
React Native JavaScript Android+iOS controllers with Kotlin/Swift native OS
bridges, Tauri/Rust desktop, Python engine and opt-in WAN relay. The Kotlin
Compose `app/` and root Gradle builds were retired with owner approval on
14 November 2026; historical dated checkpoints below document previous plans,
not current presence or a successful build. See `docs/KOTLIN_RETIREMENT.md`.

These ADRs govern architecture, not evidence of complete native verification.

## System context

```mermaid
flowchart TB
 A[Android / iOS controller] -->|QR-pinned private-LAN HTTPS| G[TLS control gateway]
 A <-->|LAN DTLS-SRTP video and Opus audio| P[Desktop aiortc peer]
 D[Tauri 2 + React JSX desktop] -->|Tauri IPC| L[Local loopback control interface]
 L --> E[Python sidecar]
 G --> E
 P --> E
 E --> C[OS camera microphone and lock controls]
 E --> F[Motion prefilter and person classifier]
 E --> Q[Append-only local audit]
 A <-->|signed encrypted metadata only| S[Optional location / incident relay]
 S -. Android FCM hints only .-> A
```

**Trust boundaries:** Android/iOS mobile device, user-owned desktop OS and
paired private LAN. The optional owner relay handles signed encrypted
location/incident metadata only. It is not a WebRTC signaling server or media
relay. The user must see and authorize camera/microphone capture. Pairing is
explicitly approved on the laptop.

**Shipped network scope:** live phone controls, discovery and WebRTC media are
LAN-only. The native mobile control transport restricts paired laptop endpoints
to private IPv4 addresses; the mobile peer connection currently has an empty
ICE-server list. WAN live media, intercom and remote controls are not delivered
by the current implementation. They require additional authenticated signaling,
WAN-capable peer discovery, TURN credential handling and mobile/desktop code,
as well as separately provisioned infrastructure. The optional metadata relay
does not provide those paths.

## ADR-001: WebRTC for real-time video and intercom — accepted / target

**Old:** GET JPEG snapshots, README-implied MJPEG and uploaded audio warnings. It cannot provide full-duplex, network migration, encryption and the requested latency guarantees in a complete media transport.

**Target design:** aiortc peer sends one video track and two-direction Opus
audio tracks; mobile uses a maintained WebRTC SDK. WebRTC negotiates DTLS-SRTP,
ICE and congestion control. A WAN deployment would use TURN only when direct
candidates fail. Keep REST for lock/alarm/status/config and still-frame
emergency fallback, never for continuous media.

**Current implementation boundary:** the mobile client currently configures no
STUN/TURN servers and the paired HTTPS control transport is private-LAN-only.
The desktop WebRTC engine alone does not complete WAN operation. Treat WAN
media and intercom as unimplemented until the authenticated signaling, remote
candidate exchange, TURN credential lifecycle and phone-side path are built
and tested.

**Decision constraints:** negotiate H.264/VP8 according to device support; measure actual negotiated codec and encode path (avoid assuming aiortc automatically uses hardware acceleration). On capture set buffer size to one where the camera backend supports it, discard stale frames, explicitly release camera when disarmed. After 5s failed ICE negotiation, show labeled still-image fallback. Validate fallback security with pinned TLS, not anonymous HTTP.

**Acceptance:** frame-age instrumentation and §2.1 physical camera measurements. 24h duration and network handoff tests required before release.

## ADR-002: QR public-key pairing and signed control messages — accepted / target

**Old:** global four-digit PIN in app database, URL and server, server accessible on all interfaces.

**New:** each desktop generates an Ed25519 identity; each phone generates its own Ed25519 key in hardware-backed storage where available. Pair QR encodes `laptopwatch://pair?id=...&pk=...&sig=...` plus authenticated address/certificate fingerprint (if QR limits demand it, encode a signed compact payload with version). The laptop opens a short pairing window, displays a challenge, and requires desktop approval before pinning phone identity. Scanning is a user-mediated trust bootstrap, not PKI or a magical trust claim.

**Request signing:** include protocol version, method, normalized path, SHA-256 body digest, UTC timestamp, 128-bit unique nonce, device identity and signature. Canonicalization is byte-for-byte specified and tested in both languages. Verify the paired key, body hash, timestamp drift (bounded), nonce uniqueness and resource/action scope before processing. Pairing endpoint is rate-limited; revoked keys are denied. TLS certificate pinning remains mandatory for REST controls and snapshot fallback. Rotate certificates via an authenticated signed update or explicit re-pairing, never silent bypass.

**Acceptance:** wrong-key, replay, body modification, TLS MITM, expired/revoked key, clock skew, downgrade and concurrent nonce collision tests. No PIN or token in URL, logs, screenshots or backups.

## ADR-003: mDNS + ICE candidate selection — accepted / target

**Old:** manual IP entry, arbitrary LAN-first probes and optional user-entered tunnel.

**Current LAN implementation:** desktop advertises `_laptopwatch._tcp.local`
(id, version, name, fingerprint); Android uses `NsdManager`. After pairing,
the phone confirms the pinned laptop endpoint and uses LAN host candidates.
The current mobile connection has no STUN/TURN configuration. The documented
STUN server-reflexive and TURN path remains a future WAN design, not an
accepted current capability. Never infer WAN/LAN solely from IP ranges.
Network callbacks and ICE restart behaviour still require physical network
handoff acceptance.

**Acceptance:** Wi-Fi 2.4/5GHz, mobile CGNAT, symmetric NAT, Wi-Fi→cellular handoff; 2s ICE restart recovery measured.

## ADR-004: Tauri 2 desktop + React JSX + packaged Python sidecar — accepted / target

**Old:** installation via generated batch and Flask daemon embedded in Kotlin source, no desktop app, no tray or settings UI.

**New:** `desktop/src-ui` React/Vite frontend, `desktop/src-tauri` Tauri 2 native shell and `desktop/src-python` Python package/sidecar. Build Python into architecture-matched executable **before** Tauri packaging, declare it under `bundle.externalBin` and spawn/terminate via constrained native commands. Desktop UI uses Tauri IPC only. Sidecar internal management listens on loopback with randomized port or a protected IPC socket. Public pair/control listener is separately configured and authenticated. Tray service and launch-on-login require user opt-in, with obvious camera status and Stop/Unpair actions.

**Risk:** on Ubuntu 24.04 WebKitGTK, verify JSX live-preview WebRTC early on physical hardware. Python-to-Android media does not rely on WebKitGTK; desktop self-preview might. If tested preview is blocked and no reliable workaround exists, Linux-only alternate packaging can be considered and documented. No fabricated test outcome.

**Reference:** https://v2.tauri.app/develop/sidecar/

## ADR-005: Person detection after cheap motion pre-filter — accepted / target

**Old:** frame differencing treats any significant change as intrusion.

**New:** lightweight frame difference only schedules an on-device MobileNet-SSD or small YOLO person classifier. Only person-class detection above configurable, measured threshold produces user alert. Keep raw motion metadata for diagnostics with retention bounds. Evaluate model licensing and download integrity before bundling. Do not claim every person is uniquely identifiable; do not add biometric recognition without consent and explicit separate scope.

**Acceptance:** seven-scene matrix with ground truth, precision/recall and false positives measured on CPU-only budget laptop, IR/night documented separately.

## ADR-006: Branch and release governance — accepted

Only `perez` (integration) and `main` (release). Every code commit lands on `perez`. Each of eight releases `v0.1.0` through `v1.0.0` uses a gated **no-fast-forward** merge into `main`, annotated tag and provenance. Never direct-commit to main, force push, invent a test result or merge a failed gate. Heavy commits by subsystem, not one-per-file. `main` must always be a tested release checkpoint.

Release boundaries:
1. v0.1.0 baseline audit/ADRs/threat model
2. v0.2.0 WebRTC, key pairing, mDNS/ICE and signaling
3. v0.3.0 desktop app and sidecar
4. v0.4.0 person detection
5. v0.5.0 platform packaging and licensing
6. v0.6.0 onboarding/accessibility/polish
7. v0.7.0 quantified performance and soak
8. v1.0.0 commercial legal/store artifacts and real submissions

**Note:** a GitHub file edit or documentation existence does not meet a binary, signing or physical device gate. Version tags are created only after all checks and required signatures are performed. To verify Mermaid in Markdown, extract fenced mermaid blocks into individual `.mmd` files and run `mmdc -i diagram.mmd -o diagram.svg`; passing the complete Markdown file as a Mermaid graph is not a valid CLI input.

## Known design conflicts requiring careful implementation

- `127.0.0.1` binds only for sidecar management, **not** for directly discoverable LAN control. A separate TLS/mTLS gateway is required for paired network clients.
- A private Ed25519 signing key cannot double as the DTLS certificate without correct conversion. Separate identities, authenticated binding and rotation policy are needed.
- Direct LAN can be HTTP only for an initial *explicitly insecure and developer-only* compatibility mode; production camera and controls require authenticated encrypted transport.
- Android 15+ limits `dataSync` foreground service time to six hours per 24 hours in the background. Rework continuous monitoring and notifications; do not rename foreground service type just to evade platform policy: https://developer.android.com/develop/background-work/services/fgs/timeout
- Client-only zero-cloud marketing must be reevaluated if relay, signaling, payments, licensing, push, or analytics providers are deployed. Data flow statements must match actual deployments.
- Android `minSdkVersion=26` (Android 8.0) is now aligned with the README
  claim. Physical devices at the minimum supported API and newer still need
  acceptance testing.

## Overhaul checkpoints — 2026-11-14 (not production accepted)

The desktop uses a Rust Tauri IPC owner UI, an independently signed HTTPS
Python gateway, and a Python sidecar. A new Rust process supervisor includes
single-instance and five-crash/60-second backoff logic, with a generation
fence to prevent stale monitors clearing a replacement process. The design
is **uncompiled/unverified** until cargo/native device tests pass.

**Owner health channel — implemented in source, native acceptance pending:**
Rust creates a random 32-byte secret for each sidecar launch and passes it
only through the child process environment. The Python owner-health listener
is loopback-only, requires the per-launch bearer, limits its routes to health
and a narrowly scoped evidence-retention purge, and returns a nonce-bound
HMAC proof. The Rust desktop shell verifies that proof before treating the
sidecar as healthy. This is distinct from phone control, which continues to
use the paired Ed25519/TLS gateway. Windows/macOS/Linux process, port-race,
spoofing and lifecycle acceptance is still required.

**Signed audit UI:** Local history is served via Tauri IPC calling
`laptopwatch audit-history`, which verifies the whole Ed25519 chained log
before returning at most 100 redacted metadata events. No unauthenticated
REST audit history endpoint is exposed.

**GNSS UI:** Desktop read-only SQLite snapshots show LAST SEEN, not LIVE.
Even if a previous GNSS fix exists, OS sleep or power-off means no guarantee
that the laptop is in the same location.

**RN mobile:** JavaScript-only React Native source defines exact LW1
signed controls, pairing, an OS-native pinning bridge, Keychain adapter,
app-private SQLite cache schema, receiver-only WebRTC, and consent-first
screens. The native Android/iOS projects, secure storage validation,
pinning registration, foreground connection service, real QR camera scan and
hardware acceptance are **not verified**. The Android/iOS source projects
and native adapters are now tracked, and old Kotlin Compose `app/` is
available only in Git history after explicit owner-authorized retirement.

**Do not distribute** the checkpoint as a production laptop security
system, market it as always-on during OS sleep, or describe native
security/recovery as externally verified. See `docs/DEFECTS.md`.

## Current source architecture — 2026-11-14 superseding earlier incomplete notes

```text
Android RN JS UI / native Kotlin                 iOS RN JS UI / native Swift
   | QR + owner-approved Ed25519 pairing              | QR + Keychain + pinning
   | native pinned OkHttp / signed LW1                 | native pinned URLSession / LW1
   +--------------- paired private LAN --------------+
                               |
                  Python HTTPS port 8765
             SignedRequestVerifier/replay cache
                               |
                 actions / GNSS / aiortc
              person model / evidence / audit
                               |
        Tauri Rust supervised Python sidecar
        separate owner-only bearer health 127.0.0.1:8766
        visible white-paper React owner dashboard

Android optional FGS (signed status only) + explicit NSD rediscovery
Android optional Firebase hints (OFF without owner credentials)
Android/iOS signed public-CA remote HTTPS relay (alerts/GNSS/FCM ONLY)
Android/iOS app-private media + OS user-directed export
Android/iOS SQLCipher cache with independent OS Keychain key
```

The foreground service does NOT run the camera, microphone, lock or alarm.
WebRTC is initiated only by authenticated, approved phone controls with
owner permission. On-device evidence remains private until deliberate
export. No lock/alarm/photo command is queued when the laptop is offline.

Source code and native project scaffolds exist in the repo; this checkpoint
has no clean compiled Android/iOS/Windows/macOS/Linux acceptance. There is
no promise that a sleeping or powered-off laptop can receive instant actions.
The old Kotlin Compose app has simulated biometric/geo/tamper UI; such
simulations are not ported as verified data. See docs/PARITY.md.
