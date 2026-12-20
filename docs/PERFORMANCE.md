# LaptopWatch — performance and soak evidence

## Measurement policy

No synthetic/demo value may be entered as a real measurement. Source inspection provides no camera latency, mic jitter, codec success, ICE recovery, device battery cost or 24h soak numbers. All values below are **NOT MEASURED** as of 2026-12-20. No physical-device measurement artifact has been supplied.

| Metric | Target | Measured | Device / setup |
|---|---:|---|---|
| Camera glass-to-glass LAN p50 | ≤100ms | NOT MEASURED | Pending 120fps capture |
| Camera glass-to-glass LAN p95 | ≤150ms | NOT MEASURED | Pending |
| Camera glass-to-glass WAN p50 | ≤250ms | NOT MEASURED | Pending |
| Camera glass-to-glass WAN p95 | ≤400ms | NOT MEASURED | Pending |
| Phone → laptop mic LAN | ≤150ms | NOT MEASURED | Pending |
| Laptop → phone mic LAN | ≤150ms | NOT MEASURED | Pending |
| Phone ↔ laptop mic WAN each direction | ≤300ms | NOT MEASURED | Pending |
| Lock LAN | ≤150ms | NOT MEASURED | Pending |
| Lock WAN | ≤400ms | NOT MEASURED | Pending |
| Siren onset LAN | ≤200ms | NOT MEASURED | Pending |
| ICE restart recovery | ≤2s | NOT MEASURED | Pending |
| Cold camera frame | ≤2s | NOT MEASURED | Pending |
| Warm camera reconnect | ≤200ms | NOT MEASURED | Pending |
| 24h dropped frames | <0.1% | NOT MEASURED | Pending |
| 24h memory growth | <5% | NOT MEASURED | Pending |
| 1h Android monitoring battery cost | report | NOT MEASURED | Pending |

## Protocol

- Use a millisecond clock on target scene, film display and handset at 120fps (or hardware camera), align clock, count display frames. Report clock skew, samples (minimum 100), p50 and p95 for LAN and WAN separately.
- For lock, log monotonic event at handset tap and desktop OS call completion with calibrated offset, repeat 100 times.
- For audio, send timestamped impulse/chirp and measure speaker playback via independent recording; test both directions and echo.
- For ICE, switch Wi-Fi to cellular mid-stream, mark last visible good frame and first recovered frame. Record selected candidate pair and relay use.
- For 24h test, collect frame sequence IDs, observed loss, RSS or heap time series, CPU and battery draw; note sleep/restart events.
- Document OS, CPU/GPU, camera backend, codec, resolution, network RTT/bandwidth, device Android version, test build SHA and date.
- Attach raw logs to an authorized evidence location (remove personal video/audio before publishing), not fabricated summary values.

Release gate stays RED until physical measurements satisfy budgets or are explicitly documented as misses.


## Evidence format and machine evaluation

The repository now includes \`ops/performance_evidence.py\`. It does not run a benchmark
or fabricate samples. It evaluates owner-collected raw evidence against the budgets
above and refuses to pass incomplete or simulator-only data.

The evidence JSON must contain:

- \`build_sha\`: exact 40-character candidate commit.
- \`collected_at\`: ISO-8601 timestamp with explicit timezone.
- \`raw_log_sha256\`: SHA-256 of the separately preserved original measurement log.
- \`environment\`: physical device model, OS/version, network setup and
  \`test_mode: "physical_device"\`.
- \`samples\`: at least 100 non-negative, finite millisecond samples for each
  latency field corresponding to the metrics above:
  \`camera_glass_to_glass_lan_ms\`, \`camera_glass_to_glass_wan_ms\`,
  \`phone_to_laptop_mic_lan_ms\`, \`laptop_to_phone_mic_lan_ms\`,
  \`phone_to_laptop_mic_wan_ms\`, \`laptop_to_phone_mic_wan_ms\`,
  \`lock_lan_ms\`, \`lock_wan_ms\`, \`siren_onset_lan_ms\`,
  \`ice_restart_recovery_ms\`, \`cold_camera_frame_ms\` and
  \`warm_camera_reconnect_ms\`.
- \`soak\`: measured elapsed milliseconds, total/dropped frame counts and
  starting/ending memory bytes. The release check requires 24 hours, under
  0.1% dropped frames and under 5% memory growth.

Evaluate, for example:

\`\`\`bash
python ops/performance_evidence.py --input owner-physical-test.json --raw-log owner-physical-test.log --expected-build-sha <exact-40-character-release-sha> --output performance-report.json
\`\`\`

Exit code 0 means the submitted performance evidence passed these defined budgets;
exit code 1 means measured performance failed at least one budget; exit code 2 means
evidence is invalid, missing or insufficient. Retain the raw logs and report with
the release candidate. The required `--expected-build-sha` must match the evidence JSON's `build_sha`, so a report for another revision cannot satisfy the candidate's gate. A PASS applies only to that exact build SHA and device setup. It is not a security, merchant, legal or distribution approval.

Battery/thermal measurements, CPU/GPU/memory traces, camera/audio quality, device
coverage and the separate independent security assessment remain required evidence
in addition to this latency/soak evaluator.
