"""Analyze decoded QNX traceprinter text output into a machine-readable JSON summary (FR-28)."""
import argparse
import json
import math
import re
import statistics
from collections import Counter
from pathlib import Path

HEADER_RE = re.compile(r'^\s*([A-Z0-9_]+)::\s*(.+?)\s*$')
EVENT_RE = re.compile(
    r'^\s*t:0x([0-9a-fA-F]+)\s+CPU:(\d+)\s+([A-Z0-9_]+)\s+:([A-Z0-9_]+)\s*(.*)$'
)
PID_RE = re.compile(r'pid:(\d+)')
TID_RE = re.compile(r'tid:(\d+)')
PRIO_RE = re.compile(r'priority:(\d+)')


def pct(vals, q):
    if not vals:
        return 0.0
    idx = max(0, math.ceil(len(vals) * q) - 1)
    return vals[min(idx, len(vals) - 1)]


def analyze_trace(path):
    header = {}
    class_counts = Counter()
    event_counts = Counter()
    cpu_counts = Counter()
    prio_counts = Counter()
    total_events = 0
    first_t = None
    last_t = None

    # Track identifiable per-CPU/thread SEND -> REPLY and READY -> RUNNING intervals
    pending_send_cpu = {}
    pending_ready = {}
    send_reply_cycles = []
    ready_run_cycles = []
    min_t = None
    max_t = None

    with open(path, encoding='utf-8', errors='ignore') as f:
        for line in f:
            hm = HEADER_RE.match(line)
            if hm and total_events == 0:
                header[hm.group(1)] = hm.group(2)
                continue
            em = EVENT_RE.match(line)
            if not em:
                continue
            total_events += 1
            t_cyc = int(em.group(1), 16)
            cpu = em.group(2)
            ev_class = em.group(3)
            ev_name = em.group(4)
            rest = em.group(5)

            if min_t is None or t_cyc < min_t:
                min_t = t_cyc
            if max_t is None or t_cyc > max_t:
                max_t = t_cyc

            class_counts[ev_class] += 1
            event_counts[f'{ev_class}:{ev_name}'] += 1
            cpu_counts[f'cpu{cpu}'] += 1

            pm = PRIO_RE.search(rest)
            if pm:
                prio_counts[pm.group(1)] += 1

            if ev_class == 'KER_CALL' and ev_name == 'MSG_SENDV':
                pending_send_cpu[cpu] = t_cyc
            elif ev_class == 'KER_EXIT' and ev_name == 'MSG_SENDV':
                start = pending_send_cpu.pop(cpu, None)
                if start is not None and t_cyc >= start:
                    send_reply_cycles.append(t_cyc - start)

            pidm = PID_RE.search(rest)
            tidm = TID_RE.search(rest)
            if pidm and tidm:
                key = (pidm.group(1), tidm.group(1))
                if ev_name == 'THREADY':
                    pending_ready[key] = t_cyc
                elif ev_name == 'THRUNNING':
                    start = pending_ready.pop(key, None)
                    if start is not None and t_cyc >= start:
                        ready_run_cycles.append(t_cyc - start)

    cps = int(header.get('TRACE_CYCLES_PER_SEC', '0') or '0')
    first_t, last_t = min_t, max_t

    def summarize_cycles(cyc_list):
        if not cyc_list or cps <= 0:
            return {'count': len(cyc_list), 'measured_us': False}
        us = sorted(c * 1e6 / cps for c in cyc_list)
        return {
            'count': len(us),
            'measured_us': True,
            'p50_us': round(pct(us, 0.50), 3),
            'p95_us': round(pct(us, 0.95), 3),
            'p99_us': round(pct(us, 0.99), 3),
            'max_us': round(us[-1], 3),
            'mean_us': round(statistics.fmean(us), 3),
        }

    span_s = ((last_t - first_t) / cps) if (cps > 0 and first_t is not None and last_t is not None and last_t >= first_t) else 0.0
    return {
        'schema_version': '1.0',
        'source_file': Path(path).name,
        'header': {
            'sysname': header.get('TRACE_SYSNAME', ''),
            'date': header.get('TRACE_DATE', ''),
            'cpu_num': int(header.get('TRACE_CPU_NUM', '0') or '0'),
            'cycles_per_sec': cps,
        },
        'total_parsed_events': total_events,
        'trace_span_s': round(span_s, 4),
        'cpu_event_distribution': dict(cpu_counts),
        'class_counts': dict(class_counts.most_common(12)),
        'top_events': dict(event_counts.most_common(15)),
        'observed_priorities': dict(prio_counts.most_common(12)),
        'ready_to_running_dispatch_delay': summarize_cycles(ready_run_cycles),
        'send_to_reply_ipc_interval': summarize_cycles(send_reply_cycles),
        'note': 'Observational QNX tracelogger summary under QEMU TCG; reports observed kernel events and paired timestamps without unsupported causal claims.',
    }


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('input', help='Decoded traceprinter text file')
    p.add_argument('output', help='Output JSON summary path')
    a = p.parse_args()
    summary = analyze_trace(a.input)
    Path(a.output).parent.mkdir(parents=True, exist_ok=True)
    Path(a.output).write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(
        f"Parsed {summary['total_parsed_events']:,} kernel events over {summary['trace_span_s']}s "
        f"(ready->run={summary['ready_to_running_dispatch_delay']['count']}, "
        f"send->reply={summary['send_to_reply_ipc_interval']['count']}) -> {a.output}"
    )
