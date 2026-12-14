#!/usr/bin/env python3
"""
TradeRT Phase 4 — BlackBox Incident Intelligence CLI (FR-44, FR-45, FR-46, FR-47).

Pure Python standard-library tool for:
  - diagnose:     Correlate application/BlackBox evidence with optional QNX kernel
                  trace summaries and apply transparent evidence-based diagnosis rules.
  - package:      Export a portable, public-safe synthetic incident reproduction package.
  - replay:       Verify deterministic functional reproduction from a package while
                  separating nondeterministic latency/scheduling observations.
  - validate-fix: Compare multi-repetition before/after experiment sets on equivalent
                  workloads with statistical deltas and honesty disclosures.
"""

from __future__ import annotations

import argparse
import glob
import hashlib
import json
import math
import os
import platform
import shutil
import statistics
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


SCHEMA_VERSION = "1.0"


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_json(path: Optional[str]) -> Optional[Dict[str, Any]]:
    if not path:
        return None
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"JSON input not found: {p}")
    with p.open("r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")


def expand_paths(items: List[str]) -> List[Path]:
    out: List[Path] = []
    for item in items:
        matches = sorted(glob.glob(item))
        if matches:
            out.extend(Path(m) for m in matches)
        else:
            out.append(Path(item))
    return out


# ---------------------------------------------------------------------------
# FR-44: Application and Kernel Event Correlation
# ---------------------------------------------------------------------------

