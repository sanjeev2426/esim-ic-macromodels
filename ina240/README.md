# INA240A1 current-sense amplifier (G = 20) — behavioural macromodel

An ngspice/eSim model of the TI INA240A1, a −4 V to 80 V bidirectional current-sense
amplifier with enhanced PWM rejection. It is written from the datasheet tables (SBOS662C,
section 7.5: T<sub>A</sub> = 25 °C, V<sub>S</sub> = 5 V, V<sub>CM</sub> = 12 V, V<sub>REF</sub> = V<sub>S</sub>/2).
No manufacturer model is used.

Pins (TSSOP-8 order, NC omitted): `IN+ IN- GND VS REF2 REF1 OUT`, in subcircuit
`INA240A1`. The parameter `VOS` (default 0) adds an input offset.

## Structure

| Block | Datasheet basis |
|---|---|
| Gain 20 V/V; REF1/REF2 50 k–50 k divider setting the output midpoint | 7.5, 8.4.3 |
| CMRR 132 dB at DC, with a zero at 560 Hz giving 93 dB at 50 kHz. A real capacitor provides the derivative, so the AC term also works in `.ac` analysis. | 7.5 |
| PSRR 1 µV/V, reference rejection 20 µV/V (input-referred) | 7.5 |
| 400 kHz single pole with 2 V/µs slew limit | 7.5 |
| Output swing 50 mV from V<sub>S</sub> and 1 mV from GND | 7.5 |
| Input bias 90 µA per input; I<sub>Q</sub> 1.8 mA | 7.5 |
| 40 nV/√Hz input noise, from a 96.6 kΩ noise resistor, so `.noise` analysis works | 7.5 |

## Verification

`verify/run.py` runs 16 checks against the datasheet: **16/16 pass**. Full table:
[`results.md`](results.md).

| Quantity | Model | Datasheet |
|---|---|---|
| Gain / gain error | 20.000 / 0.001% | 20 / ≤ 0.20% |
| CMRR DC (−4 V to 80 V) / 50 kHz | 132.0 / 93.0 dB | 132 (min 120) / 93 dB |
| PSRR, reference rejection | 1.0, 20.0 µV/V | 1 (max 10), 20 µV/V |
| −3 dB bandwidth, slew rate | 400 kHz, 1.92 V/µs | 400 kHz, 2 V/µs |
| Swing to V<sub>S</sub> / GND (10 kΩ) | 50.5 mV / 1.4 mV | 50 (max 200) / 1 (max 10) mV |
| Input noise at 10 kHz | 39.9 nV/√Hz | 40 nV/√Hz |
| I<sub>Q</sub>, I<sub>B</sub> | 1.80 mA, 90 µA | 1.8 (max 2.4) mA, 90 µA |
| 1 nF load | settles, no oscillation | stable to 1 nF |

**eSim.** `esim/INA240A1_DC` is your earlier DC-sweep project with the new model in place:
V<sub>SENSE</sub> 0–5 mV, V<sub>CM</sub> 12 V, REF1 = REF2 = GND. The converted netlist gives a gain of
19.9998 V/V. The −1 mV output offset is the datasheet reference-rejection term for references
at ground (20 µV/V × 2.5 V × 20).

## Limits

- Typical 25 °C values only; gain and offset drift are not modelled.
- The input bias current is held at its V<sub>CM</sub> = 12 V value; its V<sub>CM</sub> dependence
  (datasheet Fig. 7-14/7-15) is not modelled.
- The PWM-rejection circuitry is represented only through the AC CMRR. Large common-mode
  step transients are not fitted.
- The 9.6 µs settling time is not fitted, because the datasheet does not give its step size.
- The output current comes from an ideal source rather than from V<sub>S</sub>.
