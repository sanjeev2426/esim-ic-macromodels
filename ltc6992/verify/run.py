#!/usr/bin/env python3
"""Run the 32-case LTC6992-1 verification matrix on the model with ngspice.

Usage: python3 run.py [--ngspice PATH] [--jobs N] [--out DIR]
Writes one bench, waveform and result per case, plus summary.json.
"""
import argparse
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from measurement import analyse, load_waveform, native_gate, polarity_pairs

HERE = Path(__file__).resolve().parent
MODEL = HERE.parent / 'model' / 'LTC6992_1_R6.sub'
OPTIONS = ''  # extra solver options, set from --options
VECTORS = 'v(out) v(set) i(V.XU.VSENSE) v(xu.awake) v(xu.code) v(xu.ndiv) v(vp)'


def bench(case, out):
    supply = 'VDD vp 0 %.17g' % case['VDD_V']
    if case['kind'] == 'RESTART':
        supply = 'VDD vp 0 PWL(' + ' '.join('%.17g %.17g' % tuple(p) for p in case['supply_PWL']) + ')'
    return '\n'.join([
        'LTC6992-1 verification case ' + case['id'],
        '.include ' + str(MODEL),
        '.options reltol=1e-5 abstol=1e-12 vntol=1e-6 method=gear maxord=2 temp=25' + OPTIONS,
        supply, 'VMOD mod 0 %.17g' % case['MOD_V'],
        'BDIV div 0 V=%.17g*V(vp)' % case['DIV_ratio'],
        'RSET set 0 %.17g' % case['RSET_ohm'],
        'XU mod 0 set div vp out LTC6992_1_R6',
        'RLOAD out 0 5k', 'CLOAD out 0 5p', '.control',
        'set noaskquit', 'set wr_singlescale', 'set wr_vecnames', 'set numdgt=15',
        'tran %.17g %.17g 0 %.17g' % (case['max_step_s'], case['end_s'], case['max_step_s']),
        'wrdata %s %s' % (out / (case['id'] + '.txt'), VECTORS),
        'echo CASE_%s_COMPLETE' % case['id'].upper(),
        'quit', '.endc', '.end', ''])


def run_case(case, ngspice, out):
    cir = out / (case['id'] + '.cir')
    cir.write_text(bench(case, out))
    data = out / (case['id'] + '.txt')
    try:
        p = subprocess.run([ngspice, '-b', str(cir)], capture_output=True, text=True, timeout=600,
                           cwd=out)
        rc, so, se, to = p.returncode, p.stdout, p.stderr, False
    except subprocess.TimeoutExpired as e:
        rc, so, se, to = None, e.stdout or '', e.stderr or '', True
    native = native_gate(rc, so, se, 'CASE_%s_COMPLETE' % case['id'].upper(),
                         data.is_file() and data.stat().st_size > 0, to)
    result = dict(case=case['id'], status='FAIL', gates={}, metrics={})
    if data.is_file() and data.stat().st_size:
        result.update(analyse(case, load_waveform(data)))
    if not native['passed']:
        result['status'] = 'FAIL'
    result['native'] = native
    (out / (case['id'] + '_result.json')).write_text(json.dumps(result, indent=1, default=float))
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--ngspice', default=os.environ.get('NGSPICE', 'ngspice'))
    ap.add_argument('--jobs', type=int, default=os.cpu_count())
    ap.add_argument('--out', type=Path, default=HERE.parent / 'results')
    ap.add_argument('--options', default='trtol=1',
                    help='extra .options; trtol=1 makes the timestep resolve the 2 ns output edges')
    ap.add_argument('--only', nargs='*', help='run only these case ids')
    a = ap.parse_args()
    global OPTIONS
    OPTIONS = (' ' + a.options) if a.options else ''
    a.out.mkdir(parents=True, exist_ok=True)
    # Same simulator compatibility setting as the eSim project (.spiceinit is read from cwd)
    (a.out / '.spiceinit').write_text('set ngbehavior=psa\n')
    spec = json.loads((HERE / 'cases.json').read_text())
    cases = [c for c in spec['cases'] if not a.only or c['id'] in a.only]
    with ThreadPoolExecutor(a.jobs) as pool:
        results = list(pool.map(lambda c: run_case(c, a.ngspice, a.out), cases))
    pairs = polarity_pairs(cases, results)
    groups = {}
    for c, r in zip(cases, results):
        g = groups.setdefault(c['group'], [0, 0])
        g[0] += r['status'] == 'PASS'; g[1] += 1
    pwm = [r['metrics'].get('steady_PWM', {}) for r in results]
    ferr = [abs(m['frequency_Hz'] / c['expected_frequency_Hz'] - 1) for c, m in zip(cases, pwm)
            if m.get('frequency_Hz')]
    derr = [abs(m['duty'] - c['expected_duty']) for c, m in zip(cases, pwm) if m.get('duty') is not None
            and c['kind'] != 'DC_ENDPOINT']
    summary = dict(model=MODEL.name, cases=len(cases),
                   passed=sum(r['status'] == 'PASS' for r in results),
                   groups={k: f'{v[0]}/{v[1]}' for k, v in groups.items()},
                   polarity_pairs=f"{sum(p['status'] == 'PASS' for p in pairs)}/{len(pairs)}",
                   max_frequency_error_pct=100 * max(ferr, default=0), max_duty_error_pts=100 * max(derr, default=0),
                   failed=[{'case': r['case'], 'gates': [k for k, v in r['gates'].items() if not v]}
                           for r in results if r['status'] != 'PASS'])
    (a.out / 'summary.json').write_text(json.dumps(summary, indent=1))
    for k, v in summary['groups'].items():
        print(f'  {k:14s} {v}')
    print(f"LTC6992-1: {summary['passed']}/{summary['cases']} cases pass, polarity pairs "
          f"{summary['polarity_pairs']}, max frequency error {summary['max_frequency_error_pct']:.2e} %, "
          f"max duty error {summary['max_duty_error_pts']:.2e} points")
    for f in summary['failed']:
        print('  FAIL', f['case'], f['gates'])
    return 0 if summary['passed'] == len(cases) else 1


if __name__ == '__main__':
    sys.exit(main())
