"""SAR ADC input-acquisition study on the OPA320 macromodel.

Two complete drive paths load a sampled ADC input equivalent (TMS320F280049
external-reference parameters, 12-bit / 3 V criterion, Vin = 2.5 V, 1 us period):

  direct   : VS - Rs - pin                       (pin capacitance only)
  buffered : VS - Rs - OPA320 follower - 27 ohm - pin, 240 pF filter capacitor

The held-sample error at the aperture (0.1 ns before the acquisition switch
opens) is measured for Rs = 50 / 1k / 10k ohm and acquisition windows of
100 / 200 / 500 ns, on two time grids (0.5 ns and 0.25 ns). A case passes when
its worst error over the last 3 of 9 cycles, plus the observed grid difference,
is within half an LSB. The direct path is also solved analytically as a
two-capacitor RC state transition, as an independent check of the simulator
set-up. Buffered cases are repeated at +-25 % amplifier input capacitance
(the datasheet gives typical values only); a case is robust when it passes at
every corner. A step test (0.5 V -> 2.5 V -> 0.5 V) on the selected design
(buffered, 10 kohm, 500 ns) reports the first cycle from which every remaining
sample in the plateau is within half an LSB.

Scope: input acquisition only. No ADC codes, DNL/INL/ENOB, noise, switch charge
injection or reference dynamics; ideal switches; typical models at 25 C.

Usage:  python3 sar_study.py [--jobs N] [--out DIR]
"""
import argparse
import csv
import json
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
from scipy.linalg import expm

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from common.spice import run  # noqa: E402

MODEL = HERE.parent / 'model' / 'OPA320.sub'
ADC = HERE / 'adc_acq_eq.sub'

LSB = 3.0 / 4096
VIN = 2.5
PERIOD = 1e-6
CP, CH, RR, RON = 12.7e-12, 12.5e-12, 500.0, 1e-3
RF, CF = 27.0, 240e-12
RS_LIST = (50, 1000, 10000)
TACQ_LIST = (100e-9, 200e-9, 500e-9)
GRIDS = (0.5e-9, 0.25e-9)
CYCLES = 9
OPTIONS = '.options reltol=1e-7 abstol=1e-13 vntol=1e-9 method=gear maxord=2\n.temp 25\n'


def timing(tacq):
    """Gate and reset sources (1 ns edges, 2.5 V thresholds): the switch is closed
    for exactly tacq per cycle, reset is released 200 ns before each closure and
    re-asserted 100 ns after each opening."""
    ns = tacq * 1e9
    return ('VG gate 0 PULSE(0 5 1u 1n 1n %gn 1u)\n' % (ns - 1) +
            'VR reset 0 PULSE(5 0 .8u 1n 1n %gn 1u)\n' % (ns + 299))


def apertures(tacq, n=CYCLES):
    """Aperture times: 0.1 ns before each switch-opening threshold crossing."""
    return np.array([k * PERIOD + 0.5e-9 + tacq - 0.1e-9 for k in range(1, n + 1)])


def deck(path, rs, tacq, grid, source='VS src 0 %g' % VIN, stop=10e-6, vos=0.0, cap=''):
    d = '.include %s\n.include %s\n' % (MODEL, ADC) + OPTIONS
    d += source + '\nVP vp 0 5\n'
    if path == 'direct':
        d += 'RS src pin %g\n' % rs
    else:
        d += ('RS src inp %g\nXAMP inp amp vp 0 amp OPA320 params: VOS=%g %s\n' % (rs, vos, cap) +
              'RF amp pin %g\nCF pin 0 %g\n' % (RF, CF))
    d += 'XADC pin gate reset sh 0 adc_acq_eq\n' + timing(tacq)
    d += '.tran %g %g 0 %g\n' % (grid, stop, grid)
    return d


# input-capacitance corners: datasheet gives only typical values (4 pF CM, 5 pF diff)
CAP_CORNERS = ('CCM=3p', 'CCM=5p', 'CDIFF=3.75p', 'CDIFF=6.25p')


def simulate(job):
    path, rs, tacq, grid, cap = (job + ('',))[:5]
    r = run(deck(path, rs, tacq, grid, cap=cap), ['v(sh)', 'v(src)', 'v(pin)'] + (['v(amp)'] if path == 'buffered' else []))
    t = r['time']
    ta = apertures(tacq)
    err = (np.interp(ta, t, r['v(sh)']) - np.interp(ta, t, r['v(src)'])) / LSB
    out = {'err': err.tolist()}
    if path == 'buffered':          # solved driver offset at t = 0 (constant input)
        out['dc_offset_lsb'] = float((r['v(amp)'][0] - r['v(src)'][0]) / LSB)
    return job, out


