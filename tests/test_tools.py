import csv
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from benchmark import analyze_directory, analyze_run, position_history, risk_metrics, run_host_suite
from import_mt5 import convert
from report import _summarize_meta_group, render, render_dashboard, summarize
from verify_run import FIELDS, compare, verify, verify_meta, verify_record_count, verify_summary


def _make_row(order_id=1, ts_ms=0, side='BUY', qty=5, bid=10000, ask=10002,
              result='FILLED', fill=10002, pos=5, lat=2000, budget=1000,
              platform='Linux', mode='direct', source='synthetic', run=1):
    miss = int(lat > budget * 1000)
    return dict(
        platform=platform, mode=mode, source=source, run=str(run),
        order_id=str(order_id), ts_ms=str(ts_ms), side=side, qty=str(qty),
        bid_ticks=str(bid), ask_ticks=str(ask), result=result,
        fill_ticks=str(fill), position=str(pos), latency_ns=str(lat),
        budget_us=str(budget), deadline_miss=str(miss),
    )


def _make_meta(rows, limits=None, replay_mode='fast', kill_at=-1, recover_at=-1):
    limits = limits or dict(profile='default', max_order=10, max_position=20, max_spread=10, max_notional=2000000)
    reasons = {k: 0 for k in ('FILLED', 'INVALID', 'SPREAD', 'QUANTITY', 'NOTIONAL', 'POSITION', 'KILL_SWITCH')}
    for r in rows:
        reasons[r['result']] += 1
    first = rows[0]
    return {
        'platform': first['platform'],
        'mode': first['mode'],
        'source': first['source'],
        'repeat': 1,
        'budget_us': int(first['budget_us']),
        'replay_mode': replay_mode,
        'limits': limits,
        'scheduling': {
            'requested_policy': 'default', 'requested_priority': -1,
            'effective_policy': 'rr' if first['platform'] == 'QNX' else 'default',
            'effective_priority': 10 if first['platform'] == 'QNX' else -1,
            'applied': False, 'note': 'test',
        },
        'stress': {'workers': 0, 'intensity': 50, 'duration_ms': 1000, 'elapsed_ms': 0, 'iterations': 0},
        'kill_switch': {'kill_at_tick': kill_at, 'recover_at_tick': recover_at, 'transitions': []},
        'summary': {
            'events': len(rows),
            'filled': reasons['FILLED'],
            'rejected': len(rows) - reasons['FILLED'],
            'budget_misses': sum(int(r['deadline_miss']) for r in rows),
            'wall_clock_ms': 1.0,
            'throughput_ops_per_sec': len(rows) * 1000.0,
            'reasons': reasons,
        },
        'submit_latency_ns': {'p50': 2000, 'p95': 2000, 'p99': 2000, 'max': 2000, 'mean': 2000.0},
        'queue_delay_ns': {'measured': replay_mode != 'fast', 'p50': 0, 'p95': 0, 'p99': 0, 'max': 0, 'mean': 0.0},
    }


