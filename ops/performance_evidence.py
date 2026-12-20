"""Evaluate real LaptopWatch device performance evidence; never synthesize measurements."""
from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
import hmac
import json
import math
from pathlib import Path
import re
import sys
from typing import Any

MIN_SAMPLES = 100
SOAK_MS = 24 * 60 * 60 * 1000

# Targets are explicit product budgets. A missing target is never treated as a pass.
TARGETS = {
    "camera_glass_to_glass_lan_ms": {"p50": 100, "p95": 150},
    "camera_glass_to_glass_wan_ms": {"p50": 250, "p95": 400},
    "phone_to_laptop_mic_lan_ms": {"p95": 150},
    "laptop_to_phone_mic_lan_ms": {"p95": 150},
    "phone_to_laptop_mic_wan_ms": {"p95": 300},
    "laptop_to_phone_mic_wan_ms": {"p95": 300},
    "lock_lan_ms": {"p95": 150},
    "lock_wan_ms": {"p95": 400},
    "siren_onset_lan_ms": {"p95": 200},
    "ice_restart_recovery_ms": {"p95": 2000},
    "cold_camera_frame_ms": {"p95": 2000},
    "warm_camera_reconnect_ms": {"p95": 200},
}


class EvidenceError(ValueError):
    pass


def _percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    # Nearest-rank percentile; deterministic and conservative for small samples.
    index = max(0, math.ceil(fraction * len(ordered)) - 1)
    return ordered[index]


