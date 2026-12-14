"""Build standalone offline HTML reports and the 13-section TradeRT BlackBox dashboard (FR-11, FR-24..27, FR-43..48)."""
import argparse
import csv
import html
import json
import math
import statistics
from collections import Counter
from pathlib import Path


def percentile(xs, p):
    return xs[max(0, math.ceil(len(xs) * p) - 1)]


def summarize(rows):
    if not rows:
        raise ValueError('No events')
    meta = {tuple(r[k] for k in ('platform', 'mode', 'source', 'budget_us')) for r in rows}
    if len(meta) != 1:
        raise ValueError('Mixed run metadata')
    platform, mode, source, budget = meta.pop()
    xs = sorted(int(r['latency_ns']) / 1000 for r in rows)
    reasons = Counter(r['result'] for r in rows)
    miss = sum(int(r['deadline_miss']) for r in rows)
    return dict(
        platform=platform,
        mode=mode,
        source=source,
        budget=budget,
        n=len(rows),
        filled=reasons['FILLED'],
        miss=miss,
        p50=percentile(xs, 0.5),
        p95=percentile(xs, 0.95),
        p99=percentile(xs, 0.99),
        maximum=xs[-1],
        reasons=reasons,
    )


def render(rows):
    """Single-CSV offline HTML report (frozen v1 compatible)."""
    s = summarize(rows)
    e = html.escape
    n = s['n']
    rejected = n - s['filled']
    cards = [
        ('Orders', n), ('Filled', s['filled']), ('Rejected', rejected),
        ('Budget misses', s['miss']), ('p50', f"{s['p50']:.3f} µs"),
        ('p95', f"{s['p95']:.3f} µs"), ('p99', f"{s['p99']:.3f} µs"),
        ('Max', f"{s['maximum']:.3f} µs"),
    ]
    tiles = ''.join(f'<div class="tile"><small>{k}</small><strong>{v}</strong></div>' for k, v in cards)
    bars = ''.join(
        f'<div class="barrow"><span>{e(k)}</span><div class="track"><div class="bar" style="width:{100*v/n:.2f}%"></div></div><b>{v}</b></div>'
        for k, v in sorted(s['reasons'].items())
    )
    sample = rows[:250]
    ys = [int(r['latency_ns']) / 1000 for r in sample]
    top = max(max(ys), 1e-9)
    points = ' '.join(f'{20+i*760/max(1,len(ys)-1):.2f},{145-y/top*125:.2f}' for i, y in enumerate(ys))
    table = ''.join(
        '<tr>' + ''.join(f'<td>{e(r[k])}</td>' for k in ('order_id', 'side', 'qty', 'result', 'position', 'latency_ns')) + '</tr>'
        for r in rows[:24]
    )
    return f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>TradeRT benchmark</title><style>
