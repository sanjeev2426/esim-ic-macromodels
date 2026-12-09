#!/usr/bin/env python3
"""OPA380 model checks against datasheet SBOS291G (TA = 25 C, VS = 5 V,
RL = 2 kohm to VS/2 unless noted).
Usage: NGSPICE=/path/to/ngspice python3 run.py [--markdown out.md]
"""
import sys
from math import log10
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'common'))
from spice import Checks, crossing, run  # noqa: E402

MODEL = Path(__file__).resolve().parents[1] / 'model' / 'OPA380.sub'
DS = 'SBOS291G'
HEAD = '.include %s\n.options reltol=1e-6 abstol=1e-14 vntol=1e-9\n.temp 25\n' % MODEL
# digitised datasheet voltage-noise curve (TIA study knots, nV/rtHz)
EN_KNOTS = [(10, 140), (100, 140), (1e3, 138), (2e3, 130), (5e3, 100), (1e4, 67), (2e4, 40),
            (1e5, 15), (1e6, 6), (2e6, 5.8), (1e7, 5.8)]


def follower(vin='2.5', vs=5.0, load='RL out mid 2k', extra=''):
    return HEAD + ('VS vp 0 %g\nVMID mid 0 %g\nVI inp 0 %s\nXU inp out vp 0 out OPA380\n%s\n%s\n'
                   % (vs, vs / 2, vin, load, extra))


def openloop(vs=5.0, vcm=None, extra=''):
    """Aol fixture: DC feedback through a huge inductor, AC ground at -IN."""
    vcm = vs / 2 if vcm is None else vcm
    return HEAD + ('VS vp 0 %g\nVI inp 0 dc %g ac 1\nXU inp inn vp 0 out OPA380\nLF out inn 1e12\n'
                   'CG inn 0 1\nRL out 0 1e9\n%s\n' % (vs, vcm, extra))


def vos(vs=5.0, vcm=None):
    """Input offset at a given VCM. Gain-of-2 fixture (10 k / 10 k to VREF) keeps
    the output at mid-supply while the inputs sit at VCM (even at V-)."""
    vcm = vs / 2 if vcm is None else vcm
    vref = 2 * vcm - vs / 2
    d = HEAD + ('VS vp 0 %g\nVI inp 0 %g\nVR ref 0 %g\nR1 inn ref 10k\nR2 inn out 10k\n'
                'XU inp inn vp 0 out OPA380\n' % (vs, vcm, vref))
    out = run(d + '.op\n', ['v(out)'])['v(out)'][0]
    return (out - (2 * vcm - vref)) / 2


