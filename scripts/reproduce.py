"""FR-41 & FR-42: One-command cross-platform reproduction and public-safe evidence manifest generator."""
import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()


def run_cmd(cmd, check=True):
    print('+', ' '.join(map(str, cmd)), flush=True)
    res = subprocess.run(list(map(str, cmd)), cwd=ROOT, capture_output=True, text=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"Command failed ({res.returncode}): {' '.join(map(str, cmd))}\n{res.stdout}\n{res.stderr}")
    return res


def generate_synthetic_dataset(out_csv, n_ticks=2000):
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with out_csv.open('w', encoding='utf-8', newline='') as f:
        f.write('ts_ms,bid_ticks,ask_ticks\n')
        bid = 10000
        for i in range(n_ticks):
            bid += 1 if (i % 7) < 4 else -1
            spread = 18 if (i % 50 == 25) else 2
            f.write(f'{i * 5},{bid},{bid + spread}\n')
    return n_ticks


def git_sha():
    res = run_cmd(['git', 'rev-parse', 'HEAD'], check=False)
    return res.stdout.strip() if res.returncode == 0 else 'unknown'


def compiler_version():
    for c in ('g++', 'clang++', 'cl'):
        if shutil.which(c):
            res = run_cmd([c, '--version'] if c != 'cl' else [c], check=False)
            first = (res.stdout or res.stderr).splitlines()
            return first[0].strip() if first else c
    return 'unknown'


def reproduce_host(out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    commands = []

    # 1. Prerequisites
    for tool in ('cmake',):
        if not shutil.which(tool):
            raise RuntimeError(f'Missing prerequisite: {tool}')

    # 2. Build & core regression
    cmd_vh = [sys.executable, 'scripts/verify_host.py']
    run_cmd(cmd_vh)
    commands.append(' '.join(cmd_vh))

    build = ROOT / 'build/host'
    ext = '.exe' if os.name == 'nt' else ''
    tradert = build / f'tradert{ext}'
    if not tradert.exists():
        tradert = build / 'Release' / f'tradert{ext}'
    ping_demo = build / f'ipc_ping_demo{ext}'
    if not ping_demo.exists():
        ping_demo = build / 'Release' / f'ipc_ping_demo{ext}'

    # 3. Deterministic synthetic dataset (no private broker data)
    syn_csv = out / 'synthetic_2000.csv'
    generate_synthetic_dataset(syn_csv, 2000)

    # 4. Representative host benchmarks + universal IPC demo
    bench_dir = out / 'bench'
    bench_json = out / 'host_benchmark_summary.json'
    cmd_b = [
        sys.executable, 'tools/benchmark.py', 'run',
        '--exe', str(tradert), '--input', str(syn_csv),
        '--out-dir', str(bench_dir), '--output', str(bench_json),
        '--source', 'synthetic', '--risk-profile', 'default', '--repeat', '5',
    ]
    run_cmd(cmd_b)
    commands.append(' '.join(cmd_b))

    ping_res = run_cmd([str(ping_demo), '--direct', '--events', '2000', '--budget-us', '1000'])
    commands.append(f'{ping_demo.name} --direct --events 2000 --budget-us 1000')

    # 5. Supported fault scenarios (delay, unresponsive fail-closed, duplicate, out-of-order)
    fault_results = {}
    for ftype, extra in (
        ('delay', ['--fault-delay-ms', '10']),
        ('unresponsive', ['--ipc-timeout-ms', '20', '--fault-delay-ms', '120']),
        ('duplicate', ['--dedup-window', '64']),
        ('out-of-order', []),
    ):
        f_csv = out / f'fault_{ftype}.csv'
        f_json = out / f'fault_{ftype}.json'
        cmd_f = [
            str(tradert), str(syn_csv), str(f_csv), 'direct', '1', '1000', 'synthetic',
            '--fault-type', ftype, '--fault-at-tick', '10', '--fault-out', str(f_json),
        ] + extra
        run_cmd(cmd_f)
        commands.append(' '.join(cmd_f))
        fault_results[ftype] = json.loads(f_json.read_text(encoding='utf-8'))

    # 6. Rule-based configuration advisor (FR-39)
    advisor_json = out / 'advisor.json'
    run_cmd([sys.executable, 'scripts/advise_config.py', str(bench_json), '--output', str(advisor_json)])

    # 7. Offline HTML report via existing report interface
    report_html = out / 'reproduction_dashboard.html'
    run_cmd([sys.executable, 'tools/report.py', '--benchmark-json', str(bench_json), str(report_html)])

    # 8. Machine-readable public-safe evidence manifest (FR-42)
    outputs = {}
    for p in sorted(out.glob('*')):
        if p.is_file() and p.name != 'manifest.json':
            outputs[p.name] = sha256_file(p)

    manifest = {
        'schema_version': '1.0',
        'mode': 'host',
        'public_safe': True,
        'contains_private_market_data': False,
        'contains_qnx_binaries': False,
        'git_commit_sha': git_sha(),
        'build_configuration': 'Release (C++17)',
        'compiler': compiler_version(),
        'environment': {
            'os': platform.platform(),
            'python': sys.version.split()[0],
            'target_type': 'host_control_not_qnx',
        },
        'dataset': {
            'path': str(syn_csv.relative_to(ROOT)),
            'source': 'synthetic',
            'ticks': 2000,
            'sha256': sha256_file(syn_csv),
        },
        'commands': commands,
        'verification': {
            'verify_host_py': 'PASS',
            'ipc_ping_demo': ping_res.stdout.strip(),
        },
        'fault_scenarios': fault_results,
        'benchmark_summary': json.loads(bench_json.read_text(encoding='utf-8'))['verdicts'],
        'advisor': json.loads(advisor_json.read_text(encoding='utf-8')),
        'output_checksums': outputs,
        'limitations': (
            'Host reproduction uses synthetic quotes on the host OS (direct control path only). '
            'Host timings are not QNX evidence and make no hard-real-time or profitability claims.'
        ),
    }
    manifest_path = out / 'manifest.json'
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    print(f'Host reproduction PASS -> {manifest_path}')


def reproduce_qnx(out_dir):
    if not os.environ.get('QNX_TARGET'):
        raise RuntimeError(
            'QNX_TARGET is not set. Initialize your authorized local QNX SDP 8.0 environment '
            '(qnxsdp-env.bat / qnxsdp-env.sh) before running --mode qnx. '
            'This script never downloads or redistributes proprietary QNX components.'
        )
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    run_cmd(['q++', '-V'], check=False)
    print('QNX environment detected. Cross-compile with scripts/build_qnx.sh and execute on your authorized QNX 8.0 target.')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mode', choices=('host', 'qnx'), default='host')
    p.add_argument('--out-dir', default='results/evidence_package')
    a = p.parse_args()
    try:
        if a.mode == 'host':
            reproduce_host(ROOT / a.out_dir)
        else:
            reproduce_qnx(ROOT / a.out_dir)
    except Exception as exc:
        p.exit(1, f'{exc}\n')


if __name__ == '__main__':
    main()
