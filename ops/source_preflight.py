"""Offline source integrity/parity preflight. NOT a native build.

Usage from repository root:
    python ops/source_preflight.py

This gate executes Python syntax and installed Node's JavaScript parser,
validates linkages and obvious unsafe placeholders, and fails on source
inconsistencies. It cannot certify compiled Kotlin/Swift/Rust/JSX or hardware.
"""
from __future__ import annotations

import compileall
import json
from pathlib import Path
import re
import subprocess
import sys
import tomllib
import zipfile

ROOT = Path(__file__).resolve().parents[1]
ERRORS: list[str] = []
SKIP = {"node_modules", "target", "dist", ".git", "build", ".gradle",
        "DerivedData", "Pods", "__pycache__", ".venv"}


def require_file(path: str, contains: tuple[str, ...] = ()) -> str:
    file = ROOT / path
    if not file.is_file():
        ERRORS.append(f"Required source missing: {path}")
        return ""
    try:
        src = file.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        ERRORS.append(f"Required source unreadable: {path}")
        return ""
    for label in contains:
        if label not in src:
            ERRORS.append(f"{path}: missing expected {label}")
    return src


def command(argv: list[str]) -> None:
    try:
        result = subprocess.run(argv, cwd=ROOT, check=False, timeout=40,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        ERRORS.append(f"Unavailable source parser: {argv[0]} ({type(exc).__name__})")
        return
    if result.returncode:
        ERRORS.append(f"Nonzero syntax check: {' '.join(argv)} (exit {result.returncode})")


def scan_sources() -> None:
    for part in ("desktop", "mobile"):
        base = ROOT / part
        if not base.is_dir():
            ERRORS.append(f"Missing client root: {part}")
            continue
        for file in base.rglob("*"):
            if any(p in SKIP for p in file.relative_to(ROOT).parts):
                continue
            if not file.is_file():
                continue
            if file.suffix in {".ts", ".tsx"} or file.name == "tsconfig.json":
                ERRORS.append(f"Forbidden client TypeScript: {file.relative_to(ROOT)}")

    for part in ("desktop/src-ui/src", "mobile/src"):
        base = ROOT / part
        for file in base.rglob("*"):
            if file.suffix not in {".js", ".jsx"} or not file.is_file():
                continue
            if any(p in SKIP for p in file.relative_to(ROOT).parts):
                continue
            value = file.read_text(encoding="utf-8")
            if "console.log(" in value or "http://" in value:
                ERRORS.append(f"Insecure client debug/cleartext string: {file.relative_to(ROOT)}")
            if (part == "mobile/src" and file.suffix == ".js" and
                    file.parent.name in {"crypto", "net", "storage", "pairing",
                                         "discovery", "background", "permissions",
                                         "reports", "notifications"}):
                if not value.startswith("// @ts-check"):
                    ERRORS.append(f"Missing @ts-check: {file.relative_to(ROOT)}")
                if "export " in value and "/**" not in value:
                    ERRORS.append(f"Missing JSDoc: {file.relative_to(ROOT)}")
            for imported in re.findall(r"\bfrom\s+['\"](\.[^'\"]+)['\"]", value):
                destination = file.parent / imported
                if not (destination.is_file() or
                        (destination.with_suffix(".js")).is_file() or
                        (destination.with_suffix(".jsx")).is_file()):
                    ERRORS.append(f"Unresolved local JS import: {file.relative_to(ROOT)} -> {imported}")
            if file.suffix == ".js":
                command(["node", "--check", str(file.relative_to(ROOT))])


def native_contract() -> None:
    checks = {
        "mobile/android/app/src/main/java/com/kc/laptopwatch/mobile/MainApplication.kt": (
            "LaptopWatchPinnedPackage()", "LaptopWatchForegroundPackage()",
            "LaptopWatchEvidencePackage()", "LaptopWatchEvidenceManagementPackage()",
            "LaptopWatchRelayPackage()", "LaptopWatchDiscoveryPackage()",
            "BuildConfig.LAPTOPWATCH_FCM_ENABLED", "LaptopWatchPushPackage",
        ),
        "mobile/android/app/src/main/AndroidManifest.xml": (
            "LaptopWatchForegroundService", "LaptopWatchFcmService",
            "android:allowBackup=\"false\"", "android.permission.NEARBY_WIFI_DEVICES",
        ),
        "mobile/android/app/src/main/java/com/kc/laptopwatch/LaptopWatchForegroundService.kt": (
            "LW1", "/api/status", "Ed25519Signer", "startForeground",
            'payload == null', 'optBoolean("online", false)',
        ),
        "mobile/android/app/src/main/java/com/kc/laptopwatch/LaptopWatchEvidenceManagement.kt": (
            "fun deleteAllLocal(", "fun exportReport(", "content.none",
            "LaptopWatchEvidenceVault.deleteAllLocal", "LaptopWatchEvidenceVault.openLocal",
            "LaptopWatchEvidenceVault.deleteLocal", "noBackupFilesDir", "migrateLegacy",
            "reapPendingDownloads",
        ),
        "mobile/ios/LaptopWatchPinnedTransport/Sources/LaptopWatchPinnedTransport.swift": (
            "import UIKit", "AES.GCM.seal", "AES.GCM.open",
            "kSecAttrAccessibleWhenUnlockedThisDeviceOnly", "@objc(deleteAllLocal:rejecter:)",
            "@objc(closePreview:id:resolver:rejecter:)", "reapPendingDownloads",
            "LaptopWatchEvidenceVault.deleteAll",
            "LaptopWatchEvidenceVault.openLocal", "LWEV1",
        ),
        "mobile/ios/LaptopWatchPinnedTransport/Sources/LaptopWatchPinnedTransportBridge.m": (
            "sendPinned:", "downloadPinned:", "deleteLocal:", "exportLocal:",
            "sendSignedRelay:", "exportReport:", "deleteAllLocal:", "closePreview:",
        ),
        "mobile/src/net/SignedClient.js": (
            "GET /api/status", "POST /api/lock", "POST /api/alarm",
            "POST /api/warning/tts", "POST /api/config/person-monitor",
            "GET /api/location/history", "GET /api/evidence/list",
        ),
        "desktop/src-python/laptopwatch/gateway.py": (
            '"/api/evidence/list"', '"/api/location/history"',
            '"/api/webrtc/offer"', '"/api/config/person-monitor"',
        ),
        "desktop/src-python/laptopwatch/tracking.py": (
            "retention_days: int = 30", "def purge_expired", "self.purge_expired",
        ),
        "desktop/src-python/laptopwatch/incidents.py": (
            "def purge_expired", "self.purge_expired",
        ),
        "desktop/src-python/laptopwatch/retention.py": (
            "class RetentionWorker", "last_success_at", "purge_expired",
        ),
        "desktop/src-python/laptopwatch/cli.py": (
            "--location-retention-days", "--incident-retention-days",
            "RetentionWorker(retention_stores)", "retention_worker.start()",
        ),
        "desktop/src-python/tests/test_tracking.py": (
            "test_local_location_retention_purges_expired_rows_and_pending_queue",
            "test_local_location_retention_rejects_invalid_values",
        ),
        "desktop/src-python/tests/test_retention.py": (
            "test_incident_retention_expires_records_on_access_and_explicit_purge",
            "test_incident_retention_rejects_invalid_values",
        ),
        "desktop/src-python/tests/test_retention_worker.py": (
            "test_retention_worker_runs_periodically_and_stops",
            "test_retention_worker_records_cleanup_errors_without_crashing",
        ),
        "desktop/src-tauri/src/main.rs": (
            "LAPTOPWATCH_OWNER_BEARER", "authenticated_health_probe",
            "restart_delay", "tauri_plugin_single_instance",
        ),
        "mobile/src/net/evidence.js": (
            "downloadEvidence", "deleteEvidenceLocal", "exportEvidenceLocal", "purgePrivateEvidence",
            "closeEvidencePreview",
        ),
        "mobile/src/media/live.js": (
            "startLiveView", "mediaDevices.getUserMedia", "localMicrophone.getTracks()",
        ),
        "mobile/src/storage/db.js": (
            "encryptionKey", "cacheEncryptionKey", "laptopwatch-private-v2.sqlite", "clearCachedAlerts",
        ),
        "mobile/src/App.jsx": (
            "await purgePrivateEvidence()", "await clearCachedAlerts(", "reconcilePushOnForeground",
            "closeCommercialAccount", "Permanently close commercial account",
            "registerCustomerAccount", "verifyCustomerEmail", "requestAccountRecovery",
            "recoverCommercialAccount", "Recover account on this paired phone",
            "state !== 'active' && selectedMedia",
        ),
        "mobile/android/app/build.gradle": (
            "laptopwatchFcmEnabled", "google-services.json", "src/fcm/java",
            "laptopwatchCommercialBuild", "verifyLaptopWatchCommercialIssuer",
            "license_trust.py", "trust.js",
        ),
        "mobile/ios/LaptopWatchMobile.xcodeproj/project.pbxproj": (
            "Verify commercial issuer pins when requested",
            "LW_COMMERCIAL_BUILD", "provision_license_issuer.py",
        ),
        "mobile/android/app/src/fcm/java/com/kc/laptopwatch/LaptopWatchFcmService.kt": (
            "token_sync_pending", "onNewToken",
        ),
        "mobile/android/app/src/fcm/java/com/kc/laptopwatch/LaptopWatchPushModule.kt": (
            "FirebaseApp", "FirebaseMessaging", "LaptopWatchPushPackage",
        ),
        "mobile/src/notifications/push.js": (
            "reconcilePushOnForeground", "acknowledgeTokenSync",
        ),

    }
    for path, tokens in checks.items():
        require_file(path, tokens)

    # A doubly escaped Kotlin Unicode literal is not a valid Char.
    android_export = require_file(
        "mobile/android/app/src/main/java/com/kc/laptopwatch/LaptopWatchEvidenceManagement.kt")
    bad_literal = "'" + chr(92) * 2 + "u0000'"
    if bad_literal in android_export:
        ERRORS.append("Android report export uses malformed NUL char literal")

    manifest = require_file("mobile/package.json")
    if manifest:
        try:
            data = json.loads(manifest)
            if data.get("op-sqlite", {}).get("sqlcipher") is not True:
                ERRORS.append("SQLCipher must be explicitly enabled in mobile/package.json")
            if data.get("type") != "module":
                ERRORS.append("React Native JavaScript must stay ECMAScript module")
        except ValueError:
            ERRORS.append("Invalid mobile package manifest")
    require_file("mobile/android/gradle/wrapper/gradle-wrapper.properties", (
        "gradle-9.4.1-bin.zip",
        "distributionSha256Sum=2ab2958f2a1e51120c326cad6f385153bb11ee93b3c216c5fccebfdfbb7ec6cb",
    ))
    require_file("mobile/android/build.gradle", ("ndkVersion = \"28.2.13676358\"",))
    jar = ROOT / "mobile/android/gradle/wrapper/gradle-wrapper.jar"
    if not jar.is_file() or not zipfile.is_zipfile(jar):
        ERRORS.append("Missing or corrupt official Android Gradle wrapper JAR")
    for path in (
        "mobile/android/gradlew", "mobile/android/gradlew.bat",
        "mobile/ios/Podfile", "mobile/ios/LaptopWatchMobile.xcodeproj/project.pbxproj",
        "mobile/ios/LaptopWatchPinnedTransport/LaptopWatchPinnedTransport.podspec",
        "desktop/src-python/laptopwatch/owner_health.py",
        "desktop/src-python/tests/test_location_history.py",
    ):
        if not (ROOT / path).is_file():
            ERRORS.append(f"Missing native project source: {path}")
    # Owner explicitly authorized removal of the old Compose/Room app.
    # The root Gradle launcher and an unregistered adapter copy must not
    # reappear and confuse the sole React Native Android entrypoint.
    for obsolete in (
        "app", "mobile/android-native", "settings.gradle.kts",
        "build.gradle.kts", "gradle.properties", "gradle", "metadata.json",
    ):
        if (ROOT / obsolete).exists():
            ERRORS.append(f"Retired Kotlin build path reintroduced: {obsolete}")
    require_file("mobile/tests/source-retirement.test.js", (
        "legacy Kotlin", "mobile/android/app", "mobile/ios/",
    ))
    # Guard the owner-specific Firebase config against accidental git add.
    require_file("mobile/.gitignore", (
        "**/google-services.json", "**/GoogleService-Info.plist",
    ))
    # CI is now part of the source contract; verify all platform suites are present.
    for workflow in ("ci-python.yml", "ci-mobile.yml", "ci-desktop.yml", "ci-rust.yml",
                     "ci-desktop-installers.yml", "ci-dependency-audit.yml"):
        require_file(f".github/workflows/{workflow}", ("pull_request:", "workflow_dispatch:"))
        workflow_text = require_file(f".github/workflows/{workflow}")
        if workflow_text and workflow != "ci-dependency-audit.yml" and 'branches: ["main", "perez"]' not in workflow_text:
            ERRORS.append(f"CI must run on main and perez only: {workflow}")
    # Owner explicitly approved proprietary licensing of original source.
    require_file("LICENSE", ("Proprietary Software License Notice", "Third-party components"))



def design_and_python() -> None:
    path = ROOT / "design/tokens.json"
    if not path.is_file():
        ERRORS.append("Shared palette missing")
    else:
        colors = json.loads(path.read_text(encoding="utf-8")).get("colors", {})
        expected = {
            "paper": "#FAF9F5", "whiteSmoke": "#F5F5F5",
            "blue": "#2B5C88", "sweetYellow": "#F6D36B", "gold": "#C6A24B",
        }
        for key, value in expected.items():
            if colors.get(key) != value:
                ERRORS.append(f"Palette drift: {key}")
    command([sys.executable, "design/generate.py", "--check"])
    if not compileall.compile_dir(ROOT / "ops", quiet=1):
        ERRORS.append("Release and operations Python compilation failed")
    if not compileall.compile_dir(ROOT / "desktop/src-python/laptopwatch", quiet=1):
        ERRORS.append("Python sidecar compilation failed")
    if not compileall.compile_dir(ROOT / "desktop/src-python/tests", quiet=1):
        ERRORS.append("Python test source compilation failed")
    if not compileall.compile_dir(ROOT / "services/location-relay/laptopwatch_relay", quiet=1):
        ERRORS.append("Owner relay Python source compilation failed")
    if not compileall.compile_dir(ROOT / "services/location-relay/tests", quiet=1):
        ERRORS.append("Owner relay Python test compilation failed")
    if not compileall.compile_dir(ROOT / "services/billing/laptopwatch_billing", quiet=1):
        ERRORS.append("Billing service Python source compilation failed")
    if not compileall.compile_dir(ROOT / "services/billing/tests", quiet=1):
        ERRORS.append("Billing service Python test compilation failed")
    require_file("ops/lock_dependencies.py", (
        "--generate", "package-lock.json", "Cargo.lock", "Podfile.lock",
        "requirements.lock", "python_lock"))
    require_file("ops/lock_validation.py", (
        "npm_lock", "cargo_lock", "pod_lock", "python_lock", "sha512-"))
    require_file("ops/release_attestation.py", (
        "REQUIRED", "Ed25519PublicKey", "commit_sha", "security_review",
        "merchant_sandbox", "physical_devices"))
    require_file("ops/release_trust.py", ("TRUSTED_RELEASE_APPROVER_PUBLIC_KEY_B64URL",))
    require_file("ops/sign_release_attestation.py", (
        "sign_reports", "i-reviewed-and-approve-every-gate", "TRUSTED_RELEASE_APPROVER_PUBLIC_KEY_B64URL"))
    require_file("ops/provision_release_approver.py", (
        "i-verified-independent-approval", "TRUSTED_RELEASE_APPROVER_PUBLIC_KEY_B64URL"))
    require_file("ops/sqlite_recovery.py", (
        "AESGCM", "PRAGMA integrity_check", "O_EXCL", "RecoveryError"))
    require_file("ops/tests/test_lock_validation.py", ("test_npm_resolutions_are_integrity_and_manifest_checked",))
    require_file("ops/tests/test_release_attestation.py", ("test_authentic_evidence_verifies_exact_commit_and_all_gates",))
    require_file("ops/tests/test_sign_release_attestation.py", ("test_signed_reports_are_verifiable_without_private_key",))
    require_file("ops/tests/test_sqlite_recovery.py", ("test_backup_is_encrypted_and_restore_is_consistent",))
    require_file("ops/tests/test_release_runner.py", ("test_full_release_stays_blocked_without_signed_acceptance",))
    require_file("ops/provision_license_issuer.py", ("parse_issuer_key",
        "verify_issuer_pins", "TRUSTED_ISSUER_PUBLIC_KEY_B64URL"))
    require_file("desktop/src-python/tests/test_controller_alarm.py", (
        "test_audio_backend_failure_is_never_reported_as_success",
        "test_windows_beep_failure_is_not_success"))
    require_file("desktop/src-python/tests/test_evidence_lifecycle.py", (
        "test_finished_recording_cannot_be_replaced_before_finalization",
        "test_fsync_failure_removes_partial_photo"))
    require_file("services/billing/tests/test_cancellation.py", (
        "test_closure_queues_provider_failure_then_operator_retries",
        "test_ambiguous_post_is_recovered_by_authoritative_provider_get"))
    require_file("ops/tests/test_release_commercial_gate.py", (
        "test_commercial_source_gate_requires_matching_issuer_pins",))
    require_file("ops/tests/test_provision_license_issuer.py", ("test_public_key_provisioning_is_canonical_and_idempotent",))
    for path in ("desktop/src-python/pyproject.toml", "services/location-relay/pyproject.toml",
                 "services/billing/pyproject.toml"):
        value = require_file(path)
        if value:
            try:
                project = tomllib.loads(value)
                extras = project["project"]["optional-dependencies"]
                if "test" not in extras:
                    ERRORS.append(f"Missing test extra for {path}")
                if path == "services/location-relay/pyproject.toml" and "fcm" not in extras:
                    ERRORS.append("Relay needs explicit optional FCM dependencies")
            except (ValueError, KeyError, TypeError):
                ERRORS.append(f"Invalid Python package metadata: {path}")
    require_file("services/billing/laptopwatch_billing/app.py", (
        "verify_paddle", "verify_ticket", "verify_license",
        "subscription.", "claim_nonce", "Paddle-Signature",
        "LW-CHECKOUT-1", "/v1/billing/checkout-ticket",
        "/v1/accounts/register", "/v1/accounts/verify-email",
        "/v1/accounts/recover", "/v1/accounts/complete-recovery",
    ))
    require_file("services/billing/laptopwatch_billing/customer_identity.py", (
        "CustomerIdentityStore", "recovery_code_hash", "LW-RECOVER-1",
        "attempts<5", "DELETE FROM devices",
    ))
    require_file("services/billing/laptopwatch_billing/email_delivery.py", (
        "SMTP_SSL", "starttls", "create_default_context",
    ))
    require_file("services/billing/tests/test_customer_identity.py", (
        "test_verified_email_creates_one_time_invite_and_offline_recovery_code",
        "test_recovery_requires_email_token_recovery_code_and_new_device_signature",
        "test_recovery_bad_code_counts_toward_five_attempt_limit",
    ))
    require_file("services/billing/laptopwatch_billing/email_delivery.py", (
        "SMTP_SSL", "starttls", "create_default_context",
    ))
    require_file("services/billing/tests/test_email_delivery.py", (
        "test_starttls_is_mandatory_for_submission_ports",
        "test_implicit_tls_is_used_for_port_465",
        "test_incomplete_or_unsafe_smtp_configuration_is_rejected",
    ))
    require_file("services/billing/tests/test_billing.py", (
        "test_webhook_verifier_tampering_and_replay", "test_device_caps_fail_closed",
        "test_subscription_renewal_requires_payment_for_that_period",
        "test_checkout_ticket_requires_live_validation_and_single_subscription_binding",
    ))
    require_file("services/location-relay/laptopwatch_relay/push.py", (
        "retention_days", "purge_expired",
    ))
    require_file("services/location-relay/laptopwatch_relay/cli.py", (
        "LW_RELAY_INCIDENT_RETENTION_DAYS", "LW_RELAY_LOCATION_RETENTION_DAYS",
        "retention_days=retention_days", "retention_days=location_retention_days",
    ))
    require_file("services/location-relay/laptopwatch_relay/app.py", (
        "def purge_expired", "Location retention must be between 1 and 365 days",
    ))
    require_file("services/location-relay/tests/test_relay.py", (
        "test_location_retention_purges_expired_encrypted_history",
        "test_location_retention_rejects_unsafe_configuration",
    ))
    require_file("services/location-relay/tests/test_incident_push.py", (
        "test_incident_retention_is_configurable_and_purges_delivery_rows",
        "test_incident_retention_rejects_unsafe_configuration",
    ))
    require_file("ops/performance_evidence.py", (
        "MIN_SAMPLES = 100", "SOAK_MS", "evaluate_document",
        "release_performance_decision", "physical_device",
    ))
    require_file("ops/tests/test_performance_evidence.py", (
        "test_complete_physical_measurement_evidence_passes_only_when_every_gate_passes",
        "test_insufficient_sample_count_cannot_pass",
        "test_non_finite_samples_are_rejected",
    ))
    require_file("desktop/src-python/laptopwatch/licensing.py", (
        "verify_license", "LicenseGate", "TRUSTED_ISSUER_PUBLIC_KEY_B64URL",
    ))
    require_file("desktop/src-python/laptopwatch/identity.py", (
        "AESGCM", "_master_key", "keyring.get_keyring()",
        "keyring.backends.SecretService", "keyring.backends.Windows",
        "keyring.backends.macOS", "audit_key.lwkey", "tls_key.lwkey",
        "create_tls_runtime_file",
    ))
    require_file("desktop/src-python/laptopwatch/cli.py", (
        "create_tls_runtime_file", "ssl_keyfile=str(tls_runtime_file)",
        "tls_runtime_file.unlink(missing_ok=True)",
    ))
    require_file("desktop/src-python/tests/test_identity.py", (
        "test_legacy_pem_identity_migrates_without_changing_public_identity",
        "test_private_key_envelope_rejects_tampering",
        "test_identity_fails_closed_if_native_keyring_is_unavailable",
    ))
    require_file("desktop/src-python/laptopwatch/evidence_crypto.py", (
        "AESGCM", "LWEV1", "PREFIX_BYTES = 12", "_nonce", "encrypt_stream", "decrypt_to_temp",
        "encrypted_size", "CHUNK_BYTES", "EvidenceCryptoError", "nonce = _nonce(prefix, counter)",
    ))
    require_file("desktop/src-python/laptopwatch/evidence.py", (
        "get_evidence_key", "materialize_decrypted", "encrypt_file",
        "_migrate_legacy_plaintext_evidence", "_recover_interrupted_recordings",
        "encrypted_size(len(jpeg))", "encrypted_size(current_size)",
        "photo-{clip_id}.jpg.lwenc",
        "video-{evidence_id}.mp4.lwenc", "Evidence directory must not be a symlink",
    ))
    require_file("desktop/src-python/tests/test_evidence_crypto.py", (
        "test_multichunk_round_trip_and_size_accounting",
        "test_corrupt_chunk_and_wrong_identity_fail_authentication",
        "test_truncation_and_trailing_data_fail_closed",
    ))
    require_file("desktop/src-python/tests/test_evidence_lifecycle.py", (
        "test_legacy_plaintext_photos_and_videos_are_migrated_on_open",
        "test_interrupted_recording_is_encrypted_on_next_open",
    ))
    require_file("desktop/src-python/pyproject.toml", (
        "keyring>=25.7,<26", "secretstorage>=3.2,<4",
    ))
    require_file("services/billing/laptopwatch_billing/public/checkout.html", ("checkout.js", "LaptopWatch",))
    require_file("services/billing/laptopwatch_billing/public/checkout.js", (
        "Paddle.Checkout.open", "history.replaceState", "checkout-validation",
    ))
    command(["node", "--check", "services/billing/laptopwatch_billing/public/checkout.js"])
    require_file("services/location-relay/Dockerfile", (
        "COPY services/location-relay/pyproject.toml", "'.[fcm]'", 
    ))


def main() -> int:
    require_file("ops/ios_source_audit.py", (
        "def audit(", "PrivacyInfo.xcprivacy", "AppIcon-1024.png",
        "Xcode scheme references a nonexistent test target", "notifyVerifiedIncident"))
    require_file("mobile/scripts/prepare_ios_assets.sh", (
        "sips", "verify_ios_icon.py", "app_icon.jpg"))
    require_file("mobile/scripts/verify_ios_icon.py", ("1024", "PNG"))
    require_file("mobile/src/notifications/localIncident.js", (
        "iosIncidentAlertsAvailable", "notifyVerifiedIncident", "AppState.currentState"))
    command([sys.executable, "ops/ios_source_audit.py"])
    require_file("ops/verify_release.py", (
        "release_approved", "release:real-world-acceptance", "BLOCKED",
        "desktop:installer-build", "assembleRelease", "bundleRelease",
        "archive", "python:release-operations-tests",
    ))
    require_file("desktop/src-python/pyproject.toml", (
        "release =", "pyinstaller", "pillow"))
    scan_sources()
    native_contract()
    design_and_python()
    for error in ERRORS:
        print("FAIL:", error, file=sys.stderr)
    if ERRORS:
        print(f"Source preflight: {len(ERRORS)} failure(s). No release acceptance.", file=sys.stderr)
        return 1
    print("Source parity preflight passed. Native builds/device/security verification are separate.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
