#!/usr/bin/env python3
"""TLV3201 model checks against datasheet SBOS561C (TA = 25 C).

Each check compares a simulated quantity with the datasheet typical value
(tolerance stated) and, where the datasheet gives one, its MIN/MAX limit.
Usage: NGSPICE=/path/to/ngspice python3 run.py [--markdown out.md]
"""
import sys
from math import log10
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'common'))
from spice import Checks, crossing, run  # noqa: E402

MODEL = Path(__file__).resolve().parents[1] / 'model' / 'TLV3201.sub'
HEAD = '.include %s\n.options method=gear maxord=2 reltol=1e-5 abstol=1e-12 vntol=1e-7\n' % MODEL


def dut(vcc, inp, inn, load='', extra=''):
    return HEAD + 'VCC vcc 0 %g\nVP inp 0 %s\nVN inn 0 %s\nXU out 0 inp inn vcc TLV3201\n%s\n%s\n' % (
        vcc, inp, inn, load, extra)


def final(deck, vec, t=2e-6):
    d = run(deck + '.tran 1n %g\n' % t, [vec])
    return d[vec][-1]


def trip_points(vcc, vcm):
    """Upper and lower switching thresholds from a quasi-static differential triangle
    (0.6 V/s, so the overdrive-dependent delay adds < 0.02 mV)."""
    deck = dut(vcc, 'PWL(0 %g 10m %g 20m %g)' % (vcm - 3e-3, vcm + 3e-3, vcm - 3e-3), '%g' % vcm,
               'RL out 0 1Meg')
    d = run(deck + '.tran 1u 20m 0 1u\n', ['v(out)', 'v(inp)'])
    t, vo, vi = d['time'], d['v(out)'], d['v(inp)']
    tu = crossing(t, vo, vcc / 2, rising=True)
    td = crossing(t, vo, vcc / 2, rising=False, after=10e-3)
    return np.interp(tu, t, vi) - vcm, np.interp(td, t, vi) - vcm


