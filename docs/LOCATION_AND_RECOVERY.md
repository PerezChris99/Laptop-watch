# LaptopWatch — accurate location, offline last-seen and theft recovery

**Status:** Python GNSS plus source-level signed remote relay/uploader and Android retrieval; **not a verified theft-recovery service until deployed and field-tested**.

<img src="images/arch_overview.jpg" alt="Original LaptopWatch laptop-to-phone architecture illustration" width="100%" />

## Reality vs goal

The requested ideal is precise GPS even after a laptop is stolen, continuous operation through sleep and no Internet, and immediate reporting when connectivity briefly returns. **No ordinary program can guarantee all four**. GPS requires a real positioning source, connectivity requires a supported network state, a powered-off computer cannot execute user-mode code, and locally queued data is not remotely viewable unless delivered.

### Location sources, sorted by trust

| Source | Available | Precision | Constraints |
|---|---|---|---|
| Dedicated GNSS/GPS receiver (USB/internal, via `gpsd`) | **Python adapter implemented** | Reports receiver's actual horizontal uncertainty; depends on satellite view | Must be attached and running; indoors often unreliable |
| Native OS location services (Windows/macOS/Linux GeoClue) | Not implemented in new companion | Depends on Wi-Fi/other providers, not universally GPS | App permission, OS privacy controls and platform APIs |
| Wi-Fi positioning service | Not implemented | May be coarse, indoor improvement possible | External location provider, keys, fees, explicit consent |
| Geolocation by IP address | Not implemented on purpose | Often city/ISP level, not device GPS | Never label it a precise location |
| Phone's own GPS | Existing Android location API dependency, but **not the laptop's position** | Phone location only | Cannot track a stolen laptop by assuming its position equals the phone |
| Apple's Find My (compatible Macs) | Separate Apple feature | Hardware/OS/network dependent | May work offline and asleep with Find My network enabled |
| Microsoft's Find My Device | Separate Windows feature | OS location availability | Must be configured before loss; network/platform conditions apply |
| Dedicated battery-backed GNSS + cellular tracker | External hardware, not part of repo | True independent tracking when laptop is off | Recurring connectivity and hardware cost |

## Python implementation

`desktop/src-python/laptopwatch/tracking.py` contains:

1. `GpsdReceiver` — opt-in loopback-only `gpsd` TPV source; requires an actual 2D/3D fix and valid recent receiver time, latitude/longitude, and error estimates `epx` and `epy`. No receiver => no data. A GNSS fix with no accuracy estimate is not accepted.
2. `LocationFix.validate` — rejects invalid coordinate ranges, NaN/infinite numbers, unknown accuracy, fake provider labels and stale/future timestamps.
3. `LastSeenStore` — durable SQLite history with exact `observed_at_ms` timestamp, `accuracy_meters`, and an `is_recent_fix` age indicator (up to two minutes). Stored last-seen records always report `is_live_fix=false`; only a successful immediate receiver refresh may be marked live, and it must have been observed within 30 seconds. On Unix, database file permissions are restricted to the current user; use full-disk encryption.
4. `TrackingService` — explicit `refresh()`, pending queue of unsent records, and `on_secure_transport_available(sender)`, which **only acknowledges an event after a trusted sender confirms remote durable receipt**. No sender is automatically deployed.
5. `LocationPoller` — opt-in periodic sampling, default 30 seconds, **only while the process is running**; stopped at service shutdown.

The CLI `serve --enable-gpsd` explicitly enables provider sampling. The gateway exposes **signed** `GET /api/location/last-seen` and `POST /api/location/refresh`. With no configured real provider or valid fix, the API reports unavailable instead of fabricated location. Last-seen values become stale with age even if no new data arrives.

## Remote last-seen reconstruction — implemented in source, not field-verified

The source path now exists end to end:

- The desktop CLI accepts an owner-configured `--relay-url` only alongside explicit `--enable-gpsd` consent. It requires a paired desktop identity and a current signed paid entitlement for the remote-location capability.
- `SignedLocationSender` sends GNSS fixes to the owner relay over HTTPS, rejects redirects, signs the request with the paired desktop Ed25519 key and optionally carries the signed license lease.
- `RemoteLocationPoller` retries queued fixes while the desktop process is running. It acknowledges a local fix only after the relay returns a matching receipt with the expected event ID and exact request-body SHA-256. Retry uses bounded backoff; a brief or captive Internet connection can still be missed.
- The optional relay accepts signed desktop reports, encrypts the stored location using its deployment key, and exposes signed phone retrieval of the remote last-seen record. The phone labels this as **LAST SEEN**, never as a live laptop fix.
- The mobile Location screen can retrieve and display the remote last-seen coordinate, timestamp and reported accuracy. It does not infer the laptop's location from the phone's own GPS.
- Local desktop GNSS history has its own `--location-retention-days` policy (1–365 days, 30-day default), cleaned at startup, access, ingestion and periodically while the desktop service runs. Local verified-incident metadata has a separate `--incident-retention-days` setting with the same range/default and periodic cleanup. - The optional relay independently configures `LW_RELAY_LOCATION_RETENTION_DAYS` and `LW_RELAY_INCIDENT_RETENTION_DAYS` (each 1–365 days, 30-day default), plus explicit clear endpoints. Local camera/photo/video evidence is deliberately not auto-deleted by these metadata policies; use the explicit owner-only `purge-evidence --retention-days N` command after preserving anything required. Backup copies follow the separate backup rotation policy.

