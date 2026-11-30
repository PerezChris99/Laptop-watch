# LaptopWatch for iPhone — installation and acceptance

**Status: iPhone native source integrated; no successful Xcode compile, physical iPhone installation, TestFlight upload or App Store approval has been verified in this repository.**

## Supported configuration

- One React Native JavaScript UI for Android and iOS, with platform-specific native controls.
- React Native 0.88.1 and React 19.3.0; iPhone deployment target **iOS 15.1+**.
- A macOS host with supported **Xcode 26+**, CocoaPods, Node.js 22.13+, npm and an Apple development team for real hardware.
- The native Xcode project lives at `mobile/ios/LaptopWatchMobile.xcodeproj`.
- Bundle ID in source is `com.kc.laptopwatch.mobile`. Confirm ownership and update it in Xcode before distributing; do not invent an Apple Team ID or signing certificates.
- Do not use self-signed HTTPS except for the **exact laptop certificate hash scanned in person**, verified independently on every native LAN request.

## Install on a Mac and test an iPhone

From a complete clone with functioning registries:

```bash
python3 ops/ios_source_audit.py
cd mobile
npm ci
npm run test:protocol
npm run test:ui
npm run lint
npm run check:js

# iOS app icon is deterministically derived from docs/images/app_icon.jpg
# with macOS sips. The Xcode build phase also prepares it automatically.
npm run ios:prepare
npm run ios:verify-icon

cd ios
pod install
open LaptopWatchMobile.xcworkspace
```

In Xcode, select the **LaptopWatchMobile** target, choose an authorized
Apple Team under **Signing & Capabilities**, verify the Bundle Identifier,
select a physical unlocked iPhone, grant developer-mode trust when prompted,
and Run. Use the **.xcworkspace**, not the bare .xcodeproj, after pod install.

For command-line simulator installation when signed physical hardware is not
yet available:

```bash
cd mobile
npm run ios
```

The `preios` script automatically prepares the tracked-branded icon.
Xcode itself has a **Prepare iOS AppIcon** phase before asset compilation,
so archive and Xcode GUI builds are covered. The generated icon is kept out of
Git but checked for truecolor, 1024×1024 dimensions and an intact PNG header.

To produce a release archive, run the full controlled release verifier
and/or archive via Xcode Organizer with your actual signing team. A successful
simulator build is **not** proof of App Store eligibility.

## iPhone acceptance matrix

| Use case | Source implementation | Required real validation |
|---|---|---|
| First-run consent | Same explicit owner onboarding | Fresh install / reinstall / secure persistence |
| QR pairing | Native camera scanner, Ed25519 proof, desktop approval | iPhone camera and real laptop QR |
| Strict LAN TLS | Swift URLSession leaf-DER SHA256 pin | Correct and wrong certificate tests |
| Arm, lock, alarm, warning | Shared signed owner controls | Real hardware actions on Windows/macOS/Linux |
| Webcam photo/MP4 | Bounded signed controls, private Swift download | Camera LED, codecs, files, storage and replay |
| WebRTC live view and intercom | Native react-native-webrtc, permission-gated microphone | iPhone SDP, DTLS-SRTP, mic teardown and audio |
| Evidence vault | App-private disk, complete protection, explicit share/delete | iOS sandbox/export, overwrite and deletion |
| History and last-seen | SQLCipher/Keychain signed metadata cache | Actual keychain, GPS source, offline recovery |
| Sound alerts | Owner-opt-in local notification for fresh signed incidents **while app is open** | OS permission, silent mode, foreground and restart |
| Remote push while app closed | **Not implemented on iOS** | Requires approved APNs/Firebase bridge + relay |
| Local Wi-Fi rediscovery | Android-only NSD; iPhone uses approved paired IP or fresh QR | iPhone address-change behaviour |
| App distribution | Xcode archive source + generated icon + privacy manifest | Real Apple signing, privacy disclosures, TestFlight review |

**On iOS, background surveillance, an Android-style foreground service, or
automatic actions on push delivery are deliberately not provided.** iOS may
suspend the app when it is closed; the owner can reopen it for a signed sync.
Never market foreground-only local notification as always-on push.

## Failure modes to test

- Permission denied: QR scanner, local network, iPhone notifications and mic
  must fail safely without unpinned connection fallback or hidden recording.
- Wrong laptop certificate, expired QR, revoked pairing, replayed nonce and
  offline laptop must not result in trusted device controls.
- Changing from Wi-Fi to mobile data must not deliver offline lock/audio/media
  actions; only explicitly configured paid, signed last-seen metadata may be
  fetched from the owner relay.
- Cancelling a share or leaving a live session must not leak private data or
  leave the iPhone microphone active.
- Local incident sounds must not replay history after onboarding or announce
  private incident details on the lock screen.
- iOS App Store/privacy review must validate disclosures (e.g. optional
  device identifiers, media and location if enabled by the operator), accepted
  billing approach, SDK privacy manifests and the compiled artifact.

## Release blocks not solved by source-only changes

No authentic `mobile/package-lock.json` or `mobile/ios/Podfile.lock` exists
yet. The native libraries, Xcode scheme, Swift bridge, native SQLCipher,
React Native media packages, signable archive, real iPhone controls and
App Store policy compliance have **not** been executed or verified here.

Resolve genuine locks on a connected Mac, run tests on both simulator and
physical iPhone, then fix any failures before signing and distribution.
See `docs/PRODUCT_RELEASE_OPERATIONS.md` for release attestations.
