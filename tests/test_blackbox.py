import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
BLACKBOX_CLI = REPO_ROOT / "scripts" / "blackbox.py"


class BlackBoxCliTests(unittest.TestCase):
    def test_diagnose_priority_inversion_and_clock_domain_disclosure(self):
        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            meta = {
                "platform": "QNX",
                "budget_us": 1000,
                "scheduling": {
                    "fixed_priority": True,
                    "client_effective_priority": 18,
                    "observed_server_prio_min": 10,
                    "observed_server_prio_max": 10,
                },
                "stress": {"workers": 2, "intensity": 90},
                "summary": {
                    "events": 100000,
                    "filled": 44415,
                    "rejected": 55585,
                    "budget_misses": 651,
                    "wall_clock_ms": 5294.8,
                    "throughput_ops_per_sec": 18886.3,
                },
                "submit_latency_ns": {"p50": 10541, "p95": 39689, "p99": 147962, "max": 18366322},
            }
            trace = {
                "header": {"cycles_per_sec": 3389838014},
                "total_parsed_events": 18390,
                "trace_span_s": 1.265,
                "ready_to_running_dispatch_delay": {"count": 3110, "p99_us": 4848.4, "max_us": 21815.6},
                "send_to_reply_ipc_interval": {"count": 427, "p99_us": 7079.3, "max_us": 14629.1},
            }
            meta_p = t / "meta.json"
            trace_p = t / "trace.json"
            out_p = t / "report.json"
            meta_p.write_text(json.dumps(meta), encoding="utf-8")
            trace_p.write_text(json.dumps(trace), encoding="utf-8")

            res = subprocess.run(
                [sys.executable, str(BLACKBOX_CLI), "diagnose",
                 "--app-meta", str(meta_p), "--trace-json", str(trace_p), "--output", str(out_p)],
                capture_output=True, text=True, check=True,
            )
            self.assertEqual(res.returncode, 0)
            rep = json.loads(out_p.read_text(encoding="utf-8"))
            self.assertEqual(rep["primary_rule_id"], "RULE_PRIORITY_INVERSION")
            self.assertFalse(rep["correlation"]["clock_domains_synchronized"])
            self.assertEqual(
                rep["correlation"]["correlation_mode"],
                "UNSYNCHRONIZED_DOMAINS_AGGREGATE_CORRELATION",
            )

    def test_validate_fix_equivalent_and_invalid_mismatch(self):
        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            def make_run(name: str, p99_ns: int, misses: int, tp: float, filled: int = 1000) -> Path:
                p = t / name
                p.write_text(json.dumps({
                    "platform": "QNX",
                    "budget_us": 1000,
                    "scheduling": {"fixed_priority": misses > 50},
                    "summary": {
                        "events": 2000,
                        "filled": filled,
                        "rejected": 2000 - filled,
                        "budget_misses": misses,
                        "throughput_ops_per_sec": tp,
                    },
                    "submit_latency_ns": {"p50": 5000, "p95": 20000, "p99": p99_ns, "max": p99_ns * 5},
                }), encoding="utf-8")
                return p

            b1 = make_run("b1.json", 150000, 650, 18000.0)
            b2 = make_run("b2.json", 160000, 680, 17500.0)
            a1 = make_run("a1.json", 52000, 4, 65000.0)
            a2 = make_run("a2.json", 56000, 3, 67000.0)
            out_ok = t / "val_ok.json"
            res = subprocess.run(
                [sys.executable, str(BLACKBOX_CLI), "validate-fix",
                 "--before", str(b1), str(b2), "--after", str(a1), str(a2), "--output", str(out_ok)],
                capture_output=True, text=True,
            )
            self.assertEqual(res.returncode, 0)
            val = json.loads(out_ok.read_text(encoding="utf-8"))
            self.assertEqual(val["verdict"], "FIX_VALIDATED")
            self.assertTrue(val["equivalence_checks"]["equivalent_workload"])

            # Mismatched decisions must be rejected as INVALID_COMPARISON
            bad = make_run("bad.json", 50000, 1, 70000.0, filled=999)
            out_bad = t / "val_bad.json"
            res_bad = subprocess.run(
                [sys.executable, str(BLACKBOX_CLI), "validate-fix",
                 "--before", str(b1), "--after", str(bad), "--output", str(out_bad)],
                capture_output=True, text=True,
            )
            self.assertNotEqual(res_bad.returncode, 0)
            val_bad = json.loads(out_bad.read_text(encoding="utf-8"))
            self.assertEqual(val_bad["verdict"], "INVALID_COMPARISON")

    def test_validate_fix_rejects_config_checksum_and_sequence_mismatch(self):
        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            def make_rich(name: str, p99_ns: int, misses: int, tp: float, stress_w: int = 2, ds_sha: str = "aaa") -> Path:
                p = t / name
                p.write_text(json.dumps({
                    "platform": "QNX",
                    "source": "synthetic",
                    "repeat": 1,
                    "budget_us": 1000,
                    "replay_mode": "fast",
                    "replay_speed": 1.0,
                    "dataset_sha256": ds_sha,
                    "limits": {"max_order": 10, "max_position": 20, "max_spread": 10, "max_notional": 2000000},
                    "stress": {"workers": stress_w, "intensity": 90, "duration_ms": 5000},
                    "burst": {"rate": 0, "count": 0, "seed": 42},
                    "kill_switch": {"kill_at_tick": -1, "recover_at_tick": -1},
                    "scheduling": {"fixed_priority": misses > 50},
                    "summary": {
                        "events": 2,
                        "filled": 1,
                        "rejected": 1,
                        "budget_misses": misses,
                        "throughput_ops_per_sec": tp,
                        "reasons": {"FILLED": 1, "SPREAD": 1},
                    },
                    "submit_latency_ns": {"p50": 5000, "p95": 20000, "p99": p99_ns, "max": p99_ns * 2},
                }), encoding="utf-8")
                return p

            b1 = make_rich("b1.json", 150000, 100, 18000.0, stress_w=2, ds_sha="aaa")
            a_diff_stress = make_rich("a_st.json", 50000, 1, 65000.0, stress_w=0, ds_sha="aaa")
            a_diff_ds = make_rich("a_ds.json", 50000, 1, 65000.0, stress_w=2, ds_sha="bbb")
            a_ok = make_rich("a_ok.json", 50000, 1, 65000.0, stress_w=2, ds_sha="aaa")

            # Equal events/fills but different stress config -> INVALID_COMPARISON
            out1 = t / "o1.json"
            r1 = subprocess.run(
                [sys.executable, str(BLACKBOX_CLI), "validate-fix",
                 "--before", str(b1), "--after", str(a_diff_stress), "--output", str(out1)],
                capture_output=True, text=True,
            )
            self.assertNotEqual(r1.returncode, 0)
            self.assertEqual(json.loads(out1.read_text())["verdict"], "INVALID_COMPARISON")

            # Different dataset_sha256 -> INVALID_COMPARISON
            out2 = t / "o2.json"
            r2 = subprocess.run(
                [sys.executable, str(BLACKBOX_CLI), "validate-fix",
                 "--before", str(b1), "--after", str(a_diff_ds), "--output", str(out2)],
                capture_output=True, text=True,
            )
            self.assertNotEqual(r2.returncode, 0)
            self.assertEqual(json.loads(out2.read_text())["verdict"], "INVALID_COMPARISON")

            # Row-by-row CSV decision-sequence verification (same totals, swapped order -> INVALID)
            hdr = "seq,ts_ms,side,qty,decision,reason,pos_after,latency_ns\n"
            csv_b = t / "b.csv"
            csv_a_same = t / "a_same.csv"
            csv_a_swap = t / "a_swap.csv"
            csv_b.write_text(hdr + "1,0,BUY,5,ACCEPT,FILLED,5,150000\n2,1,BUY,5,REJECT,SPREAD,5,1000\n", encoding="utf-8")
            csv_a_same.write_text(hdr + "1,0,BUY,5,ACCEPT,FILLED,5,50000\n2,1,BUY,5,REJECT,SPREAD,5,500\n", encoding="utf-8")
            csv_a_swap.write_text(hdr + "1,0,BUY,5,REJECT,SPREAD,0,50000\n2,1,BUY,5,ACCEPT,FILLED,5,500\n", encoding="utf-8")

            out3 = t / "o3.json"
            r3 = subprocess.run(
                [sys.executable, str(BLACKBOX_CLI), "validate-fix",
                 "--before", str(b1), "--after", str(a_ok),
                 "--before-csv", str(csv_b), "--after-csv", str(csv_a_same), "--output", str(out3)],
                capture_output=True, text=True,
            )
            self.assertEqual(r3.returncode, 0)
            v3 = json.loads(out3.read_text())
            self.assertTrue(v3["equivalence_checks"]["decision_sequence_verified"])
            self.assertTrue(v3["equivalence_checks"]["dataset_checksum_verified"])

            out4 = t / "o4.json"
            r4 = subprocess.run(
                [sys.executable, str(BLACKBOX_CLI), "validate-fix",
                 "--before", str(b1), "--after", str(a_ok),
                 "--before-csv", str(csv_b), "--after-csv", str(csv_a_swap), "--output", str(out4)],
                capture_output=True, text=True,
            )
            self.assertNotEqual(r4.returncode, 0)
            self.assertEqual(json.loads(out4.read_text())["verdict"], "INVALID_COMPARISON")

    def test_package_integrity_rejects_tampered_and_incompatible_packages(self):
        exe = REPO_ROOT / "build" / "host" / ("tradert.exe" if sys.platform == "win32" else "tradert")
        if not exe.exists():
            self.skipTest(f"host binary not built at {exe}")
        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            pkg = t / "pkg"
            subprocess.run(
                [sys.executable, str(BLACKBOX_CLI), "package",
                 "--out-dir", str(pkg), "--events", "50", "--seed", "9"],
                check=True, capture_output=True, text=True,
            )
            # 1. Tamper workload.csv -> must reject with exit code 2
            (pkg / "workload.csv").write_text("tampered\n", encoding="utf-8")
            r_tamper = subprocess.run(
                [sys.executable, str(BLACKBOX_CLI), "replay", str(pkg),
                 "--exe", str(exe), "--out-dir", str(t / "out1")],
                capture_output=True, text=True,
            )
            self.assertEqual(r_tamper.returncode, 2)
            self.assertIn("SHA-256 mismatch", r_tamper.stderr)

            # 2. Incompatible schema_version -> must reject with exit code 2
            spec_p = pkg / "repro_spec.json"
            spec = json.loads(spec_p.read_text(encoding="utf-8"))
            spec["schema_version"] = "99.0"
            spec_p.write_text(json.dumps(spec), encoding="utf-8")
            r_ver = subprocess.run(
                [sys.executable, str(BLACKBOX_CLI), "replay", str(pkg),
                 "--exe", str(exe), "--out-dir", str(t / "out2")],
                capture_output=True, text=True,
            )
            self.assertEqual(r_ver.returncode, 2)
            self.assertIn("Unsupported package schema_version", r_ver.stderr)

    def test_package_and_replay_synthetic_timeout(self):
        exe = REPO_ROOT / "build" / "host" / ("tradert.exe" if sys.platform == "win32" else "tradert")
        if not exe.exists():
            self.skipTest(f"host binary not built at {exe}")
        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            pkg = t / "pkg"
            rep_dir = t / "replay"
            subprocess.run(
                [sys.executable, str(BLACKBOX_CLI), "package",
                 "--out-dir", str(pkg), "--events", "100", "--seed", "7",
                 "--fault-type", "unresponsive", "--fault-at-tick", "5",
                 "--fault-delay-ms", "120", "--ipc-timeout-ms", "20"],
                check=True, capture_output=True, text=True,
            )
            res = subprocess.run(
                [sys.executable, str(BLACKBOX_CLI), "replay", str(pkg),
                 "--exe", str(exe), "--out-dir", str(rep_dir)],
                check=True, capture_output=True, text=True,
            )
            self.assertEqual(res.returncode, 0)
            ver = json.loads((rep_dir / "replay_verification.json").read_text(encoding="utf-8"))
            self.assertTrue(ver["deterministic_reproduction_passed"])
            self.assertTrue(ver["package_integrity_verified"])
            self.assertEqual(ver["reproduction_scope"], "SYNTHETIC_FAULT_REPRODUCTION")
            self.assertFalse(ver["is_exact_historical_replay"])
            self.assertTrue(ver["deterministic_checks"]["position_unknown_honest"])
            self.assertEqual(ver["replayed_primary_diagnosis"], "RULE_IPC_TIMEOUT_UNKNOWN_OUTCOME")


if __name__ == "__main__":
    unittest.main()
