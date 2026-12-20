> **Canonical mobile paths updated 14 November 2026:** `mobile/android` and `mobile/ios` are the React Native build roots. The previous root `app/`, root Gradle files and `mobile/android-native/` were explicitly retired by the owner. Historical commands targeting those paths are no longer applicable. Builds/device/signing remain unverified; see [RELEASE_RUNBOOK.md](RELEASE_RUNBOOK.md).

# LaptopWatch — reproducible build and acceptance runbook

**Status: source/build validated by CI; not approved for commercial distribution.** The repository's GitHub Actions workflows run Python desktop/billing/relay/release tests, mobile JS tests and checks, Android release compilation/unit tests, iOS simulator compilation, desktop UI production bundling, Rust checks and unsigned Windows/macOS/Linux Tauri bundle builds. Check the exact candidate SHA and its run conclusions before relying on them. These jobs do not certify physical devices, live providers, store acceptance or signed installers. Do not distribute unsigned or unapproved binaries as commercial releases.

## 1. Development prerequisites

| Target | Required |
|---|---|
| Python sidecar | Python 3.11–3.13, pip, camera permission, optionally GNSS receiver through gpsd |
| Android | JDK 17+, Android SDK 37, Gradle 9.4.1 wrapper, NDK 28.2.13676358, real Android 8+ phone |
| Desktop | Node 22+, Rust toolchain, Tauri 2 prerequisites, PyInstaller, Pillow |
| Linux desktop | WebKitGTK, GTK3, appindicator, OpenSSL, native audio libraries |
| Mac desktop | Xcode command-line tools; valid Apple Developer ID for distribution |
| Windows desktop | WebView2, Microsoft Windows SDK, signing certificate for reputation |
| Self-hosted relay | Docker/Compose, owner-controlled DNS, real HTTPS, secured disk |

The repository tracks the Gradle wrapper scripts/JAR and pins the Gradle 9.4.1 distribution SHA-256 in `mobile/android/gradle/wrapper/gradle-wrapper.properties`. The mobile CI workflow invokes the wrapper and compiles the Android release target; inspect the exact candidate run before claiming it passed. Physical-device and signing acceptance remain separate.

## 2. Python and relay security tests

```bash
cd desktop/src-python
python -m venv .venv
# activate environment appropriate to your OS
python -m pip install -e '.[test,media,discovery]'
python -m pytest -q
cd ../..
PYTHONPATH="desktop/src-python:services/location-relay" \
  python -m pytest -q services/location-relay/tests
```

On Windows PowerShell, use
`$env:PYTHONPATH="desktop/src-python;services/location-relay"` before
running the relay suite.

Test authenticated QR proof, expired invitation, signed control, nonce replay,
camera capture/disarm, JEPG and MP4 decode, encrypted location storage,
tamper detection, TLS redirect refusal, remote report idempotency, role
separation and owner deletion. A passing simulated test is not a device test.

## Desktop private identity protection

The desktop stores its long-lived audit-signing and TLS private keys as
AES-256-GCM encrypted envelopes. The wrapping key is kept in a supported
native credential store: Windows Credential Locker, macOS Keychain, or Linux
Freedesktop Secret Service. The service fails closed when the supported native
backend cannot be opened; it must never fall back to plaintext files or a
third-party file-based keyring.

Existing installations with the legacy `audit_key.pem` and `tls_key.pem`
files are migrated after both encrypted envelopes have been written and
successfully reopened. The old PEM files are then removed. Preserve the
user's OS credential-store contents during device migration and restore:
losing the wrapping-key entry makes encrypted identity keys unusable.

Uvicorn currently needs a key file to initialize TLS, so the sidecar creates
a short-lived owner-only temporary TLS key file while the gateway is running
and removes it during normal shutdown. Abrupt process termination may leave
that temporary file for manual cleanup. This does not make a running
compromised OS safe.

Python keyring backend requirements differ by platform. Linux Secret Service
requires the `secretstorage` package and a working user session service. This
release does not package the KWallet `dbus-python` bindings. A headless Linux installation without an unlocked native keyring
must be treated as unsupported rather than silently downgraded.

## Desktop evidence vault

Newly captured desktop photos and completed recordings are stored as
authenticated chunked AES-256-GCM vault objects. The evidence identifier and
media kind are bound into each chunk's authentication data; a final
authenticated terminator detects truncation. The signed phone download path
decrypts only to a private temporary directory and returns the media only
after the complete object authenticates. The temporary copy is deleted after
the response and stale copies older than one hour are reaped on startup.

Existing regular legacy JPEG/MP4 files are migrated in place at gateway
initialization. The migration refuses symlinks, hard-linked files and
oversized objects; it preserves the original until the encrypted replacement
has been written and verified. If migration cannot complete, the gateway
fails closed rather than silently presenting plaintext evidence as protected.

The media encoder still writes a temporary MP4 in the owner-private
`.pending` directory while a recording is active, and a response requires a
temporary plaintext file during delivery. These temporary operations are
not cryptographically encrypted while they are in progress. Filesystem
permissions and the user's OS full-disk encryption remain relevant. This
source implementation has not yet passed native-platform, crash, disk-full,
or physical-device acceptance.

## 3. Android build and release gates

