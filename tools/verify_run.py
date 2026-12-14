"""Independent audit verifier for TradeRT CSV outputs and Phase 2 metadata JSON (FR-32)."""
import argparse
import csv
import hashlib
import json
import math
from collections import Counter
from pathlib import Path

FIELDS = (
    'platform,mode,source,run,order_id,ts_ms,side,qty,'
    'bid_ticks,ask_ticks,result,fill_ticks,position,latency_ns,budget_us,deadline_miss'
).split(',')
DETERMINISTIC = [k for k in FIELDS if k not in {'platform', 'mode', 'latency_ns', 'deadline_miss'}]

PROFILES = {
    'default': dict(max_order=10, max_position=20, max_spread=10, max_notional=2000000),
    'nasdaq': dict(max_order=10, max_position=20, max_spread=200, max_notional=13200000),
    'nasdaq-tight': dict(max_order=5, max_position=10, max_spread=160, max_notional=13170000),
    'nasdaq-stress': dict(max_order=10, max_position=20, max_spread=250, max_notional=26500000),
}

REQUIRED_META_KEYS = {
    'platform', 'mode', 'source', 'repeat', 'budget_us', 'replay_mode',
    'limits', 'scheduling', 'stress', 'kill_switch', 'summary',
    'submit_latency_ns', 'queue_delay_ns',
}


def load(path):
    with open(path, newline='', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != FIELDS:
            raise ValueError('Unexpected CSV contract')
        rows = []
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f'Line {reader.line_num}: unexpected CSV field count')
            rows.append(row)
    if not rows:
        raise ValueError('Empty event audit')
    return rows


def load_meta(path):
    try:
        data = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f'Invalid metadata JSON: {exc}') from exc
    if not isinstance(data, dict):
        raise ValueError('Metadata root must be a JSON object')
    missing = REQUIRED_META_KEYS - set(data.keys())
    if missing:
        raise ValueError(f'Missing metadata keys: {sorted(missing)}')
    return data


def verify(
    rows,
    max_order=10,
    max_position=20,
    max_spread=10,
    max_notional=2000000,
    kill_at_tick=-1,
    recover_at_tick=-1,
):
    if not rows:
        raise ValueError('Empty event audit')
    if max_order < 1 or max_position < 1 or max_spread < 0 or max_notional < 1:
        raise ValueError('Invalid risk limits')
    if recover_at_tick >= 0 and (kill_at_tick < 0 or recover_at_tick <= kill_at_tick):
        raise ValueError('Invalid kill_at_tick / recover_at_tick schedule')

    meta = {tuple(r[k] for k in ('platform', 'mode', 'source', 'budget_us')) for r in rows}
    if len(meta) != 1:
        raise ValueError('Mixed metadata')
    platform, mode, source, budget = next(iter(meta))
    if (
        mode not in ('direct', 'native')
        or (mode == 'native' and platform != 'QNX')
        or source not in ('synthetic', 'historical')
        or not 1 <= int(budget) <= 10**9
    ):
        raise ValueError('Invalid run metadata')

    run, pos, ts, tick_idx, ks_active = 0, 0, -1, 0, False
    for i, r in enumerate(rows, 1):
        def require(ok, reason):
            if not ok:
                raise ValueError(f'Row {i}: {reason}')

        new_run = int(r['run'])
        if i == 1 or new_run != run:
            require(new_run == run + 1, 'run sequence')
            run, pos, ts, tick_idx, ks_active = new_run, 0, -1, 0, False

        if tick_idx == kill_at_tick:
            ks_active = True
        if tick_idx == recover_at_tick:
            ks_active = False

        order_id = int(r['order_id'])
        if order_id != i:
            # Every previously accepted ID is in [1, i), so no extra ID set is needed.
            cause = 'duplicate' if 1 <= order_id < i else 'gap or invalid'
            raise ValueError(f'Row {i}: {cause} order_id: expected {i}, found {order_id}')
        now = int(r['ts_ms'])
        require(now >= 0 and now >= ts, 'timestamp order')
        ts = now
        bid, ask, qty = (int(r[k]) for k in ('bid_ticks', 'ask_ticks', 'qty'))
        require(0 < bid <= ask <= 10**9 and 0 < qty <= 10**6, 'invalid replay inputs')
        require(r['side'] in ('BUY', 'SELL'), 'side')
        sign = 1 if r['side'] == 'BUY' else -1
        price = ask if sign == 1 else bid
        candidate = pos + sign * qty

        if ks_active:
            expected = 'KILL_SWITCH'
        elif ask - bid > max_spread:
            expected = 'SPREAD'
        elif qty > max_order:
            expected = 'QUANTITY'
        elif qty * price > max_notional:
            expected = 'NOTIONAL'
        elif abs(candidate) > max_position:
            expected = 'POSITION'
        else:
            expected = 'FILLED'

        require(r['result'] == expected, f'risk decision (got {r["result"]}, expected {expected})')
        if expected == 'FILLED':
            pos = candidate
        require(int(r['position']) == pos, 'position transition')
        require(int(r['fill_ticks']) == (price if expected == 'FILLED' else 0), 'fill price')
        latency = int(r['latency_ns'])
        require(latency >= 0, 'negative latency')
        require(r['deadline_miss'] == str(int(latency > int(budget) * 1000)), 'budget flag')
        tick_idx += 1
    return len(rows)