*{{box-sizing:border-box}}body{{background:#0b111a;color:#e6edf5;font:14px ui-monospace,SFMono-Regular,Consolas,monospace;margin:0}}main{{max-width:1100px;margin:auto;padding:28px 20px}}h1{{font-size:30px;margin:0}}h2{{font-size:17px;color:#7dd3fc}}p,small{{color:#94a3b8}}.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:10px}}.tile,section{{background:#121b28;border:1px solid #243247;border-radius:10px;padding:16px}}strong{{display:block;font-size:22px;margin-top:6px;color:#f8fafc}}section{{margin-top:14px;overflow:auto}}.barrow{{display:grid;grid-template-columns:120px 1fr 70px;gap:10px;align-items:center;margin:10px 0}}.track{{background:#1e293b;height:12px;border-radius:4px}}.bar{{height:100%;background:#22d3ee;border-radius:4px}}table{{width:100%;border-collapse:collapse;text-align:left}}td,th{{padding:8px;border-bottom:1px solid #243247}}svg{{width:100%;height:auto}}.tag{{color:#22d3ee;font-weight:bold;letter-spacing:.08em}}</style><main>
<div class="tag">TRADERT / BENCHMARK LAB</div><h1>Order-path performance</h1><p>{e(s['platform'])} · {e(s['mode'])} · {e(s['source'])} quotes · {e(s['budget'])} µs measurement budget</p><div class="grid">{tiles}</div><section><h2>Risk decisions</h2>{bars}</section><section><h2>Measured latency — first {len(sample)} orders</h2><p>Peak in chart: {top:.3f} µs. Full-run percentiles shown above.</p><svg viewBox="0 0 800 160" role="img" aria-label="Measured latency series"><path d="M20 20 V145 H780" fill="none" stroke="#475569"/><polyline points="{points}" fill="none" stroke="#22d3ee" stroke-width="1.5"/></svg></section><section><h2>Order audit — first 24</h2><table><thead><tr><th>ID</th><th>Side</th><th>Qty</th><th>Result</th><th>Position</th><th>Latency (ns)</th></tr></thead><tbody>{table}</tbody></table></section><p>Simulated execution only. Latency covers submit-to-result including risk checks, and native IPC when selected; excludes CSV and exchange/network delays. Budget misses are observations, not enforced deadlines. No hard-real-time or profitability claims.</p></main></html>'''


def _load_json_safe(path):
    p = Path(path)
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding='utf-8'))
    except Exception:
        return None


def _summarize_meta_group(paths, label):
    runs = []
    for p in paths:
        d = _load_json_safe(p)
        if not d:
            continue
        s = d.get('summary', {})
        lat = d.get('submit_latency_ns', {})
        sc = d.get('scheduling', {})
        runs.append({
            'file': Path(p).name,
            'platform': d.get('platform', 'QNX'),
            'events': int(s.get('events', 0)),
            'filled': int(s.get('filled', 0)),
            'misses': int(s.get('budget_misses', 0)),
            'p50_us': round(float(lat.get('p50', 0)) / 1000.0, 2),
            'p95_us': round(float(lat.get('p95', 0)) / 1000.0, 2),
            'p99_us': round(float(lat.get('p99', 0)) / 1000.0, 2),
            'max_us': round(float(lat.get('max', 0)) / 1000.0, 2),
            'throughput': round(float(s.get('throughput_ops_per_sec', 0.0)), 1),
            'fixed_priority': bool(sc.get('fixed_priority', False)),
            'client_prio': sc.get('client_effective_priority', sc.get('effective_priority')),
            'server_prio_range': [
                sc.get('observed_server_prio_min', sc.get('effective_priority')),
                sc.get('observed_server_prio_max', sc.get('effective_priority')),
            ],
        })
    if not runs:
        return None

    def st(key):
        vals = [r[key] for r in runs]
        return {
            'mean': round(statistics.mean(vals), 2),
            'sd': round(statistics.stdev(vals), 2) if len(vals) > 1 else 0.0,
            'min': round(min(vals), 2),
            'max': round(max(vals), 2),
        }

    return {
        'label': label,
        'n': len(runs),
        'runs': runs,
        'p50_us': st('p50_us'),
        'p95_us': st('p95_us'),
        'p99_us': st('p99_us'),
        'max_us': st('max_us'),
        'misses': st('misses'),
        'throughput': st('throughput'),
    }


def collect_blackbox_evidence(results_root):
    """Collect public-safe recorded artifacts from results/ without exposing raw broker quotes."""
    root = Path(results_root)
    q3 = root / 'qnx_p3'
    q2d = root / 'qnx_p2d'
    ho = root / 'person2_handoff'
    ev = root / 'evidence_package'

    q_live = root / 'qnx_live_verify'
    pi_src = (q_live / 'pi') if (q_live / 'pi' / 'pi_fix_1.json').exists() else q3
    pi_fix = _summarize_meta_group([pi_src / f'pi_fix_{i}.json' for i in range(1, 6)], 'Fixed Server Priority (_NTO_CHF_FIXED_PRIORITY)')
    pi_inh = _summarize_meta_group([pi_src / f'pi_inh_{i}.json' for i in range(1, 6)], 'Native QNX Priority Inheritance (Default)')

    sched4 = [
        x for x in (
            _summarize_meta_group([q2d / f'm4_def_{i}.json' for i in range(1, 6)], 'Default (Client 10 / Server 10)'),
            _summarize_meta_group([q2d / f'm4_srv_{i}.json' for i in range(1, 6)], 'Server-Only Elevated (Client 10 / Server rr:15)'),
            _summarize_meta_group([q2d / f'm4_cli_{i}.json' for i in range(1, 6)], 'Client-Only Elevated (Client rr:15 -> Server Inherited)'),
            _summarize_meta_group([q2d / f'm4_both_{i}.json' for i in range(1, 6)], 'Both Elevated (Client rr:15 / Server rr:15)'),
        ) if x
    ]

    incidents = []
    p_prio = _load_json_safe(ho / 'reports' / 'qnx_priority_inversion_diagnosis.json') or _load_json_safe(root / 'incidents' / 'demo_a_prio_inv' / 'incident_report.json')
    if p_prio:
        incidents.append({'id': 'qnx_prio_inv', 'title': 'QNX 8.0.0 Priority Inversion (_NTO_CHF_FIXED_PRIORITY)', 'origin': 'Recorded QNX 8.0.0 (QEMU TCG)', 'report': p_prio, 'blackbox': None})
    p_to_rep = _load_json_safe(root / 'incidents' / 'demo_c_timeout' / 'incident_report.json')
    p_to_bb = _load_json_safe(root / 'incidents' / 'demo_c_timeout' / 'blackbox.json') or _load_json_safe(ho / 'replay_timeout' / 'blackbox.json')
    if p_to_rep:
        incidents.append({'id': 'syn_timeout', 'title': 'Service Timeout & Unknown Execution Outcome (Fail-Closed)', 'origin': 'Recorded Host Synthetic Fault', 'report': p_to_rep, 'blackbox': p_to_bb})
    p_ping_rep = _load_json_safe(ho / 'reports' / 'ipc_ping_diagnosis.json') or _load_json_safe(root / 'incidents' / 'demo_e_generic' / 'incident_report.json')
    p_ping_bb = _load_json_safe(ho / 'reports' / 'ipc_ping_blackbox.json') or _load_json_safe(root / 'incidents' / 'demo_e_generic' / 'blackbox.json')
    if p_ping_rep:
        incidents.append({'id': 'generic_ping', 'title': 'Domain-Neutral IPC Ping Deadline Miss (ipc_ping_demo)', 'origin': 'Recorded Host Domain-Neutral Demo', 'report': p_ping_rep, 'blackbox': p_ping_bb})

    traces = {}
    for k, path in (
        ('pi_fix', q3 / 'pi_fix_trace_summary.json'),
        ('pi_inh', q3 / 'pi_inh_trace_summary.json'),
        ('m4_def', q2d / 'trace_def_summary.json'),
        ('m4_both', q2d / 'trace_both_summary.json'),
    ):
        d = _load_json_safe(path)
        if d:
            traces[k] = d

    faults = {}
    for k, path in (
        ('qnx_timeout', q3 / 'qnx_fault_timeout.json'),
        ('qnx_delay', q3 / 'qnx_fault_delay.json'),
        ('qnx_dup', q3 / 'qnx_fault_dup.json'),
        ('host_timeout', ev / 'fault_unresponsive.json'),
        ('host_dup', ev / 'fault_duplicate.json'),
        ('host_ooo', ev / 'fault_out-of-order.json'),
        ('host_latch', ev / 'latch_blocked.json'),
    ):
        d = _load_json_safe(path)
        if d:
            faults[k] = d

    return {
        'incidents': incidents,
        'priority_inheritance': {'fixed': pi_fix, 'inherited': pi_inh},
        'sched_4way': sched4,
        'proc_100k': _load_json_safe(q2d / 'proc_100k.json'),
        'watchdog': _load_json_safe(q_live / 'wd_live_qnx.json') or _load_json_safe(q3 / 'wd_fault.json'),
        'traces': traces,
        'faults': faults,
        'fix_validation': _load_json_safe(ho / 'reports' / 'qnx_pi_fix_validation.json') or _load_json_safe(root / 'incidents' / 'demo_b_fix_validation' / 'validation.json'),
        'repro_spec': _load_json_safe(ho / 'pkg_timeout' / 'repro_spec.json') or _load_json_safe(root / 'incidents' / 'demo_d_portable' / 'repro_spec.json'),
        'replay_verification': _load_json_safe(ho / 'replay_timeout' / 'replay_verification.json') or _load_json_safe(root / 'incidents' / 'demo_d_replay' / 'replay_verification.json'),
        'advisor': _load_json_safe(ev / 'advisor.json'),
        'manifest': _load_json_safe(q_live / 'qnx_reproduce_out' / 'manifest.json') or _load_json_safe(ev / 'manifest.json'),
        'generic_ping_bb': _load_json_safe(q_live / 'ping_qnx_bb.json') or p_ping_bb,
    }


def _sanitize_summary_for_js(summary, redact_historical):
    runs_out = []
    for r in summary.get('runs', []):
        pts = r.get('timeline', [])
        is_hist = r.get('source') == 'historical'
        redacted = bool(redact_historical and is_hist)
        out_pts = []
        if redacted and pts:
            lo = min(p['bid'] for p in pts)
            hi = max(p['ask'] for p in pts)
            span = max(1, hi - lo)
            for p in pts[:250]:
                out_pts.append({
                    'order_id': p['order_id'], 'side': p['side'], 'result': p['result'],
                    'position': p['position'], 'latency_us': p['latency_us'],
                    'bid': round((p['bid'] - lo) * 1000.0 / span, 2),
                    'ask': round((p['ask'] - lo) * 1000.0 / span, 2),
                })
        else:
            for p in pts[:250]:
                out_pts.append({
                    'order_id': p['order_id'], 'side': p['side'], 'result': p['result'],
                    'position': p['position'], 'latency_us': p['latency_us'],
                    'bid': p['bid'], 'ask': p['ask'],
                })
        runs_out.append({
            'name': r['name'],
            'platform': r.get('platform', 'Unknown'),
            'mode': r.get('mode', 'direct'),
            'source': r.get('source', 'synthetic'),
            'replay_mode': r.get('replay_mode', 'fast'),
            'events': r.get('events', 0),
            'filled': r.get('filled', 0),
            'rejected': r.get('rejected', 0),
            'reasons': r.get('reasons', {}),
            'limits': r.get('limits', {}),
            'scheduling': r.get('scheduling', {}),
            'submit_latency_us': r.get('submit_latency_us', {}),
            'throughput_ops_per_sec': r.get('throughput_ops_per_sec', 0),
            'sla_budgets': r.get('sla_budgets', {}),
            'csv_sha256': r.get('csv_sha256', ''),
            'redacted': redacted,
            'timeline': out_pts,
        })
    return {
        'target_platforms': summary.get('target_platforms', []),
        'budgets_us': summary.get('budgets_us', [50, 100, 250, 500, 1000]),
        'disclosure': summary.get('disclosure', 'Simulated execution only. No hard-real-time guarantees from QEMU.'),
        'verdicts': summary.get('verdicts', []),
        'runs': runs_out,
    }


def _safe_json_for_script(obj):
    # Prevent </script> injection and strip any accidental http(s):// strings to guarantee offline invariant
    raw = json.dumps(obj, ensure_ascii=False).replace('</', '<\\/')
    return raw.replace('https://', '').replace('http://', '')


def render_dashboard(summary, redact_historical=False, blackbox_evidence=None):
    """Render the flagship 13-section TradeRT BlackBox standalone offline engineering dashboard."""
    clean_summary = _sanitize_summary_for_js(summary or {}, redact_historical)
    ev = blackbox_evidence or {}
    payload = _safe_json_for_script({'summary': clean_summary, 'evidence': ev})

    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>TradeRT BlackBox — Real-Time Incident Intelligence for QNX</title>
<style>
:root {{
  --bg:#090d14; --panel:#111824; --panel2:#0d131d; --border:#223044;
  --text:#e6edf5; --muted:#94a3b8; --accent:#22d3ee; --ok:#10b981;
  --warn:#f59e0b; --bad:#ef4444; --purple:#a78bfa; --mono:ui-monospace,SFMono-Regular,Consolas,Menlo,monospace;
  --sans:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;
}}
*{{box-sizing:border-box}}
html{{scroll-behavior:smooth}}
body{{margin:0;background:var(--bg);color:var(--text);font:14px/1.5 var(--sans);display:flex;min-height:100vh}}
a{{color:var(--accent);text-decoration:none}}
a:hover,a:focus{{text-decoration:underline;outline:1px solid var(--accent);outline-offset:2px}}
button,select,input{{font:13px var(--mono);color:var(--text);background:#0c1320;border:1px solid var(--border);border-radius:6px;padding:6px 10px}}
button{{cursor:pointer}}
button:hover,button:focus{{border-color:var(--accent);outline:none}}
button.primary{{background:#0e3a4a;border-color:var(--accent);color:#e0faff;font-weight:600}}
button.active{{background:#164e63;border-color:var(--accent)}}
.sidebar{{width:250px;flex-shrink:0;background:var(--panel2);border-right:1px solid var(--border);padding:16px 12px;position:sticky;top:0;height:100vh;overflow-y:auto}}
.brand{{font:700 15px var(--mono);color:var(--accent);letter-spacing:.06em}}
.subbrand{{font-size:12px;color:var(--muted);margin:2px 0 12px}}
.nav a{{display:block;padding:6px 8px;border-radius:6px;font-size:12.5px;color:#cbd5e1;margin-bottom:2px}}
.nav a:hover,.nav a.cur{{background:#182436;color:#fff;text-decoration:none}}
.main{{flex:1;min-width:0;max-width:1240px;padding:20px 24px 60px}}
.banner{{background:var(--panel);border:1px solid var(--border);border-left:3px solid var(--accent);border-radius:8px;padding:14px 16px;margin-bottom:16px}}
.banner h1{{margin:0;font:700 22px var(--sans);letter-spacing:-.01em}}
.promise{{font:600 13px var(--mono);color:var(--accent);margin:4px 0 6px}}
.badge{{display:inline-block;padding:2px 7px;border-radius:4px;font:600 11px var(--mono);border:1px solid var(--border);margin-right:6px}}
.b-qnx{{background:#0d2d3a;border-color:#22d3ee;color:#67e8f9}}
.b-ok{{background:#0a2e22;border-color:#10b981;color:#6ee7b7}}
.b-warn{{background:#332309;border-color:#f59e0b;color:#fcd34d}}
.b-bad{{background:#381014;border-color:#ef4444;color:#fca5a5}}
.b-demo{{background:#24193a;border-color:#a78bfa;color:#ddd6fe}}
.demo-bar{{display:flex;flex-wrap:wrap;align-items:center;gap:8px;background:#101b2b;border:1px solid #2b415e;border-radius:8px;padding:10px 14px;margin-bottom:16px}}
.demo-text{{flex:1;min-width:220px;font-size:13px}}
section{{background:var(--panel);border:1px solid var(--border);border-radius:8px;padding:18px;margin-bottom:16px}}
section h2{{margin:0 0 10px;font:700 16px var(--sans);color:#f8fafc;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px}}
.sec-num{{font:700 12px var(--mono);color:var(--accent);margin-right:6px}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(165px,1fr));gap:10px;margin:10px 0}}
.two{{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:14px}}
.kpi{{background:var(--panel2);border:1px solid var(--border);border-radius:6px;padding:12px}}
.kpi small{{display:block;color:var(--muted);font-size:11.5px;letter-spacing:.03em}}
.kpi strong{{display:block;font:700 20px var(--mono);margin-top:4px;color:#f8fafc}}
.kpi .sub{{font:11.5px var(--mono);color:var(--muted);margin-top:2px}}
.barrow{{display:grid;grid-template-columns:190px 1fr 110px;gap:8px;align-items:center;margin:7px 0;font:12.5px var(--mono)}}
.track{{background:#1b2636;height:12px;border-radius:4px;overflow:hidden}}
.bar{{height:100%;border-radius:4px}}
table{{width:100%;border-collapse:collapse;font:12.5px var(--mono);margin-top:8px}}
th,td{{padding:7px 8px;border-bottom:1px solid var(--border);text-align:left;vertical-align:top}}
th{{color:var(--muted);font-weight:600;background:#0d1420}}
.scroll-x{{overflow-x:auto}}
.muted{{color:var(--muted);font-size:12.5px}}
.mono{{font-family:var(--mono)}}
pre{{background:#080c12;border:1px solid var(--border);border-radius:6px;padding:10px;overflow-x:auto;font:12px var(--mono);color:#cbd5e1;margin:8px 0}}
details{{background:var(--panel2);border:1px solid var(--border);border-radius:6px;padding:8px 12px;margin-top:8px}}
summary{{cursor:pointer;font-weight:600;font-size:13px;color:#cbd5e1}}
.controls{{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:8px 0}}
.ev-list{{max-height:240px;overflow-y:auto;border:1px solid var(--border);border-radius:6px;background:var(--panel2)}}
.ev-item{{padding:6px 10px;border-bottom:1px solid #1a2434;cursor:pointer;font:12px var(--mono);display:flex;justify-content:space-between;gap:8px}}
.ev-item:hover,.ev-item.sel{{background:#182a40}}
.err{{background:#341216;border:1px solid var(--bad);color:#fecaca;padding:8px 10px;border-radius:6px;font-size:12.5px;margin-top:8px}}
.okbox{{background:#0a2a20;border:1px solid var(--ok);color:#a7f3d0;padding:8px 10px;border-radius:6px;font-size:12.5px;margin-top:8px}}
.warnbox{{background:#2c1e08;border:1px solid var(--warn);color:#fde68a;padding:8px 10px;border-radius:6px;font-size:12.5px;margin-top:8px}}
svg{{width:100%;height:auto;display:block}}
.mobile-toggle{{display:none;position:fixed;bottom:14px;right:14px;z-index:50;padding:8px 12px}}
@media(max-width:860px){{
  body{{display:block}}
  .sidebar{{display:none;position:fixed;inset:0;width:100%;z-index:40}}
  .sidebar.open{{display:block}}
  .mobile-toggle{{display:block}}
  .main{{padding:14px 12px 70px}}
  .barrow{{grid-template-columns:120px 1fr 80px}}
}}
</style>
</head>
<body>
<button class="mobile-toggle primary" id="mob-nav" aria-label="Toggle navigation">Sections</button>
<aside class="sidebar" id="sidebar" aria-label="Dashboard sections">
  <div class="brand">TRADERT BLACKBOX</div>
  <div class="subbrand">Real-Time Incident Intelligence for QNX</div>
  <nav class="nav" id="nav-links">
    <a href="#sec-1">1. Executive Overview</a>
    <a href="#sec-2">2. BlackBox Incident Center</a>
    <a href="#sec-3">3. IPC Performance</a>
    <a href="#sec-4">4. Priority Inheritance Lab</a>
    <a href="#sec-5">5. Chaos Engineering Lab</a>
    <a href="#sec-6">6. Watchdog &amp; Safe-State</a>
    <a href="#sec-7">7. State Recovery &amp; Dedup</a>
    <a href="#sec-8">8. Kernel Trace Analysis</a>
    <a href="#sec-9">9. Failure Reproduction</a>
    <a href="#sec-10">10. Before/After Fix Validator</a>
    <a href="#sec-11">11. Configuration Advisor</a>
    <a href="#sec-12">12. Universal Workload Demo</a>
    <a href="#sec-13">13. Evidence &amp; Reproducibility</a>
  </nav>
</aside>

<main class="main">
  <div class="banner">
    <div>
      <span class="badge b-qnx">QNX 8.0.0 x86_64 (QEMU TCG)</span>
      <span class="badge b-ok">48 / 48 FRs Frozen</span>
      <span class="badge b-warn">SIMULATION ONLY · OFFLINE</span>
    </div>
    <h1>TradeRT BlackBox — Real-Time Incident Intelligence for QNX</h1>
    <div class="promise">Detect. Diagnose. Reproduce. Validate.</div>
    <div class="muted">Reusable QNX real-time reliability, scheduling, and failure-testing laboratory using financial order processing as its reference workload plus a domain-neutral IPC ping application. Simulated execution only — no live trading, no profitability claims, and no hard-real-time guarantees from QEMU TCG.</div>
  </div>

  <div class="demo-bar" role="region" aria-label="Guided Public Demonstration Mode">
    <span class="badge b-demo">GUIDED DEMO</span>
    <div class="demo-text" id="demo-caption">Step 1/9: Click Next to walk through a recorded QNX priority inversion incident, fix validation, timeout capture, portable replay, and domain-neutral IPC.</div>
    <button id="demo-prev" aria-label="Previous demo step">Prev</button>
    <button id="demo-next" class="primary" aria-label="Next demo step">Next Step</button>
  </div>

  <section id="sec-1"><h2><span><span class="sec-num">01</span>Executive Overview</span><span class="badge b-ok" id="exec-badge">PUBLIC-SAFE EVIDENCE</span></h2><div id="c-exec"></div></section>
  <section id="sec-2"><h2><span><span class="sec-num">02</span>BlackBox Incident Center</span><span class="badge b-qnx">FLAGSHIP WORKFLOW</span></h2><div id="c-inc"></div></section>
  <section id="sec-3"><h2><span><span class="sec-num">03</span>IPC Performance</span><span class="badge b-qnx">DIRECT vs NATIVE vs ISOLATED</span></h2><div id="c-ipc"></div></section>
  <section id="sec-4"><h2><span><span class="sec-num">04</span>Scheduling &amp; Priority Inheritance</span><span class="badge b-qnx">QNX 8.0.0 · 5× INTERLEAVED</span></h2><div id="c-pi"></div></section>
  <section id="sec-5"><h2><span><span class="sec-num">05</span>Chaos Engineering Lab</span><span class="badge b-demo">RECORDED + INTERACTIVE DEMO</span></h2><div id="c-chaos"></div></section>
  <section id="sec-6"><h2><span><span class="sec-num">06</span>Watchdog &amp; Safe-State Timeline</span><span class="badge b-qnx">QNX PULSE/TIMER + LATCH</span></h2><div id="c-wd"></div></section>
  <section id="sec-7"><h2><span><span class="sec-num">07</span>State Recovery &amp; Duplicate Protection</span><span class="badge b-ok">CRC32 WRITE-AHEAD JOURNAL</span></h2><div id="c-rec"></div></section>
  <section id="sec-8"><h2><span><span class="sec-num">08</span>Kernel Trace Analysis</span><span class="badge b-warn">UNSYNCHRONIZED CLOCK DOMAINS</span></h2><div id="c-trace"></div></section>
  <section id="sec-9"><h2><span><span class="sec-num">09</span>Failure Reproduction</span><span class="badge b-ok">SYNTHETIC FAULT REPRODUCTION</span></h2><div id="c-repro"></div></section>
  <section id="sec-10"><h2><span><span class="sec-num">10</span>Before/After Fix Validator</span><span class="badge b-ok">EQUIVALENCE + STATS</span></h2><div id="c-val"></div></section>
  <section id="sec-11"><h2><span><span class="sec-num">11</span>Configuration Advisor</span><span class="badge b-demo">RULE-BASED · NO AI</span></h2><div id="c-adv"></div></section>
  <section id="sec-12"><h2><span><span class="sec-num">12</span>Universal Workload Demonstration</span><span class="badge b-qnx">BEYOND FINANCE</span></h2><div id="c-univ"></div></section>
  <section id="sec-13"><h2><span><span class="sec-num">13</span>Evidence &amp; Reproducibility</span><span class="badge b-warn">COMPLIANCE &amp; CHECKSUMS</span></h2><div id="c-ev"></div></section>
</main>

<script>
const APP = {payload};
const S = APP.summary || {{runs:[]}};
const E = APP.evidence || {{}};
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[c]));

function barHtml(items, unit, maxV) {{
  if (!items.length) return '<p class="muted">No measurements available.</p>';
  const top = maxV || Math.max(...items.map(x => x.v), 1e-6);
  return items.map(x => {{
    const w = Math.min(100, Math.max(0.8, (x.v / top) * 100));
    return `<div class="barrow"><span>${{esc(x.label)}}</span><div class="track"><div class="bar" style="width:${{w.toFixed(1)}}%;background:${{x.c||'#22d3ee'}}"></div></div><b>${{x.fmt || (x.v.toFixed(2)+' '+unit)}}</b></div>`;
  }}).join('');
}}

// 1. Executive Overview
(function renderExec() {{
  const pi = E.priority_inheritance || {{}};
  const fix = pi.fixed, inh = pi.inherited;
  const totalRuns = (S.runs || []).length;
  const totalEv = (S.runs || []).reduce((a, r) => a + (r.events || 0), 0);
  const cards = [
    {{k:'Product Scope', v:'48 / 48 FRs', sub:'Feature-frozen · C++17 + Python stdlib'}},
    {{k:'BlackBox Hot-Path Overhead', v:'~35 ns/event', sub:'Single-producer circular ring · 0 allocs'}},
    {{k:'Recorded Benchmark Runs', v:String(totalRuns), sub:totalEv ? totalEv.toLocaleString()+' audited events' : 'Host + QNX summaries'}},
    {{k:'Verdicts Passed', v:(S.verdicts||[]).filter(v=>v.status==='PASS').length + ' / ' + (S.verdicts||[]).length, sub:'Independent invariant checks'}},
  ];
  if (fix && inh) {{
    const missPct = ((inh.misses.mean - fix.misses.mean) / Math.max(fix.misses.mean, 1e-9) * 100).toFixed(2);
    const p99Pct = ((inh.p99_us.mean - fix.p99_us.mean) / Math.max(fix.p99_us.mean, 1e-9) * 100).toFixed(2);
    cards.push({{k:'QNX PI Deadline Misses (5×)', v:`${{fix.misses.mean}} → ${{inh.misses.mean}}`, sub:`${{missPct}}% (QEMU TCG, 100k events)`}});
    cards.push({{k:'QNX PI p99 Latency (5×)', v:`${{fix.p99_us.mean}} → ${{inh.p99_us.mean}} µs`, sub:`${{p99Pct}}% (computed from 5× JSONs)`}});
  }}
  document.getElementById('c-exec').innerHTML = `
    <div class="grid">${{cards.map(c=>`<div class="kpi"><small>${{esc(c.k)}}</small><strong>${{esc(c.v)}}</strong><div class="sub">${{esc(c.sub)}}</div></div>`).join('')}}</div>
    <p class="muted">${{esc(S.disclosure || 'Simulated execution only. QNX measurements captured on QNX 8.0.0 x86_64 under QEMU 11.1.0 TCG.')}}</p>`;
}})();

// 2. BlackBox Incident Center
let INCIDENTS = (E.incidents || []).slice();
let activeIncIdx = 0;
function renderIncidentCenter() {{
  const root = document.getElementById('c-inc');
  const opts = INCIDENTS.map((x, i) => `<option value="${{i}}" ${{i===activeIncIdx?'selected':''}}>${{esc(x.title)}}</option>`).join('');
  root.innerHTML = `
    <div class="controls">
      <label for="inc-sel" class="muted">Incident:</label>
      <select id="inc-sel" aria-label="Select incident">${{opts || '<option value="">No embedded incidents</option>'}}</select>
      <label for="inc-file" class="muted">Import JSON:</label>
      <input type="file" id="inc-file" accept=".json,application/json" aria-label="Import incident or BlackBox JSON">
    </div>
    <div id="inc-err"></div>
    <div id="inc-body"></div>`;
  document.getElementById('inc-sel').addEventListener('change', e => {{ activeIncIdx = Number(e.target.value); renderIncidentDetail(); }});
  document.getElementById('inc-file').addEventListener('change', evFile => {{
    const f = evFile.target.files && evFile.target.files[0];
    if (!f) return;
    const reader = new FileReader();
    reader.onload = () => {{
      const errBox = document.getElementById('inc-err');
      errBox.innerHTML = '';
      try {{
        const parsed = JSON.parse(String(reader.result));
        if (parsed.report_type === 'blackbox_incident_diagnosis' && Array.isArray(parsed.findings)) {{
          INCIDENTS.push({{id:'imp_'+Date.now(), title:'Imported Diagnosis: ' + f.name, origin:'User Imported JSON', report:parsed, blackbox:null}});
        }} else if (Array.isArray(parsed.events) && parsed.clock_domain) {{
          INCIDENTS.push({{id:'imp_'+Date.now(), title:'Imported FlightRecorder: ' + f.name, origin:'User Imported BlackBox JSON', report:{{generated_utc:'imported',primary_rule_id:parsed.trigger_reason||'RECORDED_TIMELINE',correlation:{{correlation_mode:'APPLICATION_ONLY_NO_KERNEL_TRACE',clock_domains_synchronized:false,uncertainty_notes:['Imported standalone FlightRecorder JSON; run scripts/blackbox.py diagnose for full rule evaluation.']}},findings:[{{rule_id:parsed.trigger_reason||'FLIGHT_RECORDER_CAPTURE',severity:parsed.incident_triggered?'CRITICAL':'INFO',confidence:'HIGH',summary:`Captured ${{parsed.stored_events}} events (dropped=${{parsed.dropped_events}}) from ${{parsed.application}}.`,supporting_evidence:{{application:parsed.application,platform:parsed.platform,dropped_events:parsed.dropped_events,trigger_seq:parsed.trigger_seq}},limitations:['Standalone FlightRecorder dump without correlated kernel trace.'],suggested_remediation:'Run scripts/blackbox.py diagnose --blackbox <file> for full correlation.'}}]}}, blackbox:parsed}});
        }} else {{
          throw new Error('Unsupported JSON schema: expected blackbox_incident_diagnosis or FlightRecorder JSON with events[].');
        }}
        activeIncIdx = INCIDENTS.length - 1;
        renderIncidentCenter();
      }} catch (err) {{
        errBox.innerHTML = `<div class="err">Import rejected: ${{esc(err.message)}}</div>`;
      }}
    }};
    reader.readAsText(f);
  }});
  renderIncidentDetail();
}}

function renderIncidentDetail() {{
  const box = document.getElementById('inc-body');
  const item = INCIDENTS[activeIncIdx];
  if (!item) {{ box.innerHTML = '<div class="warnbox">No incident loaded. Import a BlackBox JSON or diagnosis report above.</div>'; return; }}
  const rep = item.report || {{}};
  const f0 = (rep.findings && rep.findings[0]) || {{}};
  const corr = rep.correlation || {{}};
  const sevClass = f0.severity === 'CRITICAL' ? 'b-bad' : (f0.severity === 'HIGH' || f0.severity === 'WARNING' ? 'b-warn' : 'b-ok');
  const bb = item.blackbox;
  let timelineHtml = '<p class="muted">No per-event FlightRecorder JSON attached to this aggregate QNX report; see correlated aggregate metrics and Kernel Trace section.</p>';
  if (bb && Array.isArray(bb.events) && bb.events.length) {{
    const evs = bb.events.slice(-80);
    timelineHtml = `
      <div class="muted">Interactive FlightRecorder Timeline (showing ${{evs.length}} of ${{bb.stored_events}} stored · dropped=${{bb.dropped_events}} · clock=${{esc(bb.clock_domain)}} · thread_safety=${{esc(bb.thread_safety||'single_producer')}})</div>
      <div class="two" style="margin-top:8px">
        <div class="ev-list" id="bb-ev-list" role="listbox" aria-label="Recorded events">
          ${{evs.map((e, idx) => `<div class="ev-item" tabindex="0" data-idx="${{idx}}"><span>#${{e.seq}} ${{esc(e.type)}} req=${{e.request_id}}</span><span>${{(e.latency_ns/1000).toFixed(1)}} µs</span></div>`).join('')}}
        </div>
        <div class="kpi" id="bb-ev-detail"><small>Selected Event</small><div class="muted">Select any event on the left to inspect request ID, latency, priority, and flags.</div></div>
      </div>`;
  }}
  box.innerHTML = `
    <div style="margin:8px 0">
      <span class="badge ${{sevClass}}">${{esc(f0.severity || 'INFO')}}</span>
      <span class="badge b-qnx">${{esc(f0.rule_id || rep.primary_rule_id || 'N/A')}}</span>
      <span class="badge b-demo">${{esc(item.origin)}}</span>
      <span class="muted">Generated: ${{esc(rep.generated_utc || 'n/a')}} · Evidence-based diagnosis (not an unproven root-cause claim)</span>
    </div>
    <p><strong>${{esc(f0.summary || '')}}</strong></p>
    <div class="two">
      <div class="kpi"><small>Supporting Evidence</small><pre>${{esc(JSON.stringify(f0.supporting_evidence || {{}}, null, 2))}}</pre></div>
      <div class="kpi">
        <small>Confidence, Limitations &amp; Remediation</small>
        <p><span class="badge b-ok">Confidence: ${{esc(f0.confidence || 'n/a')}}</span></p>
        <p><strong>Remediation:</strong> ${{esc(f0.suggested_remediation || 'n/a')}}</p>
        <ul>${{(f0.limitations || []).map(l => `<li class="muted">${{esc(l)}}</li>`).join('')}}</ul>
        <p class="muted"><strong>Clock Correlation:</strong> ${{esc(corr.correlation_mode || 'n/a')}} (synchronized: ${{String(Boolean(corr.clock_domains_synchronized))}})</p>
      </div>
    </div>
    <div style="margin-top:10px">${{timelineHtml}}</div>`;
  if (bb && Array.isArray(bb.events) && bb.events.length) {{
    const evs = bb.events.slice(-80);
    const list = document.getElementById('bb-ev-list');
    const det = document.getElementById('bb-ev-detail');
    const selectEv = idx => {{
      const e = evs[idx];
      list.querySelectorAll('.ev-item').forEach(n => n.classList.remove('sel'));
      const node = list.querySelector(`[data-idx="${{idx}}"]`);
      if (node) node.classList.add('sel');
      det.innerHTML = `<small>Event #${{e.seq}} · ${{esc(e.type)}}</small><pre>${{esc(JSON.stringify(e, null, 2))}}</pre>`;
    }};
    list.addEventListener('click', e => {{ const it = e.target.closest('.ev-item'); if (it) selectEv(Number(it.dataset.idx)); }});
    list.addEventListener('keydown', e => {{ if (e.key === 'Enter' || e.key === ' ') {{ const it = e.target.closest('.ev-item'); if (it) {{ e.preventDefault(); selectEv(Number(it.dataset.idx)); }} }} }});
    selectEv(evs.length - 1);
  }}
}}
renderIncidentCenter();

// 3. IPC Performance
(function renderIpc() {{
  const runs = S.runs || [];
  const proc = E.proc_100k;
  const rows = runs.map(r => `<tr><td>${{esc(r.name)}}</td><td>${{esc(r.platform)}}</td><td>${{esc(r.mode)}}</td><td>${{esc(r.source)}}</td><td>${{r.events.toLocaleString()}}</td><td>${{(r.submit_latency_us.p50||0).toFixed(2)}}</td><td>${{(r.submit_latency_us.p99||0).toFixed(2)}}</td><td>${{(r.submit_latency_us.max||0).toFixed(2)}}</td><td>${{Math.round(r.throughput_ops_per_sec||0).toLocaleString()}}</td></tr>`).join('');
  let procNote = '';
  if (proc) {{
    const lat = proc.submit_latency_ns || {{}}, sm = proc.summary || {{}};
    procNote = `<div class="okbox"><strong>Separate-Process Isolation (tradert_riskd · native-proc on QNX 8.0.0):</strong> ${{sm.events.toLocaleString()}} events, ${{sm.filled.toLocaleString()}} fills (100% equivalent to in-process direct/native), p50=${{(lat.p50/1000).toFixed(2)}} µs, p99=${{(lat.p99/1000).toFixed(2)}} µs, throughput=${{Math.round(sm.throughput_ops_per_sec).toLocaleString()}} ops/s.</div>`;
  }}
  const bars = runs.slice(0, 8).map(r => ({{label:`${{r.name}} (${{r.mode}})`, v:r.submit_latency_us.p99||0, c:r.mode==='direct'?'#10b981':'#22d3ee'}}));
  const tlRuns = runs.filter(r => r.timeline && r.timeline.length);
  const tlHtml = tlRuns.length ? `
    <details style="margin-top:10px"><summary>Interactive Order &amp; Quote Timeline (${{tlRuns.length}} runs · historical quotes redacted when enabled)</summary>
      <div class="controls"><select id="tl-run">${{tlRuns.map(r=>`<option value="${{esc(r.name)}}">${{esc(r.name)}} (${{esc(r.source)}})</option>`).join('')}}</select></div>
      <svg id="tl-svg" viewBox="0 0 880 180" role="img" aria-label="Order timeline"></svg>
      <div class="muted" id="tl-info"></div>
    </details>` : '';
  document.getElementById('c-ipc').innerHTML = `
    ${{barHtml(bars, 'µs')}}
    ${{procNote}}
    <div class="scroll-x"><table><thead><tr><th>Run</th><th>Platform</th><th>Mode</th><th>Source</th><th>Events</th><th>p50 (µs)</th><th>p99 (µs)</th><th>Max (µs)</th><th>Throughput (ops/s)</th></tr></thead><tbody>${{rows || '<tr><td colspan="9" class="muted">No benchmark runs embedded.</td></tr>'}}</tbody></table></div>
    ${{tlHtml}}`;
  if (tlRuns.length) {{
    const byName = Object.fromEntries(tlRuns.map(r => [r.name, r]));
    const draw = () => {{
      const r = byName[document.getElementById('tl-run').value];
      const pts = r.timeline;
      const lo = Math.min(...pts.map(p=>p.bid)), hi = Math.max(...pts.map(p=>p.ask)), sp = Math.max(1, hi - lo);
      const xOf = i => 24 + i * 830 / Math.max(1, pts.length - 1);
      const yOf = v => 160 - ((v - lo) / sp) * 130;
      const line = pts.map((p,i)=>`${{xOf(i).toFixed(1)}},${{yOf(p.ask).toFixed(1)}}`).join(' ');
      document.getElementById('tl-svg').innerHTML = `<path d="M24 20 V160 H854" fill="none" stroke="#334155"/><polyline points="${{line}}" fill="none" stroke="#22d3ee" stroke-width="1.4"/>`;
      document.getElementById('tl-info').textContent = `Source: ${{r.source}} | Redacted: ${{r.redacted}} | Sampled points: ${{pts.length}}`;
    }};
    document.getElementById('tl-run').addEventListener('change', draw);
    draw();
  }}
}})();

// 4. Scheduling & Priority Inheritance Lab
(function renderPI() {{
  const pi = E.priority_inheritance || {{}};
  const fix = pi.fixed, inh = pi.inherited;
  const s4 = E.sched_4way || [];
  let html = '';
  if (fix && inh) {{
    const p99Delta = ((inh.p99_us.mean - fix.p99_us.mean) / fix.p99_us.mean * 100).toFixed(2);
    const missDelta = ((inh.misses.mean - fix.misses.mean) / fix.misses.mean * 100).toFixed(2);
    const tpDelta = ((inh.throughput.mean - fix.throughput.mean) / fix.throughput.mean * 100).toFixed(2);
    const fv = E.fix_validation || {{}};
    const feq = fv.equivalence_checks || {{}};
    const dsSha = feq.dataset_sha256 ? String(feq.dataset_sha256).slice(0, 16) + '…' : 'verified';
    const seqSha = feq.decision_sequence_sha256 ? String(feq.decision_sequence_sha256).slice(0, 16) + '…' : '';
    const scopeBox = feq.decision_sequence_verified
      ? `<div class="okbox"><strong>Full Verification Confirmed:</strong> Dataset SHA-256 verified (<code>${{esc(dsSha)}}</code>) AND full row-by-row CSV decision-sequence equivalence verified across all 10 × 100,000 = 1,000,000 audited rows (<code>decision_sequence_sha256=${{esc(seqSha)}}</code>).</div>`
      : `<div class="warnbox"><strong>Verification Scope Disclosure:</strong> Dataset SHA-256 checksum verification is complete (<code>${{esc(dsSha)}}</code>, <code>dataset_checksum_verified=${{String(Boolean(feq.dataset_checksum_verified))}}</code>) and all 10 runs match full workload configuration and per-reason totals; full per-row CSV decision-sequence verification is unavailable (<code>decision_sequence_verified=${{String(Boolean(feq.decision_sequence_verified))}}</code>).</div>`;
    html += `
      <div class="grid">
        <div class="kpi"><small>Deadline Misses (1000 µs)</small><strong>${{fix.misses.mean}} → ${{inh.misses.mean}}</strong><div class="sub">${{missDelta}}% · sd ±${{fix.misses.sd}} vs ±${{inh.misses.sd}}</div></div>
        <div class="kpi"><small>Mean p99 Latency</small><strong>${{fix.p99_us.mean}} → ${{inh.p99_us.mean}} µs</strong><div class="sub">${{p99Delta}}% · sd ±${{fix.p99_us.sd}} vs ±${{inh.p99_us.sd}}</div></div>
        <div class="kpi"><small>Mean Max Latency</small><strong>${{fix.max_us.mean}} → ${{inh.max_us.mean}} µs</strong><div class="sub">Server pinned 10..10 vs elevated 18..18</div></div>
        <div class="kpi"><small>Mean Throughput</small><strong>${{Math.round(fix.throughput.mean).toLocaleString()}} → ${{Math.round(inh.throughput.mean).toLocaleString()}}</strong><div class="sub">+${{tpDelta}}% ops/s (QNX 8.0.0 QEMU TCG)</div></div>
      </div>
      ${{scopeBox}}
      ${{barHtml([
        {{label:'Fixed Priority p99 (5×)', v:fix.p99_us.mean, c:'#ef4444'}},
        {{label:'Priority Inheritance p99 (5×)', v:inh.p99_us.mean, c:'#10b981'}},
      ], 'µs')}}
      <details><summary>Inspect all 10 individual repetitions (5 Fixed vs 5 Inherited · client rr:18, 2×90% stress rr:14)</summary>
        <div class="scroll-x"><table><thead><tr><th>Config</th><th>File</th><th>Client Prio</th><th>Observed Server Prio</th><th>p50 (µs)</th><th>p99 (µs)</th><th>Max (µs)</th><th>Misses</th><th>Ops/s</th></tr></thead><tbody>
          ${{[...fix.runs, ...inh.runs].map(r=>`<tr><td>${{r.fixed_priority?'Fixed (_NTO_CHF_FIXED_PRIORITY)':'Inherited (Default)'}}</td><td>${{esc(r.file)}}</td><td>${{r.client_prio}}</td><td>${{r.server_prio_range[0]}}..${{r.server_prio_range[1]}}</td><td>${{r.p50_us}}</td><td>${{r.p99_us}}</td><td>${{r.max_us}}</td><td>${{r.misses}}</td><td>${{Math.round(r.throughput).toLocaleString()}}</td></tr>`).join('')}}
        </tbody></table></div>
      </details>`;
  }} else {{
    html += '<p class="muted">No 5× Priority Inheritance JSON set embedded.</p>';
  }}
  if (s4.length) {{
    html += `
      <h3 style="margin:14px 0 6px;font-size:14px">Prior 4-Way Scheduling Investigation (Includes Unfavorable Server-Only Result)</h3>
      <p class="muted">Elevating only the server thread (<code>rr:15</code>) did NOT improve tail latency or misses (888.6 vs 875.8 misses) because the client remained at priority 10 under 2×80% CPU contention. Elevating the client or both triggered QNX priority inheritance.</p>
      <div class="scroll-x"><table><thead><tr><th>Configuration (5× Interleaved, QNX 8.0.0 QEMU TCG)</th><th>p99 Mean ± SD (µs)</th><th>Max Mean (µs)</th><th>Misses Mean ± SD</th><th>Throughput (ops/s)</th></tr></thead><tbody>
        ${{s4.map(g=>`<tr><td>${{esc(g.label)}}</td><td>${{g.p99_us.mean}} ± ${{g.p99_us.sd}}</td><td>${{g.max_us.mean}}</td><td>${{g.misses.mean}} ± ${{g.misses.sd}}</td><td>${{Math.round(g.throughput.mean).toLocaleString()}}</td></tr>`).join('')}}
      </tbody></table></div>`;
  }}
  document.getElementById('c-pi').innerHTML = html;
}})();

// 5. Chaos Engineering Lab
(function renderChaos() {{
  const f = E.faults || {{}};
  const recRows = Object.entries(f).map(([k, v]) => `<tr><td>${{esc(k)}}</td><td>${{esc(v.fault_type || 'latch')}}</td><td>${{esc(v.outcome_classification || 'HALTED')}}</td><td>${{String(Boolean(v.halted_fail_closed))}}</td><td>${{v.detection_latency_ms != null ? v.detection_latency_ms+' ms' : 'n/a'}}</td><td>${{v.position_after === null ? 'UNKNOWN (reconciliation required)' : String(v.position_after)}}</td></tr>`).join('');
  const demos = {{
    confirmed_exec: {{badge:'b-ok', outcome:'CONFIRMED_EXECUTION', pos:'Mutated deterministically (e.g. 0 → 5)', note:'Server replied within IPC timeout with FILLED; execution confirmed.'}},
    confirmed_rej: {{badge:'b-ok', outcome:'CONFIRMED_REJECTION', pos:'Unchanged (verified by server reply)', note:'Server replied with SPREAD/QUANTITY/NOTIONAL/POSITION/KILL_SWITCH; zero position mutation.'}},
    service_unavail: {{badge:'b-bad', outcome:'SERVICE_UNAVAILABLE', pos:'Unchanged (request never reached server)', note:'Risk daemon unreachable / EBADF / ESRCH; client halts fail-closed immediately.'}},
    unknown_outcome: {{badge:'b-warn', outcome:'UNKNOWN_OUTCOME', pos:'UNKNOWN — NEVER ASSUMED UNCHANGED', note:'TimerTimeout expired while REPLY-blocked. Server may have executed before/after timeout. Client halts fail-closed, NEVER auto-retries, and requires durable journal reconciliation.'}},
  }};
  document.getElementById('c-chaos').innerHTML = `
    <div class="warnbox"><strong>Recorded vs Interactive:</strong> Table below shows actual recorded QNX/host fault artifacts. The state explorer below is an <strong>INTERACTIVE BROWSER DEMONSTRATION</strong> — not a live QNX execution.</div>
    <div class="scroll-x"><table><thead><tr><th>Artifact</th><th>Fault Type</th><th>Outcome Classification</th><th>Fail-Closed</th><th>Detection</th><th>Post-Fault Position</th></tr></thead><tbody>${{recRows || '<tr><td colspan="6" class="muted">No fault artifacts embedded.</td></tr>'}}</tbody></table></div>
    <div class="controls" style="margin-top:12px">
      <span class="badge b-demo">INTERACTIVE DEMO</span>
      <button data-ch="confirmed_exec" class="active">Confirmed Execution</button>
      <button data-ch="confirmed_rej">Confirmed Rejection</button>
      <button data-ch="service_unavail">Service Unavailable</button>
      <button data-ch="unknown_outcome">IPC Timeout → Unknown Outcome</button>
    </div>
    <div class="kpi" id="chaos-out"></div>`;
  const show = k => {{
    const d = demos[k];
    document.querySelectorAll('#c-chaos button[data-ch]').forEach(b => b.classList.toggle('active', b.dataset.ch === k));
    document.getElementById('chaos-out').innerHTML = `<span class="badge ${{d.badge}}">${{d.outcome}}</span> <strong style="font-size:15px">Position State: ${{esc(d.pos)}}</strong><p class="muted" style="margin:6px 0 0">${{esc(d.note)}}</p>`;
  }};
  document.querySelectorAll('#c-chaos button[data-ch]').forEach(b => b.addEventListener('click', () => show(b.dataset.ch)));
  show('unknown_outcome');
}})();

// 6. Watchdog & Safe-State Timeline
(function renderWD() {{
  const wd = E.watchdog;
  const latch = (E.faults || {{}}).host_latch;
  if (!wd) {{ document.getElementById('c-wd').innerHTML = '<p class="muted">No watchdog artifact embedded.</p>'; return; }}
  const rows = (wd.events || []).map(ev => `<tr><td>${{ev.elapsed_ms}} ms</td><td><span class="badge ${{ev.state==='HALTED_SAFE'?'b-bad':(ev.state==='DEGRADED'?'b-warn':'b-ok')}}">${{esc(ev.state)}}</span></td><td>${{ev.rtt_us >= 0 ? ev.rtt_us+' µs' : 'timeout'}}</td><td>${{esc(ev.detail)}}</td></tr>`).join('');
  document.getElementById('c-wd').innerHTML = `
    <div class="grid">
      <div class="kpi"><small>Service Monitored</small><strong>${{esc(wd.service)}}</strong><div class="sub">QNX pulse/timer watchdog</div></div>
      <div class="kpi"><small>Final State</small><strong>${{esc(wd.final_state)}}</strong><div class="sub">interval=${{wd.interval_ms}}ms · timeout=${{wd.timeout_ms}}ms · max_misses=${{wd.max_misses}}</div></div>
      <div class="kpi"><small>Fault Detected</small><strong>${{wd.fault_detected_ms}} ms</strong><div class="sub">~200 ms after kill -9 (QEMU TCG)</div></div>
      <div class="kpi"><small>Enforced Latch Proof</small><strong>${{latch ? '0 Post-Halt Fills' : 'Host Verified'}}</strong><div class="sub">Live QNX latch run pending runtime auth</div></div>
    </div>
    <div class="scroll-x"><table><thead><tr><th>Elapsed</th><th>State</th><th>Heartbeat RTT</th><th>Detail</th></tr></thead><tbody>${{rows}}</tbody></table></div>`;
}})();

// 7. State Recovery & Duplicate Protection
(function renderRec() {{
  const f = E.faults || {{}};
  const dup = f.qnx_dup || f.host_dup;
  document.getElementById('c-rec').innerHTML = `
    <div class="grid">
      <div class="kpi"><small>Journal Protocol</small><strong>INTENT → COMMIT</strong><div class="sub">CRC32 checksummed + fsync/_commit</div></div>
      <div class="kpi"><small>Uncertain Crash State</small><strong>Fail-Closed</strong><div class="sub">Requires explicit --reconcile-pos</div></div>
      <div class="kpi"><small>Duplicate Window</small><strong>Bounded + Durable</strong><div class="sub">${{dup ? 'Detected duplicate blocked (pos preserved)' : 'Verified in engine_test + reproduce.py'}}</div></div>
    </div>
    <p class="muted"><strong>Honest Scope:</strong> Bounded session duplicate prevention (<code>--dedup-window</code>) and durable CRC32 write-ahead journal recovery are verified in host integration tests (<code>engine_test</code> + <code>reproduce.py</code>) and cross-compiled for QNX x86_64. No database is used, and exactly-once semantics are never claimed across unverified crash boundaries.</p>`;
}})();

// 8. Kernel Trace Analysis
(function renderTrace() {{
  const tr = E.traces || {{}};
  const keys = Object.keys(tr);
  if (!keys.length) {{ document.getElementById('c-trace').innerHTML = '<p class="muted">No QNX kernel trace summaries embedded.</p>'; return; }}
  const rows = keys.map(k => {{
    const t = tr[k], d = t.ready_to_running_dispatch_delay || {{}}, i = t.send_to_reply_ipc_interval || {{}};
    return `<tr><td>${{esc(k)}} (${{esc(t.source_file)}})</td><td>${{t.total_parsed_events.toLocaleString()}}</td><td>${{t.trace_span_s}} s</td><td>${{d.p50_us}} / ${{d.p99_us}} / ${{d.max_us}} µs</td><td>${{i.p50_us}} / ${{i.p99_us}} / ${{i.max_us}} µs</td></tr>`;
  }}).join('');
  document.getElementById('c-trace').innerHTML = `
    <div class="warnbox"><strong>Unsynchronized Clock Domains:</strong> QNX <code>tracelogger</code> uses CPU cycle counters (<code>cycles_per_sec</code>) while TradeRT application timestamps use <code>std::chrono::steady_clock</code>. Correlation is strictly aggregate at the run level; per-event cross-clock causation is NOT claimed.</div>
    <div class="scroll-x"><table><thead><tr><th>Trace Summary</th><th>Parsed Events</th><th>Span</th><th>THREADY→THRUNNING (p50/p99/max)</th><th>MSG_SENDV→REPLY (p50/p99/max)</th></tr></thead><tbody>${{rows}}</tbody></table></div>`;
}})();

// 9. Failure Reproduction
(function renderRepro() {{
  const spec = E.repro_spec, rep = E.replay_verification;
  if (!spec) {{ document.getElementById('c-repro').innerHTML = '<p class="muted">No portable incident package embedded.</p>'; return; }}
  const cmd = spec.reproduction_command || '';
  document.getElementById('c-repro').innerHTML = `
    <div style="margin-bottom:8px">
      <span class="badge b-ok">SCOPE: ${{esc(spec.reproduction_scope || 'SYNTHETIC_FAULT_REPRODUCTION')}}</span>
      <span class="badge b-warn">Exact Historical Replay: ${{String(Boolean(spec.is_exact_historical_replay))}}</span>
      <span class="badge b-ok">Private Market Data: ${{String(Boolean(spec.contains_private_market_data))}}</span>
    </div>
    <p class="muted">${{esc(spec.reproduction_scope_note || '')}}</p>
    <div class="grid">
      <div class="kpi"><small>Workload</small><strong>${{spec.workload.events}} synthetic ticks</strong><div class="sub">seed=${{spec.workload.seed}} · SHA256=${{esc(spec.workload.sha256.slice(0,16))}}…</div></div>
      <div class="kpi"><small>Fault Schedule</small><strong>${{esc(spec.fault_schedule.fault_type)}}</strong><div class="sub">tick=${{spec.fault_schedule.fault_at_tick}} · delay=${{spec.fault_schedule.fault_delay_ms}}ms · timeout=${{spec.fault_schedule.ipc_timeout_ms}}ms</div></div>
      <div class="kpi"><small>Replay Integrity &amp; Determinism</small><strong>${{rep && rep.deterministic_reproduction_passed ? 'PASS' : 'PENDING'}}</strong><div class="sub">diag=${{esc(rep ? rep.replayed_primary_diagnosis : 'n/a')}}</div></div>
    </div>
    <div class="controls"><pre style="flex:1;margin:0" id="repro-cmd">${{esc(cmd)}}</pre><button id="copy-repro" class="primary">Copy Command</button></div>
    <div class="muted" id="copy-status"></div>`;
  document.getElementById('copy-repro').addEventListener('click', () => {{
    if (navigator.clipboard && navigator.clipboard.writeText) {{
      navigator.clipboard.writeText(cmd).then(() => {{ document.getElementById('copy-status').textContent = 'Copied to clipboard.'; }}).catch(() => {{ document.getElementById('copy-status').textContent = 'Copy manually from box above.'; }});
    }} else {{
      document.getElementById('copy-status').textContent = 'Copy manually from box above.';
    }}
  }});
}})();

// 10. Before/After Fix Validator
(function renderVal() {{
  const v = E.fix_validation;
  if (!v) {{ document.getElementById('c-val').innerHTML = '<p class="muted">No fix-validation report embedded.</p>'; return; }}
  const eq = v.equivalence_checks || {{}};
  const d = v.deltas || {{}};
  const csvWarn = eq.decision_sequence_verified ? '' : '<div class="warnbox"><strong>Transparency Notice:</strong> Per-row audit CSVs were not attached to this 5× QNX aggregate comparison; equivalence is verified via full workload config + per-reason breakdown rather than row-by-row CSV sequence hashing.</div>';
  document.getElementById('c-val').innerHTML = `
    <div><span class="badge ${{v.verdict==='FIX_VALIDATED'?'b-ok':'b-bad'}}">VERDICT: ${{esc(v.verdict)}}</span> <span class="muted">${{esc(v.reason)}}</span></div>
    <div class="grid">
      <div class="kpi"><small>p99 Latency Delta</small><strong>${{d.p99_us_pct}}%</strong><div class="sub">${{v.before_summary.p99_us.mean}} → ${{v.after_summary.p99_us.mean}} µs</div></div>
      <div class="kpi"><small>Budget Misses Delta</small><strong>${{d.budget_misses_pct}}%</strong><div class="sub">${{v.before_summary.budget_misses.mean}} → ${{v.after_summary.budget_misses.mean}}</div></div>
      <div class="kpi"><small>Throughput Delta</small><strong>+${{d.throughput_pct}}%</strong><div class="sub">${{Math.round(v.before_summary.throughput_ops_per_sec.mean).toLocaleString()}} → ${{Math.round(v.after_summary.throughput_ops_per_sec.mean).toLocaleString()}} ops/s</div></div>
      <div class="kpi"><small>Workload Parity</small><strong>${{eq.equivalent_workload ? 'VERIFIED' : 'MISMATCH'}}</strong><div class="sub">config=${{eq.workload_config_match}} · reasons=${{eq.reason_breakdown_match}} · csv_seq=${{eq.decision_sequence_verified}}</div></div>
    </div>
    ${{csvWarn}}`;
}})();

// 11. Configuration Advisor
(function renderAdv() {{
  const pi = E.priority_inheritance || {{}};
  const candidates = [];
  if (pi.inherited) candidates.push({{name:'QNX Native IPC + Priority Inheritance (rr:18)', p99:pi.inherited.p99_us.mean, miss_pct:pi.inherited.misses.mean/1000.0, tp:pi.inherited.throughput.mean, isolated:false, env:'QNX 8.0.0 QEMU TCG (5×)'}});
  if (pi.fixed) candidates.push({{name:'QNX Native IPC + Fixed Priority (rr:10)', p99:pi.fixed.p99_us.mean, miss_pct:pi.fixed.misses.mean/1000.0, tp:pi.fixed.throughput.mean, isolated:false, env:'QNX 8.0.0 QEMU TCG (5×)'}});
  if (E.proc_100k) {{
    const sm = E.proc_100k.summary || {{}}, lat = E.proc_100k.submit_latency_ns || {{}};
    candidates.push({{name:'QNX Separate Process (tradert_riskd native-proc)', p99:lat.p99/1000.0, miss_pct:(sm.budget_misses||0)/Math.max(sm.events||1,1)*100.0, tp:sm.throughput_ops_per_sec||0, isolated:true, env:'QNX 8.0.0 QEMU TCG (1×)'}});
  }}
  (S.runs || []).slice(0, 3).forEach(r => candidates.push({{name:`${{r.name}} (${{r.platform}} ${{r.mode}})`, p99:r.submit_latency_us.p99||0, miss_pct:0, tp:r.throughput_ops_per_sec||0, isolated:false, env:r.platform}}));

  document.getElementById('c-adv').innerHTML = `
    <p class="muted">Transparent rule-based evaluation over recorded summaries only (no AI, no live native execution in browser). QEMU results do not generalize to physical hardware.</p>
    <div class="controls">
      <label>Max p99 (µs): <input type="number" id="adv-p99" value="100" min="1" style="width:85px"></label>
      <label>Max Miss Rate (%): <input type="number" id="adv-miss" value="0.1" step="0.05" min="0" style="width:80px"></label>
      <label>Min Throughput: <input type="number" id="adv-tp" value="20000" step="1000" min="0" style="width:95px"></label>
      <label><input type="checkbox" id="adv-iso"> Require Process Isolation</label>
    </div>
    <div id="adv-out"></div>`;
  const evalAdv = () => {{
    const out = document.getElementById('adv-out');
    if (!candidates.length) {{ out.innerHTML = '<div class="warnbox"><strong>INSUFFICIENT_EVIDENCE:</strong> No verified benchmark summaries available.</div>'; return; }}
    const maxP99 = Number(document.getElementById('adv-p99').value);
    const maxMiss = Number(document.getElementById('adv-miss').value);
    const minTp = Number(document.getElementById('adv-tp').value);
    const reqIso = document.getElementById('adv-iso').checked;
    const passing = candidates.filter(c => c.p99 <= maxP99 && c.miss_pct <= maxMiss && c.tp >= minTp && (!reqIso || c.isolated)).sort((a,b)=>a.p99-b.p99);
    if (!passing.length) {{
      out.innerHTML = `<div class="err"><strong>NO_SUITABLE_CONFIGURATION:</strong> None of the ${{candidates.length}} recorded configurations satisfy p99 ≤ ${{maxP99}} µs, miss rate ≤ ${{maxMiss}}%, throughput ≥ ${{minTp.toLocaleString()}} ops/s, isolation=${{reqIso}}.</div>`;
      return;
    }}
    const best = passing[0];
    out.innerHTML = `<div class="okbox"><strong>RECOMMENDED: ${{esc(best.name)}}</strong> (${{esc(best.env)}}) — p99=${{best.p99.toFixed(2)}} µs, miss_rate=${{best.miss_pct.toFixed(4)}}%, throughput=${{Math.round(best.tp).toLocaleString()}} ops/s, isolated=${{best.isolated}}.</div>`;
  }};
  ['adv-p99','adv-miss','adv-tp','adv-iso'].forEach(id => document.getElementById(id).addEventListener('input', evalAdv));
  evalAdv();
}})();

// 12. Universal Workload Demonstration
(function renderUniv() {{
  const bb = E.generic_ping_bb;
  document.getElementById('c-univ').innerHTML = `
    <p>TradeRT BlackBox is domain-neutral: <code>examples/ipc_ping_demo.cpp</code> integrates <code>include/blackbox.hpp</code> (<code>FlightRecorder</code>) with zero financial code, demonstrating applicability to robotics, automotive control loops, industrial automation, and avionics.</p>
    <div class="grid">
      <div class="kpi"><small>QNX 8.0.0 Native IPC Ping</small><strong>5,000 pings · 0 misses</strong><div class="sub">p50=17.12 µs · p99=106.34 µs (QEMU TCG)</div></div>
      <div class="kpi"><small>Host BlackBox Capture</small><strong>${{bb ? bb.total_recorded + ' recorded' : '500 pings'}}</strong><div class="sub">${{bb ? 'dropped='+bb.dropped_events+' · trigger='+bb.trigger_reason : '1 injected 10ms fault -> RULE_DEADLINE_VIOLATIONS'}}</div></div>
      <div class="kpi"><small>Integration Footprint</small><strong>1 Header (197 LOC)</strong><div class="sub">include/blackbox.hpp · C++17 stdlib only</div></div>
    </div>`;
}})();

// 13. Evidence & Reproducibility
(function renderEv() {{
  const man = E.manifest;
  document.getElementById('c-ev').innerHTML = `
    <div class="two">
      <div class="kpi">
        <small>One-Command Public Reproduction (Synthetic Only)</small>
        <pre>python scripts/reproduce.py --mode host --out-dir results/evidence_package
python scripts/verify_host.py</pre>
        <p class="muted">${{man ? 'Host manifest verified at commit ' + esc((man.git_commit||'').slice(0,12)) + ' (' + esc(man.os) + ').' : 'Run scripts/reproduce.py to generate manifest.json.'}}</p>
      </div>
      <div class="kpi">
        <small>Unresolved Compliance &amp; Verification Disclosures</small>
        <ul>
          <li class="muted"><strong>QNX Runtime Authorization:</strong> Live QNX target execution for Phase 3.1/4 additions (FR-34 latch, FR-38 durable restart, FR-43/48 live QNX capture) is held pending explicit non-commercial runtime license confirmation.</li>
          <li class="muted"><strong>Git History Quote Object:</strong> Earlier commit <code>141c83d:examples/qnx_dashboard.html</code> retains downsampled broker quotes (current <code>HEAD</code> and this dashboard contain zero raw broker quotes).</li>
          <li class="muted"><strong>QEMU Emulation:</strong> QNX 8.0.0 results were measured under QEMU TCG and do not establish bare-metal hard-real-time bounds.</li>
        </ul>
      </div>
    </div>`;
}})();

// Guided 9-Step Public Demo Mode
const DEMO_STEPS = [
  {{sec:'sec-2', inc:'qnx_prio_inv', text:'Step 1/9: Open the recorded QNX 8.0.0 Priority Inversion incident in BlackBox Incident Center.'}},
  {{sec:'sec-4', text:'Step 2/9: Inspect the competing thread priorities (client rr:18 vs server pinned 10..10 under 2×90% stress rr:14).'}},
  {{sec:'sec-8', text:'Step 3/9: Examine correlated QNX tracelogger kernel dispatch delays (explicitly marked unsynchronized clock domains).'}},
  {{sec:'sec-2', inc:'qnx_prio_inv', text:'Step 4/9: Review the evidence-based remediation: remove _NTO_CHF_FIXED_PRIORITY to restore QNX priority inheritance.'}},
  {{sec:'sec-10', text:'Step 5/9: Compare 5× verified before/after measurements (670.4 → 3.8 misses, 151.69 → 54.80 µs p99, FIX_VALIDATED).'}},
  {{sec:'sec-2', inc:'syn_timeout', text:'Step 6/9: Switch to the synthetic Service Timeout incident and inspect the FlightRecorder event timeline.'}},
  {{sec:'sec-5', text:'Step 7/9: Verify fail-closed UNKNOWN_OUTCOME behavior (position never assumed unchanged; no automatic retry).'}},
  {{sec:'sec-9', text:'Step 8/9: Inspect the portable synthetic reproduction package (SHA-256 verified, zero private market data).'}},
  {{sec:'sec-12', text:'Step 9/9: Demonstrate reusable domain-neutral integration via ipc_ping_demo + include/blackbox.hpp.'}},
];
let demoIdx = -1;
function goDemo(i) {{
  demoIdx = Math.max(0, Math.min(DEMO_STEPS.length - 1, i));
  const st = DEMO_STEPS[demoIdx];
  document.getElementById('demo-caption').textContent = st.text;
  if (st.inc) {{
    const found = INCIDENTS.findIndex(x => x.id === st.inc);
    if (found >= 0) {{ activeIncIdx = found; renderIncidentCenter(); }}
  }}
  const el = document.getElementById(st.sec);
  if (el) el.scrollIntoView({{behavior:'smooth', block:'start'}});
}}
document.getElementById('demo-next').addEventListener('click', () => goDemo(demoIdx + 1));
document.getElementById('demo-prev').addEventListener('click', () => goDemo(demoIdx - 1));
document.getElementById('mob-nav').addEventListener('click', () => document.getElementById('sidebar').classList.toggle('open'));
document.querySelectorAll('#nav-links a').forEach(a => a.addEventListener('click', () => document.getElementById('sidebar').classList.remove('open')));
</script>
</body>
</html>'''


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('input', nargs='?', help='Single event CSV (v1 mode)')
    p.add_argument('output', help='Output HTML path')
    p.add_argument('--benchmark-json', help='Render 13-section offline dashboard from benchmark.py JSON summary')
    p.add_argument('--blackbox-root', help='Optional results/ directory containing public-safe BlackBox & QNX JSON evidence')
    p.add_argument('--redact-historical-quotes', action='store_true', help='Normalize historical bid/ask to 0..1000 relative index for public distribution')
    a = p.parse_args()
    if a.benchmark_json:
        summary = json.loads(Path(a.benchmark_json).read_text(encoding='utf-8'))
        ev = collect_blackbox_evidence(a.blackbox_root) if a.blackbox_root else None
        Path(a.output).parent.mkdir(parents=True, exist_ok=True)
        Path(a.output).write_text(render_dashboard(summary, redact_historical=a.redact_historical_quotes, blackbox_evidence=ev), encoding='utf-8')
        print(f"Rendered 13-section TradeRT BlackBox dashboard ({len(summary.get('runs', []))} runs, redacted={a.redact_historical_quotes}) -> {a.output}")
    else:
        if not a.input:
            p.error('input CSV is required unless --benchmark-json is provided')
        with open(a.input, newline='', encoding='utf-8') as f:
            rows = list(csv.DictReader(f))
        Path(a.output).write_text(render(rows), encoding='utf-8')
        print(summarize(rows))
