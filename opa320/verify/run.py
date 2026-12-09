#!/usr/bin/env python3
"""OPA320 model checks against datasheet SBOS513F (TA = 25 C, VS = 5 V,
RL = 10 kohm to VS/2 unless noted).
Usage: NGSPICE=/path/to/ngspice python3 run.py [--markdown out.md]
"""
import sys
from math import log10
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'common'))
from spice import Checks, crossing, run  # noqa: E402

MODEL = Path(__file__).resolve().parents[1] / 'model' / 'OPA320.sub'
DS = 'SBOS513F'
HEAD = '.include %s\n.options reltol=1e-6 abstol=1e-14 vntol=1e-9\n.temp 25\n' % MODEL


def follower(vin='2.5', vs=5.0, load='RL out mid 10k', extra=''):
    return HEAD + ('VS vp 0 %g\nVMID mid 0 %g\nVI inp 0 %s\nXU inp out vp 0 out OPA320\n%s\n%s\n'
                   % (vs, vs / 2, vin, load, extra))


def openloop(vs=5.0, vcm=None, extra=''):
    """Aol fixture: DC feedback through a huge inductor, AC ground at -IN."""
    vcm = vs / 2 if vcm is None else vcm
    return HEAD + ('VS vp 0 %g\nVI inp 0 dc %g ac 1\nXU inp inn vp 0 out OPA320\nLF out inn 1e12\n'
                   'CG inn 0 1\nRL out 0 1e9\n%s\n' % (vs, vcm, extra))


def vos(vs=5.0, vcm=None):
    """Input offset at a given VCM. Gain-of-2 fixture (10 k / 10 k to VREF) keeps
    the output at mid-supply while the inputs sit at VCM (even at V-)."""
    vcm = vs / 2 if vcm is None else vcm
    vref = 2 * vcm - vs / 2
    d = HEAD + ('VS vp 0 %g\nVI inp 0 %g\nVR ref 0 %g\nR1 inn ref 10k\nR2 inn out 10k\n'
                'XU inp inn vp 0 out OPA320\n' % (vs, vcm, vref))
    out = run(d + '.op\n', ['v(out)'])['v(out)'][0]
    return (out - (2 * vcm - vref)) / 2


