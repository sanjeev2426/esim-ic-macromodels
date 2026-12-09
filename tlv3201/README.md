# TLV3201 40 ns push-pull comparator — behavioural macromodel

An ngspice/eSim model of the TI TLV3201, written from the datasheet tables (SBOS561C,
sections 6.5–6.8, T<sub>A</sub> = 25 °C). It uses typical values, interpolated between the
2.7 V and 5 V tables. No manufacturer model is used.

Pins (SOT-23-5 / SC70-5 order): `OUT GND IN+ IN- VCC`, in subcircuit `TLV3201`.
The parameter `VOS` (default 0) adds an input offset.

## Structure

| Stage | Datasheet basis |
|---|---|
| Input: 2 pF common-mode / 4 pF differential, 1 pA bias, offset terms from CMRR (68–70 dB) and PSRR (85 dB) | 6.5, 6.7 |
| 1.2 mV hysteresis, fed back into a clamped integrator. The integrator gives delay = a + k/V<sub>OD</sub>, fitted to the 20 mV and 100 mV overdrive delays. | 6.6, 6.8 |
| Supply-dependent fixed delay, with separate low-to-high and high-to-low values | 6.6, 6.8 |
| Push-pull output with resistance set from the typical 4 mA rail drops, limited to the typical short-circuit currents | 6.5, 6.7 |
| Output edges shaped to the typical 15 pF rise and fall times | 6.6, 6.8 |
| Quiescent current 36–40 µA | 6.5, 6.7 |

All switches are smooth (`tanh`), so the model converges in DC, operating-point and
transient analysis. It doesn't need ngspice's LTspice-compatibility mode.

## Verification

`verify/run.py` runs 31 checks. Each compares the model with the datasheet typical
value, within a stated tolerance, and with the MIN/MAX limit where one exists. The full
table is in [`results.md`](results.md).

| Group | Checks | Result |
|---|---|---|
| Output state: 2.7 / 3.3 / 5 / 5.5 V × VCM −0.2 V, mid, VCC+0.2 V × both states | 24 cases | pass |
| No phase inversion with inputs 0.5 V beyond either rail | 2 cases | pass |
| Hysteresis (1.23 mV vs 1.2 typ), offset, CMRR (70 / 68 dB), PSRR (85 dB), input bias current | 7 | pass |
| V<sub>OH</sub> / V<sub>OL</sub> at 4 mA and short-circuit currents, 2.7 V and 5 V | 8 | pass |
| Quiescent current, 2.7 V and 5 V | 2 | pass |
| Propagation delay (20 and 100 mV overdrive, both edges) and rise/fall time, 15 pF, 2.7 V and 5 V | 12 | pass |
| **Total** | **31** | **31/31** |

Example values at 5 V and 15 pF:
- t<sub>PD</sub> low-to-high: 47.1 ns (datasheet typ 47, max 50)
- t<sub>PD</sub> high-to-low: 45.4 ns (typ 45)
- V<sub>OH</sub> at 4 mA: 120 mV from the rail (typ 120, max 140)
- I<sub>Q</sub>: 40.1 µA (typ 40, max 50)

**eSim.** `esim/TLV3201_5V5_Switch` is your earlier 5.5 V switching project, with the
new model in place: ±20 mV around 2.75 V, 15 pF load. With this model the netlist switches
rail to rail, with 47.1 ns low-to-high and 45.4 ns high-to-low delay. The TI model
held its output at mid-supply in this case, because of an inclusive 5.5 V guard. In eSim,
select the `TLV3201` folder as the subcircuit, then convert.

```sh
cd verify && NGSPICE=/path/to/ngspice python3 run.py      # about 30 s
```

## Limits

- 25 °C typical behaviour only; no temperature, process spread or noise.
- Delay versus capacitive load is not fitted beyond the 15 pF condition.
- Below the specified 2.7 V supply the model keeps working with the 2.7 V parameters.
  This is not specified behaviour.
