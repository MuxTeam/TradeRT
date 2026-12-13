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

    # 5b. Verify honest UNKNOWN_OUTCOME reporting, durable journal startup recovery, and watchdog latch enforcement
    unresp = fault_results['unresponsive']
    if unresp.get('outcome_classification') != 'UNKNOWN_OUTCOME' or unresp.get('position_after') is not None or unresp.get('position_state') != 'UNKNOWN_SERVER_STATE':
        raise RuntimeError(f'Honest unknown-outcome contract violated: {unresp}')

    j_file = out / 'durable_test.journal'
    if j_file.exists():
        j_file.unlink()
    j_csv1 = out / 'journal_run1.csv'
    j_csv2 = out / 'journal_run2.csv'
    run_cmd([str(tradert), str(ROOT / 'data/sample_ticks.csv'), str(j_csv1), 'direct', '1', '1000', 'synthetic', '--journal', str(j_file), '--dedup-window', '64'])
    run_cmd([str(tradert), str(ROOT / 'data/sample_ticks.csv'), str(j_csv2), 'direct', '1', '1000', 'synthetic', '--journal', str(j_file), '--dedup-window', '64'])

    latch = out / 'wd_enforced.latch'
    latch.write_text('HALTED_SAFE host_integration_test\n', encoding='utf-8')
    l_csv = out / 'latch_blocked.csv'
    l_json = out / 'latch_blocked.json'
    run_cmd([str(tradert), str(ROOT / 'data/sample_ticks.csv'), str(l_csv), 'direct', '1', '1000', 'synthetic', '--latch-file', str(latch), '--fault-out', str(l_json)])
    latch_data = json.loads(l_json.read_text(encoding='utf-8'))
    if not latch_data.get('halted_fail_closed') or latch_data.get('outcome_classification') != 'SERVICE_UNAVAILABLE':
        raise RuntimeError(f'Watchdog latch failed to enforce halt: {latch_data}')
    latch.unlink()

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


