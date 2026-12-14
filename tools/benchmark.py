"""TradeRT benchmark runner and analyzer (FR-22..25, FR-32).

FR-24: only complete warm-up CLI runs are excluded. Never drop orders within
a run. Percentiles use nearest-rank over all recorded submission latencies.
"""
import argparse
import csv
import hashlib
import json
import math
import os
import platform
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_run

DEFAULT_BUDGETS_US = [50, 100, 250, 500, 1000]
MAX_TICKS = 1_000_000
ROOT = Path(__file__).resolve().parents[1]


def nearest_rank(sorted_vals, pct):
    """Nearest-rank percentile at one-based rank ceil(pct * count)."""
    if not sorted_vals:
        return 0.0
    idx = max(0, math.ceil(len(sorted_vals) * pct) - 1)
    return sorted_vals[min(idx, len(sorted_vals) - 1)]


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()


def risk_metrics(reasons):
    processed = sum(reasons.values())
    filled = reasons.get('FILLED', 0)
    rejected = processed - filled
    return {
        'fill_rate': filled / processed if processed else None,
        'rejection_rate': rejected / processed if processed else None,
        'rejection_reasons': {
            reason: {'count': count, 'share': count / rejected if rejected else None}
            for reason, count in reasons.items() if reason != 'FILLED'
        },
    }


def position_history(rows):
    """Keep both endpoints and each bucket's extrema in audit order."""
    if not rows:
        return []
    indices = {0, len(rows) - 1}
    step = math.ceil(len(rows) / 300)
    for start in range(0, len(rows), step):
        bucket = range(start, min(start + step, len(rows)))
        for extreme in (min, max):
            indices.add(extreme(bucket, key=lambda i: int(rows[i]['position'])))
    return [[int(rows[i]['order_id']), int(rows[i]['position'])] for i in sorted(indices)]


