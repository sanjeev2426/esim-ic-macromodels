"""Minimal ngspice runner and spec-check helpers shared by the model folders."""
import os
import re
import subprocess
import tempfile
from pathlib import Path

import numpy as np

NGSPICE = os.environ.get('NGSPICE', 'ngspice')
SPICEINIT = 'set ngbehavior=psa\n'          # same compatibility mode as the eSim projects


def run(deck, vectors, workdir=None, timeout=600, post=()):
    """Run a netlist body (without .control) and return {vector: array}.

    `deck` must contain the analysis line (e.g. '.tran ...' or '.op'). Vectors
    are written with wrdata after the analysis; `post` adds control commands
    before that (a '.noise' analysis selects the noise spectrum plot itself).
    """
    tmp = Path(workdir or tempfile.mkdtemp(prefix='ngs_'))
    tmp.mkdir(parents=True, exist_ok=True)
    (tmp / '.spiceinit').write_text(SPICEINIT)
    out = tmp / 'data.txt'
    analysis = [l for l in deck.splitlines() if l.strip().lower().startswith(('.tran', '.op', '.dc', '.ac', '.noise'))]
    body = [l for l in deck.splitlines() if l not in analysis]
    ctl = ['.control', 'set noaskquit', 'set wr_singlescale', 'set wr_vecnames', 'set numdgt=12']
    ctl += [a.strip()[1:] for a in analysis]
    if any(a.strip().lower().startswith('.noise') for a in analysis):
        ctl.append('setplot noise1')
    ctl += list(post)
    ctl += ['wrdata %s %s' % (out, ' '.join(vectors)), 'echo RUN_COMPLETE', 'quit', '.endc', '.end']
    (tmp / 'deck.cir').write_text('\n'.join(['* generated deck'] + body + ctl) + '\n')
    p = subprocess.run([NGSPICE, '-b', 'deck.cir'], cwd=tmp, capture_output=True, text=True, timeout=timeout)
    log = p.stdout + p.stderr
    bad = [l for l in log.splitlines() if re.search(r'(?i)\berror\b|fatal|timestep too small|singular', l)]
    if p.returncode != 0 or 'RUN_COMPLETE' not in p.stdout or bad or not out.is_file():
        raise RuntimeError('ngspice failed in %s:\n%s' % (tmp, '\n'.join(bad or log.splitlines()[-15:])))
    names = out.read_text().split('\n', 1)[0].split()
    data = np.loadtxt(out, skiprows=1, ndmin=2)
    return {n.lower(): data[:, i] for i, n in enumerate(names)}


def crossing(t, v, level, rising=None, after=0.0):
    """First linear-interpolated crossing of `level` after time `after`."""
    d = v - level
    for i in range(len(t) - 1):
        if t[i + 1] < after:
            continue
        up, dn = d[i] < 0 <= d[i + 1], d[i] > 0 >= d[i + 1]
        if (rising is None and (up or dn)) or (rising is True and up) or (rising is False and dn):
            return t[i] - d[i] * (t[i + 1] - t[i]) / (d[i + 1] - d[i])
    return None


class Checks:
    """Collects (name, value, typical, tolerance, min, max) rows and prints a table."""

    def __init__(self, title):
        self.title, self.rows = title, []

    def add(self, name, value, typ=None, tol=None, lo=None, hi=None, unit='', source=''):
        ok = value is not None and np.isfinite(value)
        if ok and typ is not None and tol is not None:
            ok = abs(value - typ) <= tol
        if ok and lo is not None:
            ok = value >= lo
        if ok and hi is not None:
            ok = value <= hi
        self.rows.append(dict(name=name, value=value, typ=typ, tol=tol, min=lo, max=hi,
                              unit=unit, source=source, passed=bool(ok)))
        return ok

    def report(self):
        def f(x):
            return '' if x is None else ('%.4g' % x)
        print(self.title)
        print('  %-46s %10s %10s %8s %8s %8s  %s' % ('check', 'model', 'typ', '±tol', 'min', 'max', ''))
        for r in self.rows:
            print('  %-46s %10s %10s %8s %8s %8s  %s %s' % (r['name'], f(r['value']), f(r['typ']), f(r['tol']),
                  f(r['min']), f(r['max']), r['unit'], 'PASS' if r['passed'] else 'FAIL'))
        n = sum(r['passed'] for r in self.rows)
        print('%s: %d/%d checks pass' % (self.title, n, len(self.rows)))
        return n == len(self.rows)

    def markdown(self):
        def f(x):
            return '' if x is None else ('%.4g' % x)
        lines = ['| Check | Model | Typ | ± | Min | Max | Unit | Result |', '|---|---:|---:|---:|---:|---:|---|---|']
        for r in self.rows:
            lines.append('| %s | %s | %s | %s | %s | %s | %s | %s |' % (
                r['name'], f(r['value']), f(r['typ']), f(r['tol']), f(r['min']), f(r['max']), r['unit'],
                'pass' if r['passed'] else '**fail**'))
        return '\n'.join(lines)