class Tools(unittest.TestCase):
    def test_duplicate_and_gap_diagnostics(self):
        for order_id, cause in ((1, 'duplicate'), (3, 'gap')):
            with self.subTest(order_id=order_id):
                with self.assertRaisesRegex(ValueError, f'{cause}.*order_id: expected 2, found {order_id}'):
                    verify([_make_row(), _make_row(order_id, 1, pos=10)])

    def test_missing_last_record_and_extra_records(self):
        rows = [_make_row(), _make_row(2, 1, pos=10), _make_row(3, 0, run=2)]
        self.assertEqual(verify(rows), 3)
        with self.assertRaisesRegex(ValueError, 'audit row count: expected 4, found 3'):
            verify_record_count(rows, ticks=2, repeat=2)
        with self.assertRaisesRegex(ValueError, 'audit row count: expected 2, found 3'):
            verify_record_count(rows, ticks=1, repeat=2)
        with self.assertRaisesRegex(ValueError, 'run 1 row count: expected 1, found 2'):
            verify_record_count(rows, ticks=1, repeat=3)

    def test_summary_metric_tampering(self):
        rows = [_make_row(lat=1000), _make_row(2, 1, qty=11, result='QUANTITY', fill=0, lat=3000)]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'audit.csv'
            with path.open('w', newline='', encoding='utf-8') as stream:
                writer = csv.DictWriter(stream, fieldnames=FIELDS)
                writer.writeheader()
                writer.writerows(rows)
            run = analyze_run(path)
        self.assertTrue(verify_summary(rows, run))
        for field, expected, wrong in (
            ('events', 2, 3), ('processed', 2, 1), ('filled', 1, 2), ('rejected', 1, 0),
            ('fill_rate', 0.5, 0.9), ('rejection_rate', 0.5, 0.1), ('budget_violations', 0, 1),
            ('reasons.QUANTITY', 1, 2), ('rejection_reasons.QUANTITY.count', 1, 3),
            ('submit_latency_us.p50', 1.0, 2), ('submit_latency_us.p95', 3.0, 4),
            ('submit_latency_us.p99', 3.0, 7), ('submit_latency_us.max', 3.0, 5),
            ('submit_latency_us.mean', 2.0, 9), ('engine_submission_latency.p99', 3000, 3001),
        ):
            with self.subTest(field=field):
                changed = json.loads(json.dumps(run))
                obj = changed
                keys = field.split('.')
                for key in keys[:-1]:
                    obj = obj[key]
                obj[keys[-1]] = wrong
                with self.assertRaises(ValueError) as error:
                    verify_summary(rows, changed)
                self.assertIn(field, str(error.exception))
                self.assertIn(f'expected {expected}, found {wrong}', str(error.exception))

    def test_real_benchmark_verifier_cli_and_dataset_hash(self):
        root = Path(__file__).resolve().parents[1]
        exe = root / 'build/host' / ('tradert.exe' if sys.platform == 'win32' else 'tradert')
        if not exe.exists():
            self.skipTest(f'host binary not built at {exe}')
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            dataset = root / 'data/sample_ticks.csv'
            summary = run_host_suite(exe, dataset, out, repeat=2, sizes=[4, 8],
                                     run_id='trial', direct_only=True)
            audit = out / 'trial/size_4/host_direct.csv'
            path = out / 'trial/summary.json'
            cmd = [sys.executable, str(root / 'tools/verify_run.py'), str(audit),
                   '--summary', str(path), '--dataset', str(dataset)]
            result = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('Verified 8 events', result.stdout)
            metrics = summary['size_comparison'][0]['workloads']['host_direct']
            original = metrics['p99_us']
            metrics['p99_us'] = -1
            path.write_text(json.dumps(summary), encoding='utf-8')
            result = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            self.assertIn(f'size_comparison.4.host_direct.p99_us: expected {original}, found -1',
                          result.stderr)
            metrics['p99_us'] = original
            summary['dataset_sha256'] = '0' * 64
            path.write_text(json.dumps(summary), encoding='utf-8')
            result = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            self.assertIn('dataset_sha256: expected', result.stderr)
            self.assertIn(hashlib.sha256(dataset.read_bytes()).hexdigest(), result.stderr)
            self.assertIn("found '" + '0' * 64 + "'", result.stderr)

    def test_benchmark_process_failures(self):
        benchmark = Path(__file__).resolve().parents[1] / 'tools' / 'benchmark.py'
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            script, output = root / 'fake.py', root / 'summary.json'
            for code, status, message in (
                ('import time; time.sleep(10)', 'TIMEOUT', 'TIMEOUT after'),
                ('import sys; sys.exit(7)', 'ERROR', 'exited with code 7'),
                ('pass', 'ERROR', 'missing or empty audit CSV'),
            ):
                with self.subTest(status=status, message=message):
                    script.write_text(code, encoding='utf-8')
                    proc = subprocess.run([sys.executable, str(benchmark), 'run', '--exe', sys.executable,
                                           '--input', str(script), '--out-dir', folder, '--output', str(output),
                                           '--timeout-s', '0.1' if status == 'TIMEOUT' else '5'],
                                          capture_output=True, text=True, timeout=20)
                    self.assertNotEqual(proc.returncode, 0)
                    self.assertIn(message, proc.stderr)
                    result = json.loads(output.read_text(encoding='utf-8'))
                    self.assertEqual(result['status'], status)
                    self.assertIn(message, result['error'])

    def test_warmup_and_provenance(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            script = root / 'fixture.py'
            rows = [_make_row(lat=3000), _make_row(2, 1, lat=1000, pos=10)]
            script.write_text(f"""import csv, json, sys
from pathlib import Path
audit = Path(sys.argv[1])
rows = {rows!r}
if 'warmups' in audit.parts:
    rows[0]['latency_ns'] = '900000'
with audit.open('w', newline='') as stream:
    writer = csv.DictWriter(stream, fieldnames={FIELDS!r})
    writer.writeheader()
    writer.writerows(rows)
Path(sys.argv[-1]).write_text(json.dumps({_make_meta(rows)!r}), encoding='utf-8')
""", encoding='utf-8')
            result = run_host_suite(sys.executable, script, root, repeat=1, warmup_runs=1, direct_only=True)
            self.assertEqual(result['dataset_sha256'], hashlib.sha256(script.read_bytes()).hexdigest())
            self.assertIn('commit_sha', result)
            self.assertIn('git_dirty', result)
            self.assertIn('cpu_count', result['environment'])
            self.assertIn('binary_sha256', result['build_config'])
            self.assertEqual(result['method'], 'nearest-rank')
            self.assertEqual(result['warmup_count'], 1)
            self.assertEqual(result['warmups'][0]['engine_submission_latency']['max'], 900000)
            self.assertTrue((root / 'warmups/1/host_direct.csv').is_file())
            run, = result['runs']
            self.assertEqual(run['events'], 2)
            self.assertEqual(run['submit_latency_us']['max'], 3)
            self.assertEqual(run['engine_submission_latency']['p50'], 1000)
            self.assertEqual(run['derived_submission_throughput'], 500000)
            self.assertEqual(run['cli_wall_clock_throughput'], 2e9 / run['cli_wall_clock_ns'])
            self.assertIn('includes process startup, initialization and file I/O',
                          result['throughput_labels']['cli_wall_clock_throughput'])

    def test_matrix_rejects_invalid_sizes_before_execution(self):
        with tempfile.TemporaryDirectory() as folder:
            dataset = Path(folder) / 'tiny.csv'
            dataset.write_bytes(b'ts_ms,bid_ticks,ask_ticks\n0,100,101\n')
            for sizes, message in (([1, 2], 'contains only 1'), ([1000001], '1000000'),
                                   ([250000], '2000000'), ([1, 1], 'unique')):
                with self.assertRaisesRegex(ValueError, message):
                    run_host_suite(sys.executable, dataset, folder, sizes=sizes, run_id='trial')
            self.assertFalse((Path(folder) / 'trial').exists())

    def test_matrix_prefixes_and_signed_changes(self):
        def execute(exe, dataset, folder, name, flags, timeout_s, budgets):
            size = len(dataset.read_bytes().splitlines()) - 1
            return dict(name=name, events=size, platform='Windows', verified=True,
                        throughput_ops_per_sec=100 / size, derived_submission_throughput=None,
                        cli_wall_clock_throughput=50, budget_violations=0,
                        submit_latency_us=dict.fromkeys(('p50', 'p95', 'p99', 'max'), size))

        with tempfile.TemporaryDirectory() as folder, patch('benchmark._execute', side_effect=execute):
            root = Path(folder)
            dataset = root / 'ticks.csv'
            dataset.write_bytes(b'ts_ms,bid_ticks,ask_ticks\n0,100,101\n1,101,102\n')
            summary = run_host_suite(sys.executable, dataset, root, sizes=[1, 2], run_id='trial',
                                     direct_only=True, repeat=1)
            for size in (1, 2):
                directory = root / 'trial' / f'size_{size}'
                self.assertTrue((directory / 'summary.json').is_file())
                self.assertEqual((directory / 'input/ticks.csv').read_bytes(),
                                 b''.join(dataset.read_bytes().splitlines(True)[:size + 1]))
            first, second = summary['size_comparison']
            self.assertIsNone(first['workloads']['host_direct']['change_pct']['p99_us'])
            changes = second['workloads']['host_direct']['change_pct']
            self.assertEqual(changes['throughput_ops_per_sec'], -50)
            self.assertEqual(changes['p99_us'], 100)
            self.assertIsNone(changes['budget_violations'])
            self.assertIsNone(changes['derived_submission_throughput'])

    def test_import(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'in.csv'
            o = Path(d) / 'out.csv'
            p.write_text('<DATE>\t<TIME>\t<BID>\t<ASK>\n2026.12.01\t10:00:00.000\t100.01\t100.03\n2026.12.01\t10:00:00.010\t100.02\t\n')
            self.assertEqual(convert(p, o, 100, 10), 2)
            self.assertEqual(o.read_text(), 'ts_ms,bid_ticks,ask_ticks\n0,10001,10003\n10,10002,10003\n')

    def test_reject_ohlc(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'in.csv'
            p.write_text('date,time,open,close\n2026.12.01,10:00:00,10,11\n')
            with self.assertRaises(ValueError):
                convert(p, Path(d) / 'out.csv', 100, 10)

    def test_report(self):
        r = dict(platform='Linux', mode='direct', source='synthetic', budget_us='1', latency_ns='2000', deadline_miss='1', result='FILLED', order_id='1', side='BUY', qty='5', position='5')
        self.assertEqual(summarize([r])['p99'], 2)
        self.assertEqual(summarize([r])['miss'], 1)
        self.assertIn('Simulated execution', render([r]))

    def test_verify_audit(self):
        r = dict(platform='Linux', mode='direct', source='synthetic', run='1', order_id='1', ts_ms='0', side='BUY', qty='5', bid_ticks='10000', ask_ticks='10002', result='FILLED', fill_ticks='10002', position='5', latency_ns='2000', budget_us='1', deadline_miss='1')
        self.assertEqual(verify([r]), 1)
        self.assertEqual(compare([r], [dict(r, latency_ns='500', deadline_miss='0')]), 1)
        with self.assertRaises(ValueError):
            verify([dict(r, position='6')])
        with self.assertRaises(ValueError):
            verify([dict(r, deadline_miss='0')])
        with self.assertRaises(ValueError):
            verify([dict(r, mode='native')])
        with self.assertRaises(ValueError):
            compare([r], [dict(r, source='historical')])

    def test_verify_nasdaq_limits_and_kill_switch(self):
        rows = [
            _make_row(1, 0, 'BUY', 5, 2631714, 2631859, 'FILLED', 2631859, 5, 1000, source='historical'),
            _make_row(2, 1, 'BUY', 5, 2631714, 2631859, 'KILL_SWITCH', 0, 5, 1000, source='historical'),
            _make_row(3, 2, 'SELL', 5, 2631714, 2631859, 'FILLED', 2631714, 0, 1000, source='historical'),
            _make_row(4, 3, 'BUY', 5, 2640100, 2640245, 'NOTIONAL', 0, 0, 1000, source='historical'),
        ]
        self.assertEqual(
            verify(rows, max_order=10, max_position=20, max_spread=200, max_notional=13200000, kill_at_tick=1, recover_at_tick=2),
            4,
        )
        # Mutating position during kill switch must fail
        bad = [dict(x) for x in rows]
        bad[1]['position'] = '10'
        with self.assertRaises(ValueError):
            verify(bad, max_order=10, max_position=20, max_spread=200, max_notional=13200000, kill_at_tick=1, recover_at_tick=2)

    def test_verify_meta_contract(self):
        rows = [_make_row(1, 0, 'BUY', 5, 10000, 10002, 'FILLED', 10002, 5, 2000)]
        meta = _make_meta(rows)
        self.assertTrue(verify_meta(meta, rows))
        # Inconsistent queue_delay_ns.measured for fast mode must fail
        bad_qd = json.loads(json.dumps(meta))
        bad_qd['queue_delay_ns']['measured'] = True
        with self.assertRaises(ValueError):
            verify_meta(bad_qd, rows)
        # Missing key must fail
        bad_missing = dict(meta)
        del bad_missing['scheduling']
        with self.assertRaises(ValueError):
            verify_meta(bad_missing, rows)

    def test_benchmark_and_13_section_offline_dashboard(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            rows_d = [_make_row(1, 0, 'BUY', 5, 10000, 10002, 'FILLED', 10002, 5, 500, platform='QNX', mode='direct')]
            rows_n = [_make_row(1, 0, 'BUY', 5, 10000, 10002, 'FILLED', 10002, 5, 20000, platform='QNX', mode='native')]
            for name, rows in (('syn_direct', rows_d), ('syn_native', rows_n)):
                with (p / f'{name}.csv').open('w', newline='', encoding='utf-8') as f:
                    w = csv.DictWriter(f, fieldnames=FIELDS)
                    w.writeheader()
                    w.writerows(rows)
                (p / f'{name}.json').write_text(json.dumps(_make_meta(rows)), encoding='utf-8')

            summary = analyze_directory(p, budgets_us=[50, 100, 1000])
            self.assertEqual(len(summary['runs']), 2)
            self.assertTrue(all(v['status'] == 'PASS' for v in summary['verdicts']))
            html_out = render_dashboard(summary)
            for idx in range(1, 14):
                self.assertIn(f'id="sec-{idx}"', html_out)
            self.assertNotIn('https://', html_out)
            self.assertNotIn('http://', html_out)
            self.assertIn('Simulated execution only', html_out)

    def test_risk_rates_and_charts_from_audit(self):
        rows = [_make_row(),
                _make_row(2, 1, qty=11, result='QUANTITY', fill=0),
                _make_row(3, 2, ask=10020, result='SPREAD', fill=0),
                _make_row(4, 3, qty=12, result='QUANTITY', fill=0),
                _make_row(5, 4, side='SELL', qty=8, fill=10000, pos=-3)]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'audit.csv'
            with path.open('w', newline='', encoding='utf-8') as stream:
                writer = csv.DictWriter(stream, fieldnames=FIELDS)
                writer.writeheader()
                writer.writerows(rows)
            run = analyze_run(path)
        self.assertEqual(run['fill_rate'], 0.4)
        self.assertEqual(run['rejection_rate'], 0.6)
        self.assertEqual(run['reasons'], {'FILLED': 2, 'QUANTITY': 2, 'SPREAD': 1})
        breakdown = run['rejection_reasons']
        self.assertEqual(breakdown, {'QUANTITY': {'count': 2, 'share': 2/3},
                                     'SPREAD': {'count': 1, 'share': 1/3}})
        self.assertAlmostEqual(sum(v['share'] for v in breakdown.values()), 1)
        self.assertEqual(run['position_history'], [[1, 5], [2, 5], [3, 5], [4, 5], [5, -3]])
        page = render_dashboard({'runs': [run]})
        panel = page.split('<h3>Risk Analysis</h3>')[1].split('</section>')[0]
        self.assertEqual(panel.count('<svg '), 3)
        for label in ('Filled 40.00%', 'Rejected 60.00%', 'QUANTITY', '2 · 66.67%',
                      'SPREAD', '1 · 33.33%', 'Position history', '<polyline', '>-3</text>'):
            self.assertIn(label, panel)
        self.assertNotIn('UNAVAILABLE', panel)
        self.assertNotRegex(page, r'https?://')

    def test_empty_risk_and_no_rejections(self):
        self.assertEqual(risk_metrics({}), {'fill_rate': None, 'rejection_rate': None,
                                            'rejection_reasons': {}})
        self.assertEqual(risk_metrics({'FILLED': 3}), {'fill_rate': 1, 'rejection_rate': 0,
                                                       'rejection_reasons': {}})
        panel = render_dashboard({}).split('<h3>Risk Analysis</h3>')[1].split('</section>')[0]
        for reason in ('no outcome rates', 'no rejection distribution', 'no audit positions'):
            self.assertIn('UNAVAILABLE: ' + reason, panel)
        self.assertNotIn('<svg', panel)

    def test_position_sampling_preserves_extrema_and_endpoints(self):
        rows = [{'order_id': i, 'position': 0} for i in range(1, 1001)]
        rows[5]['position'], rows[6]['position'] = 12, -7
        history = position_history(rows)
        self.assertEqual((history[0], history[-1]), ([1, 0], [1000, 0]))
        self.assertIn([6, 12], history)
        self.assertIn([7, -7], history)
        self.assertLess(len(history), len(rows))

    def test_dashboard_without_native_results(self):
        for runs in ([], [{'name': 'host', 'platform': 'Windows', 'mode': 'direct',
                           'events': 7, 'rejected': 0}]):
            with self.subTest(runs=runs):
                page = render_dashboard({'runs': runs})
                self.assertIn('UNAVAILABLE: no native IPC result imported', page)
                self.assertNotRegex(page, r'https?://')
                for claim in ('670.4', '151.69', '54.80', '888.6', '875.8', '5,000 pings',
                              '500 pings', '17.12', '106.34', '~35 ns', '~200 ms',
                              '0 Post-Halt Fills', 'Verified', 'VERIFIED', "'verified'"):
                    self.assertNotIn(claim, page)
                payload = json.JSONDecoder().raw_decode(page.split('const APP = ', 1)[1])[0]
                if runs:
                    run = payload['summary']['runs'][0]
                    self.assertIsNone(run['source'])
                    self.assertIsNone(run['filled'])
                    self.assertIsNone(run['throughput_ops_per_sec'])
                    self.assertEqual(run['rejected'], 0)

    def test_dashboard_native_source_and_zero(self):
        for source in ('synthetic', 'historical'):
            page = render_dashboard({'runs': [{'name': 'ipc', 'platform': 'QNX',
                                               'mode': 'native', 'events': 4, 'source': source,
                                               'submit_latency_us': {'p99': 0}}]})
            self.assertNotIn('no native IPC result imported', page)
            self.assertIn(f'"source": "{source}"', page)
            self.assertIn('"p99": 0', page)

    def test_partial_scheduling_metadata(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'run.json'
            path.write_text(json.dumps({'summary': {'budget_misses': 0}}), encoding='utf-8')
            group = _summarize_meta_group([path], 'partial')
            self.assertIsNone(group['p99_us'])
            self.assertIsNone(group['throughput'])
            self.assertIsNone(group['misses']['sd'])
            self.assertEqual(group['misses']['mean'], 0)

    def test_dashboard_redacts_historical_quotes(self):
        summary = {
            'target_platforms': ['QNX'],
            'budgets_us': [1000],
            'disclosure': 'Simulated execution only.',
            'comparisons': {},
            'verdicts': [],
            'runs': [{
                'name': 'us100_native', 'csv_file': 'us100_native.csv', 'csv_sha256': '0' * 64,
                'platform': 'QNX', 'mode': 'native', 'source': 'historical', 'replay_mode': 'fast',
                'events': 2, 'filled': 2, 'rejected': 0, 'reasons': {'FILLED': 2},
                'limits': {'profile': 'nasdaq', 'max_position': 20},
                'scheduling': {'effective_policy': 'rr', 'effective_priority': 10},
                'kill_switch': {'transitions': []},
                'submit_latency_us': {'p50': 10, 'p95': 10, 'p99': 10, 'max': 10, 'mean': 10, 'stdev': 0, 'iqr': 0},
                'queue_delay_us': {'measured': False, 'p99': 0},
                'throughput_ops_per_sec': 1000,
                'sla_budgets': {'1000': {'misses': 0, 'compliance_pct': 100.0}},
                'timeline': [
                    {'order_id': 1, 'ts_ms': 0, 'bid': 2631714, 'ask': 2631859, 'side': 'BUY', 'result': 'FILLED', 'position': 5, 'latency_us': 10.0},
                    {'order_id': 2, 'ts_ms': 1, 'bid': 2632000, 'ask': 2632145, 'side': 'SELL', 'result': 'FILLED', 'position': 0, 'latency_us': 10.0},
                ],
            }],
        }
        redacted = render_dashboard(summary, redact_historical=True)
        self.assertNotIn('2631714', redacted)
        self.assertNotIn('2632145', redacted)
        self.assertIn('"redacted": true', redacted)


if __name__ == '__main__':
    unittest.main()