def main():
    c = Checks('OPA320')
    r = run(openloop() + '.ac dec 50 0.1 1g\n', ['vdb(out)', 'vm(out)'])
    f, db, m = r['frequency'], r['vdb(out)'], r['vm(out)']
    c.add('open-loop gain (DC), 10 kohm', db[0], typ=132, tol=1, lo=114, unit='dB', source=DS)
    fu = float(np.exp(np.interp(0, -np.log(m), np.log(f))))
    c.add('gain-bandwidth (unity crossover)', fu / 1e6, typ=20, tol=2, unit='MHz', source=DS)
    r = run(openloop().replace('RL out 0 1e9', 'RL out 0 1e9\nCL out 0 50p') + '.ac dec 200 1meg 200meg\n',
            ['vm(out)', 'vp(out)'])
    f, m, ph = r['frequency'], r['vm(out)'], np.unwrap(r['vp(out)'])
    i = np.argmin(np.abs(np.log(m)))
    c.add('phase margin, CL = 50 pF', 180 + np.degrees(ph[i]), typ=47, tol=3, unit='deg', source=DS)
    c.add('input offset, VOS parameter 0', abs(vos()) * 1e6, lo=0, hi=150, unit='uV', source=DS)
    cm = abs(vos(vs=5.5, vcm=5.6) - vos(vs=5.5, vcm=-0.1)) / 5.7
    c.add('CMRR, (V-)-0.1 V < VCM < (V+)+0.1 V, 5.5 V', 20 * log10(1 / cm), typ=114, tol=1, lo=100, unit='dB', source=DS)
    ps = abs(vos(5.5, 0.0) - vos(1.8, 0.0)) / 3.7
    c.add('PSRR, VS 1.8 to 5.5 V', ps * 1e6, typ=5, tol=0.3, hi=20, unit='uV/V', source=DS)
    r = run(follower(load='') + '.op\n', ['i(vi)'])
    c.add('input bias current', abs(r['i(vi)'][0]) * 1e12, typ=0.2, tol=0.05, hi=0.9, unit='pA', source=DS)
    r = run(follower(vin='2.75', vs=5.5, load='') + '.op\n', ['i(vs)'])
    c.add('quiescent current, 5.5 V', -r['i(vs)'][0] * 1e3, typ=1.5, tol=0.05, hi=1.75, unit='mA', source=DS)
    for rl, typ, mx in (('10k', 10, 20), ('2k', 25, 35)):
        hi_ = run(follower('5.2', load='RL out mid %s' % rl) + '.op\n', ['v(out)'])['v(out)'][0]
        lo_ = run(follower('-0.2', load='RL out mid %s' % rl) + '.op\n', ['v(out)'])['v(out)'][0]
        c.add('swing from rails, RL = %s (worst rail)' % rl, max(5 - hi_, lo_) * 1e3, typ=typ, tol=3, hi=mx,
              unit='mV', source=DS)
    r = run(follower('5.0', vs=5.5, load='VSC out 0 0') + '.op\n', ['i(vsc)'])
    c.add('short-circuit current, 5.5 V', abs(r['i(vsc)'][0]) * 1e3, typ=65, tol=6.5, unit='mA', source=DS)
    r = run(openloop(extra='IZ 0 out dc 0 ac 1').replace('dc 2.5 ac 1', 'dc 2.5') + '.ac lin 1 1meg 1meg\n',
            ['vm(out)'])
    c.add('open-loop output resistance, 1 MHz', r['vm(out)'][0], typ=90, tol=9, unit='ohm', source=DS)
    r = run(follower('PULSE(1 4 100n 5n 5n 3u 6u)') + '.tran 0.1n 1.5u 0 0.1n\n', ['v(out)'])
    t, v = r['time'], r['v(out)']
    sr = 1.8 / (crossing(t, v, 3.4, True) - crossing(t, v, 1.6, True)) / 1e6
    c.add('slew rate, G = +1, 3 V step', sr, typ=10, tol=1, unit='V/us', source=DS)
    r = run(follower('PULSE(1.5 3.5 100n 1n 1n 3u 6u)') + '.tran 0.1n 1.5u 0 0.1n\n', ['v(out)'])
    t, v = r['time'], r['v(out)']
    for frac, typ, name in ((1e-3, 0.25, '0.1 %'), (1e-4, 0.32, '0.01 %')):
        bad = np.flatnonzero(np.abs(v - 3.5) > frac * 2)
        ts = t[bad[-1] + 1] - 100.5e-9
        c.add('settling time %s, 2 V step, G = +1' % name, ts * 1e6, typ=typ, tol=0.25 * typ, unit='us', source=DS)
    r = run(follower('dc 2.5 ac 1') + '.noise v(out) VI dec 20 10 1meg\n', ['onoise_spectrum'])
    fn, en = r['frequency'], r['onoise_spectrum'] * 1e9
    c.add('voltage noise, 1 kHz', float(np.interp(1e3, fn, en)), typ=8.5, tol=0.43, unit='nV/rtHz', source=DS)
    c.add('voltage noise, 10 kHz', float(np.interp(1e4, fn, en)), typ=7, tol=0.35, unit='nV/rtHz', source=DS)
    d = HEAD + ('VS vp 0 5\nVI src 0 dc 2.5 ac 1\nVAP src inp 0\nVAN src inn 0\nXU inp inn vp 0 out OPA320\n'
                'HM meas 0 VAP 1\nRM meas 0 1e9 noisy=0\n')
    r = run(d + '.noise v(meas) VI dec 10 100 10k\n', ['onoise_spectrum'])
    c.add('current noise, 1 kHz', float(np.interp(1e3, r['frequency'], r['onoise_spectrum'])) * 1e15,
          typ=0.6, tol=0.05, unit='fA/rtHz', source=DS)

    ok = c.report()
    if '--markdown' in sys.argv:
        Path(sys.argv[sys.argv.index('--markdown') + 1]).write_text(c.markdown() + '\n')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