def reproduce_qnx(out_dir, host, port, user, ssh_key, remote_dir):
    if not os.environ.get('QNX_TARGET'):
        raise RuntimeError(
            'QNX_TARGET is not set. Initialize your authorized local QNX SDP 8.0 environment '
            '(qnxsdp-env.bat / qnxsdp-env.sh) before running --mode qnx. '
            'This script never downloads or redistributes proprietary QNX components.'
        )
    if not host:
        raise RuntimeError('--qnx-host is required for --mode qnx (e.g. 127.0.0.1)')
    if not shutil.which('q++'):
        raise RuntimeError('q++ not found on PATH; source qnxsdp-env first')

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    commands = []

    # 1. Cross-compile all 5 QNX binaries (permitted application source only)
    qnx_build = ROOT / 'build/qnx'
    qnx_build.mkdir(parents=True, exist_ok=True)
    builds = [
        (['q++', '-V', 'gcc_ntox86_64', '-std=c++17', '-O2', '-Iinclude', 'src/engine.cpp', 'src/transport.cpp', 'src/stress.cpp', 'src/journal.cpp', 'src/main.cpp', '-o', 'build/qnx/tradert']),
        (['q++', '-V', 'gcc_ntox86_64', '-std=c++17', '-O2', '-Iinclude', 'src/engine.cpp', 'src/transport.cpp', 'src/stress.cpp', 'src/journal.cpp', 'tests/engine_test.cpp', '-o', 'build/qnx/engine_test']),
        (['q++', '-V', 'gcc_ntox86_64', '-std=c++17', '-O2', '-Iinclude', 'src/engine.cpp', 'src/transport.cpp', 'src/riskd.cpp', '-o', 'build/qnx/tradert_riskd']),
        (['q++', '-V', 'gcc_ntox86_64', '-std=c++17', '-O2', '-Iinclude', 'src/engine.cpp', 'src/transport.cpp', 'src/watchdog.cpp', '-o', 'build/qnx/tradert_watchdog']),
        (['q++', '-V', 'gcc_ntox86_64', '-std=c++17', '-O2', '-Iinclude', 'src/engine.cpp', 'src/transport.cpp', 'src/stress.cpp', 'examples/ipc_ping_demo.cpp', '-o', 'build/qnx/ipc_ping_demo']),
    ]
    for cmd in builds:
        run_cmd(cmd)
        commands.append(' '.join(cmd))

    # 2. Generate deterministic synthetic workload (no private broker data)
    syn_csv = out / 'synthetic_2000.csv'
    generate_synthetic_dataset(syn_csv, 2000)

    # 3. Transfer permitted application binaries & synthetic CSV to authorized QNX target
    ssh_opts = [
        '-o', 'StrictHostKeyChecking=no', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10',
        '-o', 'Ciphers=aes128-ctr', '-o', 'MACs=hmac-sha2-256',
    ]
    if ssh_key:
        ssh_opts += ['-i', str(ssh_key)]
    target = f'{user}@{host}'
    run_cmd(['ssh'] + ssh_opts + ['-p', str(port), target, f'mkdir -p {remote_dir}'])
    bins = [str(qnx_build / b) for b in ('tradert', 'engine_test', 'tradert_riskd', 'tradert_watchdog', 'ipc_ping_demo')]
    run_cmd(['scp'] + ssh_opts + ['-P', str(port)] + bins + [str(syn_csv), f'{target}:{remote_dir}/'])

    # 4. Execute native tests, priority inheritance comparison, watchdog enforcement, and timeout chaos
    remote_cmd = (
        f'set -e; cd {remote_dir}; chmod +x tradert engine_test tradert_riskd tradert_watchdog ipc_ping_demo; '
        'uname -a; ./engine_test; ./ipc_ping_demo --native --events 2000 --budget-us 1000; '
        './tradert synthetic_2000.csv qnx_direct.csv direct 5 1000 synthetic --meta-out qnx_direct.json; '
        './tradert synthetic_2000.csv qnx_native.csv native 5 1000 synthetic --meta-out qnx_native.json; '
        './tradert synthetic_2000.csv qnx_pi_inh.csv native 5 1000 synthetic --sched-policy rr --sched-priority 18 --sched-scope client --stress-workers 2 --stress-intensity 80 --stress-duration-ms 10000 --stress-priority 14 --meta-out qnx_pi_inh.json; '
        './tradert synthetic_2000.csv qnx_pi_fix.csv native 5 1000 synthetic --sched-policy rr --sched-priority 18 --sched-scope client --fixed-priority --stress-workers 2 --stress-intensity 80 --stress-duration-ms 10000 --stress-priority 14 --meta-out qnx_pi_fix.json; '
        './tradert synthetic_2000.csv qnx_timeout.csv native 1 1000 synthetic --fault-type unresponsive --fault-at-tick 5 --fault-delay-ms 150 --ipc-timeout-ms 30 --fault-out qnx_timeout.json; '
        'rm -f wd.latch; ./tradert_riskd --service-name repro_svc --latch-file wd.latch > riskd.log 2>&1 & RPID=$!; sleep 1; '
        './tradert_watchdog --service-name repro_svc --latch-file wd.latch --interval-ms 100 --timeout-ms 50 --max-misses 2 --duration-ms 3000 --out qnx_watchdog.json & WPID=$!; '
        'sleep 1; kill -9 $RPID || true; wait $WPID; '
        './tradert synthetic_2000.csv qnx_latch.csv native 1 1000 synthetic --latch-file wd.latch --fault-out qnx_latch.json'
    )
    uname_res = run_cmd(['ssh'] + ssh_opts + ['-p', str(port), target, remote_cmd])
    commands.append(f'ssh -p {port} {target} <qnx_reproduction_suite>')

    # 5. Retrieve results & independently validate with verify_run.py
    run_cmd(['scp'] + ssh_opts + ['-P', str(port), f'{target}:{remote_dir}/qnx_*.csv', f'{target}:{remote_dir}/qnx_*.json', str(out)])
    run_cmd([sys.executable, 'tools/verify_run.py', str(out / 'qnx_native.csv'), '--compare', str(out / 'qnx_direct.csv'), '--meta', str(out / 'qnx_native.json')])

    # 6. Verify watchdog latch enforcement & honest unknown-outcome JSON
    wd_latch = json.loads((out / 'qnx_latch.json').read_text(encoding='utf-8'))
    to_json = json.loads((out / 'qnx_timeout.json').read_text(encoding='utf-8'))
    if not wd_latch.get('halted_fail_closed') or to_json.get('outcome_classification') != 'UNKNOWN_OUTCOME' or to_json.get('position_after') is not None:
        raise RuntimeError('QNX fail-closed safety verification failed')

    # 7. Write reproducible QNX evidence manifest (public-safe synthetic data only, zero QNX binaries)
    outputs = {p.name: sha256_file(p) for p in sorted(out.glob('qnx_*')) if p.is_file()}
    manifest = {
        'schema_version': '1.0',
        'mode': 'qnx',
        'public_safe': True,
        'contains_private_market_data': False,
        'contains_qnx_binaries': False,
        'git_commit_sha': git_sha(),
        'target_uname': uname_res.stdout.splitlines()[0] if uname_res.stdout else 'QNX',
        'dataset': {'path': str(syn_csv.relative_to(ROOT)), 'source': 'synthetic', 'ticks': 2000, 'sha256': sha256_file(syn_csv)},
        'commands': commands,
        'verification': {'verify_run_equiv': 'PASS', 'watchdog_enforced_halt': 'PASS', 'timeout_unknown_outcome': 'PASS'},
        'output_checksums': outputs,
        'limitations': 'Synthetic quotes on authorized QNX 8.0 target; QEMU TCG measurements make no hard-real-time guarantees.',
    }
    manifest_path = out / 'manifest.json'
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    print(f'QNX reproduction PASS -> {manifest_path}')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mode', choices=('host', 'qnx'), default='host')
    p.add_argument('--out-dir', default='results/evidence_package')
    p.add_argument('--qnx-host', default='127.0.0.1')
    p.add_argument('--qnx-port', type=int, default=2222)
    p.add_argument('--qnx-user', default='root')
    p.add_argument('--qnx-key', default='')
    p.add_argument('--qnx-remote-dir', default='/tmp/tradert_repro')
    a = p.parse_args()
    try:
        if a.mode == 'host':
            reproduce_host(ROOT / a.out_dir)
        else:
            reproduce_qnx(ROOT / a.out_dir, a.qnx_host, a.qnx_port, a.qnx_user, a.qnx_key, a.qnx_remote_dir)
    except Exception as exc:
        p.exit(1, f'{exc}\n')


if __name__ == '__main__':
    main()