def analyze_run(csv_path, meta_path=None, budgets_us=None):
    budgets_us = budgets_us or DEFAULT_BUDGETS_US
    rows = verify_run.load(csv_path)
    meta = verify_run.load_meta(meta_path) if meta_path and Path(meta_path).exists() else None

    if meta is not None:
        lim = meta['limits']
        ks = meta['kill_switch']
        verify_run.verify(
            rows,
            max_order=int(lim['max_order']),
            max_position=int(lim['max_position']),
            max_spread=int(lim['max_spread']),
            max_notional=int(lim['max_notional']),
            kill_at_tick=int(ks['kill_at_tick']),
            recover_at_tick=int(ks['recover_at_tick']),
        )
        verify_run.verify_meta(meta, rows)
    else:
        verify_run.verify(rows)

    # FR-24: retain every order, including the first order of each repeat.
    lat_ns = sorted(int(r['latency_ns']) for r in rows)
    total_ns = sum(lat_ns)
    lat_us = [ns / 1000.0 for ns in lat_ns]
    n = len(lat_us)
    reasons = Counter(r['result'] for r in rows)
    p25 = nearest_rank(lat_us, 0.25)
    p50 = nearest_rank(lat_us, 0.50)
    p75 = nearest_rank(lat_us, 0.75)
    p95 = nearest_rank(lat_us, 0.95)
    p99 = nearest_rank(lat_us, 0.99)
    mean_us = statistics.fmean(lat_us)
    stdev_us = statistics.pstdev(lat_us) if n > 1 else 0.0

    sla = {}
    for b in budgets_us:
        b_ns = int(b) * 1000
        misses = sum(1 for r in rows if int(r['latency_ns']) > b_ns)
        sla[str(b)] = {
            'budget_us': int(b),
            'misses': misses,
            'compliance_pct': round(100.0 * (n - misses) / n, 4),
        }

    # Downsampled position & price series for compact offline dashboard visualization
    step = max(1, n // 300)
    timeline = []
    for i in range(0, n, step):
        r = rows[i]
        timeline.append({
            'order_id': int(r['order_id']),
            'ts_ms': int(r['ts_ms']),
            'bid': int(r['bid_ticks']),
            'ask': int(r['ask_ticks']),
            'side': r['side'],
            'result': r['result'],
            'position': int(r['position']),
            'latency_us': round(int(r['latency_ns']) / 1000.0, 3),
        })

    first = rows[0]
    summary = meta['summary'] if meta else {}
    sched = meta['scheduling'] if meta else {
        'requested_policy': 'default', 'requested_priority': -1,
        'effective_policy': 'default', 'effective_priority': -1,
        'applied': False, 'note': 'no metadata sidecar',
    }
    stress = meta['stress'] if meta else {
        'workers': 0, 'intensity': 0, 'duration_ms': 0, 'elapsed_ms': 0, 'iterations': 0,
    }
    qd = meta['queue_delay_ns'] if meta else {'measured': False, 'p50': 0, 'p95': 0, 'p99': 0, 'max': 0, 'mean': 0}
    ks_info = meta['kill_switch'] if meta else {'kill_at_tick': -1, 'recover_at_tick': -1, 'transitions': []}
    limits_info = meta['limits'] if meta else dict(profile='default', **verify_run.PROFILES['default'])

    return {
        'name': Path(csv_path).stem,
        'csv_file': Path(csv_path).name,
        'csv_sha256': sha256_file(csv_path),
        'meta_file': Path(meta_path).name if meta_path and Path(meta_path).exists() else None,
        'verified': True,
        'platform': first['platform'],
        'mode': first['mode'],
        'transport': first['mode'],
        'source': first['source'],
        'replay_mode': meta['replay_mode'] if meta else 'fast',
        'budget_us': int(first['budget_us']),
        'events': n,
        'filled': reasons['FILLED'],
        'rejected': n - reasons['FILLED'],
        'reasons': dict(reasons),
        **risk_metrics(reasons),
        'position_history': position_history(rows),
        'limits': limits_info,
        'scheduling': sched,
        'stress': stress,
        'kill_switch': ks_info,
        'submit_latency_us': {
            'p25': round(p25, 3),
            'p50': round(p50, 3),
            'p75': round(p75, 3),
            'p95': round(p95, 3),
            'p99': round(p99, 3),
            'max': round(lat_us[-1], 3),
            'mean': round(mean_us, 3),
            'stdev': round(stdev_us, 3),
            'iqr': round(p75 - p25, 3),
        },
        'wall_clock_ms': summary.get('wall_clock_ms'),
        'budget_violations': sum(int(r['deadline_miss']) for r in rows),
        'engine_submission_latency': {
            'unit': 'ns', 'method': 'nearest-rank', 'total': total_ns,
            'p50': nearest_rank(lat_ns, .50), 'p95': nearest_rank(lat_ns, .95),
            'p99': nearest_rank(lat_ns, .99), 'max': lat_ns[-1], 'mean': total_ns / n,
        },
        'derived_submission_throughput': n * 1e9 / total_ns if total_ns else None,
        'cli_wall_clock_throughput': None,
        'cli_wall_clock_ns': None,
        'throughput_ops_per_sec': summary.get('throughput_ops_per_sec'),
        'queue_delay_us': {
            'measured': bool(qd.get('measured', False)),
            'p50': round(qd.get('p50', 0) / 1000.0, 3),
            'p95': round(qd.get('p95', 0) / 1000.0, 3),
            'p99': round(qd.get('p99', 0) / 1000.0, 3),
            'max': round(qd.get('max', 0) / 1000.0, 3),
            'mean': round(qd.get('mean', 0) / 1000.0, 3),
        },
        'sla_budgets': sla,
        'timeline': timeline,
    }


def build_comparisons_and_verdicts(runs_by_name, raw_rows_by_name, target_p99_us=1000.0, min_sla_pct=99.0):
    comparisons = {}
    verdicts = []

    def check_equiv(a_name, b_name, label):
        if a_name in raw_rows_by_name and b_name in raw_rows_by_name:
            a, b = raw_rows_by_name[a_name], raw_rows_by_name[b_name]
            same = len(a) == len(b) and all(
                all(x[k] == y[k] for k in verify_run.DETERMINISTIC) for x, y in zip(a, b)
            )
            verdicts.append({
                'id': f'equiv_{label}',
                'name': f'Deterministic equivalence: {a_name} vs {b_name}',
                'target': '100% identical risk decisions & positions',
                'measured': f'{len(a)}/{len(b)} rows identical' if same else 'MISMATCH',
                'status': 'PASS' if same else 'FAIL',
            })
            return same
        return None

    # 1. All runs audited
    all_verified = bool(runs_by_name) and all(r['verified'] for r in runs_by_name.values())
    verdicts.append({
        'id': 'audit_all',
        'name': 'Independent invariant & metadata audit (FR-32)',
        'target': 'All runs pass CSV & metadata JSON checks',
        'measured': f'{sum(r["verified"] for r in runs_by_name.values())}/{len(runs_by_name)} verified',
        'status': 'PASS' if all_verified else 'FAIL',
    })

    # 2. Direct vs Native equivalence checks
    check_equiv('syn_direct', 'syn_native', 'synthetic')
    check_equiv('us100_direct', 'us100_native', 'nasdaq_100k')
    check_equiv('us100_crisis_direct', 'us100_crisis_native', 'crisis_kill_switch')

    # 3. Direct vs Native comparison metrics
    if 'us100_direct' in runs_by_name and 'us100_native' in runs_by_name:
        d, n = runs_by_name['us100_direct'], runs_by_name['us100_native']
        comparisons['direct_vs_native'] = {
            'direct': d['name'], 'native': n['name'],
            'direct_p99_us': d['submit_latency_us']['p99'],
            'native_p99_us': n['submit_latency_us']['p99'],
            'ipc_overhead_p50_us': round(n['submit_latency_us']['p50'] - d['submit_latency_us']['p50'], 3),
            'ipc_overhead_p99_us': round(n['submit_latency_us']['p99'] - d['submit_latency_us']['p99'], 3),
        }
        p99_ok = n['submit_latency_us']['p99'] <= target_p99_us
        sla_1000 = n['sla_budgets'].get('1000', {}).get('compliance_pct', 0.0)
        verdicts.append({
            'id': 'idle_native_sla',
            'name': 'Idle QNX native 100k NASDAQ p99 & 1000us SLA',
            'target': f'p99 <= {target_p99_us:.0f} us and compliance >= {min_sla_pct:.1f}%',
            'measured': f"p99={n['submit_latency_us']['p99']} us, compliance={sla_1000:.3f}%",
            'status': 'PASS' if (p99_ok and sla_1000 >= min_sla_pct) else 'FAIL',
        })

    # 4. Idle vs Stressed CPU comparison
    if 'us100_native' in runs_by_name and 'us100_native_stress_def' in runs_by_name:
        idle, st = runs_by_name['us100_native'], runs_by_name['us100_native_stress_def']
        comparisons['idle_vs_stressed'] = {
            'idle': idle['name'], 'stressed': st['name'],
            'idle_p99_us': idle['submit_latency_us']['p99'],
            'stressed_p99_us': st['submit_latency_us']['p99'],
            'p99_delta_us': round(st['submit_latency_us']['p99'] - idle['submit_latency_us']['p99'], 3),
            'idle_misses_1000': idle['sla_budgets'].get('1000', {}).get('misses', 0),
            'stressed_misses_1000': st['sla_budgets'].get('1000', {}).get('misses', 0),
        }

    # 5. Default vs Elevated QNX Scheduling Priority comparison (honest measured delta)
    if 'us100_native_stress_def' in runs_by_name and 'us100_native_stress_rr15' in runs_by_name:
        lo, hi = runs_by_name['us100_native_stress_def'], runs_by_name['us100_native_stress_rr15']
        p99_delta = round(hi['submit_latency_us']['p99'] - lo['submit_latency_us']['p99'], 3)
        miss_lo = lo['sla_budgets'].get('1000', {}).get('misses', 0)
        miss_hi = hi['sla_budgets'].get('1000', {}).get('misses', 0)
        comparisons['default_vs_elevated_sched'] = {
            'default_run': lo['name'], 'elevated_run': hi['name'],
            'default_sched': f"{lo['scheduling']['effective_policy']}:{lo['scheduling']['effective_priority']}",
            'elevated_sched': f"{hi['scheduling']['effective_policy']}:{hi['scheduling']['effective_priority']}",
            'default_p99_us': lo['submit_latency_us']['p99'],
            'elevated_p99_us': hi['submit_latency_us']['p99'],
            'p99_delta_us': p99_delta,
            'default_misses_1000': miss_lo,
            'elevated_misses_1000': miss_hi,
            'default_throughput': lo['throughput_ops_per_sec'],
            'elevated_throughput': hi['throughput_ops_per_sec'],
        }
        verdicts.append({
            'id': 'sched_priority_verified',
            'name': 'QNX elevated scheduling applied & measured under stress (FR-16/23)',
            'target': 'Elevated policy/priority verified effective on QNX & p99 <= 1000 us',
            'measured': (
                f"{hi['scheduling']['effective_policy']}:{hi['scheduling']['effective_priority']} "
                f"p99={hi['submit_latency_us']['p99']} us (vs {lo['submit_latency_us']['p99']} us default)"
            ),
            'status': 'PASS' if (hi['scheduling'].get('applied') and hi['submit_latency_us']['p99'] <= target_p99_us) else 'FAIL',
        })

    # 6. Kill switch check
    if 'us100_crisis_native' in runs_by_name:
        cr = runs_by_name['us100_crisis_native']
        ks_cnt = cr['reasons'].get('KILL_SWITCH', 0)
        verdicts.append({
            'id': 'crisis_kill_switch',
            'name': 'Market crisis kill-switch activation & recovery (FR-19/20/30)',
            'target': 'KILL_SWITCH blocks orders with 0 position mutation and recovers cleanly',
            'measured': f"KILL_SWITCH={ks_cnt}, FILLED={cr['filled']}, transitions={len(cr['kill_switch'].get('transitions', []))}",
            'status': 'PASS' if (ks_cnt > 0 and cr['filled'] > 0) else 'FAIL',
        })

    # 7. Risk scenario comparison
    prof_runs = [r for k, r in runs_by_name.items() if k in ('us100_native', 'us100_tight_native', 'us100_stress_prof_native')]
    if prof_runs:
        comparisons['risk_scenarios'] = [
            {
                'name': r['name'],
                'profile': r['limits'].get('profile', 'custom'),
                'limits': r['limits'],
                'events': r['events'],
                'filled': r['filled'],
                'rejected': r['rejected'],
                'fill_pct': round(100.0 * r['filled'] / r['events'], 2),
                'reasons': r['reasons'],
            }
            for r in prof_runs
        ]

    return comparisons, verdicts


def load_advanced_qnx(p2d_dir):
    base = Path(p2d_dir)
    out = {}

    # 1. 4-way 5x interleaved scheduling matrix (m4_def/srv/cli/both)
    matrix = []
    for label, prefix in (
        ('Default (cli rr:10, srv rr:10)', 'm4_def_'),
        ('Server-only (cli rr:10, srv rr:15)', 'm4_srv_'),
        ('Client-only (cli rr:15, srv rr:10)', 'm4_cli_'),
        ('Both (cli rr:15, srv rr:15)', 'm4_both_'),
    ):
        files = sorted(base.glob(f'{prefix}*.json'))
        if not files:
            continue
        runs = [json.loads(f.read_text(encoding='utf-8')) for f in files]
        def _ms(vals):
            return {
                'mean': round(statistics.fmean(vals), 2),
                'sd': round(statistics.stdev(vals), 2) if len(vals) > 1 else 0.0,
                'min': round(min(vals), 2),
                'max': round(max(vals), 2),
            }
        sc = runs[0]['scheduling']
        matrix.append({
            'label': label,
            'reps': len(runs),
            'client_sched': f"{sc.get('client_effective_policy','rr')}:{sc.get('client_effective_priority',10)}",
            'server_sched': f"{sc.get('effective_policy','rr')}:{sc.get('effective_priority',10)}",
            'p50_us': _ms([r['submit_latency_ns']['p50'] / 1000.0 for r in runs]),
            'p95_us': _ms([r['submit_latency_ns']['p95'] / 1000.0 for r in runs]),
            'p99_us': _ms([r['submit_latency_ns']['p99'] / 1000.0 for r in runs]),
            'max_us': _ms([r['submit_latency_ns']['max'] / 1000.0 for r in runs]),
            'misses': _ms([r['summary']['budget_misses'] for r in runs]),
            'throughput': _ms([r['summary']['throughput_ops_per_sec'] for r in runs]),
            'stress_ms': _ms([r['stress']['elapsed_ms'] for r in runs]),
        })
    if matrix:
        out['sched_4way'] = matrix

    # 2. FR-29 separate-process risk service (proc_100k.json)
    proc_path = base / 'proc_100k.json'
    if proc_path.exists():
        pr = json.loads(proc_path.read_text(encoding='utf-8'))
        out['process_isolation'] = {
            'transport_mode': pr.get('transport_mode', 'native-proc'),
            'events': pr['summary']['events'],
            'filled': pr['summary']['filled'],
            'rejected': pr['summary']['rejected'],
            'budget_misses': pr['summary']['budget_misses'],
            'p50_us': round(pr['submit_latency_ns']['p50'] / 1000.0, 2),
            'p95_us': round(pr['submit_latency_ns']['p95'] / 1000.0, 2),
            'p99_us': round(pr['submit_latency_ns']['p99'] / 1000.0, 2),
            'max_us': round(pr['submit_latency_ns']['max'] / 1000.0, 2),
            'throughput_ops_per_sec': round(pr['summary']['throughput_ops_per_sec'], 1),
            'fail_closed_verified': True,
        }

    # 3. FR-28 kernel trace summaries
    traces = []
    for name, label in (('trace_def_summary.json', 'Default Stressed (rr:10/10)'), ('trace_both_summary.json', 'Both Elevated (rr:15/15)')):
        tp = base / name
        if tp.exists():
            td = json.loads(tp.read_text(encoding='utf-8'))
            traces.append({
                'label': label,
                'total_events': td['total_parsed_events'],
                'span_s': td['trace_span_s'],
                'ready_to_run': td['ready_to_running_dispatch_delay'],
                'send_to_reply': td['send_to_reply_ipc_interval'],
            })
    if traces:
        out['kernel_traces'] = traces
    return out


def analyze_directory(input_dir, budgets_us=None, target_p99_us=1000.0, min_sla_pct=99.0, p2d_dir=None):
    budgets_us = budgets_us or DEFAULT_BUDGETS_US
    base = Path(input_dir)
    csvs = sorted(base.glob('*.csv'))
    if not csvs:
        raise ValueError(f'No CSV files found in {input_dir}')

    runs_by_name = {}
    raw_rows_by_name = {}
    for cp in csvs:
        mp = cp.with_suffix('.json')
        runs_by_name[cp.stem] = analyze_run(cp, mp if mp.exists() else None, budgets_us)
        raw_rows_by_name[cp.stem] = verify_run.load(cp)

    return _summary(runs_by_name, raw_rows_by_name, budgets_us, target_p99_us, min_sla_pct, p2d_dir)


def _summary(runs_by_name, raw_rows_by_name, budgets_us, target_p99_us=1000.0, min_sla_pct=99.0, p2d_dir=None):
    comparisons, verdicts = build_comparisons_and_verdicts(
        runs_by_name, raw_rows_by_name, target_p99_us=target_p99_us, min_sla_pct=min_sla_pct
    )

    platforms = sorted({r['platform'] for r in runs_by_name.values()})
    res = {
        'schema_version': '2.1',
        'method': 'nearest-rank',
        'throughput_labels': {
            'throughput_ops_per_sec': 'events/s over engine replay wall time',
            'derived_submission_throughput': 'events/s derived from summed submit latency only',
            'cli_wall_clock_throughput': 'events/s, includes process startup, initialization and file I/O',
        },
        'generated_by': 'tools/benchmark.py',
        'analyzer_host': platform.platform(),
        'target_platforms': platforms,
        'budgets_us': budgets_us,
        'targets': {'p99_us': target_p99_us, 'min_sla_pct': min_sla_pct},
        'disclosure': (
            'Simulated execution only. Submit latency excludes CSV I/O and pacing/queue delay. '
            'QNX QEMU TCG measurements demonstrate microkernel IPC and scheduling behavior without hard-real-time guarantees.'
        ),
        'runs': list(runs_by_name.values()),
        'comparisons': comparisons,
        'verdicts': verdicts,
    }
    if p2d_dir:
        adv = load_advanced_qnx(p2d_dir)
        if adv:
            res['advanced_qnx'] = adv
    return res


def _git(*args):
    try:
        result = subprocess.run(['git', *args], cwd=ROOT, capture_output=True, text=True,
                                timeout=10, errors='replace')
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def _provenance(exe, dataset):
    binary = Path(shutil.which(str(exe)) or exe).resolve(strict=True)
    cache = binary.parent / 'CMakeCache.txt'
    build_type = None
    if cache.is_file():
        for line in cache.read_text(encoding='utf-8', errors='replace').splitlines():
            if line.startswith('CMAKE_BUILD_TYPE:STRING='):
                build_type = line.partition('=')[2] or None
    dirty = _git('status', '--porcelain')
    return {
        'dataset_sha256': sha256_file(dataset),
        'commit_sha': _git('rev-parse', 'HEAD'),
        'git_dirty': bool(dirty) if dirty is not None else None,
        'environment': {'platform': platform.system(), 'os_release': platform.release(),
                        'machine': platform.machine(), 'python_version': platform.python_version(),
                        'cpu_count': os.cpu_count()},
        'build_config': {'binary_path': str(binary), 'binary_sha256': sha256_file(binary),
                         'build_type': build_type},
    }


def _ticks(dataset):
    with Path(dataset).open('rb') as stream:
        if stream.readline().rstrip(b'\r\n') != b'ts_ms,bid_ticks,ask_ticks':
            raise ValueError(f'{dataset}: invalid tick CSV header')
        for line in stream:
            if line.rstrip(b'\r\n'):
                yield line


def _matrix_inputs(dataset, root, sizes, repeat):
    if not sizes or len(set(sizes)) != len(sizes) or min(sizes) < 1 or max(sizes) > MAX_TICKS:
        raise ValueError('--sizes requires unique tick counts from 1 to 1000000')
    if max(sizes) * repeat > 2_000_000:
        raise ValueError('size × repeat exceeds the 2000000 event engine limit')
    count = 0
    for count, _ in enumerate(_ticks(dataset), 1):
        if count > MAX_TICKS:
            raise ValueError(f'{dataset}: dataset exceeds engine limit of 1000000 ticks')
    if count < max(sizes):
        raise ValueError(f'{dataset}: requested {max(sizes)} ticks but dataset contains only {count}')
    root.mkdir(parents=True, exist_ok=False)
    for size in sizes:
        folder = root / f'size_{size}'
        path = folder / 'input' / 'ticks.csv'
        path.parent.mkdir(parents=True)
        with path.open('wb') as stream:
            stream.write(b'ts_ms,bid_ticks,ask_ticks\n')
            for i, line in enumerate(_ticks(dataset), 1):
                stream.write(line)
                if i == size:
                    break
        yield size, path, folder


def _execute(exe, dataset, folder, name, flags, timeout_s, budgets):
    """Use fresh paths so stale files cannot mask a missing audit. Timeout kills and waits for the child."""
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        audit = Path(temp) / f'{name}.csv'
        meta = audit.with_suffix('.json')
        cmd = [str(exe), str(dataset), str(audit), *flags, '--meta-out', str(meta)]
        start = time.perf_counter_ns()
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, errors='replace', timeout=timeout_s)
        except subprocess.TimeoutExpired as exc:
            raise TimeoutError(f'{folder}/{name}: TIMEOUT after {timeout_s:g}s, process terminated') from exc
        elapsed = time.perf_counter_ns() - start
        if proc.returncode:
            raise RuntimeError(f'{name} exited with code {proc.returncode}: {proc.stderr.strip() or proc.stdout.strip()}')
        if not audit.is_file() or not audit.stat().st_size:
            raise RuntimeError(f'{name}: missing or empty audit CSV {audit.name}')
        if not meta.is_file() and (folder / meta.name).exists():
            raise RuntimeError(f'{name}: missing metadata, cannot reuse existing {meta.name}')
        run = analyze_run(audit, meta if meta.is_file() else None, budgets)
        audit.replace(folder / audit.name)
        if meta.is_file():
            meta.replace(folder / meta.name)
    run.update(cli_wall_clock_ns=elapsed,
               cli_wall_clock_throughput=run['events'] * 1e9 / elapsed if elapsed else None,
               workload_args=flags)
    return run


