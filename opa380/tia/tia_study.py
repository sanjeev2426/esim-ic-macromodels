#!/usr/bin/env python3
"""Photodiode transimpedance receiver (BPW34 + OPA380), simulated natively.

Circuit (selected design): RF = 1 Mohm, CF = 0.47 pF + 0.2 pF stray, 5 V detector
reverse bias, 5 V supply with 2.5 V reference, 2 kohm || 50 pF load, 25 C.
Detector: BPW34 engineering equivalent (bpw34_eq.sub), 2/3 A/W at 950 nm.

1. DC transfer, 0 to 2.5 uW
2. Compensation matrix: bias 0/3/5 V x CF 0/0.47/2.2/10 pF (+0.2 pF stray)
3. Noise and detection limit at 0, 100 nA and 1 uA background photocurrent:
   amplifier, feedback-resistor, detector dark-shot and shunt noise from ngspice
   .noise; background and signal shot noise (2qI) added, since the controlled
   photocurrent source is noiseless. SNR = 3 for a 1 kHz, 100 % modulated
   sinusoid in a 10 Hz - 20 kHz band (RMS optical amplitude).
Usage: NGSPICE=/path/to/ngspice python3 tia_study.py
"""
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'common'))
from spice import Checks, run  # noqa: E402

AMP = HERE.parent / 'model' / 'OPA380.sub'
PD = HERE / 'bpw34_eq.sub'
RESP = 2 / 3                  # A/W
Q = 1.602176634e-19


def receiver(bias=5.0, cf=0.47e-12, popt='DC 150n AC 1'):
    return ('.include %s\n.include %s\n.temp 25\n.options reltol=1e-6 abstol=1e-14 vntol=1e-9\n'
            'VCC vcc 0 5\nVREF ref 0 2.5\nVBIAS vdet ref %g\nVOPT p_w 0 %s\n'
            'XAMP ref sum vcc 0 out OPA380\nXPD sum vdet p_w bpw34_eq\n'
            'RF sum out 1Meg\nCF sum out %g\nCSTRAY sum out 0.2p\nRL out ref 2k\nCL out ref 50p\n'
            % (AMP, PD, bias, popt, cf))


def ac_response(bias, cf):
    r = run(receiver(bias, cf) + '.ac dec 100 10 100meg\n', ['vm(out)', 'vp(out)'])
    f, m = r['frequency'], r['vm(out)']
    m0 = m[0]
    f3 = float(np.exp(np.interp(-m0 / np.sqrt(2), -m[np.argmax(m):], np.log(f[np.argmax(m):]))))
    peak = 20 * np.log10(m.max() / m0)
    return m0, f3, peak


def noise_limit(i_bg):
    """Native output noise + added shot noise; returns (threshold W rms, NEP W/rtHz at 1 kHz)."""
    p_bg = i_bg / RESP
    r = run(receiver(popt='DC %g AC 1' % p_bg) + '.noise v(out,ref) VOPT dec 300 10 20k\n',
            ['onoise_spectrum', 'inoise_spectrum'])
    f = r['frequency']
    s_native = r['onoise_spectrum'] ** 2                     # V^2/Hz at the output
    zt_w = r['onoise_spectrum'] / r['inoise_spectrum']       # |V_out / P| in V/W
    zt_i = zt_w / RESP                                       # V/A
    s_bg = 2 * Q * i_bg * zt_i ** 2
    n0 = np.trapezoid(s_native + s_bg, f)
    k = np.trapezoid(zt_i ** 2, f)
    z1 = np.interp(1e3, f, zt_w)
    # (z1 P)^2 = 9 (n0 + 2 q R sqrt2 P k): signal self-shot from the 100 % pedestal
    a, b, c = z1 ** 2, 9 * 2 * Q * RESP * np.sqrt(2) * k, 9 * n0
    p = (b + np.sqrt(b * b + 4 * a * c)) / (2 * a)
    nep = np.sqrt(np.interp(1e3, f, s_native + s_bg)) / z1
    return p, nep


def main():
    c = Checks('Photodiode TIA (BPW34 + OPA380)')
    # 1. DC transfer
    r = run(receiver() + '.dc VOPT 0 2.5u 0.05u\n', ['v(out)', 'v(sum)'])
    p, vo, vs = r['v-sweep'], r['v(out)'], r['v(sum)']
    g = -np.polyfit(p, vo, 1)[0]
    c.add('DC transimpedance gain, 0-2.5 uW', g / 1e6, typ=RESP, tol=0.05 * RESP, unit='V/uW')
    c.add('summing-node error, max over sweep', np.max(np.abs(vs - 2.5)) * 1e6, lo=0, hi=100, unit='uV')
    c.add('output at 2.5 uW (headroom 0.5-4.0 V)', vo[-1], lo=0.5, hi=4.0, unit='V')

    # 2. compensation matrix
    print('Compensation matrix (AC, 150 nW background):')
    print('  bias  CF(+0.2p)   |ZT| (V/uW)   -3dB BW (kHz)   peaking (dB)')
    table = {}
    for bias in (0.0, 3.0, 5.0):
        for cf in (0.0, 0.47e-12, 2.2e-12, 10e-12):
            m0, f3, pk = ac_response(bias, cf)
            table[(bias, cf)] = (m0, f3, pk)
            print('  %3.0f V  %5.2f pF   %10.4f   %12.1f   %10.2f' % (bias, cf * 1e12, m0 / 1e6, f3 / 1e3, pk))
    m0, f3, pk = table[(5.0, 0.47e-12)]
    c.add('selected (5 V, 0.47 pF): peaking', pk, lo=0, hi=1.0, unit='dB')
    c.add('selected (5 V, 0.47 pF): bandwidth', f3 / 1e3, lo=100, unit='kHz')
    c.add('uncompensated (0 V, CF 0): peaking', table[(0.0, 0.0)][2], lo=3.0, unit='dB')

    # 3. noise and detection limit
    print('Detection limit (SNR 3, 10 Hz - 20 kHz, 1 kHz 100 % modulation):')
    earlier = {0: 114.70, 100e-9: 161.52, 1e-6: 377.46}   # datasheet-based estimate, TIA study R2
    for ib in (0.0, 100e-9, 1e-6):
        p_th, nep = noise_limit(ib)
        print('  background %6.0f nA: threshold %7.2f pW rms, NEP(1 kHz) %.4f pW/rtHz'
              ' (earlier datasheet-based estimate %.2f pW)' % (ib * 1e9, p_th * 1e12, nep * 1e12, earlier[ib]))
        c.add('threshold at %.0f nA vs separate datasheet estimate' % (ib * 1e9), p_th * 1e12,
              typ=earlier[ib], tol=0.05 * earlier[ib], unit='pW rms')
    return 0 if c.report() else 1


if __name__ == '__main__':
    sys.exit(main())