def _finite_nonnegative(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise EvidenceError(f"{field} must be a number")
    number = float(value)
    if not math.isfinite(number) or number < 0:
        raise EvidenceError(f"{field} must be finite and non-negative")
    return number


def _validate_environment(document: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    build_sha = document.get("build_sha")
    if not isinstance(build_sha, str) or not re.fullmatch(r"[0-9a-f]{40}", build_sha):
        errors.append("build_sha must be a full lowercase 40-character Git SHA")
    collected_at = document.get("collected_at")
    if not isinstance(collected_at, str):
        errors.append("collected_at must be an ISO-8601 timestamp with timezone")
    else:
        try:
            parsed = datetime.fromisoformat(collected_at.replace("Z", "+00:00"))
            if parsed.tzinfo is None or parsed.utcoffset() is None:
                errors.append("collected_at must include an explicit timezone")
        except ValueError:
            errors.append("collected_at is not a valid ISO-8601 timestamp")
    environment = document.get("environment")
    if not isinstance(environment, dict):
        errors.append("environment object is required")
        return errors
    for field in ("device_model", "os", "os_version", "network", "test_mode"):
        value = environment.get(field)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"environment.{field} is required")
    if environment.get("test_mode") != "physical_device":
        errors.append("performance evidence must come from a physical device, not a simulator")
    digest = document.get("raw_log_sha256")
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        errors.append("raw_log_sha256 must identify the separately retained raw log")
    return errors


def evaluate_document(document: Any) -> dict[str, Any]:
    if not isinstance(document, dict):
        raise EvidenceError("evidence document must be a JSON object")
    errors = _validate_environment(document)
    samples = document.get("samples")
    if not isinstance(samples, dict):
        samples = {}
        errors.append("samples object is required")

    metric_results: dict[str, Any] = {}
    missing: list[str] = []
    failures: list[str] = []
    for metric, budgets in TARGETS.items():
        raw = samples.get(metric)
        if not isinstance(raw, list):
            missing.append(metric)
            metric_results[metric] = {
                "status": "NOT_MEASURED",
                "required_samples": MIN_SAMPLES,
                "targets_ms": budgets,
            }
            continue
        if len(raw) < MIN_SAMPLES:
            missing.append(metric)
            metric_results[metric] = {
                "status": "INSUFFICIENT_SAMPLES",
                "sample_count": len(raw),
                "required_samples": MIN_SAMPLES,
                "targets_ms": budgets,
            }
            continue
        try:
            values = [_finite_nonnegative(value, f"samples.{metric}[{index}]")
                      for index, value in enumerate(raw)]
        except EvidenceError as exc:
            errors.append(str(exc))
            metric_results[metric] = {"status": "INVALID", "error": str(exc)}
            continue
        measured = {
            "p50_ms": round(_percentile(values, 0.50), 3),
            "p95_ms": round(_percentile(values, 0.95), 3),
            "sample_count": len(values),
            "targets_ms": budgets,
        }
        exceeded = []
        for percentile, target in budgets.items():
            actual = measured[f"{percentile}_ms"]
            if actual > target:
                exceeded.append(f"{percentile} {actual}ms > {target}ms")
        measured["status"] = "FAIL" if exceeded else "PASS"
        if exceeded:
            failures.append(metric)
            measured["exceeded"] = exceeded
        metric_results[metric] = measured

    soak = document.get("soak")
    soak_result: dict[str, Any]
    if not isinstance(soak, dict):
        soak_result = {"status": "NOT_MEASURED"}
        missing.append("soak")
    else:
        try:
            elapsed = _finite_nonnegative(soak.get("elapsed_ms"), "soak.elapsed_ms")
            frames_total = _finite_nonnegative(soak.get("frames_total"), "soak.frames_total")
            frames_dropped = _finite_nonnegative(soak.get("frames_dropped"), "soak.frames_dropped")
            memory_start = _finite_nonnegative(soak.get("memory_start_bytes"), "soak.memory_start_bytes")
            memory_end = _finite_nonnegative(soak.get("memory_end_bytes"), "soak.memory_end_bytes")
            if frames_total <= 0 or frames_dropped > frames_total or memory_start <= 0:
                raise EvidenceError("soak frame counts and starting memory are invalid")
            if frames_dropped < 0:
                raise EvidenceError("soak.frames_dropped is invalid")
            loss = frames_dropped / frames_total
            growth = (memory_end - memory_start) / memory_start
            if elapsed < SOAK_MS:
                soak_status = "INSUFFICIENT_DURATION"
                missing.append("soak")
            elif loss >= 0.001 or growth >= 0.05:
                soak_status = "FAIL"
                failures.append("soak")
            else:
                soak_status = "PASS"
            soak_result = {
                "status": soak_status,
                "elapsed_ms": int(elapsed),
                "frames_total": int(frames_total),
                "frames_dropped": int(frames_dropped),
                "frame_loss_ratio": round(loss, 6),
                "memory_start_bytes": int(memory_start),
                "memory_end_bytes": int(memory_end),
                "memory_growth_ratio": round(growth, 6),
                "requirements": {
                    "elapsed_ms_minimum": SOAK_MS,
                    "frame_loss_ratio_maximum_exclusive": 0.001,
                    "memory_growth_ratio_maximum_exclusive": 0.05,
                },
            }
        except EvidenceError as exc:
            errors.append(str(exc))
            soak_result = {"status": "INVALID", "error": str(exc)}

    all_measured = not missing
    if errors:
        decision = "INVALID"
    elif failures:
        decision = "FAIL"
    elif all_measured and all(v.get("status") == "PASS" for v in metric_results.values()) and soak_result.get("status") == "PASS":
        decision = "PASS"
    else:
        decision = "BLOCKED"

    return {
        "schema_version": 1,
        "product": "LaptopWatch",
        "build_sha": document.get("build_sha"),
        "collected_at": document.get("collected_at"),
        "environment": document.get("environment"),
        "release_performance_decision": decision,
        "metrics": metric_results,
        "soak": soak_result,
        "missing_or_insufficient": sorted(set(missing)),
        "failed_checks": sorted(set(failures)),
        "validation_errors": errors,
        "important": "This report evaluates supplied physical-device data only; it does not prove security, legal compliance, merchant acceptance or distribution readiness.",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="Owner-captured measurement JSON")
    parser.add_argument("--raw-log", required=True, type=Path,
                        help="Original unmodified measurement log whose SHA-256 is recorded in the JSON")
    parser.add_argument("--expected-build-sha", required=True,
                        help="Exact release-candidate Git SHA being evaluated")
    parser.add_argument("--output", type=Path, help="Write evaluation JSON to this path")
    args = parser.parse_args(argv)
    try:
        raw = args.input.read_bytes()
        source = json.loads(raw)
        if not isinstance(source, dict):
            raise EvidenceError("evidence input must be a JSON object")
        if not re.fullmatch(r"[0-9a-f]{40}", args.expected_build_sha):
            raise EvidenceError("expected build SHA must be a full lowercase Git SHA")
        if source.get("build_sha") != args.expected_build_sha:
            raise EvidenceError("evidence build_sha does not match the release candidate")
        if not args.raw_log.is_file():
            raise EvidenceError("the original raw measurement log is required")
        digest = hashlib.sha256()
        with args.raw_log.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        if not hmac.compare_digest(digest.hexdigest(), str(source.get("raw_log_sha256", ""))):
            raise EvidenceError("raw_log_sha256 does not match the supplied original log")
        result = evaluate_document(source)
    except (OSError, json.JSONDecodeError, EvidenceError) as exc:
        print(f"Invalid performance evidence: {exc}", file=sys.stderr)
        return 2
    rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0 if result["release_performance_decision"] == "PASS" else (
        1 if result["release_performance_decision"] == "FAIL" else 2
    )


if __name__ == "__main__":
    raise SystemExit(main())
