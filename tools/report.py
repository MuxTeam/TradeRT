"""Build an offline HTML report from a single TradeRT event CSV."""
import argparse,csv,html,math,statistics
from collections import Counter
from pathlib import Path

def percentile(xs,p):return xs[max(0,math.ceil(len(xs)*p)-1)]
def summarize(rows):
    if not rows:raise ValueError('No events')
    meta={tuple(r[k] for k in ('platform','mode','source','budget_us')) for r in rows}
    if len(meta)!=1:raise ValueError('Mixed run metadata')
    platform,mode,source,budget=meta.pop();xs=sorted(int(r['latency_ns'])/1000 for r in rows)
    reasons=Counter(r['result'] for r in rows);miss=sum(int(r['deadline_miss']) for r in rows)
    return dict(platform=platform,mode=mode,source=source,budget=budget,n=len(rows),filled=reasons['FILLED'],miss=miss,p50=percentile(xs,.5),p95=percentile(xs,.95),p99=percentile(xs,.99),maximum=xs[-1],reasons=reasons)
def render(rows):
    s=summarize(rows);e=html.escape; n=s['n']; rejected=n-s['filled'];
    cards=[('Orders',n),('Filled',s['filled']),('Rejected',rejected),('Budget misses',s['miss']),('p50',f"{s['p50']:.3f} µs"),('p95',f"{s['p95']:.3f} µs"),('p99',f"{s['p99']:.3f} µs"),('Max',f"{s['maximum']:.3f} µs")]
    tiles=''.join(f'<div class="tile"><small>{k}</small><strong>{v}</strong></div>' for k,v in cards)
    bars=''.join(f'<div class="barrow"><span>{e(k)}</span><div class="track"><div class="bar" style="width:{100*v/n:.2f}%"></div></div><b>{v}</b></div>' for k,v in sorted(s['reasons'].items()))
    sample=rows[:250];ys=[int(r['latency_ns'])/1000 for r in sample];top=max(max(ys),1e-9);points=' '.join(f'{20+i*760/max(1,len(ys)-1):.2f},{145-y/top*125:.2f}' for i,y in enumerate(ys))
    table=''.join('<tr>'+''.join(f'<td>{e(r[k])}</td>' for k in ('order_id','side','qty','result','position','latency_ns'))+'</tr>' for r in rows[:24])
    return f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>TradeRT benchmark</title><style>
    *{{box-sizing:border-box}}body{{background:#101722;color:#edf2f7;font:15px system-ui,sans-serif;margin:0}}main{{max-width:1050px;margin:auto;padding:32px 20px}}h1{{font-size:36px;margin:0}}h2{{font-size:19px}}p,small{{color:#a9b9ca}}.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(155px,1fr));gap:12px}}.tile,section{{background:#192433;border:1px solid #304055;border-radius:12px;padding:18px}}strong{{display:block;font-size:25px;margin-top:8px}}section{{margin-top:16px;overflow:auto}}.barrow{{display:grid;grid-template-columns:110px 1fr 60px;gap:10px;align-items:center;margin:12px 0}}.track{{background:#344355;height:12px;border-radius:5px}}.bar{{height:100%;background:#4ed1b4;border-radius:5px}}table{{width:100%;border-collapse:collapse;text-align:left}}td,th{{padding:9px;border-bottom:1px solid #344355}}svg{{width:100%;height:auto}}.tag{{color:#4ed1b4;font-weight:bold}}</style><main>
    <div class="tag">TRADERT / BENCHMARK LAB</div><h1>Order-path performance</h1><p>{e(s['platform'])} · {e(s['mode'])} · {e(s['source'])} quotes · {e(s['budget'])} µs measurement budget</p><div class="grid">{tiles}</div><section><h2>Risk decisions</h2>{bars}</section><section><h2>Measured latency — first {len(sample)} orders</h2><p>Peak in chart: {top:.3f} µs. Full-run percentiles shown above.</p><svg viewBox="0 0 800 160" role="img" aria-label="Measured latency series"><path d="M20 20 V145 H780" fill="none" stroke="#718096"/><polyline points="{points}" fill="none" stroke="#4ed1b4" stroke-width="1.5"/></svg></section><section><h2>Order audit — first 24</h2><table><thead><tr><th>ID</th><th>Side</th><th>Qty</th><th>Result</th><th>Position</th><th>Latency (ns)</th></tr></thead><tbody>{table}</tbody></table></section><p>Simulated execution only. Latency covers submit-to-result including risk checks, and native IPC when selected; excludes CSV and exchange/network delays. Budget misses are observations, not enforced deadlines. No hard-real-time or profitability claims.</p></main></html>'''
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('input');p.add_argument('output');a=p.parse_args()
    with open(a.input,newline='',encoding='utf-8') as f:rows=list(csv.DictReader(f))
    Path(a.output).write_text(render(rows),encoding='utf-8');print(summarize(rows))
