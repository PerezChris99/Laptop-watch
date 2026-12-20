# LaptopWatch — Data Safety declaration worksheet

**NOT A VERIFIED PLAY CONSOLE DECLARATION.** Never claim "no data collected" solely because the app is designed for local use. The source includes opt-in remote services and an optional Android FCM integration. Finish a release-binary dependency/network audit before completing Play Console or Apple privacy declarations.

| Data category | Prototype source | Planned storage and destination | Required audit |
|---|---|---|---|
| Camera images/video | Local camera capture, snapshots | Desktop, Android; opt-in encrypted relay packets | Confirm file paths, retention and upload network traces |
| Audio | Android RECORD_AUDIO, warning playback | Only on user-initiated intercom/recording | Permission timing, streams, retained recordings |
| Device identifiers | Configuration, future pairing | Local keystore/Room and optional signaling | Identity creation, revocation and logging |
| Precise location | Android permission/UI, signed mobile relay client and encrypted relay storage | Optional last-seen GPS fix and accuracy/timestamps on owner-configured relay | Confirm exact permissions, purpose/consent, device source accuracy, configured retention and actual network traces |
| Person/face data | Prototype synthetic profiles | No verified live biometric feature | Remove simulation from live disclosure and assess future biometric scope |
| Diagnostics/crashes | No default analytics claim may be assumed | Only opt-in if provider integrated | Search dependencies, logs and network |
| Purchase/subscription | Paddle checkout, webhook, customer portal and signed-lease source | Paddle processes billing/customer/transaction metadata when provisioned; no card data should be stored by LaptopWatch | Live merchant sandbox, exact data fields, refund/dispute/cancellation, transaction retention, tax and privacy notices |
| Push tokens | Optional Android FCM native integration and relay token store; iOS local alerts only | Android push token encrypted at rest by owner relay; Firebase receives generic event notification and token metadata | Firebase project/ADC, Android opt-in and delivery tests, token rotation/deletion, Google Play data-safety disclosure; APNs remote push is not implemented |

## Questions for release owner

1. Does data leave the device at any point via relay, telemetry, crash reporting, sign-in, app store SDK or support?
2. Is data collection optional, user-controlled, encrypted in transit and deletable?
3. Can bystander images, audio, precise location or inferred identity be classified as sensitive?
4. What account/deletion requests can the company actually fulfill?
5. Are any providers collecting device/IP diagnostics even if the app does not upload footage?

## Technical verification

Inspect release APK/AAB dependencies and manifest. Test network traffic with and without all opt-in toggles, including cold startup, pairing, stream, push, payment and failure flows. Inspect Android Auto Backup and account deletion behavior. Compare declarations, shipped privacy policy and actual network tracing. Record reviewer/signoff date.

There is **no verified production network/data-flow audit**. The relay has source-level configurable retention for location and incident records (independent 1–365 day settings, 30-day default); verify actual deployment values and backup rotation. Real Paddle, SMTP and Firebase credentials are not provisioned in this repository. iOS remote APNs delivery and native app-store billing are not implemented. Do not submit store privacy declarations until the final signed binaries, manifests, SDKs, network traces and provider contracts have been reviewed.
