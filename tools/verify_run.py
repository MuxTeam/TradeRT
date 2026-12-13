"""Verify replay audit invariants and optionally compare two equivalent workloads."""
import argparse
import csv
from pathlib import Path

FIELDS = 'platform,mode,source,run,order_id,ts_ms,side,qty,bid_ticks,ask_ticks,result,fill_ticks,position,latency_ns,budget_us,deadline_miss'.split(',')
DETERMINISTIC = [k for k in FIELDS if k not in {'platform','mode','latency_ns','deadline_miss'}]


def load(path):
    with open(path, newline='', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != FIELDS:
            raise ValueError('Unexpected CSV contract')
        rows = list(reader)
    if not rows:
        raise ValueError('Empty event audit')
    return rows


def verify(rows):
    if not rows:
        raise ValueError('Empty event audit')
    meta = {tuple(r[k] for k in ('platform','mode','source','budget_us')) for r in rows}
    if len(meta) != 1:
        raise ValueError('Mixed metadata')
    platform, mode, source, budget = next(iter(meta))
    if mode not in ('direct','native') or (mode == 'native' and platform != 'QNX') or source not in ('synthetic','historical') or not 1 <= int(budget) <= 10**9:
        raise ValueError('Invalid run metadata')
    run, pos, ts = 0, 0, -1
    for i,r in enumerate(rows,1):
        def require(ok, reason):
            if not ok:
                raise ValueError(f'Row {i}: {reason}')
        new_run = int(r['run'])
        if new_run != run:
            require(new_run == run + 1, 'run sequence')
            run, pos, ts = new_run, 0, -1
        require(int(r['order_id']) == i, 'order sequence')
        now = int(r['ts_ms']); require(now >= 0 and now >= ts, 'timestamp order'); ts = now
        bid, ask, qty = (int(r[k]) for k in ('bid_ticks','ask_ticks','qty'))
        require(0 < bid <= ask <= 10**9 and 0 < qty <= 10**6, 'invalid replay inputs')
        require(r['side'] in ('BUY','SELL'), 'side')
        sign = 1 if r['side']=='BUY' else -1
        price = ask if sign == 1 else bid
        candidate = pos + sign*qty
        expected = ('SPREAD' if ask-bid > 10 else 'QUANTITY' if qty > 10 else 'NOTIONAL' if qty*price > 2000000 else 'POSITION' if abs(candidate)>20 else 'FILLED')
        require(r['result']==expected, 'risk decision')
        if expected == 'FILLED': pos = candidate
        require(int(r['position']) == pos, 'position transition')
        require(int(r['fill_ticks']) == (price if expected=='FILLED' else 0), 'fill price')
        latency = int(r['latency_ns']); require(latency >= 0, 'negative latency')
        require(r['deadline_miss'] == str(int(latency > int(budget)*1000)), 'budget flag')
    return len(rows)


def compare(a,b):
    verify(a); verify(b)
    if len(a)!=len(b): raise ValueError('Different workload length')
    for i,(x,y) in enumerate(zip(a,b),1):
        if any(x[k]!=y[k] for k in DETERMINISTIC):
            raise ValueError(f'Different deterministic result at row {i}')
    return len(a)


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('input');p.add_argument('--compare');a=p.parse_args()
    try:
        rows=load(a.input);print(f'Verified {verify(rows)} events')
        if a.compare: print(f'Equivalent workload and decisions: {compare(rows,load(a.compare))} events')
    except (ValueError,OSError,TypeError,KeyError) as e: p.exit(1,f'{e}\n')
