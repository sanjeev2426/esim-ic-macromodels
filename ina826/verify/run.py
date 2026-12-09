#!/usr/bin/env python3
"""INA826 model checks against datasheet SBOS562G (TA = 25 C, VS = +-15 V,
RL = 10 kohm, VREF = 0, G = 1 unless noted).
Usage: NGSPICE=/path/to/ngspice python3 run.py [--markdown out.md]
"""
import sys
from math import log10
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'common'))
from spice import Checks, crossing, run  # noqa: E402

MODEL = Path(__file__).resolve().parents[1] / 'model' / 'INA826.sub'
DS = 'SBOS562G'
RG = {1: None, 10: 5489, 100: 499, 1000: 49.5}


def deck(vd='0', vcm='0', g=1, vp=15.0, vn=-15.0, ref='0', load='RL out 0 10k', extra=''):
    rg = '' if RG[g] is None else 'RGX rg1 rg2 %g\n' % RG[g]
    return ('.include %s\n.options reltol=1e-6 abstol=1e-13 vntol=1e-8\n.temp 25\n'
            'VP vp 0 %g\nVN vn 0 %g\nVCM cm 0 %s\nVD inp cm %s\nRSH inn cm 1e-6\nVREF ref 0 %s\n%s'
            'XU inn rg1 rg2 vn ref out vp inp INA826\n%s\n%s\n') % (MODEL, vp, vn, vcm, vd, ref, rg, load, extra)


def op(d, vecs):
    r = run(d + '.op\n', vecs)
    return [r[v][0] for v in vecs]


def gain_ideal(g):
    return 1.0 if RG[g] is None else 1 + 49.4e3 / RG[g]