def main():
    c = Checks('OPA380')
    # open-loop gain and gain-bandwidth
    r = run(openloop() + '.ac dec 50 0.1 1g\n', ['vdb(out)', 'vm(out)'])
    f, db, m = r['frequency'], r['vdb(out)'], r['vm(out)']
    c.add('open-loop gain (DC)', db[0], typ=130, tol=1, lo=110, unit='dB', source=DS)
    fu = float(np.exp(np.interp(0, -np.log(m), np.log(f))))
    c.add('gain-bandwidth (unity crossover)', fu / 1e6, typ=90, tol=9, unit='MHz', source=DS)
    # offset terms
    c.add('input offset, VOS parameter 0', abs(vos()) * 1e6, lo=0, hi=25, unit='uV', source=DS)
    cm = abs(vos(vcm=3.2) - vos(vcm=0.0)) / 3.2
    c.add('CMRR, V- < VCM < V+ - 1.8 V', 20 * log10(1 / cm), typ=110, tol=1, lo=100, unit='dB', source=DS)
    ps = abs(vos(5.5, 0.0) - vos(2.7, 0.0)) / 2.8
    c.add('PSRR, VS 2.7 to 5.5 V', ps * 1e6, typ=2.4, tol=0.2, hi=10, unit='uV/V', source=DS)
    # bias current, supply current
    r = run(follower(load='') + '.op\n', ['i(vi)'])
    c.add('input bias current', abs(r['i(vi)'][0]) * 1e12, typ=3, tol=0.5, hi=50, unit='pA', source=DS)
    r = run(follower(load='') + '.op\n', ['i(vs)'])
    c.add('quiescent current', -r['i(vs)'][0] * 1e3, typ=7.5, tol=0.2, hi=9.5, unit='mA', source=DS)
    # output swing, 2 kohm to VS/2
    hi_ = run(follower('5') + '.op\n', ['v(out)'])['v(out)'][0]
    lo_ = run(follower('0') + '.op\n', ['v(out)'])['v(out)'][0]
    c.add('swing from V+, 2 kohm to VS/2', (5 - hi_) * 1e3, typ=400, tol=20, hi=600, unit='mV', source=DS)
    c.add('swing from V-, 2 kohm to VS/2', lo_ * 1e3, typ=60, tol=10, hi=100, unit='mV', source=DS)
    # short-circuit current (output driven high, shorted to ground)
    r = run(follower('4', load='VSC out 0 0') + '.op\n', ['i(vsc)'])
    c.add('short-circuit current', abs(r['i(vsc)'][0]) * 1e3, typ=150, tol=15, unit='mA', source=DS)
    # open-loop output impedance at 1 MHz (AC current into OUT, open-loop fixture)
    r = run(openloop(extra='IZ 0 out dc 0 ac 1').replace('dc 2.5 ac 1', 'dc 2.5') + '.ac lin 1 1meg 1meg\n',
            ['vm(out)'])
    c.add('open-loop output impedance, 1 MHz', r['vm(out)'][0], typ=40, tol=4, unit='ohm', source=DS)
    # slew rate, G = +1, 4 V step
    r = run(follower('PULSE(0.5 4.5 100n 5n 5n 1u 2u)') + '.tran 0.05n 300n 0 0.05n\n', ['v(out)'])
    t, v = r['time'], r['v(out)']
    sr = 2.4 / (crossing(t, v, 3.7, True) - crossing(t, v, 1.3, True)) / 1e6
    c.add('slew rate, G = +1, 4 V step', sr, typ=80, tol=8, unit='V/us', source=DS)
    # voltage noise (follower, output-referred = input noise)
    r = run(follower('dc 2.5 ac 1') + '.noise v(out) VI dec 20 10 10meg\n', ['onoise_spectrum'])
    fn, en = r['frequency'], r['onoise_spectrum'] * 1e9
    c.add('voltage noise, 10 kHz', float(np.interp(1e4, fn, en)), typ=67, tol=3.35, unit='nV/rtHz', source=DS)
    c.add('voltage noise, 3 MHz (f > 1 MHz)', float(np.interp(3e6, fn, en)), typ=5.8, tol=0.29, unit='nV/rtHz',
          source=DS)
    dev = max(abs(np.interp(fk, fn, en) / ek - 1) for fk, ek in EN_KNOTS)
    c.add('noise curve, 11 digitised points, max deviation', dev * 100, lo=0, hi=10, unit='%', source=DS + ' Fig.')
    # current noise: both inputs held by ideal sources through ammeters (open loop),
    # so the input capacitances carry no current; a 1 V/A CCVS reads the INP current
    d = HEAD + ('VS vp 0 5\nVI src 0 dc 2.5 ac 1\nVAP src inp 0\nVAN src inn 0\nXU inp inn vp 0 out OPA380\n'
                'HM meas 0 VAP 1\nRM meas 0 1e9 noisy=0\n')
    r = run(d + '.noise v(meas) VI dec 10 1k 100k\n', ['onoise_spectrum'])
    c.add('current noise, 10 kHz', float(np.interp(1e4, r['frequency'], r['onoise_spectrum'])) * 1e15,
          typ=10, tol=0.5, unit='fA/rtHz', source=DS)

    ok = c.report()
    if '--markdown' in sys.argv:
        Path(sys.argv[sys.argv.index('--markdown') + 1]).write_text(c.markdown() + '\n')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
