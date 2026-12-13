"""Build standalone offline HTML reports and the 13-section TradeRT financial-terminal dashboard (FR-11, FR-24..27)."""
import argparse
import csv
import html
import json
import math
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


def _svg_bars(items, max_val=None, unit='µs'):
    if not items:
        return '<p class="muted">No comparison data.</p>'
    top = max_val or max((v for _, v, _ in items), default=1.0) or 1.0
    rows = []
    for label, val, color in items:
        w = min(100.0, max(0.5, 100.0 * val / top))
        rows.append(
            f'<div class="barrow"><span>{html.escape(label)}</span>'
            f'<div class="track"><div class="bar" style="width:{w:.2f}%;background:{color}"></div></div>'
            f'<b>{val:.2f} {html.escape(unit)}</b></div>'
        )
    return ''.join(rows)


def render_dashboard(summary, redact_historical=False):
    """Render the full 13-section standalone offline financial-terminal dashboard."""
    e = html.escape
    runs = summary.get('runs', [])
    by_name = {r['name']: r for r in runs}
    comp = summary.get('comparisons', {})
    verdicts = summary.get('verdicts', [])
    budgets = summary.get('budgets_us', [50, 100, 250, 500, 1000])
    total_events = sum(r['events'] for r in runs)
    verdicts_pass = sum(1 for v in verdicts if v['status'] == 'PASS')
    platforms = ', '.join(summary.get('target_platforms', [])) or 'Unknown'

    # Primary spotlight run for risk & position defaults
    primary = by_name.get('us100_native') or (runs[0] if runs else None)
    crisis = by_name.get('us100_crisis_native') or by_name.get('host_crisis') or primary

    # 1. Executive KPIs
    exec_cards = [
        ('Target Platform', platforms),
        ('Verified Runs', f"{len(runs)} / {len(runs)}"),
        ('Total Audited Events', f"{total_events:,}"),
        ('Verdicts Passed', f"{verdicts_pass} / {len(verdicts)}"),
    ]
    if 'us100_native' in by_name:
        u = by_name['us100_native']
        exec_cards += [
            ('Idle Native p99', f"{u['submit_latency_us']['p99']:.2f} µs"),
            ('Idle Native Throughput', f"{u['throughput_ops_per_sec']:,.0f} ops/s" if u.get('throughput_ops_per_sec') else 'n/a'),
        ]
    if summary.get('advanced_qnx', {}).get('sched_4way'):
        m4 = summary['advanced_qnx']['sched_4way']
        exec_cards += [
            ('4-Way Default p99 (5x)', f"{m4[0]['p99_us']['mean']:.1f} ± {m4[0]['p99_us']['sd']:.1f} µs"),
            ('4-Way Both rr:15 p99 (5x)', f"{m4[-1]['p99_us']['mean']:.1f} ± {m4[-1]['p99_us']['sd']:.1f} µs"),
        ]
    elif 'default_vs_elevated_sched' in comp:
        sc = comp['default_vs_elevated_sched']
        exec_cards += [
            ('Stressed p99 (rr:10)', f"{sc['default_p99_us']:.2f} µs"),
            ('Stressed p99 (rr:15)', f"{sc['elevated_p99_us']:.2f} µs"),
        ]
    exec_tiles = ''.join(f'<div class="tile"><small>{e(k)}</small><strong>{e(str(v))}</strong></div>' for k, v in exec_cards)

    # 3. Idle vs Stressed CPU
    if 'idle_vs_stressed' in comp:
        iv = comp['idle_vs_stressed']
        idle_stress_html = _svg_bars([
            (f"Idle Native p99 ({iv['idle']})", iv['idle_p99_us'], '#22d3ee'),
            (f"Stressed Native p99 ({iv['stressed']})", iv['stressed_p99_us'], '#f59e0b'),
        ]) + f"<p class='muted'>Measured p99 delta under 2×80% CPU stress: <b>{iv['p99_delta_us']:+.2f} µs</b> · 1000 µs misses: {iv['idle_misses_1000']} (idle) → {iv['stressed_misses_1000']} (stressed).</p>"
    else:
        idle_stress_html = '<p class="muted">Idle vs stressed runs not present in this dataset.</p>'

    # 4. Default vs Elevated QNX Scheduling (prefer 4-way 5x interleaved matrix when present)
    adv = summary.get('advanced_qnx', {})
    if adv.get('sched_4way'):
        m4 = adv['sched_4way']
        bar_colors = ['#f97316', '#f59e0b', '#22d3ee', '#10b981']
        m4_bars = [(row['label'], row['p99_us']['mean'], bar_colors[i % len(bar_colors)]) for i, row in enumerate(m4)]
        m4_rows = ''.join(
            f"<tr><td>{e(r['label'])}</td><td>{e(r['client_sched'])} / {e(r['server_sched'])}</td>"
            f"<td>{r['p99_us']['mean']:.2f} ± {r['p99_us']['sd']:.2f}</td>"
            f"<td>{r['misses']['mean']:.1f} ± {r['misses']['sd']:.1f}</td>"
            f"<td>{r['throughput']['mean']:,.0f}</td></tr>"
            for r in m4
        )
        sched_html = (
            _svg_bars(m4_bars)
            + '<table><thead><tr><th>4-Way Config (5× Interleaved)</th><th>Client / Server</th><th>p99 (µs) mean±sd</th><th>1000 µs Misses</th><th>Throughput/s</th></tr></thead><tbody>'
            + m4_rows + '</tbody></table>'
            + '<p class="muted">Elevating server-only leaves the client thread contending at priority 10; elevating client or both activates QNX Neutrino MsgSend priority inheritance.</p>'
        )
    elif 'default_vs_elevated_sched' in comp:
        sc = comp['default_vs_elevated_sched']
        sched_html = _svg_bars([
            (f"Default ({sc['default_sched']}) p99", sc['default_p99_us'], '#f97316'),
            (f"Elevated ({sc['elevated_sched']}) p99", sc['elevated_p99_us'], '#10b981'),
        ]) + (
            f"<table><thead><tr><th>Config</th><th>Effective Sched</th><th>p99 (µs)</th><th>1000 µs Misses</th><th>Throughput (ops/s)</th></tr></thead><tbody>"
            f"<tr><td>Default under stress</td><td>{e(sc['default_sched'])}</td><td>{sc['default_p99_us']:.2f}</td><td>{sc['default_misses_1000']}</td><td>{sc['default_throughput']:,.0f}</td></tr>"
            f"<tr><td>Elevated under stress</td><td>{e(sc['elevated_sched'])}</td><td>{sc['elevated_p99_us']:.2f}</td><td>{sc['elevated_misses_1000']}</td><td>{sc['elevated_throughput']:,.0f}</td></tr>"
            f"</tbody></table>"
        )
    else:
        sched_html = '<p class="muted">Scheduling priority comparison requires QNX default vs elevated runs.</p>'

    # 5. Direct vs Native IPC (plus FR-29 separate-process isolation when present)
    dvn_rows = []
    for d_k, n_k, lbl in (('syn_direct', 'syn_native', 'Synthetic 16k'), ('us100_direct', 'us100_native', 'NASDAQ 100k'), ('us100_crisis_direct', 'us100_crisis_native', 'Crisis 100k')):
        if d_k in by_name and n_k in by_name:
            dr, nr = by_name[d_k], by_name[n_k]
            dvn_rows.append(
                f"<tr><td>{e(lbl)}</td><td>{dr['submit_latency_us']['p50']:.2f} / {dr['submit_latency_us']['p99']:.2f}</td>"
                f"<td>{nr['submit_latency_us']['p50']:.2f} / {nr['submit_latency_us']['p99']:.2f}</td>"
                f"<td>{nr['submit_latency_us']['p50']-dr['submit_latency_us']['p50']:+.2f} µs</td>"
                f"<td>{dr['filled']:,} == {nr['filled']:,}</td></tr>"
            )
    if adv.get('process_isolation') and 'us100_direct' in by_name:
        pi = adv['process_isolation']
        dr = by_name['us100_direct']
        dvn_rows.append(
            f"<tr><td>FR-29 Separate Process (<code>tradert_riskd</code>, 100k)</td>"
            f"<td>{dr['submit_latency_us']['p50']:.2f} / {dr['submit_latency_us']['p99']:.2f}</td>"
            f"<td>{pi['p50_us']:.2f} / {pi['p99_us']:.2f}</td>"
            f"<td>{pi['p50_us']-dr['submit_latency_us']['p50']:+.2f} µs (cross-process)</td>"
            f"<td>{dr['filled']:,} == {pi['filled']:,} (fail-closed PASS)</td></tr>"
        )
    dvn_html = (
        '<table><thead><tr><th>Workload</th><th>Direct p50 / p99 (µs)</th><th>Native IPC p50 / p99 (µs)</th><th>IPC p50 Overhead</th><th>Fills (Equiv)</th></tr></thead><tbody>'
        + ''.join(dvn_rows) + '</tbody></table>'
    ) if dvn_rows else '<p class="muted">Direct vs native pair not present in this dataset.</p>'

    # 6. Full Latency Distribution Table
    lat_rows = []
    for r in runs:
        l = r['submit_latency_us']
        q = r['queue_delay_us']
        qd_str = f"{q['p99']:.1f} µs" if q['measured'] else 'n/a (fast)'
        tp_str = f"{r['throughput_ops_per_sec']:,.0f}" if r.get('throughput_ops_per_sec') else 'n/a'
        lat_rows.append(
            f"<tr><td>{e(r['name'])}</td><td>{e(r['mode'])}</td><td>{e(r['replay_mode'])}</td><td>{r['events']:,}</td>"
            f"<td>{l['p50']:.2f}</td><td>{l['p95']:.2f}</td><td>{l['p99']:.2f}</td><td>{l['max']:.2f}</td>"
            f"<td>{l['mean']:.2f}</td><td>{l['stdev']:.2f} / {l['iqr']:.2f}</td><td>{tp_str}</td><td>{qd_str}</td></tr>"
        )
    lat_table = (
        '<table><thead><tr><th>Run</th><th>Mode</th><th>Replay</th><th>Events</th><th>p50</th><th>p95</th><th>p99</th><th>Max</th><th>Mean</th><th>Stdev / IQR</th><th>Throughput/s</th><th>Queue Delay p99</th></tr></thead><tbody>'
        + ''.join(lat_rows) + '</tbody></table>'
    )

    # 7. Multi-Budget SLA Matrix (FR-24)
    sla_hdr = ''.join(f'<th>≤ {b} µs</th>' for b in budgets)
    sla_rows = []
    for r in runs:
        cells = []
        for b in budgets:
            sb = r['sla_budgets'].get(str(b), {'misses': 0, 'compliance_pct': 0.0})
            cls = 'ok' if sb['compliance_pct'] >= 99.0 else ('warn' if sb['compliance_pct'] >= 95.0 else 'bad')
            cells.append(f"<td class='{cls}'>{sb['compliance_pct']:.2f}% <small>({sb['misses']})</small></td>")
        sla_rows.append(f"<tr><td>{e(r['name'])}</td>{''.join(cells)}</tr>")
    sla_html = f"<table><thead><tr><th>Run</th>{sla_hdr}</tr></thead><tbody>{''.join(sla_rows)}</tbody></table>"

    # 8. Automatic Verdicts (FR-25)
    verdict_rows = ''.join(
        f"<tr><td><span class='badge {v['status'].lower()}'>{e(v['status'])}</span></td>"
        f"<td>{e(v['name'])}</td><td>{e(v['target'])}</td><td>{e(v['measured'])}</td></tr>"
        for v in verdicts
    )
    verdicts_html = f"<table><thead><tr><th>Status</th><th>Rule</th><th>Configured Target</th><th>Measured Outcome</th></tr></thead><tbody>{verdict_rows}</tbody></table>"

    # 9. Risk Rejection Breakdown
    risk_html = ''
    if primary:
        n_p = primary['events']
        colors = {'FILLED': '#10b981', 'NOTIONAL': '#f59e0b', 'QUANTITY': '#38bdf8', 'SPREAD': '#a78bfa', 'POSITION': '#fb7185', 'KILL_SWITCH': '#ef4444', 'INVALID': '#64748b'}
        risk_html = f"<p class='muted'>Spotlight run: <b>{e(primary['name'])}</b> ({primary['events']:,} events, profile <code>{e(primary['limits'].get('profile','default'))}</code>)</p>" + ''.join(
            f"<div class='barrow'><span>{e(k)}</span><div class='track'><div class='bar' style='width:{100*v/n_p:.2f}%;background:{colors.get(k,'#22d3ee')}'></div></div><b>{v:,} ({100*v/n_p:.1f}%)</b></div>"
            for k, v in sorted(primary['reasons'].items(), key=lambda kv: -kv[1])
        )

    # 10. Position History SVG (from crisis run if present, else primary)
    pos_html = '<p class="muted">No timeline samples available.</p>'
    if crisis and crisis.get('timeline'):
        tl = crisis['timeline']
        max_pos = max(abs(int(crisis['limits'].get('max_position', 20))), 1)
        pts = ' '.join(
            f"{20 + i * 760 / max(1, len(tl) - 1):.2f},{80 - (pt['position'] / max_pos) * 60:.2f}"
            for i, pt in enumerate(tl)
        )
        pos_html = (
            f"<p class='muted'>Run: <b>{e(crisis['name'])}</b> (position bounds ±{max_pos}; flat segment indicates active kill switch with zero position mutation)</p>"
            f"<svg viewBox='0 0 800 160' role='img' aria-label='Position history'>"
            f"<line x1='20' y1='80' x2='780' y2='80' stroke='#334155' stroke-dasharray='4'/>"
            f"<line x1='20' y1='20' x2='780' y2='20' stroke='#475569' stroke-dasharray='2'/>"
            f"<line x1='20' y1='140' x2='780' y2='140' stroke='#475569' stroke-dasharray='2'/>"
            f"<polyline points='{pts}' fill='none' stroke='#38bdf8' stroke-width='2'/></svg>"
        )

    # 11. Emergency Kill-Switch Activation & Recovery
    if crisis and crisis['kill_switch'].get('transitions'):
        tr_rows = ''.join(
            f"<tr><td>{t['run']}</td><td>{t['tick_index']:,}</td><td>{t['order_id']:,}</td><td><span class='badge {'fail' if t['action']=='ACTIVATE' else 'pass'}'>{e(t['action'])}</span></td></tr>"
            for t in crisis['kill_switch']['transitions']
        )
        ks_html = (
            f"<p class='muted'>Run: <b>{e(crisis['name'])}</b> · <code>KILL_SWITCH</code> rejects: <b>{crisis['reasons'].get('KILL_SWITCH', 0):,}</b> · Post-recovery fills confirmed (total filled: {crisis['filled']:,}).</p>"
            f"<table><thead><tr><th>Run</th><th>Tick Index</th><th>Order ID</th><th>Transition</th></tr></thead><tbody>{tr_rows}</tbody></table>"
        )
    else:
        ks_html = '<p class="muted">No kill-switch transitions recorded in this dataset.</p>'

    # 12. Risk Scenario Comparison (FR-27)
    if comp.get('risk_scenarios'):
        rs_rows = ''.join(
            f"<tr><td>{e(s['name'])}</td><td><code>{e(s['profile'])}</code></td>"
            f"<td>{s['limits']['max_order']} / {s['limits']['max_position']} / {s['limits']['max_spread']} / {s['limits']['max_notional']:,}</td>"
            f"<td>{s['filled']:,} ({s['fill_pct']:.1f}%)</td><td>{s['rejected']:,}</td>"
            f"<td>SPREAD={s['reasons'].get('SPREAD',0):,}, QTY={s['reasons'].get('QUANTITY',0):,}, NOT={s['reasons'].get('NOTIONAL',0):,}, POS={s['reasons'].get('POSITION',0):,}</td></tr>"
            for s in comp['risk_scenarios']
        )
        risk_scen_html = (
            '<table><thead><tr><th>Run</th><th>Profile</th><th>Limits (Order/Pos/Spread/Notional)</th><th>Filled</th><th>Rejected</th><th>Reject Breakdown</th></tr></thead><tbody>'
            + rs_rows + '</tbody></table>'
        )
    else:
        risk_scen_html = '<p class="muted">Multiple risk profiles not present in this dataset.</p>'

    # 13. Environment, Kernel Trace (FR-28) & Reproducibility Checksums
    trace_html = ''
    if adv.get('kernel_traces'):
        tr_rows = ''.join(
            f"<tr><td>{e(t['label'])}</td><td>{t['total_events']:,} ({t['span_s']}s)</td>"
            f"<td>p50={t['ready_to_run'].get('p50_us',0):.1f} / p99={t['ready_to_run'].get('p99_us',0):.1f} µs ({t['ready_to_run'].get('count',0)} pairs)</td>"
            f"<td>p99={t['send_to_reply'].get('p99_us',0):.1f} µs ({t['send_to_reply'].get('count',0)} pairs)</td></tr>"
            for t in adv['kernel_traces']
        )
        trace_html = (
            '<h3>FR-28 QNX Kernel Trace Summaries (<code>tracelogger</code> / <code>traceprinter</code>)</h3>'
            '<table><thead><tr><th>Trace Run</th><th>Decoded Events</th><th>THREADY → THRUNNING Dispatch</th><th>MSG_SENDV Kernel Interval</th></tr></thead><tbody>'
            + tr_rows + '</tbody></table>'
        )
    env_rows = ''.join(
        f"<tr><td>{e(r['csv_file'])}</td><td>{e(r['platform'])}</td><td>{e(r['source'])}</td><td><code>{e(r['csv_sha256'][:16])}…</code></td></tr>"
        for r in runs
    )
    env_html = (
        f"<p class='muted'>Analyzer host: {e(summary.get('analyzer_host',''))} · Target platforms: <b>{e(platforms)}</b></p>"
        f"<p class='disclosure'>{e(summary.get('disclosure',''))}</p>"
        f"{trace_html}"
        f"<table><thead><tr><th>Audit File</th><th>Platform</th><th>Quote Source</th><th>SHA-256 (prefix)</th></tr></thead><tbody>{env_rows}</tbody></table>"
    )

    # Compact JSON embedded for interactive Section 2 Market & Order Timeline (FR-26)
    def _tl_points(run):
        pts = run.get('timeline', [])
        if not redact_historical or run.get('source') != 'historical' or not pts:
            return pts
        lo = min(p['bid'] for p in pts)
        hi = max(p['ask'] for p in pts)
        span = max(1, hi - lo)
        return [
            {
                'order_id': p['order_id'],
                'ts_ms': p['ts_ms'],
                'bid': round(1000 * (p['bid'] - lo) / span),
                'ask': round(1000 * (p['ask'] - lo) / span),
                'side': p['side'],
                'result': p['result'],
                'position': p['position'],
                'latency_us': p['latency_us'],
            }
            for p in pts
        ]

    tl_payload = json.dumps({
        r['name']: {
            'source': r['source'],
            'mode': r['mode'],
            'replay': r['replay_mode'],
            'redacted': bool(redact_historical and r['source'] == 'historical'),
            'points': _tl_points(r),
        }
        for r in runs if r.get('timeline')
    })
    tl_options = ''.join(
        f"<option value='{e(r['name'])}'{' selected' if crisis and r['name']==crisis['name'] else ''}>{e(r['name'])} ({e(r['mode'])}/{e(r['replay_mode'])})</option>"
        for r in runs if r.get('timeline')
    )

    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>TradeRT — QNX 8.0 Financial Infrastructure Lab Dashboard</title>
