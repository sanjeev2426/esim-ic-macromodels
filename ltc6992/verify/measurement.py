"""LTC6992 waveform measurements (frequency, duty, levels, SET, startup, restart)."""
from pathlib import Path
import re
import numpy as np

HEADERS = ['time', 'v(out)', 'v(set)', 'i(v.xu.vsense)', 'v(xu.awake)',
           'v(xu.code)', 'v(xu.ndiv)', 'v(vp)']


def load_waveform(path):
    with Path(path).open(encoding='utf-8-sig') as handle:
        header = handle.readline().lower().split()
    if header != HEADERS:
        raise ValueError('Unexpected waveform columns: ' + repr(header))
    return np.loadtxt(path, skiprows=1, ndmin=2)


def crossings(time, voltage, threshold, rising):
    """Linear crossing interpolation; each threshold plateau is counted once."""
    delta = np.asarray(voltage) - threshold
    if rising:
        indices = np.flatnonzero((delta[:-1] < 0) & (delta[1:] >= 0))
    else:
        indices = np.flatnonzero((delta[:-1] > 0) & (delta[1:] <= 0))
    return time[indices] - delta[indices] * (time[indices+1]-time[indices]) / (
        delta[indices+1]-delta[indices])


def crossing_brackets(time, voltage, threshold, edges):
    """For each interpolated crossing, the sample times on either side of it."""
    right = np.searchsorted(time, edges, side='left')
    right = np.clip(right, 1, len(time) - 1)
    return time[right - 1], time[right]


def pwm_metrics(time, output, threshold, left, right):
    rises = crossings(time, output, threshold, True)
    falls = crossings(time, output, threshold, False)
    rises = rises[(rises >= left) & (rises <= right)]
    periods, duties = [], []
    malformed = 0
    for a, b in zip(rises[:-1], rises[1:]):
        between = falls[(falls > a) & (falls < b)]
        if len(between) != 1:
            malformed += 1
            continue
        periods.append(float(b-a))
        duties.append(float((between[0]-a)/(b-a)))
    result = dict(complete_cycles=len(periods), malformed_cycles=malformed,
                  frequency_Hz=None, duty=None)
    if periods:
        result.update(frequency_Hz=1/float(np.mean(periods)),
                      duty=float(np.mean(duties)),
                      period_min_s=min(periods), period_max_s=max(periods),
                      duty_min=min(duties), duty_max=max(duties))
    return result


def native_gate(returncode, stdout, stderr, marker, data_fresh, timed_out=False):
    combined = stdout + '\n' + stderr
    diagnostics = [line for line in combined.splitlines() if re.search(
        r'(?i)(\berror\b|\bfatal\b|timestep too small|singular matrix|'
        r'convergence (?:fail|problem)|no such function|doanalyses:)', line)]
    warnings = [line for line in combined.splitlines() if 'warning' in line.lower()]
    marker_present = marker in [line.strip() for line in stdout.splitlines()]
    return dict(passed=returncode == 0 and marker_present and data_fresh
                and not diagnostics and not timed_out,
                returncode=returncode, marker_present=marker_present,
                data_fresh=bool(data_fresh), timed_out=bool(timed_out),
                diagnostics=diagnostics, warnings=warnings)


