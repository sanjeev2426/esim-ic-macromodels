# INA826 instrumentation amplifier — behavioural macromodel

An ngspice/eSim model of the TI INA826, a 200 µA, 3–36 V instrumentation amplifier with
gain set by an external R<sub>G</sub>. It is written from the datasheet (SBOS562G, Electrical
Characteristics: T<sub>A</sub> = 25 °C, V<sub>S</sub> = ±15 V, R<sub>L</sub> = 10 kΩ, V<sub>REF</sub> = 0).
No manufacturer model is used.

Pins (SOIC-8 order): `-IN RG RG -VS REF OUT +VS +IN`, in subcircuit `INA826`.
G = 1 + 49.4 kΩ / R<sub>G</sub>. The parameters `VOSI` and `VOSO` (default 0) add input-stage
and output-stage offsets.

## Structure

The model follows the three-amplifier topology in the datasheet block diagram, so gain,
bandwidth and the reference input come out of the circuit rather than being imposed:

- Two input amplifiers (6 MHz gain-bandwidth) with internal 24.7 kΩ feedback resistors and
  the external R<sub>G</sub>. The bandwidth therefore falls with gain, as in the datasheet:
  1 MHz, 500 kHz, 60 kHz and 6 kHz at G = 1, 10, 100 and 1000.
- A difference stage with four 50 kΩ resistors. This gives the 100 kΩ REF input resistance
  and unity gain from REF to the output.
- Common-mode and supply errors split into an input-stage part (referred to the input) and
  an output-stage part. That reproduces how CMRR and PSRR improve with gain.
- Output stage: 1 V/µs slew, swing of +V<sub>S</sub> − 0.15 V and −V<sub>S</sub> + 0.1 V (10 kΩ load),
  ±16 mA current limit.
- Noise resistors giving e<sub>NI</sub> = 18 nV/√Hz and e<sub>NO</sub> = 110 nV/√Hz, including the
  thermal noise of the internal resistors.

## Verification

`verify/run.py` runs 27 checks against the datasheet: **27/27 pass**. Full table:
[`results.md`](results.md).

| Quantity | Model | Datasheet (typ / limit) |
|---|---|---|
| Gain error G = 1 / 10 / 100 / 1000 | 0.0005 / 0.001 / 0.011 / 0.107% | max 0.015 / 0.15 / 0.15 / 0.15% |
| −3 dB bandwidth G = 1 / 10 / 100 / 1000 | 982 / 478 / 59.8 / 6.01 kHz | 1000 / 500 / 60 / 6 kHz |
| CMRR (RTI) G = 1 / 10 / 100 / 1000 | 95.0 / 113.8 / 126.5 / 130.7 dB | 95 / 115 / 130 / 130 (min 84 / 104 / 120 / 120) |
| PSRR (RTI) G = 1 / 1000 | 123.6 / 140.1 dB | 124 / 140 (min 100 / 120) |
| Slew rate, 0.01% settling (10 V step, G = 1) | 1.00 V/µs, 10.7 µs | 1 V/µs, 12 µs |
| Noise e<sub>NI</sub> (G = 100), e<sub>NO</sub> (G = 1) at 1 kHz | 18.3, 110 nV/√Hz | 18, 110 nV/√Hz |
| Swing, short-circuit current | +V<sub>S</sub> − 0.152 V / −V<sub>S</sub> + 0.102 V, ±16 mA | −0.15 / +0.1 V, ±16 mA |
| REF gain, REF input resistance | 1.0000, 100 kΩ | 1, 100 kΩ |
| I<sub>B</sub>, I<sub>Q</sub> | 35 nA, 200 µA | 35 (max 65) nA, 200 (max 250) µA |

At G = 100 the CMRR is 126.5 dB, against 130 dB typical (minimum 120 dB). The two-term
common-mode model cannot match G = 1 and G = 1000 exactly and also hit G = 100.

**eSim.** `esim/INA826_G10` is your earlier operating-point project (±15 V,
R<sub>G</sub> = 5.489 kΩ for G = 10) with the new model in place. The `INA826_ESIM` wrapper keeps
the project's port order. From the converted netlist, 0.1 V in gives 0.99999 V and −0.5 V gives
−4.99993 V.

## Limits

- 25 °C typical behaviour only.
- Input current noise (100 fA/√Hz) is not modelled; a resistor that produced it would load
  the input.
- Input overvoltage protection is not modelled, and the input common-mode limit
  (V<sub>CM</sub> ≤ +V<sub>S</sub> − 1 V) is not enforced.
- CMRR versus frequency beyond the amplifier poles is not fitted.
