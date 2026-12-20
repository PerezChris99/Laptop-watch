# LaptopWatch — privacy policy draft

**DRAFT — NOT A PUBLISHED PRIVACY POLICY.** Publication requires confirmed company name, address, support email, exact production data flows, deployed retention configuration, provider contracts and legal review. This is not evidence that any third-party service or production build has passed acceptance.

**Effective date:** To be assigned at launch.  
**Provider/controller:** [Legal entity or sole proprietor name — required].  
**Contact:** [Support/privacy email and address — required].  
**Jurisdictions:** [Confirm countries served and legal bases before launch].

## Product and users

LaptopWatch is intended to help a device owner monitor their own laptop and surroundings with an Android controller and a local desktop application. Users must only monitor places, devices, audio and people they are legally entitled to monitor. Audio and video recording laws can require notice or consent from others; app use is not proof of legal permission.

## Data that may be processed

- **Camera/video:** webcam frames and user-enabled recordings, snapshots and alerts. May depict people and their surroundings.
- **Audio:** microphone and intercom data when the user activates a permitted intercom or recording function.
- **Security events:** event type, timestamps, device status, user-selected action, and linked snapshot identifiers.
- **Device and network:** device identifiers, pairing public keys, certificate fingerprints, IP/network metadata and diagnostics necessary to establish connections.
- **Account/billing (if commercial features launch):** entitlement, plan/device allocation and payment provider transaction references; payment card numbers must stay with the Merchant of Record.
- **Location (optional relay):** last-seen location fixes, source, accuracy and timestamps may be sent to the owner-configured relay after location permission and explicit feature enablement. Accuracy depends on the attached GNSS receiver or other disclosed provider; a laptop does not inherently provide a meter-level GPS fix.
- **Biometric recognition:** not offered as a verified live feature in the current prototype. Any future face identification requires an additional documented legal basis, opt-in and risk assessment.

## Where data flows

The default design keeps evidence on the user's devices. WebRTC media is intended to be encrypted in transit. If WAN operation is configured, owner-selected signaling/TURN providers may process IP addresses, connection times and encrypted relay traffic. The optional location/incident relay stores encrypted last-seen location and incident metadata; it does not need camera frames or audio. Android FCM support can send generic incident notifications and uses a phone push token; Firebase may process token/device delivery metadata. iOS currently supports local foreground alerts only; APNs remote delivery is not implemented. Paddle billing, when configured, processes customer and transaction metadata as Merchant of Record. A production inventory must enumerate every provider, geography, data category and retention setting.

## Purpose and lawful basis

To provide an explicitly enabled security function, prevent unauthorized control, pair devices, maintain reliable service, support lawful requests and deliver purchased features. Applicable legal basis depends on jurisdiction and provider role; obtain legal review for legitimate interests vs consent vs contract and any surveillance/high-risk special categories.

## Visibility and choice

Camera and microphone activity must be visibly indicated on desktop/phone. Users can arm/disarm, stop a stream, revoke phone pairing and delete local logs. Cloud services and telemetry are disabled by default unless a separately disclosed and opt-in function is deployed. Never bypass a camera's hardware activity indicator.

## Retention and deletion

**Implemented in source, not yet operationally accepted:** the optional relay has separate owner-configurable retention settings for encrypted last-seen GPS history and incident metadata/delivery receipts. Each setting accepts 1–365 days and defaults to 30 days; the owner must configure the value before deployment and test expiry on the deployed database. Billing email verification/recovery challenges expire after 15 minutes and are single-use. Account closure erases customer email identity, outstanding email challenges, device keys and replay nonces, while minimum billing/subscription cancellation records remain for reconciliation and legal accounting. Off-host backups are not automatically erased by the application retention scheduler. Local recordings/exports remain in user-chosen locations until removed. Do not promise a tier-based schedule or complete backup erasure until production retention, backup rotation and processor deletion are validated.

## Security safeguards

Source includes pair-specific public-key authentication, encrypted local evidence and relay data, replay protection, access limits and signed license leases. Their production configuration, OS credential-store behaviour, key rotation/recovery, signed update pipeline and security efficacy remain **unverified** until independent and platform-specific acceptance. Users should enable OS disk encryption, login passwords and device updates.

## Sharing and international transfers

No sale of personal content is intended. Any Merchant of Record, signaling, relay, push, support or infrastructure vendor must be disclosed with a concrete purpose, geography, retention, and contractual transfer mechanism where required. A final processor list and transfers table must be added.

## Individual rights and contact

Provide a real channel for access, correction, export, deletion, objections and complaints, subject to law and third-party privacy rights. The controller must document response deadlines and any national representative/authority information required for each launch market. Current source does not establish a complete self-service data-subject request portal or prove processor/backup deletion; implement an operational request workflow before launch.

## Children and bystanders

Not designed for covert surveillance, workplaces without lawful authorization or recording children without required protections. Device owners must notify bystanders when the law requires.

## Changes

Show the effective date, policy version and user notice before deploying material changes.

**Publication gate:** replace placeholders, verify every technical data-flow claim against shipping binaries and network traces, reconcile Android Data Safety, then approve with legal counsel.