def main():
    c = Checks('INA826')
    # gain accuracy
    for g, gemax, getyp in ((1, 0.015, 0.003), (10, 0.15, 0.03), (100, 0.15, 0.04), (1000, 0.15, 0.04)):
        span = 10.0 / gain_ideal(g)
        a, = op(deck('%g' % -span, g=g), ['v(out)']); b, = op(deck('%g' % span, g=g), ['v(out)'])
        err = abs((b - a) / (2 * span) / gain_ideal(g) - 1) * 100
        c.add('gain error, G = %d, VO = +-10 V' % g, err, lo=0, hi=gemax, unit='%', source=DS)
    # bandwidth
    for g, bw in ((1, 1000), (10, 500), (100, 60), (1000, 6)):
        r = run(deck('dc 0 ac 1', g=g) + '.ac dec 40 100 20meg\n', ['vm(out)'])
        f, m = r['frequency'], r['vm(out)']
        f3 = np.interp(-(m[0] / np.sqrt(2)), -m, f) / 1e3
        c.add('-3 dB bandwidth, G = %d' % g, f3, typ=bw, tol=0.1 * bw, unit='kHz', source=DS)
    # CMRR (RTI): VCM from V- to V+ - 1 V
    for g, typ, mn in ((1, 95, 84), (10, 115, 104), (100, 130, 120), (1000, 130, 120)):
        o1, = op(deck('0', '-15', g), ['v(out)']); o2, = op(deck('0', '14', g), ['v(out)'])
        rti = abs(o2 - o1) / gain_ideal(g) / 29
        c.add('CMRR (RTI), G = %d' % g, 20 * log10(1 / rti), typ=typ, tol=4, lo=mn, unit='dB', source=DS)
    # PSRR (RTI): +-1.5 V to +-18 V
    for g, typ, mn in ((1, 124, 100), (1000, 140, 120)):
        o1, = op(deck('0', '0', g, 18, -18), ['v(out)']); o2, = op(deck('0', '0', g, 1.5, -1.5), ['v(out)'])
        rti = abs(o2 - o1) / gain_ideal(g) / 33
        c.add('PSRR (RTI), G = %d' % g, 20 * log10(1 / rti), typ=typ, tol=4, lo=mn, unit='dB', source=DS)
    # bias current, supply current
    ib, = op(deck(), ['i(vd)'])
    c.add('input bias current', abs(ib) * 1e9, typ=35, tol=2, hi=65, unit='nA', source=DS)
    iq, = op(deck(load=''), ['i(vp)'])
    c.add('quiescent current', -iq * 1e6, typ=200, tol=5, hi=250, unit='uA', source=DS)
    # output swing and short-circuit current
    # saturate the output through gain (G = 10, +-2 V) with the inputs inside their range
    hi_, = op(deck('2', g=10), ['v(out)']); lo_, = op(deck('-2', g=10), ['v(out)'])
    c.add('swing to V+, 10 kohm', 15 - hi_, typ=0.15, tol=0.01, unit='V from V+', source=DS)
    c.add('swing to V-, 10 kohm', lo_ + 15, typ=0.10, tol=0.01, unit='V from V-', source=DS)
    isc, = op(deck('1', load='VSC out 0 0'), ['i(vsc)'])
    c.add('short-circuit current, sourcing', isc * 1e3, typ=16, tol=1.6, unit='mA', source=DS)
    isc, = op(deck('-1', load='VSC out 0 0'), ['i(vsc)'])
    c.add('short-circuit current, sinking', -isc * 1e3, typ=16, tol=1.6, unit='mA', source=DS)
    # reference input
    o1, = op(deck(ref='-1'), ['v(out)']); o2, = op(deck(ref='1'), ['v(out)'])
    c.add('reference gain to output', (o2 - o1) / 2, typ=1, tol=1e-4, unit='V/V', source=DS)
    i1, = op(deck(ref='-1', load=''), ['i(vref)']); i2, = op(deck(ref='1', load=''), ['i(vref)'])
    c.add('reference input resistance', abs(2 / (i2 - i1)) / 1e3, typ=100, tol=1, unit='kohm', source=DS)
    # slew rate and settling, G = 1, 10 V step (-5 V to +5 V)
    r = run(deck('PULSE(-5 5 2u 1n 1n 40u 80u)') + '.tran 5n 40u 0 5n\n', ['v(out)'])
    t, v = r['time'], r['v(out)']
    sr = 6.0 / (crossing(t, v, 3, True) - crossing(t, v, -3, True)) / 1e6
    c.add('slew rate, G = 1', sr, typ=1, tol=0.1, unit='V/us', source=DS)
    out = np.abs(v - 5) > 1e-3                     # 0.01 % of 10 V
    ts = t[np.flatnonzero(out)[-1] + 1] - 2e-6
    c.add('settling time 0.01 %, G = 1, 10 V step', ts * 1e6, typ=12, tol=3, unit='us', source=DS)
    # noise (RTI) at 1 kHz
    for g, typ, name in ((100, 18, 'input-stage noise eNI, G = 100'), (1, 110, 'output-stage noise eNO, G = 1')):
        r = run(deck('dc 0 ac 1', g=g) + '.noise v(out) VD dec 10 100 10k\n', ['inoise_spectrum'])
        n = float(np.interp(1e3, r['frequency'], r['inoise_spectrum'])) * 1e9
        if g == 1:
            n = np.sqrt(max(n ** 2 - 18 ** 2, 0))  # remove the input-stage part to compare with eNO
        c.add(name + ' (1 kHz, RTI)', n, typ=typ, tol=0.05 * typ, unit='nV/rtHz', source=DS)
    # 1000 pF load stability
    r = run(deck('PULSE(0 0.1 2u 1n 1n 40u 80u)', load='RL out 0 10k\nCL out 0 1n') + '.tran 5n 30u 0 5n\n',
            ['v(out)'])
    tail = r['v(out)'][r['time'] > 20e-6]
    c.add('1000 pF load: ripple after step', (tail.max() - tail.min()) * 1e3, lo=0, hi=0.1, unit='mVpp', source=DS)

    ok = c.report()
    if '--markdown' in sys.argv:
        Path(sys.argv[sys.argv.index('--markdown') + 1]).write_text(c.markdown() + '\n')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
