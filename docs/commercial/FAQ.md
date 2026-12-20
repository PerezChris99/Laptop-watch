# LaptopWatch — customer FAQ draft

**Availability:** LaptopWatch is not currently available as a signed commercial download. Source builds and automated CI exist, but production signing, store acceptance, independent security review and real-device acceptance are still pending.

**Does it work without Internet?** The source supports local paired use over a trusted LAN. Optional remote last-seen location and incident relay features require an owner-deployed HTTPS relay and a currently valid entitlement. Internet outage delays remote delivery; no short-blip or sleep-time guarantee is made.

**Does it secretly record people?** The product is intended for visible, user-controlled use. Camera, microphone, location and notifications must be explicitly enabled and used lawfully. No covert recording or tracking mode should be sold or advertised.

**Does my laptop have GPS?** Usually not. The current desktop remote-location source requires an actual GNSS receiver exposed through local `gpsd`; invalid or missing fixes are rejected. The phone's own GPS is not treated as the laptop's position.

**Can I find a stolen laptop?** The source includes a signed, encrypted owner-relay last-seen path and mobile display of the most recently delivered record. This depends on the laptop being powered on, the monitoring process running, a valid GNSS fix, Internet access and an already configured relay. It cannot track a powered-off or sleeping laptop, and it has not been certified in a real theft-recovery field test. It is not a replacement for Apple Find My, Windows Find My Device, backups or an independent tracker.

**Is my video stored in the cloud?** The default product design is local-first. The optional location/incident relay is designed for encrypted metadata, not camera video or microphone audio. Actual production network flows and third-party providers must be verified against the signed release before publication of a final privacy statement.

**What happens if the laptop sleeps or the lid closes?** User-mode monitoring may pause or stop. Device and OS power behaviour varies; the product does not guarantee camera, microphone, GPS or network operation while asleep, powered off or physically blocked.

**Can I recover my account or a lost phone?** Source now includes email-verified signup and account recovery using a one-time email token, a separately stored offline recovery code and proof from a newly paired phone. Recovery revokes previously enrolled phone keys and rotates the recovery code. Real SMTP delivery and physical-device recovery acceptance are still pending. Losing both the mailbox and offline code means this recovery path cannot restore access.

**What happens after a false person alert?** Detection code exists, but the production model's licensing, accuracy and false-positive rates have not been approved or independently measured. Do not rely on it as a guaranteed security alarm.

**Does it prevent theft?** No. LaptopWatch is a deterrence and evidence aid, not physical theft protection or a substitute for full-disk encryption, OS account security or backups.

**Where can I get help?** A public support address, published support hours, escalation policy and incident-response channel must be established before commercial launch.
