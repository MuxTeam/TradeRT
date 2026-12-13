import csv, tempfile, unittest, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from import_mt5 import convert
from report import summarize,render
from verify_run import verify,compare
class Tools(unittest.TestCase):
    def test_import(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'in.csv';o=Path(d)/'out.csv'
            p.write_text('<DATE>\t<TIME>\t<BID>\t<ASK>\n2026.12.01\t10:00:00.000\t100.01\t100.03\n2026.12.01\t10:00:00.010\t100.02\t\n')
            self.assertEqual(convert(p,o,100,10),2);self.assertEqual(o.read_text(),'ts_ms,bid_ticks,ask_ticks\n0,10001,10003\n10,10002,10003\n')
    def test_reject_ohlc(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'in.csv';p.write_text('date,time,open,close\n2026.12.01,10:00:00,10,11\n')
            with self.assertRaises(ValueError):convert(p,Path(d)/'out.csv',100,10)
    def test_report(self):
        r=dict(platform='Linux',mode='direct',source='synthetic',budget_us='1',latency_ns='2000',deadline_miss='1',result='FILLED',order_id='1',side='BUY',qty='5',position='5')
        self.assertEqual(summarize([r])['p99'],2);self.assertEqual(summarize([r])['miss'],1);self.assertIn('Simulated execution',render([r]))
    def test_verify_audit(self):
        r=dict(platform='Linux',mode='direct',source='synthetic',run='1',order_id='1',ts_ms='0',side='BUY',qty='5',bid_ticks='10000',ask_ticks='10002',result='FILLED',fill_ticks='10002',position='5',latency_ns='2000',budget_us='1',deadline_miss='1')
        self.assertEqual(verify([r]),1)
        self.assertEqual(compare([r],[dict(r,latency_ns='500',deadline_miss='0')]),1)
        with self.assertRaises(ValueError):verify([dict(r,position='6')])
        with self.assertRaises(ValueError):verify([dict(r,deadline_miss='0')])
        with self.assertRaises(ValueError):verify([dict(r,mode='native')])
        with self.assertRaises(ValueError):compare([r],[dict(r,source='historical')])
if __name__=='__main__':unittest.main()