def analyse(case, data):
    """Evaluate a single case; every gate is explicit and omissions fail closed."""
    gates, metrics = {}, {}
    result = dict(case=case['id'], status='FAIL', gates=gates, metrics=metrics)
    valid = (isinstance(data, np.ndarray) and data.ndim == 2
             and data.shape[1] == len(HEADERS) and len(data) >= 3
             and bool(np.isfinite(data).all()))
    gates['finite_required_vectors'] = valid
    if not valid:
        return result
    time, output = data[:, 0], data[:, 1]
    gates['strictly_increasing_time'] = bool(np.all(np.diff(time) > 0))
    gates['full_time_coverage'] = bool(time[0] <= case['max_step_s']
        and time[-1] >= case['end_s'] - case['max_step_s']
        and time[0] >= 0)
    if not gates['strictly_increasing_time'] or not gates['full_time_coverage']:
        return result

    threshold = .5 * case['VDD_V']
    rise = crossings(time, output, threshold, True)
    fall = crossings(time, output, threshold, False)
    edges = np.sort(np.concatenate([rise, fall]))
    brackets = crossing_brackets(time, output, threshold, edges)
    windows = [('steady', case['measure_from_s'], case['end_s'])]
    if case['kind'] == 'RESTART':
        windows.insert(0, ('first', *case['first_window_s']))
    for label, left, right in windows:
        mask = (time >= left) & (time <= right)
        values = data[mask]
        gates[label+'_window_present'] = bool(len(values) >= 3)
        if len(values) < 3:
            continue
        set_voltage = float(np.median(values[:, 2]))
        set_current = float(np.median(values[:, 3]))
        metrics[label+'_SET'] = dict(voltage_V=set_voltage, current_A=set_current,
            voltage_min_V=float(np.min(values[:, 2])),
            voltage_max_V=float(np.max(values[:, 2])),
            current_min_A=float(np.min(values[:, 3])),
            current_max_A=float(np.max(values[:, 3])))
        gates[label+'_SET_voltage'] = abs(set_voltage-1) <= .001
        gates[label+'_SET_current'] = abs(set_current/(1/case['RSET_ohm'])-1) <= .005
        if case['kind'] == 'DC_ENDPOINT':
            metrics[label+'_PWM'] = dict(frequency_Hz=None, frequency_status='N/A',
                                        duty=case['expected_duty'])
            gates[label+'_no_endpoint_crossings'] = not bool(np.any(
                (edges >= left) & (edges <= right)))
            target = 0 if case['expected_duty'] == 0 else case['VDD_V']*5000/5030
            limit = .1 if target == 0 else .05
            gates[label+'_endpoint_level'] = bool(np.all(abs(values[:, 1]-target) <= limit))
        else:
            measured = pwm_metrics(time, output, threshold, left, right)
            metrics[label+'_PWM'] = measured
            gates[label+'_enough_complete_cycles'] = measured['complete_cycles'] >= 20
            gates[label+'_unambiguous_cycles'] = measured['malformed_cycles'] == 0
            gates[label+'_frequency'] = (measured['frequency_Hz'] is not None
                and abs(measured['frequency_Hz']/case['expected_frequency_Hz']-1) <= .01)
            gates[label+'_duty'] = (measured['duty'] is not None
                and abs(measured['duty']-case['expected_duty']) <= .01)
            # Settling distance is measured from the samples that bracket each
            # crossing: the true crossing lies somewhere between them, so the
            # interpolated time can be off by up to one solver step. Samples
            # after an edge count from the first sample beyond it; samples
            # before an edge count up to the last sample ahead of it.
            left_b, right_b = brackets
            positions = np.searchsorted(edges, values[:, 0])
            distance = np.full(len(values), np.inf)
            prev = positions - 1
            ok = prev >= 0
            distance[ok] = np.minimum(distance[ok], values[ok, 0] - right_b[prev[ok]])
            ok = positions < len(edges)
            distance[ok] = np.minimum(distance[ok], left_b[positions[ok]] - values[ok, 0])
            # Level samples must lie inside a complete interval bounded by two
            # observed crossings. Samples before the first or after the last
            # crossing are censored: the trace may start or stop mid-transition.
            inside = (positions > 0) & (positions < len(edges))
            quiet = (distance >= 5e-9) & inside
            high = quiet & (values[:, 1] >= threshold)
            low = quiet & (values[:, 1] < threshold)
            gates[label+'_both_levels_sampled'] = bool(np.any(high) and np.any(low))
            gates[label+'_high_level'] = bool(np.any(high) and np.all(abs(
                values[high, 1]-case['VDD_V']*5000/5030) <= .05))
            gates[label+'_low_level'] = bool(np.any(low) and np.all(
                abs(values[low, 1]) <= .1))

    timing_required = (case['DIVCODE'] in [0, 15]
                       and case['max_step_s'] <= 50e-9)
    awake_edges = crossings(time, data[:, 4], .5, True)
    metrics['awake_rises_s'] = awake_edges.tolist()
    if timing_required:
        early = (time >= 0) & (time <= .99*case['nominal_startup_s'])
        gates['startup_held_low'] = bool(np.any(early) and np.all(abs(output[early]) <= .01))
        gates['startup_awake_time'] = bool(len(awake_edges) and abs(
            awake_edges[0]-case['nominal_startup_s']) <= max(
                .02*case['nominal_startup_s'], 2e-6))
    metrics['startup_timing_scope'] = 'IMPLEMENTATION_GATE' if timing_required else 'DIAGNOSTIC_ONLY'
    if case['kind'] == 'RESTART':
        expected = case['second_POR_crossing_s'] + case['nominal_startup_s']
        off = (time >= case['off_check_from_s']) & (time <=
            case['second_POR_crossing_s'] + .99*case['nominal_startup_s'])
        gates['restart_held_low'] = bool(np.any(off) and np.all(abs(output[off]) <= .01))
        after = awake_edges[awake_edges > case['off_check_from_s']]
        gates['restart_awake_time'] = bool(len(after) == 1 and abs(after[0]-expected)
            <= max(.02*case['nominal_startup_s'], 2e-6))
    result['status'] = 'PASS' if all(gates.values()) else 'FAIL'
    return result


def polarity_pairs(cases, results):
    by_id = {r['case']: r for r in results}
    pairs = []
    for code in range(8):
        left, right = 'div_%02d' % code, 'div_%02d' % (15-code)
        a, b = by_id.get(left), by_id.get(right)
        pair = dict(cases=[left, right], status='NOT_RUN')
        if a is not None and b is not None:
            ma = a.get('metrics', {}).get('steady_PWM', {})
            mb = b.get('metrics', {}).get('steady_PWM', {})
            fa, fb, da, db = (ma.get('frequency_Hz'), mb.get('frequency_Hz'),
                              ma.get('duty'), mb.get('duty'))
            reference = next(c['expected_frequency_Hz'] for c in cases if c['id'] == left)
            if all(x is not None for x in [fa, fb, da, db]):
                pair.update(frequency_relative_difference=abs(fa-fb)/reference,
                            duty_sum=da+db)
                pair['status'] = 'PASS' if (a['status'] == b['status'] == 'PASS'
                    and abs(fa-fb)/reference <= .01 and abs(da+db-1) <= .01) else 'FAIL'
            else:
                pair['status'] = 'FAIL'
        pairs.append(pair)
    return pairs