Use the checked-in Gradle wrapper from `mobile/android`:

```bash
./gradlew :app:assembleDebug
./gradlew :app:testDebugUnitTest
./gradlew :app:lintDebug
./gradlew :app:connectedDebugAndroidTest  # physical Android device connected
```

Do not commit signing keys. Release APK/AAB requires owner-provided
`KEYSTORE_PATH`, `STORE_PASSWORD` and `KEY_PASSWORD`, Play Console
approval, privacy policy, data safety declaration and release keystore backup.
The package ID is a legacy ID; changing it breaks update identity and
requires a migration decision before store launch.

Acceptance in a real café-like location:
1. Owner opens the desktop app, opts into visible camera access and starts pairing.
2. Android scans a QR, confirms desktop identity/certificate pin, and sends
   Ed25519 public key proof; desktop owner explicitly approves.
3. Android signed HTTPS arm succeeds; camera does not capture while disarmed.
4. JPEG photo is captured, downloaded privately and rendered without URL PINs.
5. MP4 clip is started, played, stopped, decoded and saved with actual frame
   count; camera release verified; failure never shows a fake success.
6. Live WebRTC video works in both directions of ICE signaling, then optional
   microphone path works **only after** Android user grants mic permission.
7. Repeat with denied camera/mic permissions, unplugged camera, bad QR, revoked
   phone, expired TLS certificate, wrong fingerprint, clock skew, replayed
   requests, disarm race and network loss.
8. Validate thermal/power limits and OS screen-lock behavior in a closed-lid
   state; do not disable safety lid policies.

## 4. Desktop build

```bash
python -m pip install -e 'desktop/src-python[test,media,discovery]' pyinstaller pillow
python desktop/scripts/prepare_sidecar.py
cd desktop
npm ci              # uses the tracked, reviewed package-lock.json
npm run build
npm run tauri build # needs platform toolchain and signing
```

**Current blocker:** The desktop npm lockfile is tracked and used by CI. CI Tauri bundles are unsigned; production code-signing certificates, macOS notarization, Windows publisher identity, install/upgrade/uninstall tests and platform-specific physical acceptance remain outstanding. Running Tauri dev without the sidecar will fail.

Verify Windows 10/11, macOS Apple Silicon/Intel and Ubuntu/Debian versions
in scope; signing, notarization, permissions, AV false positives, upgrades,
uninstall cleanup and OS autostart behavior are independent release gates.

## 5. Opt-in GNSS and remote last-seen

Ordinary laptops usually do not have actual GPS hardware. A real GNSS
receiver connected to a locally running gpsd daemon is required for the
current source provider. Invalid, future or missing fixes are rejected.

On laptop, generate physical pairing invitation and copy the desktop public
key from QR fields `id` and `pk`. On Android, use "Copy phone public key
for relay enrollment." Enroll **public keys only** on the self-hosted
private relay (see [its README](../services/location-relay/README.md)).
Set a real HTTPS domain, DNS, TLS and encrypted server storage, then
enable gpsd and optional relay from the desktop Settings screen before
starting the gateway.

Test an Internet outage, persisted queue, reconnection, signed delivery
receipt, phone fetch with laptop offline, revocation and encrypted store
reopen. Only remote-received records can be fetched after theft.
Short Internet blips may be missed. No Python camera/GNSS code runs after
power-off and deep sleep; use OS Find My or independently powered hardware.

**Storage key backup:** securely back up the relay's `location.location-key`
alongside encrypted backups; a lost key makes history unrecoverable. Do not
store backups beside publicly served Caddy content.

## 6. Release stop conditions

Stop release for any HIGH/CRITICAL issue: unsigned or unverifiable binary,
insecure HTTP/PIN fallback, false live GPS, incompatible Android/desktop
pairing, missing user consent, photo/video failure, silent retention,
crashed background process, revoked key still accepted, PII leakage,
unverified push alerts, missing hardware test or illegal store listing.

A production-ready declaration requires signed installers, complete
device/test matrix evidence, independent security review, legal approval,
commercial accounts and live operational acceptance. Source commits,
documentation and a mock test suite do not meet that standard.


## Local metadata retention

The desktop service accepts `--location-retention-days N` and
`--incident-retention-days N` (1–365; default 30). The service removes expired
local GNSS and verified-incident metadata at startup, on access/ingestion and
hourly while the service is running. The worker reports cleanup failures to
the application log. These settings do not delete local photos/videos;
evidence retention remains an explicit owner action:
`laptopwatch purge-evidence --retention-days N`. Relay retention is configured
separately using `LW_RELAY_LOCATION_RETENTION_DAYS` and
`LW_RELAY_INCIDENT_RETENTION_DAYS`. Off-host backups must have their own
rotation/deletion policy.

## Paid mobile build key gate

Free/development builds retain blank commercial issuer trust anchors and deny paid features. A paid Android release must explicitly set
`-PlaptopwatchCommercialBuild=true`; a paid iOS build must set
`LW_COMMERCIAL_BUILD=1`. These build phases reject missing, malformed or
mismatched desktop/mobile issuer pins. The proprietor must supply and
independently approve the issuer public key and provision it with
`ops/provision_license_issuer.py`; no production key is stored in this repository.