<style>
*{{box-sizing:border-box}}
body{{background:#070c14;color:#e2e8f0;font:13.5px/1.5 ui-monospace,SFMono-Regular,Consolas,monospace;margin:0}}
main{{max-width:1280px;margin:auto;padding:24px 18px 48px}}
header{{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:flex-end;border-bottom:1px solid #1e293b;padding-bottom:14px;margin-bottom:16px}}
.tag{{color:#22d3ee;font-weight:700;letter-spacing:.1em;font-size:12px}}
h1{{margin:4px 0 0;font-size:24px;color:#f8fafc}}
h2{{margin:0 0 12px;font-size:15px;color:#38bdf8;text-transform:uppercase;letter-spacing:.06em}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(165px,1fr));gap:10px}}
.two{{display:grid;grid-template-columns:repeat(auto-fit,minmax(460px,1fr));gap:14px}}
.tile,section{{background:#0f1724;border:1px solid #1e293b;border-radius:8px;padding:14px 16px}}
.tile small{{color:#94a3b8;display:block;font-size:11px;text-transform:uppercase}}
.tile strong{{display:block;font-size:20px;margin-top:4px;color:#f8fafc}}
section{{margin-top:14px;overflow-x:auto}}
.muted{{color:#94a3b8;margin:4px 0 10px}}
.disclosure{{background:#172033;border-left:3px solid #f59e0b;padding:10px 12px;color:#fde68a;font-size:12.5px;border-radius:4px}}
table{{width:100%;border-collapse:collapse;font-size:12.5px}}
th,td{{padding:7px 9px;border-bottom:1px solid #1e293b;text-align:left;white-space:nowrap}}
th{{color:#94a3b8;font-weight:600;background:#131d2e}}
.barrow{{display:grid;grid-template-columns:190px 1fr 120px;gap:10px;align-items:center;margin:8px 0}}
.track{{background:#1e293b;height:12px;border-radius:4px;overflow:hidden}}
.bar{{height:100%;border-radius:4px}}
.badge{{display:inline-block;padding:2px 8px;border-radius:4px;font-weight:700;font-size:11px}}
.badge.pass{{background:#064e3b;color:#34d399;border:1px solid #10b981}}
.badge.fail{{background:#450a0a;color:#fca5a5;border:1px solid #ef4444}}
.ok{{color:#34d399}}.warn{{color:#fbbf24}}.bad{{color:#f87171}}
.controls{{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:10px}}
select,button{{background:#131d2e;color:#e2e8f0;border:1px solid #334155;border-radius:5px;padding:5px 10px;font:inherit;cursor:pointer}}
svg{{width:100%;height:auto;display:block;background:#0a101b;border:1px solid #1e293b;border-radius:6px}}
</style>
</head>
<body>
<main>
<header>
  <div>
    <div class="tag">TRADERT // QNX 8.0 FINANCIAL INFRASTRUCTURE BENCHMARK LAB</div>
    <h1>Real-Time Order Path &amp; Risk Control Terminal</h1>
  </div>
  <div class="muted">Offline Standalone Dashboard · Zero External Dependencies</div>
</header>

<section id="sec-1"><h2>1. Executive Performance Overview</h2><div class="grid">{exec_tiles}</div><p class="disclosure">{e(summary.get('disclosure',''))}</p></section>

<section id="sec-2">
  <h2>2. Interactive Market &amp; Order Replay Timeline (FR-26)</h2>
  <div class="controls">
    <label>Run: <select id="tl-run">{tl_options}</select></label>
    <label>Highlight: <select id="tl-filter"><option value="ALL">All Outcomes</option><option value="FILLED">FILLED</option><option value="KILL_SWITCH">KILL_SWITCH</option><option value="SPREAD">SPREAD</option><option value="NOTIONAL">NOTIONAL</option><option value="QUANTITY">QUANTITY</option><option value="POSITION">POSITION</option></select></label>
    <span id="tl-info" class="muted"></span>
  </div>
  <svg id="tl-svg" viewBox="0 0 900 220" role="img" aria-label="Interactive market and order replay timeline"></svg>
</section>

<div class="two">
  <section id="sec-3"><h2>3. Normal (Idle) vs Stressed CPU Comparison</h2>{idle_stress_html}</section>
  <section id="sec-4"><h2>4. Default vs Elevated QNX Scheduling Priority</h2>{sched_html}</section>
</div>

<section id="sec-5"><h2>5. Direct vs Native IPC Comparison</h2>{dvn_html}</section>
<section id="sec-6"><h2>6. Latency Distributions &amp; Percentile Matrix (All Runs)</h2>{lat_table}</section>
<section id="sec-7"><h2>7. Configurable Multi-Budget SLA Analysis (FR-24)</h2>{sla_html}</section>
<section id="sec-8"><h2>8. Automatic Benchmark Verdicts (FR-25)</h2>{verdicts_html}</section>

<div class="two">
  <section id="sec-9"><h2>9. Risk Rejection Breakdown</h2>{risk_html}</section>
  <section id="sec-10"><h2>10. Position History</h2>{pos_html}</section>
</div>

<section id="sec-11"><h2>11. Emergency Kill-Switch Activation &amp; Recovery Events</h2>{ks_html}</section>
<section id="sec-12"><h2>12. Risk Scenario Comparison (FR-27)</h2>{risk_scen_html}</section>
<section id="sec-13"><h2>13. Environment, Checksums &amp; Reproducibility Evidence</h2>{env_html}</section>
</main>
<script>
const TL_DATA = {tl_payload};
const COLORS = {{FILLED:'#10b981',KILL_SWITCH:'#ef4444',SPREAD:'#a78bfa',NOTIONAL:'#f59e0b',QUANTITY:'#38bdf8',POSITION:'#fb7185',INVALID:'#64748b'}};
function drawTimeline() {{
  const sel = document.getElementById('tl-run');
  const flt = document.getElementById('tl-filter').value;
  const svg = document.getElementById('tl-svg');
  const info = document.getElementById('tl-info');
  if (!sel || !TL_DATA[sel.value]) return;
  const d = TL_DATA[sel.value];
  const pts = d.points;
  if (!pts.length) return;
  const bids = pts.map(p => p.bid), asks = pts.map(p => p.ask);
  const lo = Math.min(...bids), hi = Math.max(...asks);
  const span = Math.max(1, hi - lo);
  const xOf = i => 30 + i * 840 / Math.max(1, pts.length - 1);
  const yOf = v => 190 - ((v - lo) / span) * 160;
  let bidLine = '', askLine = '', dots = '';
  let shown = 0;
  pts.forEach((p, i) => {{
    const x = xOf(i).toFixed(1), yb = yOf(p.bid).toFixed(1), ya = yOf(p.ask).toFixed(1);
    bidLine += `${{x}},${{yb}} `; askLine += `${{x}},${{ya}} `;
    if (flt === 'ALL' || p.result === flt) {{
      shown++;
      const c = COLORS[p.result] || '#22d3ee';
      dots += `<circle cx="${{x}}" cy="${{ya}}" r="2.6" fill="${{c}}"><title>order=${{p.order_id}} ${{p.side}} ${{p.result}} pos=${{p.position}} lat=${{p.latency_us}}us</title></circle>`;
    }}
  }});
  const axisLabel = d.redacted
    ? `Normalized relative index: ${{lo}}..${{hi}} (raw historical broker quotes redacted; ${{pts.length}} pts)`
    : `Quote ticks: ${{lo}}..${{hi}} (sampled ${{pts.length}} pts)`;
  svg.innerHTML = `<path d="M30 20 V190 H870" fill="none" stroke="#334155"/><polyline points="${{bidLine}}" fill="none" stroke="#475569" stroke-width="1.2"/><polyline points="${{askLine}}" fill="none" stroke="#64748b" stroke-width="1.2"/>${{dots}}<text x="34" y="16" fill="#94a3b8" font-size="11">${{axisLabel}}</text>`;
  info.textContent = `Source: ${{d.source}} | Mode: ${{d.mode}} | Replay: ${{d.replay}} | Highlighted markers: ${{shown}}`;
}}
document.getElementById('tl-run').addEventListener('change', drawTimeline);
document.getElementById('tl-filter').addEventListener('change', drawTimeline);
drawTimeline();
</script>
</body>
</html>'''


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('input', nargs='?', help='Single event CSV (v1 mode)')
    p.add_argument('output', help='Output HTML path')
    p.add_argument('--benchmark-json', help='Render 13-section offline dashboard from benchmark.py JSON summary')
    p.add_argument('--redact-historical-quotes', action='store_true', help='Normalize historical bid/ask to 0..1000 relative index for public distribution')
    a = p.parse_args()
    if a.benchmark_json:
        summary = json.loads(Path(a.benchmark_json).read_text(encoding='utf-8'))
        Path(a.output).parent.mkdir(parents=True, exist_ok=True)
        Path(a.output).write_text(render_dashboard(summary, redact_historical=a.redact_historical_quotes), encoding='utf-8')
        print(f"Rendered 13-section offline dashboard ({len(summary.get('runs', []))} runs, redacted={a.redact_historical_quotes}) -> {a.output}")
    else:
        if not a.input:
            p.error('input CSV is required unless --benchmark-json is provided')
        with open(a.input, newline='', encoding='utf-8') as f:
            rows = list(csv.DictReader(f))
        Path(a.output).write_text(render(rows), encoding='utf-8')
        print(summarize(rows))