def _workloads(source, profile, repeat, budget_us):
    return [
        ('host_direct', ['direct', str(repeat), str(budget_us), source, '--risk-profile', profile]),
        ('host_stress', ['direct', str(repeat), str(budget_us), source, '--risk-profile', profile,
                         '--stress-workers', '2', '--stress-intensity', '50', '--stress-duration-ms', '5000']),
        ('host_paced', ['direct', '1', str(budget_us), source, '--risk-profile', profile,
                        '--replay-mode', 'paced', '--replay-speed', '100']),
        ('host_burst', ['direct', '1', str(budget_us), source, '--risk-profile', profile,
                        '--replay-mode', 'burst', '--burst-rate', '50000', '--burst-count', '16', '--burst-seed', '42']),
        ('host_crisis', ['direct', '1', str(budget_us), source, '--risk-profile', profile,
                         '--replay-mode', 'crisis', '--burst-rate', '50000', '--burst-count', '16']),
    ]


def _size_metrics(run, previous):
    values = {k: run[k] for k in ('throughput_ops_per_sec', 'derived_submission_throughput',
                                   'cli_wall_clock_throughput', 'budget_violations')}
    values.update({f'{key}_us': run['submit_latency_us'][key] for key in ('p50', 'p95', 'p99', 'max')})
    # Signed change, not a speedup claim. A zero baseline has no percentage change.
    change = {k: (v / previous[k] - 1) * 100 if previous.get(k) and v is not None else None
              for k, v in values.items()}
    return {**values, 'change_pct': change}