def _check(field, expected, found):
    if isinstance(expected, float):
        matches = type(found) in (int, float) and math.isclose(expected, found, rel_tol=1e-12)
    else:
        matches = type(expected) is type(found) and expected == found
    if not matches:
        raise ValueError(f'{field}: expected {expected!r}, found {found!r}')


def verify_record_count(rows, ticks, repeat=None):
    """One order per tick in every replay, including the last one."""
    if (ticks is not None and ticks < 1) or (repeat is not None and repeat < 1):
        raise ValueError('Dataset ticks and repeat must be positive')
    runs = Counter(int(row['run']) for row in rows)
    if ticks is not None:
        _check('audit row count', ticks * (repeat if repeat is not None else len(runs)), len(rows))
        for number, count in runs.items():
            _check(f'run {number} row count', ticks, count)
    if repeat is not None:
        _check('repeat count', repeat, len(runs))


def _sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(65536), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _select_run(summary, audit_path, run_name):
    if 'runs' not in summary:
        return summary
    if run_name:
        matches = [r for r in summary['runs'] if r['name'] == run_name]
    else:
        path = Path(audit_path)
        matches = [r for r in summary['runs'] if r.get('csv_file') == path.name]
        if len(matches) > 1:
            matches = [r for r in matches if r['name'] == f'{path.parent.name}/{path.stem}']
    if len(matches) != 1:
        raise ValueError('Expected one matching benchmark run, specify --run-name')
    return matches[0]


