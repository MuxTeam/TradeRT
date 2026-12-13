"""Independent audit verifier for TradeRT CSV outputs and Phase 2 metadata JSON (FR-32)."""
import argparse
import csv
import json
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
        rows = list(reader)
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
        if new_run != run:
            require(new_run == run + 1, 'run sequence')
            run, pos, ts, tick_idx, ks_active = new_run, 0, -1, 0, False

        if tick_idx == kill_at_tick:
            ks_active = True
        if tick_idx == recover_at_tick:
            ks_active = False

        require(int(r['order_id']) == i, 'order sequence')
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
        if meta is not None:
            verify_meta(meta, rows)
            print(f'Verified {n} events + metadata JSON')
        else:
            print(f'Verified {n} events')
        if a.compare:
            print(f'Equivalent workload and decisions: {compare(rows, load(a.compare), **params)} events')
    except (ValueError, OSError, TypeError, KeyError) as e:
        p.exit(1, f'{e}\n')