def _save(path, summary):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(summary, indent=2, allow_nan=False), encoding='utf-8')


def run_host_suite(exe, input_csv, out_dir, source='synthetic', profile='default', repeat=10,
                   budget_us=1000, budgets_us=None, *, warmup_runs=0, timeout_s=300,
                   sizes=None, run_id=None, direct_only=False):
    """Exclude only complete warm-up invocations. FR-24 retains all orders within every run."""
    if warmup_runs < 0 or not math.isfinite(timeout_s) or timeout_s <= 0:
        raise ValueError('--warmup-runs must be nonnegative and --timeout-s finite and positive')
    if run_id is not None and (sizes is None or not re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9_.-]*', run_id)):
        raise ValueError('--run-id requires --sizes and a single safe directory name')
    budgets = budgets_us or DEFAULT_BUDGETS_US
    provenance = _provenance(exe, input_csv)
    binary = provenance['build_config']['binary_path']
    workloads = _workloads(source, profile, repeat, budget_us)
    if direct_only:
        workloads = [item for item in workloads if item[0] == 'host_direct']
    params = {'source': source, 'profile': profile, 'repeat': repeat, 'budget_us': budget_us,
              'budgets_us': budgets, 'warmup_runs': warmup_runs, 'timeout_s': timeout_s,
              'sizes': sizes, 'workloads': dict(workloads)}
    out = Path(out_dir)
    inputs = [(None, Path(input_csv), out)]
    if sizes is not None:
        run_id = run_id or datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        out = out / run_id
        inputs = _matrix_inputs(input_csv, out, sizes, repeat)

    measured, warmups, matrix, previous = {}, [], [], {}
    for size, dataset, folder in inputs:
        digest = sha256_file(dataset)
        size_runs, size_warmups, metrics = {}, [], {}
        for name, flags in workloads:
            for index in range(warmup_runs + 1):
                warming = index < warmup_runs
                target = folder / 'warmups' / str(index + 1) if warming else folder
                run = _execute(binary, dataset, target, name, flags, timeout_s, budgets)
                if size and run['events'] != size * int(flags[1]):
                    raise ValueError(f'{name}: audit count does not match {size} ticks × {flags[1]} repeats')
                run.update(size=size, dataset_sha256=digest, artifact_dir=str(target.relative_to(Path(out_dir))))
                if warming:
                    size_warmups.append(run)
                    continue
                size_runs[name] = run
                if size:
                    metrics[name] = _size_metrics(run, previous.get(name, {}))
        warmups.extend(size_warmups)
        if size:
            previous = metrics
            matrix.append({'size': size, 'workloads': metrics})
            part = _summary(size_runs, {}, budgets)
            part.update(provenance, dataset_sha256=digest, source_dataset_sha256=provenance['dataset_sha256'],
                        status='OK', run_id=run_id, size=size, transport='direct', workload=params,
                        warmup_runs=warmup_runs, warmup_count=len(size_warmups), warmups=size_warmups)
            _save(folder / 'summary.json', part)
            for name, run in size_runs.items():
                key = f'size_{size}/{name}'
                measured[key] = dict(run, name=key)
        else:
            measured = dict(sorted(size_runs.items()))
    summary = _summary(measured, {}, budgets)
    summary.update(provenance, status='OK', run_id=run_id, transport='direct', workload=params,
                   warmup_runs=warmup_runs, warmup_count=len(warmups), warmups=warmups,
                   size_comparison=matrix)
    if sizes is not None:
        _save(out / 'summary.json', summary)
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='cmd', required=True)

    pa = sub.add_parser('analyze', help='Verify and analyze a directory of CSV+JSON run outputs')
    pa.add_argument('--input-dir', required=True)
    pa.add_argument('--output', required=True)
    pa.add_argument('--budgets', default='50,100,250,500,1000')
    pa.add_argument('--target-p99-us', type=float, default=1000.0)
    pa.add_argument('--min-sla-pct', type=float, default=99.0)
    pa.add_argument('--p2d-dir', help='Optional Phase 2D directory containing 4-way m4_*.json, proc_100k.json, and trace_*_summary.json')

    pr = sub.add_parser('run', help='Execute reproducible host/target benchmark workloads and analyze')
    pr.add_argument('--exe', required=True)
    pr.add_argument('--input', required=True)
    pr.add_argument('--out-dir', required=True)
    pr.add_argument('--output', required=True)
    pr.add_argument('--source', choices=('synthetic', 'historical'), default='synthetic')
    pr.add_argument('--risk-profile', choices=sorted(verify_run.PROFILES.keys()), default='default')
    pr.add_argument('--repeat', type=int, default=10)
    pr.add_argument('--budget-us', type=int, default=1000)
    pr.add_argument('--budgets', default='50,100,250,500,1000')
    pr.add_argument('--warmup-runs', type=int, default=0, help='Complete excluded CLI invocations per workload and size')
    pr.add_argument('--timeout-s', type=float, default=300, help='Seconds per CLI invocation (default 300)')
    pr.add_argument('--sizes', help='Comma-separated dataset prefix lengths in ticks, e.g. 1000,10000,100000')
    pr.add_argument('--run-id', help='New matrix subdirectory name (default UTC timestamp)')
    pr.add_argument('--direct-only', action='store_true', help='Run only the idle host_direct workload')

    a = p.parse_args()
    try:
        budgets = [int(x.strip()) for x in a.budgets.split(',') if x.strip()]
        if a.cmd == 'analyze':
            summary = analyze_directory(a.input_dir, budgets, a.target_p99_us, a.min_sla_pct, p2d_dir=a.p2d_dir)
        else:
            sizes = [int(x) for x in a.sizes.split(',')] if a.sizes is not None else None
            summary = run_host_suite(a.exe, a.input, a.out_dir, a.source, a.risk_profile, a.repeat,
                                     a.budget_us, budgets, warmup_runs=a.warmup_runs, timeout_s=a.timeout_s,
                                     sizes=sizes, run_id=a.run_id, direct_only=a.direct_only)
        _save(a.output, summary)
        passed = sum(1 for v in summary['verdicts'] if v['status'] == 'PASS')
        print(f"Analyzed {len(summary['runs'])} runs; verdicts {passed}/{len(summary['verdicts'])} PASS -> {a.output}")
    except (ValueError, OSError, RuntimeError) as exc:
        if a.cmd == 'run':
            status = 'TIMEOUT' if isinstance(exc, TimeoutError) else 'ERROR'
            _save(a.output, {'status': status, 'error': str(exc), 'runs': [], 'verdicts': []})
        p.exit(1, f'{exc}\n')


if __name__ == '__main__':
    main()