def verify_summary(rows, run):
    """Recompute metrics from the audit, independently of the benchmark producer."""
    n = len(rows)
    if not n:
        raise ValueError('Empty event audit')
    counts = Counter(row['result'] for row in rows)
    filled = counts['FILLED']
    rejected = n - filled
    if 'events' in run or 'processed' not in run:
        _check('events (processed)', n, run.get('events'))
    if 'processed' in run:
        _check('processed', n, run['processed'])
    for key, value in (('filled', filled), ('rejected', rejected),
                       ('fill_rate', filled / n), ('rejection_rate', rejected / n)):
        _check(key, value, run.get(key))
    reasons = run.get('reasons', {})
    for reason in sorted(set(counts) | set(reasons)):
        _check(f'reasons.{reason}', counts[reason], reasons.get(reason))
    breakdown = run.get('rejection_reasons', {})
    for reason in sorted((set(counts) - {'FILLED'}) | set(breakdown)):
        item = breakdown.get(reason, {})
        _check(f'rejection_reasons.{reason}.count', counts[reason] if reason != 'FILLED' else 0,
               item.get('count'))
        if rejected:
            _check(f'rejection_reasons.{reason}.share', counts[reason] / rejected, item.get('share'))

    budget = int(rows[0]['budget_us'])
    _check('budget_us', budget, run.get('budget_us'))
    ns = sorted(int(row['latency_ns']) for row in rows)
    _check('budget_violations', sum(t > budget * 1000 for t in ns), run.get('budget_violations'))
    for key, sla in run.get('sla_budgets', {}).items():
        misses = sum(t > int(key) * 1000 for t in ns)
        _check(f'sla_budgets.{key}.misses', misses, sla.get('misses'))

    # Integer ceil(n * percentile / 100) gives the one-based nearest rank.
    metrics = {f'p{p}': ns[(n * p + 99) // 100 - 1] for p in (50, 95, 99)}
    total = sum(ns)
    metrics.update(max=ns[-1], mean=total / n)
    us = run.get('submit_latency_us', {})
    for key, value in metrics.items():
        expected = math.fsum(t / 1000 for t in ns) / n if key == 'mean' else value / 1000
        _check(f'submit_latency_us.{key}', round(expected, 3), us.get(key))
    if 'engine_submission_latency' in run:
        engine = run['engine_submission_latency']
        for key, value in dict(metrics, total=total, method='nearest-rank', unit='ns').items():
            _check(f'engine_submission_latency.{key}', value, engine.get(key))
    return True


def verify_benchmark(rows, audit_path, summary, run_name=None, dataset=None, ticks=None, repeat=None):
    """Check one measured run. Matrix root hashes identify the original dataset."""
    run = _select_run(summary, audit_path, run_name)
    if 'method' in summary:
        _check('method', 'nearest-rank', summary['method'])
    workload = summary.get('workload', {})
    for value in (run.get('size'), summary.get('size'), run.get('dataset_ticks'),
                  summary.get('dataset_ticks'), workload.get('dataset_ticks')):
        if value is not None:
            if ticks is not None:
                _check('dataset_ticks', ticks, value)
            ticks = value
    flags = run.get('workload_args')
    # Paced/burst/crisis invocations can override the suite's repeat count.
    declared = int(flags[1]) if flags else run.get('repeat', summary.get('repeat', workload.get('repeat')))
    if declared is not None:
        if repeat is not None:
            _check('repeat', repeat, declared)
        repeat = declared
    if dataset is not None:
        digest = _sha256(dataset)
        if 'dataset_sha256' in summary:
            _check('dataset_sha256', digest, summary['dataset_sha256'])
        # A matrix uses a prefix of the source CSV for each size.
        prefix = hashlib.sha256(b'ts_ms,bid_ticks,ask_ticks\n')
        count = 0
        with Path(dataset).open('rb') as stream:
            if stream.readline().rstrip(b'\r\n') != b'ts_ms,bid_ticks,ask_ticks':
                raise ValueError('Invalid dataset CSV header')
            for line in stream:
                if line.rstrip(b'\r\n'):
                    count += 1
                    if ticks is None or count <= ticks:
                        prefix.update(line)
        if ticks is None:
            ticks = count
        if run.get('size') is None:
            _check('dataset ticks', ticks, count)
        elif count < ticks:
            raise ValueError(f'dataset ticks: expected at least {ticks}, found {count}')
        if 'dataset_sha256' in run:
            actual = prefix.hexdigest() if run.get('size') else digest
            _check('run.dataset_sha256', actual, run['dataset_sha256'])
    verify_record_count(rows, ticks, repeat)
    verify_summary(rows, run)
    if summary.get('size_comparison'):
        size = run['size']
        name = run['name'].rsplit('/', 1)[-1]
        matches = [entry for entry in summary['size_comparison'] if entry['size'] == size]
        _check(f'size_comparison.{size} entries', 1, len(matches))
        metrics = matches[0]['workloads'].get(name, {})
        for key in ('p50', 'p95', 'p99', 'max'):
            _check(f'size_comparison.{size}.{name}.{key}_us',
                   run['submit_latency_us'][key], metrics.get(f'{key}_us'))
        _check(f'size_comparison.{size}.{name}.budget_violations',
               run['budget_violations'], metrics.get('budget_violations'))
    if 'csv_sha256' in run:
        _check('csv_sha256', _sha256(audit_path), run['csv_sha256'])
    return True


def verify_meta(meta, rows):
    if not isinstance(meta, dict):
        raise ValueError('Metadata must be a dict')
    missing = REQUIRED_META_KEYS - set(meta.keys())
    if missing:
        raise ValueError(f'Missing metadata keys: {sorted(missing)}')
    if not rows:
        raise ValueError('Empty rows for metadata verification')

    first = rows[0]
    if meta['platform'] != first['platform']:
        raise ValueError('Metadata platform mismatch')
    if meta['mode'] != first['mode']:
        raise ValueError('Metadata mode mismatch')
    if meta['source'] != first['source']:
        raise ValueError('Metadata source mismatch')
    if int(meta['budget_us']) != int(first['budget_us']):
        raise ValueError('Metadata budget_us mismatch')
    if meta['replay_mode'] not in ('fast', 'paced', 'burst', 'crisis'):
        raise ValueError('Invalid metadata replay_mode')

    summary = meta['summary']
    if int(summary['events']) != len(rows):
        raise ValueError('Metadata event count mismatch')
    counts = Counter(r['result'] for r in rows)
    if int(summary['filled']) != counts['FILLED']:
        raise ValueError('Metadata filled count mismatch')
    if int(summary['rejected']) != len(rows) - counts['FILLED']:
        raise ValueError('Metadata rejected count mismatch')
    misses = sum(int(r['deadline_miss']) for r in rows)
    if int(summary['budget_misses']) != misses:
        raise ValueError('Metadata budget_misses mismatch')

    meta_reasons = summary.get('reasons', {})
    for key in ('FILLED', 'INVALID', 'SPREAD', 'QUANTITY', 'NOTIONAL', 'POSITION', 'KILL_SWITCH'):
        if int(meta_reasons.get(key, -1)) != counts.get(key, 0):
            raise ValueError(f'Metadata reason count mismatch for {key}')

    qd = meta['queue_delay_ns']
    expected_measured = meta['replay_mode'] != 'fast'
    if bool(qd.get('measured')) != expected_measured:
        raise ValueError('Metadata queue_delay_ns.measured inconsistent with replay_mode')

    sched = meta['scheduling']
    if sched.get('applied') and meta['platform'] != 'QNX':
        raise ValueError('Non-QNX metadata cannot claim QNX scheduling applied')

    return True


def compare(
    a,
    b,
    max_order=10,
    max_position=20,
    max_spread=10,
    max_notional=2000000,
    kill_at_tick=-1,
    recover_at_tick=-1,
):
    verify(a, max_order, max_position, max_spread, max_notional, kill_at_tick, recover_at_tick)
    verify(b, max_order, max_position, max_spread, max_notional, kill_at_tick, recover_at_tick)
    if len(a) != len(b):
        raise ValueError('Different workload length')
    for i, (x, y) in enumerate(zip(a, b), 1):
        if any(x[k] != y[k] for k in DETERMINISTIC):
            raise ValueError(f'Different deterministic result at row {i}')
    return len(a)


def resolve_params(args, meta=None):
    params = dict(PROFILES[args.risk_profile])
    if meta is not None and args.risk_profile == 'default' and all(
        v is None for v in (args.max_order, args.max_position, args.max_spread, args.max_notional)
    ):
        lim = meta.get('limits', {})
        for k in ('max_order', 'max_position', 'max_spread', 'max_notional'):
            if k in lim:
                params[k] = int(lim[k])
    if args.max_order is not None:
        params['max_order'] = args.max_order
    if args.max_position is not None:
        params['max_position'] = args.max_position
    if args.max_spread is not None:
        params['max_spread'] = args.max_spread
    if args.max_notional is not None:
        params['max_notional'] = args.max_notional

    kill_at = args.kill_at_tick
    recover_at = args.recover_at_tick
    if meta is not None and kill_at is None and recover_at is None:
        ks = meta.get('kill_switch', {})
        kill_at = int(ks.get('kill_at_tick', -1))
        recover_at = int(ks.get('recover_at_tick', -1))
    params['kill_at_tick'] = -1 if kill_at is None else kill_at
    params['recover_at_tick'] = -1 if recover_at is None else recover_at
    return params


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('input')
    p.add_argument('--compare')
    p.add_argument('--meta', help='Optional --meta-out JSON sidecar to verify against CSV')
    p.add_argument('--summary', help='Benchmark summary JSON (matrix, per-size or single run)')
    p.add_argument('--run-name', help='Measured run name in --summary, e.g. size_1000/host_direct')
    p.add_argument('--dataset', help='Source tick CSV for --summary SHA-256 verification')
    p.add_argument('--dataset-ticks', type=int, help='Expected ticks per replay')
    p.add_argument('--repeat', type=int, help='Expected number of replays')
    p.add_argument('--risk-profile', choices=sorted(PROFILES.keys()), default='default')
    p.add_argument('--max-order', type=int)
    p.add_argument('--max-position', type=int)
    p.add_argument('--max-spread', type=int)
    p.add_argument('--max-notional', type=int)
    p.add_argument('--kill-at-tick', type=int)
    p.add_argument('--recover-at-tick', type=int)
    a = p.parse_args()
    try:
        rows = load(a.input)
        meta = load_meta(a.meta) if a.meta else None
        params = resolve_params(a, meta)
        n = verify(rows, **params)
        repeat = a.repeat
        if meta is not None and (a.summary or a.dataset_ticks is not None or repeat is not None):
            if repeat is not None:
                _check('metadata repeat', repeat, int(meta['repeat']))
            repeat = int(meta['repeat'])
        if a.summary:
            summary = json.loads(Path(a.summary).read_text(encoding='utf-8'))
            if not isinstance(summary, dict):
                raise ValueError('Benchmark summary must be a JSON object')
            verify_benchmark(rows, a.input, summary, a.run_name, a.dataset, a.dataset_ticks, repeat)
        elif a.run_name or a.dataset:
            raise ValueError('--run-name and --dataset require --summary')
        elif a.dataset_ticks is not None or repeat is not None:
            verify_record_count(rows, a.dataset_ticks, repeat)
        if meta is not None:
            verify_meta(meta, rows)
            print(f'Verified {n} events + metadata JSON')
        else:
            print(f'Verified {n} events')
        if a.summary:
            print(f'Verified benchmark summary: {a.summary}')
        if a.compare:
            print(f'Equivalent workload and decisions: {compare(rows, load(a.compare), **params)} events')
    except (ValueError, OSError, TypeError, KeyError, IndexError, AttributeError, csv.Error) as e:
        p.exit(1, f'{e}\n')