def main():
    c = Checks('TLV3201')
    ds = 'SBOS561C'

    # 1. output state across supply and common-mode range (no load)
    ok = 0; n = 0
    for vcc in (2.7, 3.3, 5.0, 5.5):
        for vcm in (-0.2, vcc / 2, vcc + 0.2):
            for sign in (+1, -1):
                v = final(dut(vcc, '%g' % (vcm + sign * 0.02), '%g' % vcm, 'RL out 0 1Meg'), 'v(out)')
                want = vcc if sign > 0 else 0.0
                ok += abs(v - want) <= 0.05; n += 1
    c.add('output state, 4 supplies x 3 VCM x 2 states', ok, typ=n, tol=0, unit='cases', source='6.3/6.5')
    # no phase inversion with an input 0.5 V outside each rail
    v1 = final(dut(5, '5.5', '2.5', 'RL out 0 1Meg'), 'v(out)')
    v2 = final(dut(5, '-0.5', '2.5', 'RL out 0 1Meg'), 'v(out)')
    c.add('no phase inversion, inputs 0.5 V beyond rails', int(v1 > 4.95) + int(v2 < 0.05), typ=2, tol=0,
          unit='cases', source='Fig. 25')

    # 2. hysteresis, CMRR, PSRR from switching thresholds
    up, dn = trip_points(5, 2.5)
    c.add('hysteresis, 5 V', (up - dn) * 1e3, typ=1.2, tol=0.05, unit='mV', source=ds + ' 6.5')
    up27, dn27 = trip_points(2.7, 1.35)
    c.add('hysteresis, 2.7 V', (up27 - dn27) * 1e3, typ=1.2, tol=0.05, unit='mV', source=ds + ' 6.7')
    c.add('input offset (VOS parameter = 0), 5 V', abs(up + dn) / 2 * 1e3, lo=0, hi=3, unit='mV', source=ds + ' 6.5')
    a = trip_points(5, -0.2); b = trip_points(5, 5.2)
    cmrr = 20 * log10(5.4 / abs((b[0] + b[1]) / 2 - (a[0] + a[1]) / 2))
    c.add('CMRR, -0.2 V < VCM < 5.2 V, 5 V', cmrr, typ=70, tol=1, lo=60, unit='dB', source=ds + ' 6.5')
    a = trip_points(2.7, -0.2); b = trip_points(2.7, 2.9)
    cmrr27 = 20 * log10(3.1 / abs((b[0] + b[1]) / 2 - (a[0] + a[1]) / 2))
    c.add('CMRR, -0.2 V < VCM < 2.9 V, 2.7 V', cmrr27, typ=68, tol=1, lo=56, unit='dB', source=ds + ' 6.7')
    a = trip_points(2.5, 1.25); b = trip_points(5.5, 2.75)
    psrr = 20 * log10(3.0 / abs((b[0] + b[1]) / 2 - (a[0] + a[1]) / 2 - 0 * 1))
    # remove the CMRR contribution of the different mid-supply VCM (both at VCC/2: none)
    c.add('PSRR, VCC 2.5 to 5.5 V', psrr, typ=85, tol=1.5, lo=65, unit='dB', source=ds + ' 6.5')

    # 3. input bias current
    d = run(dut(5, '2.52', '2.5', 'RL out 0 1Meg') + '.op\n', ['i(vp)'])
    c.add('input bias current, 5 V', abs(d['i(vp)'][0]) * 1e12, typ=1, tol=0.5, hi=50, unit='pA', source=ds + ' 6.5')

    # 4. output drive: 4 mA swing and short-circuit current
    for vcc, voh_t, voh_m, vol_t, vol_m, isrc, isrc_min, isnk, isnk_min, sec in (
            (5.0, 120, 140, 175, 190, 60, 52, 48, 40, '6.5'), (2.7, 210, 250, 230, 260, 21, 15, 19, 13, '6.7')):
        voh = vcc - final(dut(vcc, '%g' % (vcc / 2 + .02), '%g' % (vcc / 2), 'IL out 0 4m'), 'v(out)')
        vol = final(dut(vcc, '%g' % (vcc / 2 - .02), '%g' % (vcc / 2), 'IL vcc out 4m'), 'v(out)')
        c.add('VOH from rail, 4 mA source, %g V' % vcc, voh * 1e3, typ=voh_t, tol=5, hi=voh_m, unit='mV', source=ds + ' ' + sec)
        c.add('VOL, 4 mA sink, %g V' % vcc, vol * 1e3, typ=vol_t, tol=5, hi=vol_m, unit='mV', source=ds + ' ' + sec)
        d = run(dut(vcc, '%g' % (vcc / 2 + .02), '%g' % (vcc / 2), 'VSH out 0 0') + '.tran 1n 2u\n', ['i(vsh)'])
        c.add('short-circuit current, sourcing, %g V' % vcc, d['i(vsh)'][-1] * 1e3, typ=isrc, tol=0.1 * isrc, lo=isrc_min,
              unit='mA', source=ds + ' ' + sec)
        d = run(dut(vcc, '%g' % (vcc / 2 - .02), '%g' % (vcc / 2), 'VSH vcc out 0') + '.tran 1n 2u\n', ['i(vsh)'])
        c.add('short-circuit current, sinking, %g V' % vcc, d['i(vsh)'][-1] * 1e3, typ=isnk, tol=0.1 * isnk, lo=isnk_min,
              unit='mA', source=ds + ' ' + sec)

    # 5. quiescent current (output high and low, unloaded)
    for vcc, iq_t, iq_m, sec in ((5.0, 40, 50, '6.5'), (2.7, 36, 46, '6.7')):
        vals = []
        for sign in (1, -1):
            d = run(dut(vcc, '%g' % (vcc / 2 + sign * .02), '%g' % (vcc / 2)) + '.tran 1n 2u\n', ['i(vcc)'])
            vals.append(-d['i(vcc)'][-1] * 1e6)
        c.add('quiescent current, %g V (worst state)' % vcc, max(vals), typ=iq_t, tol=1, hi=iq_m, unit='uA', source=ds + ' ' + sec)

    # 6. switching: propagation delay, rise and fall time, 15 pF load
    table = {5.0: dict(lh20=47, lh100=43, hl20=45, hl100=42, tr=2.9, tf=3.7),
             2.7: dict(lh20=47, lh100=42, hl20=40, hl100=38, tr=4.8, tf=5.2)}
    for vcc, ref in table.items():
        sec = '6.6' if vcc == 5 else '6.8'
        vcm = vcc / 2
        for od in (0.02, 0.1):
            deck = dut(vcc, 'PULSE(%g %g 200n 1n 1n 400n 800n)' % (vcm - od, vcm + od), '%g' % vcm, 'CL out 0 15p')
            d = run(deck + '.tran 0.05n 1.2u 0 0.05n\n', ['v(out)', 'v(inp)'])
            t, vo, vi = d['time'], d['v(out)'], d['v(inp)']
            tin_r = crossing(t, vi, vcm, True); tin_f = crossing(t, vi, vcm, False, after=500e-9)
            lh = crossing(t, vo, vcc / 2, True, after=tin_r) - tin_r
            hl = crossing(t, vo, vcc / 2, False, after=tin_f) - tin_f
            k = int(od * 1000)
            c.add('tPD low-to-high, %d mV overdrive, %g V' % (k, vcc), lh * 1e9, typ=ref['lh%d' % k], tol=2, hi=50,
                  unit='ns', source=ds + ' ' + sec)
            c.add('tPD high-to-low, %d mV overdrive, %g V' % (k, vcc), hl * 1e9, typ=ref['hl%d' % k], tol=2, hi=50,
                  unit='ns', source=ds + ' ' + sec)
            if od == 0.02:
                r10 = crossing(t, vo, 0.1 * vcc, True, after=tin_r); r90 = crossing(t, vo, 0.9 * vcc, True, after=tin_r)
                f90 = crossing(t, vo, 0.9 * vcc, False, after=tin_f); f10 = crossing(t, vo, 0.1 * vcc, False, after=tin_f)
                c.add('rise time 10-90 %%, %g V' % vcc, (r90 - r10) * 1e9, typ=ref['tr'], tol=0.15 * ref['tr'],
                      unit='ns', source=ds + ' ' + sec)
                c.add('fall time 10-90 %%, %g V' % vcc, (f10 - f90) * 1e9, typ=ref['tf'], tol=0.15 * ref['tf'],
                      unit='ns', source=ds + ' ' + sec)

    ok = c.report()
    if '--markdown' in sys.argv:
        Path(sys.argv[sys.argv.index('--markdown') + 1]).write_text(c.markdown() + '\n')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