def build_correlation(
    app_meta: Optional[Dict[str, Any]],
    blackbox: Optional[Dict[str, Any]],
    fault_json: Optional[Dict[str, Any]],
    watchdog_json: Optional[Dict[str, Any]],
    trace_json: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    app_domains: List[str] = []
    if app_meta:
        app_domains.append("application_monotonic_steady_clock_ns")
    if blackbox:
        app_domains.append(str(blackbox.get("clock_domain", "std::chrono::steady_clock_relative_ns")))
    if fault_json:
        app_domains.append("fault_elapsed_ms")
    if watchdog_json:
        app_domains.append("watchdog_elapsed_ms")

    kernel_domain = None
    if trace_json:
        cps = trace_json.get("header", {}).get("cycles_per_sec")
        kernel_domain = f"qnx_trace_cycles (cycles_per_sec={cps})" if cps else "qnx_trace_cycles"

    missing_signals: List[str] = []
    if not app_meta:
        missing_signals.append("app_meta_json")
    if not blackbox:
        missing_signals.append("blackbox_flight_recorder_json")
    if not trace_json:
        missing_signals.append("qnx_kernel_trace_summary_json")
    if not fault_json:
        missing_signals.append("fault_injection_json")
    if not watchdog_json:
        missing_signals.append("watchdog_health_json")

    uncertainty_notes: List[str] = []
    aligned_metrics: Dict[str, Any] = {}

    if (app_meta or blackbox) and trace_json:
        mode = "UNSYNCHRONIZED_DOMAINS_AGGREGATE_CORRELATION"
        uncertainty_notes.append(
            "Application monotonic clock (steady_clock) and QNX kernel trace clock "
            "(CPU cycle counter) do not share a synchronized per-event anchor; "
            "correlation is limited to aggregate run-level distributions and event counts."
        )
        uncertainty_notes.append(
            "Under QEMU TCG emulation, host OS preemption can inflate both kernel "
            "dispatch delays and application submit latencies simultaneously."
        )
        if app_meta:
            lat = app_meta.get("submit_latency_ns", {})
            disp = trace_json.get("ready_to_running_dispatch_delay", {})
            ipc = trace_json.get("send_to_reply_ipc_interval", {})
            app_max_us = round(lat.get("max", 0) / 1000.0, 3) if lat else None
            app_p99_us = round(lat.get("p99", 0) / 1000.0, 3) if lat else None
            aligned_metrics = {
                "app_wall_clock_ms": app_meta.get("summary", {}).get("wall_clock_ms"),
                "kernel_trace_span_s": trace_json.get("trace_span_s"),
                "app_submit_p99_us": app_p99_us,
                "app_submit_max_us": app_max_us,
                "kernel_dispatch_p99_us": disp.get("p99_us"),
                "kernel_dispatch_max_us": disp.get("max_us"),
                "kernel_ipc_p99_us": ipc.get("p99_us"),
                "kernel_total_parsed_events": trace_json.get("total_parsed_events"),
                "kernel_dispatch_samples": disp.get("count"),
                "kernel_ipc_samples": ipc.get("count"),
            }
            if app_max_us is not None and disp.get("max_us") is not None:
                ratio = round(app_max_us / max(disp["max_us"], 0.001), 3)
                aligned_metrics["max_latency_to_dispatch_ratio"] = ratio
    elif app_meta or blackbox or fault_json or watchdog_json:
        mode = "APPLICATION_ONLY_NO_KERNEL_TRACE"
        uncertainty_notes.append(
            "No QNX kernel trace summary provided; scheduling and kernel-level "
            "preemption cannot be directly confirmed from kernel events."
        )
    elif trace_json:
        mode = "KERNEL_TRACE_ONLY"
        uncertainty_notes.append(
            "No application metadata or BlackBox recording provided; application-level "
            "order outcomes and risk decisions cannot be confirmed."
        )
    else:
        mode = "NO_EVIDENCE"
        uncertainty_notes.append("No evidence files were supplied.")

    return {
        "correlation_mode": mode,
        "application_clock_domains": sorted(set(app_domains)),
        "kernel_clock_domain": kernel_domain,
        "clock_domains_synchronized": False,
        "missing_signals": missing_signals,
        "aligned_aggregate_metrics": aligned_metrics,
        "uncertainty_notes": uncertainty_notes,
    }


# ---------------------------------------------------------------------------
# FR-45: Transparent Evidence-Based Diagnostic Rules
# ---------------------------------------------------------------------------

def run_diagnostic_rules(
    app_meta: Optional[Dict[str, Any]],
    blackbox: Optional[Dict[str, Any]],
    fault_json: Optional[Dict[str, Any]],
    watchdog_json: Optional[Dict[str, Any]],
    trace_json: Optional[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    findings: List[Dict[str, Any]] = []

    # Rule 1: Priority Inversion (QNX fixed priority channel under contention)
    if app_meta:
        sched = app_meta.get("scheduling", {})
        summary = app_meta.get("summary", {})
        lat = app_meta.get("submit_latency_ns", {})
        stress = app_meta.get("stress", {})

        fixed_prio = bool(sched.get("fixed_priority", False))
        cli_prio = sched.get("client_effective_priority")
        srv_max = sched.get("observed_server_prio_max")
        srv_min = sched.get("observed_server_prio_min")
        misses = int(summary.get("budget_misses", 0))
        p99_us = round(lat.get("p99", 0) / 1000.0, 3) if lat else 0.0
        max_us = round(lat.get("max", 0) / 1000.0, 3) if lat else 0.0

        if (
            fixed_prio
            and isinstance(cli_prio, (int, float))
            and isinstance(srv_max, (int, float))
            and cli_prio > srv_max
        ):
            evidence: Dict[str, Any] = {
                "fixed_priority_flag": True,
                "client_effective_priority": cli_prio,
                "observed_server_prio_range": [srv_min, srv_max],
                "stress_workers": stress.get("workers", 0),
                "stress_intensity": stress.get("intensity", 0),
                "budget_us": app_meta.get("budget_us"),
                "budget_misses": misses,
                "submit_p99_us": p99_us,
                "submit_max_us": max_us,
                "throughput_ops_per_sec": summary.get("throughput_ops_per_sec"),
            }
            confidence = "HIGH"
            limitations = [
                "Observed under QEMU TCG software emulation; absolute latency values "
                "do not generalize to bare-metal QNX hardware."
            ]
            if trace_json:
                disp = trace_json.get("ready_to_running_dispatch_delay", {})
                ipc = trace_json.get("send_to_reply_ipc_interval", {})
                evidence["kernel_dispatch_p99_us"] = disp.get("p99_us")
                evidence["kernel_dispatch_max_us"] = disp.get("max_us")
                evidence["kernel_ipc_p99_us"] = ipc.get("p99_us")
                limitations.append(
                    "Kernel trace and application monotonic clocks are unsynchronized; "
                    "trace correlation is aggregate across the run."
                )
            else:
                confidence = "MEDIUM"
                limitations.append(
                    "No QNX kernel trace summary was attached to corroborate kernel dispatch delays."
                )

            findings.append({
                "rule_id": "RULE_PRIORITY_INVERSION",
                "category": "SCHEDULING_PRIORITY_INVERSION",
                "severity": "CRITICAL" if misses > 0 else "WARNING",
                "confidence": confidence,
                "summary": (
                    f"QNX channel configured with _NTO_CHF_FIXED_PRIORITY kept server at "
                    f"priority {srv_min}..{srv_max} while client ran at priority {cli_prio}, "
                    f"producing {misses} budget misses (p99={p99_us} us, max={max_us} us)."
                ),
                "supporting_evidence": evidence,
                "limitations": limitations,
                "suggested_remediation": (
                    "Remove _NTO_CHF_FIXED_PRIORITY (--fixed-priority) so QNX native "
                    "priority inheritance elevates the risk server thread to the client's "
                    "priority during MsgSend/MsgReceive IPC, then verify with validate-fix."
                ),
            })

    # Rule 2: IPC Timeout / Unknown Execution Outcome
    bb_events = blackbox.get("events", []) if blackbox else []
    bb_timeouts = [e for e in bb_events if e.get("type") in ("TIMEOUT_UNKNOWN", "TimeoutUnknown")]
    bb_unavail = [e for e in bb_events if e.get("type") in ("SERVICE_UNAVAILABLE", "ServiceUnavailable")]
    bb_misses = [e for e in bb_events if e.get("type") in ("LATENCY_MISS", "LatencyMiss")]
    bb_wd = [e for e in bb_events if e.get("type") in ("WATCHDOG_EVENT", "WatchdogEvent")]

    if (fault_json and fault_json.get("outcome_classification") == "UNKNOWN_OUTCOME") or bb_timeouts:
        evidence = {}
        if fault_json:
            evidence.update({
                "fault_type": fault_json.get("fault_type"),
                "fault_at_tick": fault_json.get("fault_at_tick"),
                "ipc_timeout_ms": fault_json.get("ipc_timeout_ms"),
                "detection_latency_ms": fault_json.get("detection_latency_ms"),
                "outcome_classification": fault_json.get("outcome_classification"),
                "halted_fail_closed": fault_json.get("halted_fail_closed"),
                "position_before": fault_json.get("position_before"),
                "position_after": fault_json.get("position_after"),
                "position_state": (
                    "UNKNOWN_RECONCILIATION_REQUIRED"
                    if fault_json.get("position_after") is None
                    else "REPORTED_UNVERIFIED_UNDER_TIMEOUT"
                ),
            })
        if bb_timeouts:
            evidence["blackbox_timeout_events"] = len(bb_timeouts)
            evidence["first_timeout_request_id"] = bb_timeouts[0].get("request_id")
            evidence["blackbox_incident_triggered"] = blackbox.get("incident_triggered")
            evidence["blackbox_dropped_events"] = blackbox.get("dropped_events")

        findings.append({
            "rule_id": "RULE_IPC_TIMEOUT_UNKNOWN_OUTCOME",
            "category": "IPC_TIMEOUT_UNCERTAIN_EXECUTION",
            "severity": "CRITICAL",
            "confidence": "HIGH",
            "summary": (
                "Bounded IPC wait expired before receiving a server reply; execution outcome "
                "on the risk server is unknown and the client halted fail-closed."
            ),
            "supporting_evidence": evidence,
            "limitations": [
                "A client-side timeout cannot prove whether the server executed the request "
                "before or after the timeout boundary; server-side durable journal inspection "
                "is required for reconciliation."
            ],
            "suggested_remediation": (
                "Keep the execution path halted fail-closed. Do NOT automatically retry the "
                "ambiguous request. Reconcile the durable state journal against risk-server "
                "records before issuing explicit operator recovery."
            ),
        })

    # Rule 3: Service Unavailable
    if (fault_json and fault_json.get("outcome_classification") == "SERVICE_UNAVAILABLE") or bb_unavail:
        evidence = {}
        if fault_json:
            evidence.update({
                "fault_type": fault_json.get("fault_type"),
                "outcome_classification": fault_json.get("outcome_classification"),
                "halted_fail_closed": fault_json.get("halted_fail_closed"),
                "affected_requests": fault_json.get("affected_requests"),
            })
        if bb_unavail:
            evidence["blackbox_unavailable_events"] = len(bb_unavail)
        findings.append({
            "rule_id": "RULE_SERVICE_UNAVAILABLE",
            "category": "RISK_SERVICE_UNAVAILABLE",
            "severity": "CRITICAL",
            "confidence": "HIGH",
            "summary": "Risk service became unreachable during active processing; new fills blocked fail-closed.",
            "supporting_evidence": evidence,
            "limitations": [
                "Process termination cause (signal, crash, or administrative stop) must be "
                "confirmed from OS process logs outside the client recorder."
            ],
            "suggested_remediation": (
                "Inspect risk daemon process logs and durable state journal, restart the risk "
                "service cleanly, and verify health via the watchdog before resuming."
            ),
        })

    # Rule 4: Watchdog Safe-Halt
    if (watchdog_json and watchdog_json.get("final_state") == "HALTED_SAFE") or bb_wd:
        evidence = {}
        if watchdog_json:
            evidence.update({
                "service": watchdog_json.get("service"),
                "final_state": watchdog_json.get("final_state"),
                "interval_ms": watchdog_json.get("interval_ms"),
                "timeout_ms": watchdog_json.get("timeout_ms"),
                "max_misses": watchdog_json.get("max_misses"),
                "total_heartbeats": watchdog_json.get("total_heartbeats"),
                "total_failures": watchdog_json.get("total_failures"),
                "fault_detected_ms": watchdog_json.get("fault_detected_ms"),
            })
        if bb_wd:
            evidence["blackbox_watchdog_events"] = len(bb_wd)
        findings.append({
            "rule_id": "RULE_WATCHDOG_HALT",
            "category": "WATCHDOG_ENFORCED_HALT",
            "severity": "CRITICAL",
            "confidence": "HIGH",
            "summary": (
                "Independent watchdog detected consecutive missed heartbeats and transitioned "
                "the system to HALTED_SAFE."
            ),
            "supporting_evidence": evidence,
            "limitations": [
                "Watchdog detection latency is bounded by interval_ms * max_misses plus "
                "OS scheduling jitter; QEMU emulation does not provide hard real-time bounds."
            ],
            "suggested_remediation": (
                "Verify why the risk service stopped responding to health probes, confirm zero "
                "post-halt fills in audit logs, and perform explicit authorized recovery."
            ),
        })

    # Rule 5: Latency Deadline Violations (from app_meta or BlackBox)
    app_misses = int(app_meta.get("summary", {}).get("budget_misses", 0)) if app_meta else 0
    total_bb_misses = len(bb_misses)
    if app_misses > 0 or total_bb_misses > 0:
        evidence = {}
        if app_meta:
            ev_count = int(app_meta.get("summary", {}).get("events", 0))
            lat = app_meta.get("submit_latency_ns", {})
            evidence.update({
                "budget_us": app_meta.get("budget_us"),
                "app_budget_misses": app_misses,
                "app_events": ev_count,
                "miss_rate_pct": round((app_misses / max(ev_count, 1)) * 100.0, 4),
                "submit_p99_us": round(lat.get("p99", 0) / 1000.0, 3) if lat else None,
                "submit_max_us": round(lat.get("max", 0) / 1000.0, 3) if lat else None,
            })
        if total_bb_misses > 0:
            max_bb_ns = max(int(e.get("latency_ns", 0)) for e in bb_misses)
            evidence.update({
                "blackbox_latency_miss_events": total_bb_misses,
                "blackbox_max_miss_us": round(max_bb_ns / 1000.0, 3),
                "blackbox_application": blackbox.get("application"),
                "blackbox_dropped_events": blackbox.get("dropped_events"),
                "blackbox_trigger_reason": blackbox.get("trigger_reason"),
            })
        findings.append({
            "rule_id": "RULE_DEADLINE_VIOLATIONS",
            "category": "LATENCY_BUDGET_VIOLATION",
            "severity": "WARNING" if app_misses < 100 and total_bb_misses < 100 else "HIGH",
            "confidence": "HIGH",
            "summary": (
                f"Observed latency deadline violations "
                f"(app_meta={app_misses}, blackbox_recorded={total_bb_misses})."
            ),
            "supporting_evidence": evidence,
            "limitations": [
                "Deadline misses alone do not distinguish between CPU contention, priority "
                "inversion, host virtualization stalls, or injected faults without correlated "
                "scheduling/fault metadata."
            ],
            "suggested_remediation": (
                "Inspect correlated scheduling configuration, CPU stress load, and injected "
                "faults; validate any mitigation using repeated equivalent runs via validate-fix."
            ),
        })

    if not findings:
        findings.append({
            "rule_id": "RULE_NO_INCIDENT_DETECTED",
            "category": "CLEAN",
            "severity": "INFO",
            "confidence": "MEDIUM",
            "summary": "No priority inversion, timeout, watchdog halt, or deadline violation detected in supplied evidence.",
            "supporting_evidence": {
                "has_app_meta": app_meta is not None,
                "has_blackbox": blackbox is not None,
                "has_fault_json": fault_json is not None,
                "has_watchdog_json": watchdog_json is not None,
                "has_trace_json": trace_json is not None,
            },
            "limitations": [
                "Absence of triggered rules only reflects the supplied artifacts and does not "
                "prove hard real-time determinism."
            ],
            "suggested_remediation": "No immediate remediation required.",
        })

    return findings


def cmd_diagnose(args: argparse.Namespace) -> int:
    app_meta = load_json(args.app_meta)
    blackbox = load_json(args.blackbox)
    fault_json = load_json(args.fault_json)
    watchdog_json = load_json(args.watchdog_json)
    trace_json = load_json(args.trace_json)

    correlation = build_correlation(app_meta, blackbox, fault_json, watchdog_json, trace_json)
    findings = run_diagnostic_rules(app_meta, blackbox, fault_json, watchdog_json, trace_json)

    report = {
        "schema_version": SCHEMA_VERSION,
        "report_type": "blackbox_incident_diagnosis",
        "generated_utc": utc_now_iso(),
        "inputs": {
            "app_meta": args.app_meta,
            "blackbox": args.blackbox,
            "fault_json": args.fault_json,
            "watchdog_json": args.watchdog_json,
            "trace_json": args.trace_json,
        },
        "correlation": correlation,
        "finding_count": len(findings),
        "primary_rule_id": findings[0]["rule_id"] if findings else None,
        "findings": findings,
    }

    out_path = Path(args.output)
    write_json(out_path, report)
    print(f"[blackbox] diagnosis written -> {out_path} (primary={report['primary_rule_id']}, findings={len(findings)})")
    return 0


# ---------------------------------------------------------------------------
# FR-46: Portable Failure Reproduction Package & Replay
# ---------------------------------------------------------------------------

def generate_synthetic_ticks(path: Path, count: int, seed: int) -> None:
    """Deterministic synthetic bid/ask tick generator (no private market data)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    # Deterministic LCG so output is identical across Python versions & OSes
    state = (seed & 0xFFFFFFFF) or 1
    mid = 10000
    with path.open("w", encoding="utf-8", newline="\n") as f:
        f.write("ts_ms,bid_ticks,ask_ticks\n")
        for i in range(count):
            state = (1664525 * state + 1013904223) & 0xFFFFFFFF
            delta = int((state % 5)) - 2
            mid = max(9000, min(11000, mid + delta))
            spread = 2 + int((state >> 16) % 4)
            bid = mid
            ask = mid + spread
            f.write(f"{i},{bid},{ask}\n")


def cmd_package(args: argparse.Namespace) -> int:
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    workload_path = out_dir / "workload.csv"
    generate_synthetic_ticks(workload_path, args.events, args.seed)
    workload_sha = sha256_file(workload_path)

    expected_outcome = "CONFIRMED_EXECUTION"
    expected_halted = False
    expected_position_unknown = False
    if args.fault_type == "unresponsive":
        expected_outcome = "UNKNOWN_OUTCOME"
        expected_halted = True
        expected_position_unknown = True
    elif args.fault_type == "disconnect":
        expected_outcome = "SERVICE_UNAVAILABLE"
        expected_halted = True

    cli_args = [
        "workload.csv",
        "audit.csv",
        "direct",
        "1",
        str(args.budget_us),
        "--fault-type", args.fault_type,
        "--fault-at-tick", str(args.fault_at_tick),
        "--fault-delay-ms", str(args.fault_delay_ms),
        "--ipc-timeout-ms", str(args.ipc_timeout_ms),
        "--fault-out", "fault.json",
        "--meta-out", "meta.json",
        "--blackbox-out", "blackbox.json",
        "--blackbox-capacity", str(args.blackbox_capacity),
        "--blackbox-post", str(args.blackbox_post),
    ]

    spec = {
        "schema_version": SCHEMA_VERSION,
        "package_type": "portable_incident_reproduction",
        "reproduction_scope": "SYNTHETIC_FAULT_REPRODUCTION",
        "is_exact_historical_replay": False,
        "created_utc": utc_now_iso(),
        "data_provenance": "synthetic_deterministic_lcg",
        "contains_private_market_data": False,
        "reproduction_scope_note": (
            "This package reproduces the deterministic fault mechanism and fail-closed "
            "control flow on a synthetic LCG tick stream. It is NOT an exact replay of "
            "historical market quotes or bare-metal QNX hardware timing."
        ),
        "environment_created_on": {
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
            "python": platform.python_version(),
        },
        "workload": {
            "file": "workload.csv",
            "events": args.events,
            "seed": args.seed,
            "sha256": workload_sha,
        },
        "fault_schedule": {
            "fault_type": args.fault_type,
            "fault_at_tick": args.fault_at_tick,
            "fault_delay_ms": args.fault_delay_ms,
            "ipc_timeout_ms": args.ipc_timeout_ms,
        },
        "cli_args": cli_args,
        "deterministic_expectations": {
            "triggered": args.fault_type != "none",
            "outcome_classification": expected_outcome,
            "halted_fail_closed": expected_halted,
            "position_after_is_null": expected_position_unknown,
        },
        "nondeterministic_disclaimer": (
            "Latency percentiles, wall-clock throughput, and OS scheduling jitter are "
            "environment-dependent and are recorded for observation rather than exact "
            "reproduction assertions."
        ),
        "reproduction_command": (
            f"python scripts/blackbox.py replay {out_dir.as_posix()} "
            f"--exe <path/to/tradert> --out-dir <replay_out_dir>"
        ),
    }

    if args.incident_report:
        src_report = Path(args.incident_report)
        if src_report.exists():
            shutil.copy2(src_report, out_dir / "incident_report.json")
            spec["attached_incident_report"] = {
                "file": "incident_report.json",
                "sha256": sha256_file(out_dir / "incident_report.json"),
            }

    write_json(out_dir / "repro_spec.json", spec)
    print(f"[blackbox] portable package written -> {out_dir} (workload_sha256={workload_sha[:16]}...)")
    return 0


def validate_package_integrity(pkg_dir: Path, spec: Dict[str, Any]) -> None:
    """Strictly verify schema version, required fields, provenance, and file checksums."""
    if not isinstance(spec, dict):
        raise ValueError("repro_spec.json root must be a JSON object")
    if spec.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(
            f"Unsupported package schema_version={spec.get('schema_version')!r} "
            f"(expected {SCHEMA_VERSION!r})"
        )
    if spec.get("package_type") != "portable_incident_reproduction":
        raise ValueError(f"Incompatible package_type={spec.get('package_type')!r}")
    if spec.get("contains_private_market_data") is not False:
        raise ValueError("Refusing package that declares or omits public-safe synthetic market data guarantee")
    for req_key in ("workload", "fault_schedule", "cli_args", "deterministic_expectations"):
        if req_key not in spec:
            raise ValueError(f"Corrupted package: missing required section '{req_key}'")
    w = spec["workload"]
    if not isinstance(w, dict) or "file" not in w or "sha256" not in w:
        raise ValueError("Corrupted package: workload section missing 'file' or 'sha256'")
    workload_src = pkg_dir / w["file"]
    if not workload_src.exists():
        raise ValueError(f"Corrupted package: missing workload file '{w['file']}'")
    actual_sha = sha256_file(workload_src)
    if actual_sha != w["sha256"]:
        raise ValueError(f"Corrupted package: workload SHA-256 mismatch ({actual_sha} != {w['sha256']})")
    if "attached_incident_report" in spec:
        rep = spec["attached_incident_report"]
        rep_path = pkg_dir / rep.get("file", "")
        if not rep_path.exists():
            raise ValueError(f"Corrupted package: missing attached report '{rep.get('file')}'")
        rep_sha = sha256_file(rep_path)
        if rep_sha != rep.get("sha256"):
            raise ValueError(
                f"Corrupted package: attached incident_report SHA-256 mismatch ({rep_sha} != {rep.get('sha256')})"
            )


def cmd_replay(args: argparse.Namespace) -> int:
    pkg_dir = Path(args.package_dir)
    spec_path = pkg_dir / "repro_spec.json"
    if not spec_path.exists():
        print(f"[blackbox] ERROR: missing repro_spec.json in {pkg_dir}", file=sys.stderr)
        return 2

    try:
        spec = load_json(str(spec_path))
        assert spec is not None
        validate_package_integrity(pkg_dir, spec)
    except (ValueError, json.JSONDecodeError, OSError) as exc:
        print(f"[blackbox] ERROR: package integrity check failed: {exc}", file=sys.stderr)
        return 2

    workload_src = pkg_dir / spec["workload"]["file"]

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(workload_src, out_dir / spec["workload"]["file"])

    exe_path = Path(args.exe).resolve()
    cmd = [str(exe_path)] + spec["cli_args"]
    proc = subprocess.run(cmd, cwd=str(out_dir), capture_output=True, text=True)

    fault_path = out_dir / "fault.json"
    meta_path = out_dir / "meta.json"
    bb_path = out_dir / "blackbox.json"

    fault_data = load_json(str(fault_path)) if fault_path.exists() else None
    meta_data = load_json(str(meta_path)) if meta_path.exists() else None
    bb_data = load_json(str(bb_path)) if bb_path.exists() else None

    exp = spec["deterministic_expectations"]
    checks: Dict[str, Any] = {}
    all_pass = True

    if fault_data is None:
        checks["fault_json_present"] = False
        all_pass = False
    else:
        checks["fault_json_present"] = True
        checks["triggered_match"] = (fault_data.get("triggered") == exp["triggered"])
        checks["outcome_match"] = (fault_data.get("outcome_classification") == exp["outcome_classification"])
        checks["halted_fail_closed_match"] = (fault_data.get("halted_fail_closed") == exp["halted_fail_closed"])
        if exp.get("position_after_is_null"):
            checks["position_unknown_honest"] = (fault_data.get("position_after") is None)
        else:
            checks["position_unknown_honest"] = True
        all_pass = all_pass and all(checks.values())

    checks["blackbox_json_present"] = bb_data is not None
    all_pass = all_pass and checks["blackbox_json_present"]

    # Run diagnosis on replayed artifacts as well
    diag_findings = run_diagnostic_rules(meta_data, bb_data, fault_data, None, None)

    nondet: Dict[str, Any] = {
        "note": spec["nondeterministic_disclaimer"],
        "exit_code": proc.returncode,
    }
    if fault_data:
        nondet["detection_latency_ms"] = fault_data.get("detection_latency_ms")
    if meta_data:
        nondet["submit_latency_ns"] = meta_data.get("submit_latency_ns")
        nondet["wall_clock_ms"] = meta_data.get("summary", {}).get("wall_clock_ms")
        nondet["throughput_ops_per_sec"] = meta_data.get("summary", {}).get("throughput_ops_per_sec")
    if bb_data:
        nondet["blackbox_total_recorded"] = bb_data.get("total_recorded")
        nondet["blackbox_dropped_events"] = bb_data.get("dropped_events")
        nondet["blackbox_incident_triggered"] = bb_data.get("incident_triggered")

    result = {
        "schema_version": SCHEMA_VERSION,
        "report_type": "blackbox_replay_verification",
        "reproduction_scope": spec.get("reproduction_scope", "SYNTHETIC_FAULT_REPRODUCTION"),
        "is_exact_historical_replay": bool(spec.get("is_exact_historical_replay", False)),
        "replayed_utc": utc_now_iso(),
        "package_dir": str(pkg_dir),
        "package_integrity_verified": True,
        "workload_sha256_verified": True,
        "deterministic_reproduction_passed": all_pass,
        "deterministic_checks": checks,
        "replayed_primary_diagnosis": diag_findings[0]["rule_id"] if diag_findings else None,
        "nondeterministic_observations": nondet,
    }
    write_json(out_dir / "replay_verification.json", result)
    status = "PASS" if all_pass else "FAIL"
    print(f"[blackbox] replay {status} -> {out_dir / 'replay_verification.json'} (diag={result['replayed_primary_diagnosis']})")
    return 0 if all_pass else 1


# ---------------------------------------------------------------------------
# FR-47: Before / After Fix Validation
# ---------------------------------------------------------------------------

def agg_stats(values: List[float]) -> Dict[str, float]:
    if not values:
        return {"mean": 0.0, "stdev": 0.0, "min": 0.0, "max": 0.0}
    mean_v = statistics.mean(values)
    sd_v = statistics.stdev(values) if len(values) > 1 else 0.0
    return {
        "mean": round(mean_v, 3),
        "stdev": round(sd_v, 3),
        "min": round(min(values), 3),
        "max": round(max(values), 3),
    }


def decision_sequence_sha256(csv_path: Path) -> str:
    """Hash full decision sequence (excluding timing columns) for TradeRT v1 16-col CSV or compact test CSV."""
    import csv as _csv
    h = hashlib.sha256()
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = _csv.DictReader(f)
        fields = set(reader.fieldnames or [])
        v1_cols = ("order_id", "ts_ms", "side", "qty", "bid_ticks", "ask_ticks", "result", "fill_ticks", "position")
        compact_cols = ("seq", "ts_ms", "side", "qty", "decision", "reason", "pos_after")
        if all(c in fields for c in v1_cols):
            cols = v1_cols
        elif all(c in fields for c in compact_cols):
            cols = compact_cols
        else:
            raise ValueError(f"Audit CSV missing required decision columns: {csv_path}")
        for row in reader:
            rec = "|".join(row[c] for c in cols) + "\n"
            h.update(rec.encode("utf-8"))
    return h.hexdigest()


def extract_run_metrics(meta: Dict[str, Any]) -> Dict[str, Any]:
    s = meta.get("summary", {})
    lat = meta.get("submit_latency_ns", {})
    limits = meta.get("limits", {})
    stress = meta.get("stress", {})
    burst = meta.get("burst", {})
    ks = meta.get("kill_switch", {})
    reasons = s.get("reasons", {})
    return {
        "events": int(s.get("events", 0)),
        "filled": int(s.get("filled", 0)),
        "rejected": int(s.get("rejected", 0)),
        "budget_us": int(meta.get("budget_us", 0)),
        "budget_misses": float(s.get("budget_misses", 0)),
        "p50_us": round(float(lat.get("p50", 0)) / 1000.0, 3),
        "p95_us": round(float(lat.get("p95", 0)) / 1000.0, 3),
        "p99_us": round(float(lat.get("p99", 0)) / 1000.0, 3),
        "max_us": round(float(lat.get("max", 0)) / 1000.0, 3),
        "throughput_ops_per_sec": float(s.get("throughput_ops_per_sec", 0.0)),
        "platform": meta.get("platform", "UNKNOWN"),
        "source": meta.get("source", "UNKNOWN"),
        "repeat": meta.get("repeat", 1),
        "replay_mode": meta.get("replay_mode", "fast"),
        "replay_speed": meta.get("replay_speed", 1.0),
        "dataset_sha256": meta.get("dataset_sha256"),
        "limits_sig": {
            "max_order": limits.get("max_order"),
            "max_position": limits.get("max_position"),
            "max_spread": limits.get("max_spread"),
            "max_notional": limits.get("max_notional"),
        },
        "stress_sig": {
            "workers": stress.get("workers", 0),
            "intensity": stress.get("intensity", 0),
            "duration_ms": stress.get("duration_ms", 0),
        },
        "burst_sig": {
            "rate": burst.get("rate", 0),
            "count": burst.get("count", 0),
            "seed": burst.get("seed", 0),
        },
        "kill_switch_sig": {
            "kill_at_tick": ks.get("kill_at_tick", -1),
            "recover_at_tick": ks.get("recover_at_tick", -1),
        },
        "reasons_sig": {k: int(v) for k, v in sorted(reasons.items())} if isinstance(reasons, dict) else {},
        "fixed_priority": meta.get("scheduling", {}).get("fixed_priority"),
    }


def cmd_validate_fix(args: argparse.Namespace) -> int:
    before_paths = expand_paths(args.before)
    after_paths = expand_paths(args.after)

    if not before_paths or not after_paths:
        print("[blackbox] ERROR: both --before and --after require at least one JSON file", file=sys.stderr)
        return 2

    before_runs = [extract_run_metrics(load_json(str(p)) or {}) for p in before_paths]
    after_runs = [extract_run_metrics(load_json(str(p)) or {}) for p in after_paths]
    all_runs = before_runs + after_runs

    # Strengthened equivalence checks: workload config, risk limits, stress, burst, full reason distribution
    ref = before_runs[0]
    equiv_events = all(r["events"] == ref["events"] for r in all_runs)
    equiv_fills = all(r["filled"] == ref["filled"] and r["rejected"] == ref["rejected"] for r in all_runs)
    equiv_reasons = all(r["reasons_sig"] == ref["reasons_sig"] for r in all_runs)
    equiv_budget = all(r["budget_us"] == ref["budget_us"] for r in all_runs)
    equiv_platform = all(r["platform"] == ref["platform"] and r["source"] == ref["source"] for r in all_runs)
    equiv_workload_cfg = all(
        r["repeat"] == ref["repeat"]
        and r["replay_mode"] == ref["replay_mode"]
        and r["replay_speed"] == ref["replay_speed"]
        and r["limits_sig"] == ref["limits_sig"]
        and r["stress_sig"] == ref["stress_sig"]
        and r["burst_sig"] == ref["burst_sig"]
        and r["kill_switch_sig"] == ref["kill_switch_sig"]
        for r in all_runs
    )

    # Dataset checksum verification (from explicit --dataset / --dataset-sha256 or embedded meta dataset_sha256)
    explicit_ds_sha = args.dataset_sha256
    if args.dataset:
        explicit_ds_sha = sha256_file(Path(args.dataset))
    embedded_shas = [r["dataset_sha256"] for r in all_runs if r["dataset_sha256"]]
    dataset_checksum_verified = False
    dataset_checksum_match = True
    if embedded_shas:
        if len(embedded_shas) != len(all_runs) or len(set(embedded_shas)) != 1:
            dataset_checksum_match = False
        elif explicit_ds_sha and embedded_shas[0] != explicit_ds_sha:
            dataset_checksum_match = False
        else:
            dataset_checksum_verified = True
    elif explicit_ds_sha:
        dataset_checksum_verified = True

    # Full decision-sequence verification when audit CSVs are supplied
    before_csvs = expand_paths(args.before_csv) if args.before_csv else []
    after_csvs = expand_paths(args.after_csv) if args.after_csv else []
    decision_sequence_verified = False
    decision_sequence_match = True
    decision_sequence_hash = None
    if before_csvs or after_csvs:
        if not before_csvs or not after_csvs:
            decision_sequence_match = False
        else:
            try:
                hashes = [decision_sequence_sha256(p) for p in before_csvs + after_csvs]
                if len(set(hashes)) == 1:
                    decision_sequence_verified = True
                    decision_sequence_hash = hashes[0]
                else:
                    decision_sequence_match = False
            except (ValueError, OSError):
                decision_sequence_match = False

    equivalent = (
        equiv_events
        and equiv_fills
        and equiv_reasons
        and equiv_budget
        and equiv_platform
        and equiv_workload_cfg
        and dataset_checksum_match
        and decision_sequence_match
    )

    def summarize_group(runs: List[Dict[str, Any]]) -> Dict[str, Any]:
        return {
            "repetitions": len(runs),
            "platform": runs[0]["platform"],
            "events": runs[0]["events"],
            "filled": runs[0]["filled"],
            "rejected": runs[0]["rejected"],
            "budget_us": runs[0]["budget_us"],
            "p50_us": agg_stats([r["p50_us"] for r in runs]),
            "p95_us": agg_stats([r["p95_us"] for r in runs]),
            "p99_us": agg_stats([r["p99_us"] for r in runs]),
            "max_us": agg_stats([r["max_us"] for r in runs]),
            "budget_misses": agg_stats([r["budget_misses"] for r in runs]),
            "throughput_ops_per_sec": agg_stats([r["throughput_ops_per_sec"] for r in runs]),
        }

    b_sum = summarize_group(before_runs)
    a_sum = summarize_group(after_runs)

    def pct_delta(before_v: float, after_v: float) -> Optional[float]:
        if before_v == 0:
            return None
        return round(((after_v - before_v) / before_v) * 100.0, 2)

    deltas = {
        "p99_us_pct": pct_delta(b_sum["p99_us"]["mean"], a_sum["p99_us"]["mean"]),
        "max_us_pct": pct_delta(b_sum["max_us"]["mean"], a_sum["max_us"]["mean"]),
        "budget_misses_pct": pct_delta(b_sum["budget_misses"]["mean"], a_sum["budget_misses"]["mean"]),
        "throughput_pct": pct_delta(b_sum["throughput_ops_per_sec"]["mean"], a_sum["throughput_ops_per_sec"]["mean"]),
    }

    if not equivalent:
        verdict = "INVALID_COMPARISON"
        reason = "Before and after runs do not have identical event counts, risk decisions, or latency budget."
    else:
        p99_improved = a_sum["p99_us"]["mean"] < b_sum["p99_us"]["mean"]
        misses_improved = a_sum["budget_misses"]["mean"] <= b_sum["budget_misses"]["mean"]
        tp_improved = a_sum["throughput_ops_per_sec"]["mean"] >= b_sum["throughput_ops_per_sec"]["mean"]
        # Check non-overlapping 1-sd separation on p99 or budget_misses
        p99_clear = (a_sum["p99_us"]["mean"] + a_sum["p99_us"]["stdev"]) < (b_sum["p99_us"]["mean"] - b_sum["p99_us"]["stdev"])
        misses_clear = (a_sum["budget_misses"]["mean"] + a_sum["budget_misses"]["stdev"]) < (b_sum["budget_misses"]["mean"] - b_sum["budget_misses"]["stdev"])

        if p99_improved and misses_improved and (p99_clear or misses_clear):
            verdict = "FIX_VALIDATED"
            reason = (
                f"Equivalent workloads ({ref['events']} events, {ref['filled']} fills) confirmed; "
                f"mean p99 improved by {deltas['p99_us_pct']}%, budget misses by "
                f"{deltas['budget_misses_pct']}%, and throughput by {deltas['throughput_pct']}% "
                f"with >1-sigma separation across {len(before_runs)} vs {len(after_runs)} runs."
            )
        elif a_sum["p99_us"]["mean"] > b_sum["p99_us"]["mean"] and a_sum["budget_misses"]["mean"] > b_sum["budget_misses"]["mean"]:
            verdict = "FIX_REGRESSION"
            reason = "After configuration worsened both mean p99 latency and budget misses."
        else:
            verdict = "FIX_INCONCLUSIVE"
            reason = (
                f"Mixed or overlapping variance across repetitions "
                f"(p99_improved={p99_improved}, misses_improved={misses_improved}, tp_improved={tp_improved})."
            )

    limitations = [
        "Statistical comparison is valid for the tested environment only; QEMU TCG "
        "measurements do not establish bare-metal QNX hardware real-time bounds."
    ]
    if not decision_sequence_verified:
        limitations.append(
            "Per-row audit CSVs were not supplied (--before-csv / --after-csv); decision "
            "equivalence was verified via aggregate per-reason counts rather than full "
            "row-by-row decision-sequence hashing."
        )
    if not dataset_checksum_verified:
        limitations.append(
            "Dataset SHA-256 checksum was not supplied or embedded in metadata; verify "
            "dataset provenance externally or pass --dataset / --dataset-sha256."
        )

    report = {
        "schema_version": SCHEMA_VERSION,
        "report_type": "blackbox_fix_validation",
        "generated_utc": utc_now_iso(),
        "verdict": verdict,
        "reason": reason,
        "equivalence_checks": {
            "equivalent_workload": equivalent,
            "events_match": equiv_events,
            "decisions_match": equiv_fills,
            "reason_breakdown_match": equiv_reasons,
            "budget_match": equiv_budget,
            "platform_and_source_match": equiv_platform,
            "workload_config_match": equiv_workload_cfg,
            "dataset_checksum_match": dataset_checksum_match,
            "dataset_checksum_verified": dataset_checksum_verified,
            "dataset_sha256": explicit_ds_sha or (embedded_shas[0] if embedded_shas else None),
            "decision_sequence_match": decision_sequence_match,
            "decision_sequence_verified": decision_sequence_verified,
            "decision_sequence_sha256": decision_sequence_hash,
        },
        "before_files": [str(p) for p in before_paths],
        "after_files": [str(p) for p in after_paths],
        "before_summary": b_sum,
        "after_summary": a_sum,
        "deltas": deltas,
        "limitations": limitations,
    }

    out_path = Path(args.output)
    write_json(out_path, report)
    print(f"[blackbox] validate-fix -> {verdict} ({out_path})")
    return 0 if verdict == "FIX_VALIDATED" else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="TradeRT BlackBox Incident Intelligence CLI")
    sub = p.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("diagnose", help="Correlate app + kernel evidence and diagnose incidents")
    d.add_argument("--app-meta", help="Path to tradert --meta-out JSON")
    d.add_argument("--blackbox", help="Path to --blackbox-out JSON")
    d.add_argument("--fault-json", help="Path to --fault-out JSON")
    d.add_argument("--watchdog-json", help="Path to tradert_watchdog --json-out JSON")
    d.add_argument("--trace-json", help="Path to QNX kernel trace summary JSON")
    d.add_argument("--output", required=True, help="Output incident report JSON path")
    d.set_defaults(func=cmd_diagnose)

    pkg = sub.add_parser("package", help="Export portable synthetic incident reproduction package")
    pkg.add_argument("--out-dir", required=True, help="Target package directory")
    pkg.add_argument("--events", type=int, default=200, help="Synthetic tick count (default 200)")
    pkg.add_argument("--seed", type=int, default=42, help="Deterministic RNG seed (default 42)")
    pkg.add_argument("--budget-us", type=int, default=1000, help="Latency budget in us")
    pkg.add_argument("--fault-type", default="unresponsive", choices=["none", "unresponsive", "delayed", "disconnect"])
    pkg.add_argument("--fault-at-tick", type=int, default=5)
    pkg.add_argument("--fault-delay-ms", type=int, default=120)
    pkg.add_argument("--ipc-timeout-ms", type=int, default=20)
    pkg.add_argument("--blackbox-capacity", type=int, default=256)
    pkg.add_argument("--blackbox-post", type=int, default=32)
    pkg.add_argument("--incident-report", help="Optional incident_report.json to attach")
    pkg.set_defaults(func=cmd_package)

    rp = sub.add_parser("replay", help="Replay a portable incident package and verify reproduction")
    rp.add_argument("package_dir", help="Portable incident package directory")
    rp.add_argument("--exe", required=True, help="Path to tradert executable")
    rp.add_argument("--out-dir", required=True, help="Output directory for replay artifacts")
    rp.set_defaults(func=cmd_replay)

    vf = sub.add_parser("validate-fix", help="Compare multi-repetition before/after experiment JSONs")
    vf.add_argument("--before", nargs="+", required=True, help="Before-fix meta JSON paths or globs")
    vf.add_argument("--after", nargs="+", required=True, help="After-fix meta JSON paths or globs")
    vf.add_argument("--before-csv", nargs="+", help="Optional before-fix audit CSVs for full row-by-row decision-sequence hash verification")
    vf.add_argument("--after-csv", nargs="+", help="Optional after-fix audit CSVs for full row-by-row decision-sequence hash verification")
    vf.add_argument("--dataset", help="Optional dataset file path whose SHA-256 will be recorded/verified")
    vf.add_argument("--dataset-sha256", help="Optional expected dataset SHA-256 hex digest")
    vf.add_argument("--output", required=True, help="Output fix validation JSON path")
    vf.set_defaults(func=cmd_validate_fix)

    return p


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
