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
            self.assertTrue(ver["deterministic_checks"]["position_unknown_honest"])
            self.assertEqual(ver["replayed_primary_diagnosis"], "RULE_IPC_TIMEOUT_UNKNOWN_OUTCOME")


if __name__ == "__main__":
    unittest.main()
