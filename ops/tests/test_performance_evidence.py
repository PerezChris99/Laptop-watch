from ops.performance_evidence import MIN_SAMPLES, SOAK_MS, TARGETS, evaluate_document


def valid_evidence():
    return {
        "schema_version": 1,
        "build_sha": "a" * 40,
        "collected_at": "2026-12-20T10:00:00+03:00",
        "raw_log_sha256": "b" * 64,
        "environment": {
            "device_model": "Owner test handset",
            "os": "Android",
            "os_version": "16",
            "network": "LAN",
            "test_mode": "physical_device",
        },
        "samples": {name: [10.0] * MIN_SAMPLES for name in TARGETS},
        "soak": {
            "elapsed_ms": SOAK_MS,
            "frames_total": 1_000_000,
            "frames_dropped": 100,
            "memory_start_bytes": 500_000_000,
            "memory_end_bytes": 510_000_000,
        },
    }


def test_complete_physical_measurement_evidence_passes_only_when_every_gate_passes():
    result = evaluate_document(valid_evidence())
    assert result["release_performance_decision"] == "PASS"
    assert len(result["metrics"]) == len(TARGETS)
    assert all(item["status"] == "PASS" for item in result["metrics"].values())
    assert result["soak"]["status"] == "PASS"


def test_missing_samples_or_soak_is_blocked_not_assumed_to_pass():
    document = valid_evidence()
    document["samples"].pop("lock_wan_ms")
    document["soak"]["elapsed_ms"] = SOAK_MS - 1
    result = evaluate_document(document)
    assert result["release_performance_decision"] == "BLOCKED"
    assert "lock_wan_ms" in result["missing_or_insufficient"]
    assert result["soak"]["status"] == "INSUFFICIENT_DURATION"


def test_threshold_exceedance_fails_the_performance_gate():
    document = valid_evidence()
    document["samples"]["camera_glass_to_glass_wan_ms"] = [500.0] * MIN_SAMPLES
    result = evaluate_document(document)
    assert result["release_performance_decision"] == "FAIL"
    assert result["metrics"]["camera_glass_to_glass_wan_ms"]["status"] == "FAIL"
    assert "camera_glass_to_glass_wan_ms" in result["failed_checks"]


def test_simulator_measurements_are_invalid_for_release_acceptance():
    document = valid_evidence()
    document["environment"]["test_mode"] = "simulator"
    result = evaluate_document(document)
    assert result["release_performance_decision"] == "INVALID"
    assert any("physical device" in error for error in result["validation_errors"])


def test_insufficient_sample_count_cannot_pass():
    document = valid_evidence()
    document["samples"]["lock_lan_ms"] = [10.0] * (MIN_SAMPLES - 1)
    result = evaluate_document(document)
    assert result["release_performance_decision"] == "BLOCKED"
    assert result["metrics"]["lock_lan_ms"]["status"] == "INSUFFICIENT_SAMPLES"


def test_non_finite_samples_are_rejected():
    document = valid_evidence()
    document["samples"]["lock_lan_ms"][0] = float("nan")
    result = evaluate_document(document)
    assert result["release_performance_decision"] == "INVALID"
    assert result["metrics"]["lock_lan_ms"]["status"] == "INVALID"
