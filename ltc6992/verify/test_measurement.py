"""Synthetic checks of the measurement code (no simulator)."""
import numpy as np
from measurement import analyse, crossings, pwm_metrics

VDD, HIGH = 3.3, 3.3 * 5000 / 5030


def square(f, duty, t_end, tr=1.5e-9, dt=0.2e-9, t_crop=None):
    t = np.arange(0, t_end, dt)
    if t_crop is not None:
        t = t[t <= t_crop]
    ph = (t * f) % 1
    target = np.where(ph < duty, HIGH, 0.0)
    v = np.empty_like(t); v[0] = target[0]
    a = dt / (tr / 2.197)
    for i in range(1, len(t)):                     # first-order (RC-like) edges
        v[i] = v[i - 1] + a * (target[i] - v[i - 1]) if a < 1 else target[i]
    return t, v


def case(**kw):
    c = dict(id='synthetic', kind='PWM', VDD_V=VDD, RSET_ohm=50000, MOD_V=0.2, DIVCODE=3,
             expected_frequency_Hz=1e6, expected_duty=0.125, measure_from_s=2e-6,
             end_s=30e-6, max_step_s=1e-9, nominal_startup_s=5e-4)
    c.update(kw)
    return c


def frame(t, v):
    n = len(t)
    return np.column_stack([t, v, np.ones(n), np.full(n, 2e-5), np.ones(n),
                            np.full(n, 3.0), np.full(n, 64.0), np.full(n, VDD)])


def test_crossing_interpolation():
    t = np.array([0, 1, 2.0]); v = np.array([0, 2, 4.0])
    assert abs(crossings(t, v, 1.0, True)[0] - 0.5) < 1e-12


def test_frequency_and_duty():
    t, v = square(1e6, 0.125, 30e-6)
    m = pwm_metrics(t, v, VDD / 2, 2e-6, 30e-6)
    assert abs(m['frequency_Hz'] / 1e6 - 1) < 1e-4 and abs(m['duty'] - 0.125) < 2e-3


def test_complete_trace_passes():
    t, v = square(1e6, 0.875, 30e-6)
    r = analyse(case(expected_duty=0.875), frame(t, v))
    assert r['gates']['steady_high_level'] and r['gates']['steady_low_level'], r['gates']


def test_trace_cropped_inside_falling_edge():
    """Regression for the div_13 Stage02 result: the run ends 1 ns into a
    falling edge, before the threshold crossing. Those samples are not a level."""
    f, duty = 1e6, 0.875
    t_crop = 29e-6 + duty / f + 0.1e-9           # one sample into the high-to-low edge
    t, v = square(f, duty, 30e-6, t_crop=t_crop)
    assert v[-1] > VDD / 2 and v[-1] < HIGH - 0.05  # really cropped mid-edge
    r = analyse(case(expected_duty=duty, end_s=t[-1]), frame(t, v))
    assert r['gates']['steady_high_level'], r['gates']


def test_coarse_solver_step_across_edge():
    """A solver step of 12 ns jumps across a rising edge; the next samples are
    still settling. They are within 5 ns of the first sample past the edge."""
    t, v = square(1e6, 0.5, 30e-6)
    keep = np.ones(len(t), bool)
    edge = 20e-6                                   # rising edge at 20 us
    keep[(t > edge - 11e-9) & (t < edge + 1.4e-9)] = False   # one 12 ns step over the edge
    t, v = t[keep], v[keep]
    r = analyse(case(expected_duty=0.5), frame(t, v))
    assert r['gates']['steady_high_level'], r['gates']


def test_real_level_error_still_fails():
    t, v = square(1e6, 0.5, 30e-6)
    v = np.where(v > VDD / 2, v - 0.2, v)          # high level 0.2 V low everywhere
    r = analyse(case(expected_duty=0.5), frame(t, v))
    assert not r['gates']['steady_high_level']


if __name__ == '__main__':
    import sys
    tests = [g for n, g in sorted(globals().items()) if n.startswith('test_')]
    failed = 0
    for g in tests:
        try:
            g(); print('PASS', g.__name__)
        except AssertionError as e:
            failed += 1; print('FAIL', g.__name__, e)
    print(f'measurement self-test: {len(tests) - failed}/{len(tests)}')
    sys.exit(1 if failed else 0)
