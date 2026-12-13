"""One command for a clean portable host integration check; never QNX evidence."""
import argparse, os, subprocess, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def run(*args, fail=False):
    print('+', ' '.join(map(str,args)), flush=True)
    result=subprocess.run(list(map(str,args)),cwd=ROOT)
    if (result.returncode == 0) == fail: raise SystemExit('Unexpected exit status: '+str(result.returncode))

def main():
    p=argparse.ArgumentParser();p.add_argument('--build-dir',default='build/host');a=p.parse_args()
    build=ROOT/a.build_dir;out=build/'verification';out.mkdir(parents=True,exist_ok=True)
    run('cmake','-S',ROOT,'-B',build,'-DCMAKE_BUILD_TYPE=Release')
    run('cmake','--build',build,'--config','Release','--parallel')
    run('ctest','--test-dir',build,'-C','Release','--output-on-failure')
    run(sys.executable,'-m','unittest','discover','-s','tests','-p','test_*.py')
    name='tradert.exe' if os.name=='nt' else 'tradert';exe=build/name
    if not exe.exists():exe=build/'Release'/name
    fixture=ROOT/'data/sample_ticks.csv';events=out/'events.csv';again=out/'repeat.csv'
    for target in (events,again):run(exe,fixture,target,'direct',100,1000,'synthetic')
    run(sys.executable,'tools/verify_run.py',events,'--compare',again)
    run(sys.executable,'tools/report.py',events,out/'report.html')
    bad=out/'invalid.csv';bad.write_text('ts_ms,bid_ticks,ask_ticks\n0,100,99\n')
    run(exe,bad,out/'invalid_events.csv','direct',fail=True)
    run(exe,fixture,out/'native.csv','native',fail=True)
    print('Host integration PASS; QNX target still pending.')
if __name__=='__main__':main()
