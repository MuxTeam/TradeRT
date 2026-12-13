"""Convert MT5 tick export to single-instrument TradeRT CSV; no invented quotes."""
import argparse, csv, datetime as dt
from decimal import Decimal, InvalidOperation
from pathlib import Path

def convert(src, dst, scale, limit):
    count=0; last=-1; origin=None; bid=ask=None
    with open(src, encoding='utf-8-sig', newline='') as f:
        dialect=csv.Sniffer().sniff(f.read(8192), delimiters=',;\t'); f.seek(0)
        reader=csv.DictReader(f, dialect=dialect)
        if not reader.fieldnames: raise ValueError('No columns')
        keys={k.strip().strip('<>').lower():k for k in reader.fieldnames}
        if not {'date','time','bid','ask'} <= keys.keys(): raise ValueError('Expected MT5 DATE TIME BID ASK tick export, not OHLC bars')
        def get(row,k): return (row[keys[k]] or '').strip()
        def price(raw):
            v=Decimal(raw)*scale
            if not v.is_finite() or v!=v.to_integral_value() or not 0<v<=10**9: raise ValueError('Price not representable; check --scale')
            return int(v)
        # Atomic output so failed conversion never looks successful.
        tmp=Path(str(dst)+'.tmp')
        try:
            with tmp.open('w',newline='',encoding='utf-8') as out:
                w=csv.writer(out,lineterminator='\n');w.writerow(['ts_ms','bid_ticks','ask_ticks'])
                for row in reader:
                    stamp=dt.datetime.fromisoformat(get(row,'date').replace('.','-')+'T'+get(row,'time'))
                    if origin is None: origin=stamp
                    delta=stamp-origin; ms=delta.days*86400000+delta.seconds*1000+delta.microseconds//1000
                    if ms<last or ms<0: raise ValueError('Input not chronological')
                    last=ms
                    if get(row,'bid'): bid=price(get(row,'bid'))
                    if get(row,'ask'): ask=price(get(row,'ask'))
                    if bid is None or ask is None: continue
                    if ask<bid: raise ValueError('Crossed quotes')
                    w.writerow([ms,bid,ask]);count+=1
                    if count>=limit:break
            if not count: raise ValueError('No complete quotes')
            tmp.replace(dst)
        finally:
            if tmp.exists():tmp.unlink()
    return count
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('input');p.add_argument('output');p.add_argument('--scale',type=int,required=True,help='integer units per price, e.g. 100 for 0.01');p.add_argument('--limit',type=int,default=100000)
    a=p.parse_args()
    if a.scale<=0 or not 1<=a.limit<=1000000:p.error('Invalid scale/limit')
    try:print(f'Converted {convert(a.input,a.output,a.scale,a.limit)} historical quotes; source rights must be checked.')
    except (ValueError,InvalidOperation,OSError,csv.Error) as e:p.exit(1,f'{e}\n')
