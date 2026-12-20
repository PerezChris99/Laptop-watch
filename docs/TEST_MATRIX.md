> **Retirement checkpoint:** the former Kotlin controller was deleted with express owner permission before device parity acceptance. Apply this test matrix to the current React Native `mobile/android` and `mobile/ios` apps plus Tauri/Python service. Old Kotlin test names are historical. GitHub Actions executes current source/build suites on `perez` and pull requests. No physical-device outcomes have been certified.

# LaptopWatch — automated and physical acceptance matrix

| Gate | Environment | Test case | Pass condition | Evidence status |
|---|---|---|---|---|
| A1 | Android SDK/Gradle | clean build + unit + lint | all pass from wrapper | UNRUN |
| A2 | Pixel Android current | pair/stream/lock/alarms | no crash or permission error | UNRUN |
| A3 | Samsung One UI | background service/notifications | policy-compliant, actionable alert | UNRUN |
| A4 | Android 12 3GB | UI 60fps, battery/soak | targets measured | UNRUN |
| D1 | Windows 11 | install/launch/tray/capture/lock | works under ordinary user | UNRUN |
| D2 | macOS Intel and ARM | install/notarize/tray/capture/lock | works and Gatekeeper accepted | UNRUN |
| D3 | Ubuntu 24.04 X11/Wayland | WebRTC preview and daemon | both sessions work; fallback documented | UNRUN |
| D4 | Fedora Linux | OS-lock/session/unit behavior | commands and systemd work | UNRUN |
| N1 | same Wi-Fi 2.4/5GHz | mDNS then ICE LAN | no IP typing, meets latency | UNRUN |
| N2 | mobile CGNAT | STUN then TURN if needed | encrypted connectivity | UNRUN |
| N3 | symmetric NAT at both ends | opt-in coturn | relay established and measured | UNRUN |
| N4 | Wi-Fi ↔ cellular | ICE restart and label | ≤2s measured or honest degraded banner | UNRUN |
| CV1 | empty office | no person alert | zero false alert | UNRUN |
| CV2 | person enters | detect class person | sensitivity/recall measured | UNRUN |
| CV3 | moving curtain | motion logged, no person alert | zero person false alert | UNRUN |
| CV4 | television flicker | motion logged, no person alert | zero person false alert | UNRUN |
| CV5 | pet | motion logged, no person alert | zero person false alert | UNRUN |
| CV6 | lighting change | motion logged, no person alert | zero person false alert | UNRUN |
| CV7 | IR/night | documented limitations | measurable detection + constraints | UNRUN |
| S1 | hostile LAN | wrong key, MITM, replay, downgrade, brute force | all rejected; no action | UNRUN |
| S2 | local host | audit tamper/reorder + key revocation | verifier rejects | UNRUN |
| S3 | backup/restore | key/data exposure | secrets unavailable after restore | UNRUN |
| I1 | clean Windows/macOS/Linux | uninstall | no daemon, camera or startup orphaned | UNRUN |
| I2 | fresh installed user | 3-step QR onboarding | no README needed | UNRUN |

Test report must contain build commit, environment, time, log/video evidence and reason for any failure. Do not mark test pass based solely on compilation, design notes or a demo-mode run.


## Additional acceptance checks — 2026-11-14

| ID | Test | Present state |
|---|---|---|
| PY-EVID-01 | Saves JPEG, releases webcam, fails closed if hardware missing | PASS: local mocked unit tests |
| PY-EVID-02 | Start/stop local MP4, returns actual bytes/frames, camera released | PASS: local mocked unit tests |
| PY-EVID-03 | Authenticated photo/video gateway and evidence downloads | Source implemented; gateway integration suite NOT RUN in current environment |
| PY-GPS-01 | Reject coordinates without genuine accuracy, invalid/stale fixes | PASS: local mocked unit tests |
| PY-GPS-02 | Fixes persist after restart; stale state reported | PASS: local SQLite unit tests |
| PY-GPS-03 | Offline queue retains unacknowledged records; retry only marks on delivery | PASS: local mocked unit tests |
| PY-GPS-04 | Real GNSS hardware and OS permission accuracy compared with reference | NOT RUN |
| PY-GPS-05 | Paired WAN location relay receives on reconnect and phone displays last delivered record | SOURCE IMPLEMENTED; automated sender/relay tests run in CI; real relay, GNSS and physical handset acceptance NOT RUN |
| AND-CAM-01 | Android Photo/Record/Download signed control and consent | NOT IMPLEMENTED |
| OS-POWER-01 | Laptop sleep/wake/hibernate/Modern Standby, Find My compatibility | NOT RUN |

**Note:** `PY-EVID-01/02` and `PY-GPS-01/02/03` comprise 13 executed tests in the newly added media/tracking test files; they are not substitutes for actual hardware, full Android builds or pen-testing.


## Source regressions added on 16 November 2026

| Test suite | Coverage | Integrated evidence |
|---|---|---|
| `test_evidence_lifecycle.py` | MP4 finalization, failed encoder, atomic photo saves and fsync cleanup | NOT RUN in complete checkout |
| `test_controller_alarm.py` | Linux PCM format, missing players, nonzero exit, timeout, Windows beep | Mirrored isolated harness: 6 passed; actual integrated tests NOT RUN |
| `test_closure.py` | Billing closure erases device keys and replay nonces | NOT RUN against current billing app |
| `test_provision_license_issuer.py` | Same approved public issuer pinned on mobile/desktop | NOT RUN against complete checkout |
| `test_release_commercial_gate.py` | Missing issuer blocks paid source gate | NOT RUN against complete checkout |

**Release remains STOP-SHIP.** Isolated source tests cannot replace
physical webcam/audio, OS lock, Android/iOS, merchant or installer validation.


## 20 December 2026 — CI vs field acceptance

The following are source/build checks, not physical-device certification:
- Python desktop, billing, relay and release-operations tests run in GitHub Actions.
- Mobile JavaScript tests, lint and types run in GitHub Actions.
- Android release compilation/unit tests and iOS simulator compilation run in GitHub Actions.
- Desktop UI production bundle, Rust formatting/tests/Linux compile and unsigned Tauri bundles run in GitHub Actions.
- Node dependency audit runs for mobile and desktop.

Record exact workflow run URLs and conclusions for the release candidate SHA. Android/iOS simulator or compilation success does not establish real camera, background notification, battery, GNSS, sleep/wake or store-distribution acceptance. Unsigned Tauri bundles do not establish signed installation or Gatekeeper/SmartScreen acceptance. The physical gates above remain UNRUN until a dated report with device/build identifiers and raw evidence is attached.
