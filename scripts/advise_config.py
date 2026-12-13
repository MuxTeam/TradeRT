"""FR-39: Transparent rule-based QNX/TradeRT configuration advisor (pure Python stdlib, zero AI)."""
import argparse
import json
from pathlib import Path


def advise(summary, max_p99_us=500.0, max_miss_pct=1.0, min_throughput=10000.0, require_isolation=False):
    if not isinstance(summary, dict) or not summary.get('runs'):
        return {
            'status': 'INSUFFICIENT_EVIDENCE',
            'recommended': None,
            'explanation': 'Input summary contains no verified benchmark runs.',
            'candidates_evaluated': 0,
            'disclosure': 'QEMU-derived recommendations do not generalize to physical hardware.',
        }

    candidates = []
    # Prefer 4-way repeated scheduling matrix entries when available
    adv = summary.get('advanced_qnx', {})
    for row in adv.get('sched_4way', []):
        p99 = float(row['p99_us']['mean'])
        p99_sd = float(row['p99_us']['sd'])
        misses_pct = 100.0 * float(row['misses']['mean']) / 100000.0
        tp = float(row['throughput']['mean'])
        candidates.append({
            'name': row['label'],
            'mode': 'native (thread IPC)',
            'isolated_process': False,
            'verified': True,
            'reps': row['reps'],
            'p99_us': p99,
            'p99_sd_us': p99_sd,
            'miss_pct': round(misses_pct, 4),
            'throughput_ops_per_sec': tp,
        })

    if adv.get('process_isolation'):
        pi = adv['process_isolation']
        miss_pct = 100.0 * pi['budget_misses'] / max(1, pi['events'])
        candidates.append({
            'name': 'FR-29 Separate Process (tradert_riskd + native-proc)',
            'mode': 'native-proc (process isolated)',
            'isolated_process': True,
            'verified': bool(pi.get('fail_closed_verified')),
            'reps': 1,
            'p99_us': float(pi['p99_us']),
            'p99_sd_us': 0.0,
            'miss_pct': round(miss_pct, 4),
            'throughput_ops_per_sec': float(pi['throughput_ops_per_sec']),
        })

    # Fallback to baseline verified runs if advanced_qnx absent
    if not candidates:
        for r in summary['runs']:
            if not r.get('verified'):
                continue
            n = max(1, int(r['events']))
            misses = int(r['sla_budgets'].get('1000', {}).get('misses', 0))
            candidates.append({
                'name': r['name'],
                'mode': r['mode'],
                'isolated_process': False,
                'verified': True,
                'reps': 1,
                'p99_us': float(r['submit_latency_us']['p99']),
                'p99_sd_us': 0.0,
                'miss_pct': round(100.0 * misses / n, 4),
                'throughput_ops_per_sec': float(r.get('throughput_ops_per_sec') or 0.0),
            })

    if not candidates:
        return {
            'status': 'INSUFFICIENT_EVIDENCE',
            'recommended': None,
            'explanation': 'No verified candidates found.',
            'candidates_evaluated': 0,
            'disclosure': 'QEMU-derived recommendations do not generalize to physical hardware.',
        }

    passing = []
    rejected = []
    for c in candidates:
        reasons = []
        if not c['verified']:
            reasons.append('failed independent verification')
        if require_isolation and not c['isolated_process']:
            reasons.append('does not provide separate-process fault isolation')
        if c['p99_us'] > max_p99_us:
            reasons.append(f"p99 {c['p99_us']:.2f} us > limit {max_p99_us:.2f} us")
        if c['miss_pct'] > max_miss_pct:
            reasons.append(f"miss rate {c['miss_pct']:.3f}% > limit {max_miss_pct:.3f}%")
        if c['throughput_ops_per_sec'] < min_throughput:
            reasons.append(f"throughput {c['throughput_ops_per_sec']:.0f} < min {min_throughput:.0f} ops/s")
        if reasons:
            rejected.append({'name': c['name'], 'reasons': reasons})
        else:
            passing.append(c)

    if not passing:
        return {
            'status': 'NO_SUITABLE_CONFIGURATION',
            'recommended': None,
            'constraints': {
                'max_p99_us': max_p99_us, 'max_miss_pct': max_miss_pct,
                'min_throughput': min_throughput, 'require_isolation': require_isolation,
            },
            'rejected': rejected,
            'explanation': 'No evaluated configuration satisfies all user constraints.',
            'disclosure': 'QEMU-derived recommendations do not generalize to physical hardware.',
        }

    # Rank passing candidates deterministically: lowest p99 + 0.5*p99_sd, then lowest miss_pct, then highest throughput
    passing.sort(key=lambda c: (c['p99_us'] + 0.5 * c['p99_sd_us'], c['miss_pct'], -c['throughput_ops_per_sec']))
    best = passing[0]
    return {
        'status': 'RECOMMENDED',
        'recommended': best,
        'alternatives': passing[1:],
        'rejected': rejected,
        'constraints': {
            'max_p99_us': max_p99_us, 'max_miss_pct': max_miss_pct,
            'min_throughput': min_throughput, 'require_isolation': require_isolation,
        },
        'explanation': (
            f"Selected '{best['name']}' because it passed verification, satisfied all constraints "
            f"(p99={best['p99_us']:.2f} us, sd={best['p99_sd_us']:.2f} us, miss={best['miss_pct']:.4f}%, "
            f"throughput={best['throughput_ops_per_sec']:.0f} ops/s), and achieved the lowest tail-latency+variability score."
        ),
        'disclosure': 'Rule-based evaluation on supplied evidence only. QEMU-derived recommendations do not generalize to physical hardware.',
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('summary_json', help='Verified benchmark.py JSON summary')
    p.add_argument('--output', help='Optional output JSON path')
    p.add_argument('--max-p99-us', type=float, default=500.0)
    p.add_argument('--max-miss-pct', type=float, default=1.0)
    p.add_argument('--min-throughput', type=float, default=10000.0)
    p.add_argument('--require-isolation', action='store_true')
    a = p.parse_args()
    data = json.loads(Path(a.summary_json).read_text(encoding='utf-8'))
    rec = advise(data, a.max_p99_us, a.max_miss_pct, a.min_throughput, a.require_isolation)
    text = json.dumps(rec, indent=2)
    if a.output:
        Path(a.output).parent.mkdir(parents=True, exist_ok=True)
        Path(a.output).write_text(text, encoding='utf-8')
    print(f"Advisor status={rec['status']}: {rec['explanation']}")


if __name__ == '__main__':
    main()
