# LTC6992-1 voltage-controlled PWM — behavioural model

An ngspice/eSim model of the Analog Devices LTC6992-1 (TimerBlox PWM, 3.8 Hz to 1 MHz).
It is written directly from the equations, tables and typical curves of the datasheet
(rev. D). No manufacturer model is used.

Pins (TSOT-23 order): `MOD GND SET DIV V+ OUT`, in subcircuit `LTC6992_1_R6`.

## What the model implements

| Datasheet behaviour | Implementation |
|---|---|
| f<sub>OUT</sub> = 1 MHz · (50 kΩ / R<sub>SET</sub>) / N<sub>DIV</sub> | SET is held at 1 V and its current is measured, so any SET network works, not just a resistor |
| Duty = (V<sub>MOD</sub>/V<sub>SET</sub> − 0.1) · 1.25, clamped to 0–100% | Smooth periodic comparator (20 ps numerical width) |
| DIV pin: 16 codes, N<sub>DIV</sub> = 1 … 16384, inverted polarity for codes 8–15 | Ratiometric decode with a stable-input filter before a new code is accepted |
| 500-cycle start-up, held low until ready; restart after supply loss | Master-cycle counter with power-on reset at 1.95 V |
| First inverted pulse ≥ ¼ period | Deterministic first pulse |
| Oscillator freezes below about 500 nA SET current | Output state held |
| Output edges, 5 pF typical | Rise and fall times interpolated from the typical values at 2.25, 3.3 and 5.5 V |
| Supply current vs frequency, N<sub>DIV</sub> and V+ | Interpolated from the tabulated typical values, plus the load current |
| MOD input capacitance | 2.5 pF |

## Verification (ngspice 47)

`verify/run.py` runs 32 cases at 25 °C with a 5 kΩ ∥ 5 pF load:
- all 16 DIV codes, with polarity
- DC endpoints
- duty settings near the clamps
- 2.25 V and 5.5 V supply corners
- a supply-loss restart
- three frequency/duty regressions (R<sub>SET</sub> 50 k, 200 k, 800 k)

Each case checks frequency, duty, output high and low levels, SET voltage and current,
start-up time and restart.

| Group | Result |
|---|---|
| Divider codes 0–15 | 16/16 |
| DC endpoints | 4/4 |
| Near the duty clamps | 4/4 |
| Supply corners | 4/4 |
| Restart | 1/1 |
| Regressions | 3/3 |
| Polarity pairs (code *c* vs 15−*c*) | 8/8 |
| **Total** | **32/32** |

Maximum frequency error is 0.00002% and maximum duty error 0.011 percentage
points; the limits are 1% and 1 point. `verify/test_measurement.py` checks the
measurement code itself on synthetic waveforms (6/6).

**Measurement fixes made during verification.** Neither changes a pass limit; the level
must still settle within 5 ns.
- *Trace ending mid-edge.* An earlier campaign failed one case because the
  simulation stopped partway through an edge, and those samples were counted as the
  output level. Samples after the last complete edge are now excluded.
- *Large solver step across an edge.* On long periods, the solver can step across a
  2 ns edge in one step, so the interpolated crossing time is uncertain by up to
  that step. Settling is now timed from the samples on either side of the crossing,
  and `trtol=1` keeps those steps small.

Synthetic tests reproduce both failures on the old checker and pass on the new one.
A level that stays wrong away from the edges still fails.

**eSim.** `esim/LTC6992_Demo` (3.3 V, MOD 0.5 V, DIV 0, R<sub>SET</sub> 200 k) was converted
by the eSim 2.6 GUI on Ubuntu. The converted netlist simulates to 250.000 kHz and
49.999% duty, with output starting at 2.000 ms (500 master cycles). Before converting,
run `python3 rebind_project.py` in the copied project to point it at its subcircuit folder.

```sh
cd verify
python3 test_measurement.py
python3 run.py --ngspice /path/to/ngspice47          # about 3 min on 2 cores
```

## Limits

This is a nominal model at 25 °C. It does not model:
- temperature or process drift, or jitter
- MOD bandwidth and settling dynamics
- output current limiting
- the -2, -3 and -4 variants

The supply-current and edge-time values are fits to typical datasheet figures, not
independent measurements.