def direct_analytic(rs, tacq):
    """Piecewise-linear two-capacitor solution of the direct path, cycle by cycle.

    State x = [Vpin, Vch]. Outside the window the pin recovers through Rs and the
    hold capacitor is either held or reset to 0 (reset is always asserted before
    the next closure). During the window the switch (500 ohm + 1 mohm) connects
    them. Off-state leakage (1e12 ohm) is neglected."""
    r = RR + RON
    a_trk = np.array([[-(1 / (rs * CP) + 1 / (r * CP)), 1 / (r * CP)], [1 / (r * CH), -1 / (r * CH)]])
    b_trk = np.array([VIN / (rs * CP), 0.0])
    tau = rs * CP

    def track(x, dt):        # exact solution of x' = A x + b
        xs = -np.linalg.solve(a_trk, b_trk)
        return xs + expm(a_trk * dt) @ (x - xs)

    vpin, held = VIN, []
    for _ in range(CYCLES):
        x = track(np.array([vpin, 0.0]), tacq - 0.1e-9)
        held.append((x[1] - VIN) / LSB)
        x = track(x, 0.1e-9)
        vpin = VIN + (x[0] - VIN) * np.exp(-(PERIOD - tacq) / tau)
    return np.array(held)


def classify(base, fine):
    base, fine = np.asarray(base)[-3:], np.asarray(fine)[-3:]
    worst = float(np.max(np.abs(fine)))
    guard = float(np.max(np.abs(fine - base)))
    if worst + guard <= 0.5:
        cls = 'PASS'
    elif worst - guard > 0.5:
        cls = 'FAIL'
    else:
        cls = 'INDETERMINATE'
    return cls, worst, guard, float(np.ptp(fine)), float(fine[-1])


def step_test(grid, vos=0.0):
    src = 'VS src 0 PWL(0 .5 4.5u .5 4.51u 2.5 12.5u 2.5 12.51u .5 20u .5)'
    tacq = 500e-9
    r = run(deck('buffered', 10000, tacq, grid, source=src, stop=20e-6, vos=vos), ['v(sh)', 'v(src)'])
    ta = apertures(tacq, 19)
    err = (np.interp(ta, r['time'], r['v(sh)']) - np.interp(ta, r['time'], r['v(src)'])) / LSB
    return err


