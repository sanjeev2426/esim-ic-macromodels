#!/usr/bin/env python3
"""INA240A1 model checks against datasheet SBOS662C section 7.5 (TA = 25 C).
Default conditions: VS = 5 V, VCM = 12 V, REF1 = REF2 = VS/2.
Usage: NGSPICE=/path/to/ngspice python3 run.py [--markdown out.md]
"""
import sys
from math import log10
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'common'))
from spice import Checks, crossing, run  # noqa: E402

MODEL = Path(__file__).resolve().parents[1] / 'model' / 'INA240A1.sub'
DS = 'SBOS662C 7.5'


def deck(vsense='0', vcm='12', vs=5.0, ref1=None, ref2=None, load='RL out 0 10k', extra=''):
    ref1 = '%g' % (vs / 2) if ref1 is None else ref1
    ref2 = '%g' % (vs / 2) if ref2 is None else ref2
    return ('.include %s\n.options reltol=1e-6 abstol=1e-12 vntol=1e-7\n.temp 25\n'
            'VS vs 0 %g\nVCM cm 0 %s\nVSN inp cm %s\nRSHORT inn cm 1e-6\n'
            'VR1 ref1 0 %s\nVR2 ref2 0 %s\nXU inp inn 0 vs ref2 ref1 out INA240A1\n%s\n%s\n') % (
        MODEL, vs, vcm, vsense, ref1, ref2, load, extra)


def op(d, vecs):
    r = run(d + '.op\n', vecs)
    return [r[v][0] for v in vecs]


def vos_in(vcm='12', vs=5.0, ref=None):
    """Input-referred offset: output deviation from the reference midpoint / 20."""
    ref = vs / 2 if ref is None else ref
    (vo,) = op(deck('0', vcm, vs, '%g' % ref, '%g' % ref, load=''), ['v(out)'])  # unloaded, as in 7.5
    return (vo - ref) / 20


def main():
    c = Checks('INA240A1')
    # gain and gain error (two points inside the linear range)
    a, = op(deck('-50m'), ['v(out)']); b, = op(deck('50m'), ['v(out)'])
    g = (b - a) / 0.1
    c.add('gain (VSENSE +-50 mV)', g, typ=20, tol=0.01, unit='V/V', source=DS)
    c.add('gain error', abs(g / 20 - 1) * 100, lo=0, hi=0.2, unit='%', source=DS)
    # offset and DC rejection terms
    c.add('input offset, VOS parameter 0', abs(vos_in()) * 1e6, lo=0, hi=25, unit='uV', source=DS)
    v1, v2 = vos_in('-4'), vos_in('80')
    c.add('CMRR, DC, VCM -4 V to 80 V', 20 * log10(84 / abs(v2 - v1)), typ=132, tol=1, lo=120, unit='dB', source=DS)
    p = abs(vos_in(vs=5.5) - vos_in(vs=2.7)) / 2.8
    c.add('PSRR, VS 2.7 to 5.5 V', p * 1e6, typ=1, tol=0.1, hi=10, unit='uV/V', source=DS)
    r = abs(vos_in(ref=4.5) - vos_in(ref=0.5)) / 4.0
    c.add('reference voltage rejection (A1)', r * 1e6, typ=20, tol=1, unit='uV/V', source=DS)
    # reference divider: REF1 = VS, REF2 = GND gives VS/2
    vo, = op(deck('0', ref1='5', ref2='0'), ['v(out)'])
    c.add('midpoint, REF1 = VS, REF2 = GND', abs(vo / 2.5 - 1) * 100, lo=0, hi=0.1, unit='% error', source='8.4.3.2')
    # input bias current
    ib, = op(deck('0'), ['i(vsn)'])
    c.add('input bias current, IN+', abs(ib) * 1e6, typ=90, tol=2, unit='uA', source=DS)
    # supply current
    iq, = op(deck('0', load=''), ['i(vs)'])
    c.add('quiescent current', -iq * 1e3, typ=1.8, tol=0.05, hi=2.4, unit='mA', source=DS)
    # output swing with 10 kohm load
    hi_, = op(deck('1', ref1='2.5', ref2='2.5'), ['v(out)'])
    lo_, = op(deck('-1', ref1='2.5', ref2='2.5'), ['v(out)'])
    c.add('swing to VS, 10 kohm', (5 - hi_) * 1e3, typ=50, tol=5, hi=200, unit='mV from VS', source=DS)
    c.add('swing to GND, 10 kohm', lo_ * 1e3, typ=1, tol=0.5, hi=10, unit='mV', source=DS)
    # small-signal bandwidth (AC on VSENSE)
    r = run(deck('dc 0 ac 1') + '.ac dec 50 1k 10meg\n', ['vm(out)'])
    f, m = r['frequency'], r['vm(out)']
    f3 = np.interp(-(m[0] / np.sqrt(2)), -m, f)
    c.add('-3 dB bandwidth', f3 / 1e3, typ=400, tol=20, unit='kHz', source=DS)
    # AC CMRR at 50 kHz: common-mode excitation, output referred to input via gain
    r = run(deck('0', vcm='dc 12 ac 1') + '.ac lin 1 50k 50k\n', ['vm(out)'])
    gain50 = 20 / np.sqrt(1 + (50e3 / 400e3) ** 2)
    c.add('CMRR, AC, 50 kHz', 20 * log10(gain50 / r['vm(out)'][0]), typ=93, tol=1, unit='dB', source=DS)
    # slew rate: 4 V output step (VSENSE -0.1 V -> +0.1 V around a 2.5 V reference)
    r = run(deck('PULSE(-0.1 0.1 1u 1n 1n 20u 40u)') + '.tran 10n 12u 0 10n\n', ['v(out)'])
    t, v = r['time'], r['v(out)']
    t20 = crossing(t, v, 0.5 + 0.2 * 4, True); t80 = crossing(t, v, 0.5 + 0.8 * 3.95, True)
    sr = (0.8 * 3.95 - 0.2 * 4 + 0.0) / (t80 - t20) / 1e6
    c.add('slew rate, 4 V step', sr, typ=2, tol=0.2, unit='V/us', source=DS)
    # noise density at 10 kHz, input-referred
    r = run(deck('dc 0 ac 1') + '.noise v(out) VSN dec 10 1k 100k\n', ['inoise_spectrum'])
    # .noise writes spectra in the noise plot; read input-referred density
    c.add('input noise density, 10 kHz', float(np.interp(10e3, r['frequency'], r['inoise_spectrum'])) * 1e9,
          typ=40, tol=2, unit='nV/rtHz', source=DS)
    # 1 nF capacitive load: step settles without sustained oscillation
    r = run(deck('PULSE(0 10m 1u 1n 1n 20u 40u)', load='RL out 0 10k\nCL out 0 1n') + '.tran 10n 20u 0 10n\n', ['v(out)'])
    tail = r['v(out)'][r['time'] > 15e-6]
    c.add('1 nF load: settled ripple after step', (tail.max() - tail.min()) * 1e3, lo=0, hi=1, unit='mVpp', source=DS)

    ok = c.report()
    if '--markdown' in sys.argv:
        Path(sys.argv[sys.argv.index('--markdown') + 1]).write_text(c.markdown() + '\n')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