Operational steps:

1. Configure and verify the owner's DNS, TLS reverse proxy, relay enrollment and encrypted storage/key backup. The included relay Compose/Caddy source is not a live hosted service.
2. Pair the phone and desktop. Enable the owner's actual GNSS receiver and explicit location consent on the desktop.
3. Configure the same HTTPS relay URL on the desktop and mobile app. Set and record the intended location and incident retention values.
4. Test signed report acceptance, receipt mismatch, replay rejection, offline queueing, reconnection, stale timestamps, phone retrieval while the laptop is offline, device revocation, clear/delete and backup rotation.
5. Preserve redacted request/receipt logs and the exact build SHA. Never record a location as LIVE merely because it was recently received by the relay.

The following limitations still apply:

- The service only runs while the laptop is powered and its user-mode process is scheduled. Normal sleep, hibernation, power loss or a wiped disk can stop updates.
- Retry is periodic/backoff-driven while the process is alive; there is no guarantee that a very short network blip completes a report.
- A genuine GNSS receiver and valid fix are required for the desktop's current location source. Native laptop OS/Wi-Fi positioning providers are not implemented in this path.
- The relay is optional and must be deployed by the owner. Public DNS/TLS, key custody, monitoring, backup rotation, data residency and operational support have not been provisioned or tested here.
- The source path has automated tests, but no end-to-end test against a real external relay, GNSS hardware, a physical Android handset, sleep/resume or a stolen-device scenario has been performed.

**Brief Internet reconnect:** queued reports are retried with bounded backoff while the desktop service is running. A matching signed durable receipt is required before the local queue marks a report delivered. This is not an instant-ping guarantee. Report both the original GNSS observation time and the relay receipt time.

## Sleep, lid closed, stolen device

- If the laptop enters normal system sleep, Python code and most processes are suspended; webcam capture cannot be guaranteed. Windows Modern Standby provides tightly restricted OS-mediated background networking, not general indefinite Python daemon execution.
- Apple documents offline locating for supported sleeping Macs via its Find My network, which is separate from LaptopWatch and uses other Apple devices to relay location. LaptopWatch cannot silently access Find My location data.
- For Windows, enable Microsoft account Find My Device and system location before theft; availability is subject to Windows service and networking.
- If the laptop loses power or storage is wiped, only **previously remotely delivered** records remain accessible. For guaranteed independence from the laptop, buy independent battery-powered GPS/cellular hardware.

Official documentation:
- https://support.apple.com/guide/security/find-my-security-sec6cbc80fd0/web
- https://support.apple.com/guide/findmy-mac/set-up-fmm53101237/mac
- https://support.microsoft.com/en-au/accounts-billing/security/find-and-lock-a-lost-windows-device
- https://learn.microsoft.com/windows-hardware/design/device-experiences/modern-standby-network-connectivity

## Privacy, encryption and consent

Location of a person or device can be highly sensitive. Require explicit opt-in on the locally owned laptop, show an active tracking indicator, allow Stop/Delete, do not upload photos/audio/location without clear consent, and do not use this system to track someone else's device. SQLite permissions alone do not replace full-disk encryption. Key and trusted remote-receiver design must be completed before WAN sync is enabled.

## Verification evidence

- Tested locally on Python with mocked GNSS receiver, SQLite restart, stale-fix checks and offline queue replay; **not hardware-GPS accuracy measurement**.
- No receiver/OS permission tests, no actual WAN relay service, no phone integration, no sleep-resume/device-wipe testing, no mobile user interface for tracking.
- Release gate: real fix accuracy comparison with reference GNSS at outdoor/indoor positions, cold/warm fix latency, network outages, power-state matrix and server receipt replay testing.

See [SCENARIOS.md](SCENARIOS.md) and [RELEASE_CHECKLIST.md](RELEASE_CHECKLIST.md).