def first_sustained(err, cycles):
    """First cycle (1-based) in `cycles` from which every remaining sample passes.
    Cycles 4 and 12 sample during the 10 ns source ramps and are not plateau samples."""
    for k in cycles:
        if all(abs(err[j - 1]) <= 0.5 for j in cycles if j >= k):
            return k
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--jobs', type=int, default=2)
    ap.add_argument('--out', default=str(HERE / 'results'))
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    jobs = [(p, rs, t, g) for p in ('direct', 'buffered') for rs in RS_LIST for t in TACQ_LIST for g in GRIDS]
    corner_jobs = [('buffered', rs, t, GRIDS[1], c) for rs in RS_LIST for t in TACQ_LIST for c in CAP_CORNERS]
    with Pool(a.jobs) as pool:
        res = dict(pool.map(simulate, jobs + corner_jobs))

    rows = []
    for p in ('direct', 'buffered'):
        for rs in RS_LIST:
            for t in TACQ_LIST:
                base, fine = res[(p, rs, t, GRIDS[0])], res[(p, rs, t, GRIDS[1])]
                cls, worst, guard, var, last = classify(base['err'], fine['err'])
                row = dict(path=p, rs_ohm=rs, tacq_ns=round(t * 1e9), classification=cls,
                           last_cycle_error_lsb=last, last3_worst_abs_lsb=worst, grid_guard_lsb=guard,
                           last3_variation_lsb=var, periodic=var <= 0.02)
                if p == 'direct':
                    row['analytic_max_diff_lsb'] = float(np.max(np.abs(np.array(fine['err']) -
                                                                       direct_analytic(rs, t))))
                else:
                    row['dc_offset_lsb'] = fine['dc_offset_lsb']
                    corner = max(float(np.max(np.abs(res[(p, rs, t, GRIDS[1], c)]['err'][-3:]))) for c in CAP_CORNERS)
                    row['cap_corner_worst_lsb'] = corner
                    row['robust'] = cls == 'PASS' and corner + guard <= 0.5
                rows.append(row)

    keys = ['path', 'rs_ohm', 'tacq_ns', 'classification', 'last_cycle_error_lsb', 'last3_worst_abs_lsb',
            'grid_guard_lsb', 'last3_variation_lsb', 'periodic', 'analytic_max_diff_lsb', 'dc_offset_lsb',
            'cap_corner_worst_lsb', 'robust']
    with open(out / 'acquisition_matrix.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, keys)
        w.writeheader()
        w.writerows(rows)

    # selected design: smallest passing window per path and source resistance
    selected = {}
    for p in ('direct', 'buffered'):
        for rs in RS_LIST:
            ok = [r['tacq_ns'] for r in rows if r['path'] == p and r['rs_ohm'] == rs and r['classification'] == 'PASS']
            selected['%s_%d' % (p, rs)] = min(ok) if ok else None
    robust = {}
    for rs in RS_LIST:
        ok = [r['tacq_ns'] for r in rows if r['path'] == 'buffered' and r['rs_ohm'] == rs and r['robust']]
        robust['buffered_%d' % rs] = min(ok) if ok else None

    steps = {}
    for g in GRIDS:
        steps[g] = step_test(g)
    e = steps[GRIDS[1]]
    step = dict(grid_guard_lsb=float(np.max(np.abs(steps[GRIDS[0]] - e))),
                rising_first_passing_cycle=first_sustained(e, range(5, 12)),
                falling_first_passing_cycle=first_sustained(e, range(13, 20)),
                rising_last_plateau_error_lsb=float(e[10]), falling_last_plateau_error_lsb=float(e[18]),
                error_lsb=e.tolist())
    # offset sensitivity of the selected point (datasheet maximum offset +-150 uV)
    sens = {}
    for v in (-150e-6, 150e-6):
        for c in ('',) + CAP_CORNERS:
            r = run(deck('buffered', 10000, 500e-9, GRIDS[1], vos=v, cap=c), ['v(sh)', 'v(src)'])
            ta = apertures(500e-9)
            er = (np.interp(ta, r['time'], r['v(sh)']) - np.interp(ta, r['time'], r['v(src)'])) / LSB
            sens[('VOS=%+duV %s' % (round(v * 1e6), c or 'nominal Cin')).strip()] = float(np.max(np.abs(er[-3:])))

    checks = {
        'all cases periodic (last-3 variation <= 0.02 LSB)': all(r['periodic'] for r in rows),
        'all grid guards <= 0.02 LSB': all(r['grid_guard_lsb'] <= 0.02 for r in rows) and step['grid_guard_lsb'] <= 0.02,
        'direct path matches analytic solution within 0.02 LSB':
            all(r['analytic_max_diff_lsb'] <= 0.02 for r in rows if r['path'] == 'direct'),
        'no INDETERMINATE case': all(r['classification'] != 'INDETERMINATE' for r in rows),
    }
    summary = dict(rows=rows, selected=selected, selected_robust=robust, step=step, offset_sensitivity_selected=sens, checks=checks)
    (out / 'summary.json').write_text(json.dumps(summary, indent=1))

    print('%-9s %6s %5s  %-13s %12s %10s %12s' % ('path', 'Rs', 'Tacq', 'class', 'worst LSB', 'guard', 'Cin corner'))
    for r in rows:
        print('%-9s %6d %5d  %-13s %12.4g %10.2g %12s' % (r['path'], r['rs_ohm'], r['tacq_ns'], r['classification'],
                                                          r['last3_worst_abs_lsb'], r['grid_guard_lsb'],
                                                          '%.4g' % r['cap_corner_worst_lsb'] if 'robust' in r else ''))
    print('selected (nominal):', selected)
    print('selected (all input-capacitance corners):', robust)
    print('step:', {k: v for k, v in step.items() if k != 'error_lsb'})
    print('offset sensitivity (selected point, worst last-3):', sens)
    for k, v in checks.items():
        print('%-58s %s' % (k, 'PASS' if v else 'FAIL'))
    return 0 if all(checks.values()) else 1


if __name__ == '__main__':
    sys.exit(main())
