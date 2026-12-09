"""Run every model check and study in this repository and print one summary.

Usage:  python3 run_all.py [--ngspice /path/to/ngspice]
Each script exits 0 only when all of its checks pass. Total run time is a few
minutes on two cores (most of it is the LTC6992 32-case set).
"""
import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
JOBS = [
    ('TLV3201 comparator', 'tlv3201/verify', ['run.py']),
    ('INA240A1 current-sense amplifier', 'ina240/verify', ['run.py']),
    ('INA826 instrumentation amplifier', 'ina826/verify', ['run.py']),
    ('OPA380 transimpedance amplifier', 'opa380/verify', ['run.py']),
    ('Photodiode receiver study (OPA380)', 'opa380/tia', ['tia_study.py']),
    ('OPA320 op amp', 'opa320/verify', ['run.py']),
    ('SAR ADC acquisition study (OPA320)', 'opa320/sar', ['sar_study.py']),
    ('LTC6992 measurement self-test', 'ltc6992/verify', ['test_measurement.py']),
    ('LTC6992 PWM model, 32 cases', 'ltc6992/verify', ['run.py']),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--ngspice', default=os.environ.get('NGSPICE', 'ngspice'))
    a = ap.parse_args()
    env = dict(os.environ, NGSPICE=a.ngspice)
    rows = []
    for name, folder, cmd in JOBS:
        extra = ['--ngspice', a.ngspice] if folder.startswith('ltc6992') and cmd == ['run.py'] else []
        t0 = time.time()
        p = subprocess.run([sys.executable] + cmd + extra, cwd=ROOT / folder, env=env,
                           capture_output=True, text=True)
        last = [l for l in p.stdout.strip().splitlines() if l.strip()][-1:] or ['']
        rows.append((name, p.returncode == 0, time.time() - t0, last[0].strip()))
        print('%-40s %s  (%.0f s)  %s' % (name, 'PASS' if p.returncode == 0 else 'FAIL', rows[-1][2], last[0].strip()[:70]),
              flush=True)
        if p.returncode:
            print(p.stdout[-2000:] + p.stderr[-2000:])
    ok = all(r[1] for r in rows)
    print('\n%d/%d passed' % (sum(r[1] for r in rows), len(rows)))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
