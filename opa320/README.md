# OPA320 op amp and SAR ADC input-acquisition study

An ngspice/eSim model of the TI OPA320 (20 MHz, rail-to-rail I/O, precision CMOS
op amp), written from the datasheet (SBOS513F, Electrical Characteristics). It is used
here to drive the sampled input of a 12-bit SAR ADC and measure how much error is
left on the hold capacitor at the end of the acquisition window. No manufacturer
model is used.

Port order: `+IN -IN V+ V- OUT`, in subcircuit `OPA320`.
Parameters: `VOS` (input offset, default 0), `CCM` / `CDIFF` (input capacitance,
default 4 pF / 5 pF), and `KD` / `TD` (settling doublet, default 0.1 / 30 ns).

## Model

| Block | Datasheet basis |
|---|---|
| Open-loop gain 132 dB, GBW 20 MHz, slew 10 V/µs | EC table |
| Second pole at 57 MHz, set so that the 90 Ω output resistance and a 50 pF load give the 47° phase margin | EC table (phase margin, R<sub>O</sub>) |
| Pole-zero doublet (KD = 0.1, 30 ns) fitted to the settling times: 0.25 µs to 0.1% and 0.32 µs to 0.01% for a 2 V step | EC table (settling) |
| CMRR 114 dB, PSRR 5 µV/V, I<sub>B</sub> 0.2 pA, input capacitance 4 pF common-mode / 5 pF differential | EC table |
| Output: 90 Ω open-loop resistance, 65 mA short-circuit current, swing 10 mV (10 kΩ) / 25 mV (2 kΩ) from the rails | EC table |
| Voltage noise 8.5 nV/√Hz at 1 kHz and 7 nV/√Hz at 10 kHz; current noise 0.6 fA/√Hz | EC table |
| I<sub>Q</sub> 1.5 mA | EC table |

ngspice resistors have no flicker-noise parameters, so the low-frequency rise in voltage
noise comes from a second thermal generator through a 300 Hz pole.

## Verification

`verify/run.py` runs 18 checks: **18/18 pass**. Full table: [`results.md`](results.md).
Highlights:
- open-loop gain 131.8 dB; unity crossover 20.6 MHz
- phase margin 45.9° with 50 pF
- slew rate 9.93 V/µs
- settling 0.248 µs to 0.1% and 0.325 µs to 0.01%
- swing 9.7 mV / 24.6 mV from the rails at 10 kΩ / 2 kΩ
- noise 8.51 nV/√Hz at 1 kHz, 7.00 nV/√Hz at 10 kHz, 0.600 fA/√Hz

## SAR ADC acquisition study (`sar/`)

The ADC input equivalent (`sar/adc_acq_eq.sub`) uses TMS320F280049 external-reference
input parameters: 12.7 pF pin capacitance, a 500 Ω sampling switch, and a 12.5 pF hold
capacitor that is reset to 0 V before every acquisition. Criterion: 12 bits over 3 V
(1 LSB = 0.732 mV), with a target of half an LSB. The input is 2.5 V and the period is 1 µs.

Two complete drive paths are compared:
- **direct:** source → R<sub>S</sub> → ADC pin
- **buffered:** source → R<sub>S</sub> → OPA320 follower → 27 Ω → ADC pin, with 240 pF on the pin

For each case, the error is sampled 0.1 ns before the switch opens. The study takes the
worst value over the last 3 of 9 cycles, on 0.5 ns and 0.25 ns time grids. A case passes
when that worst value plus the grid difference is within 0.5 LSB.

The datasheet gives only typical input capacitance, and with a 10 kΩ source the kickback
reaches the + input through that capacitance. So every buffered case is repeated at ±25%
input capacitance, and a case is called robust only if it passes at every corner.

Worst error, last 3 cycles (LSB):

| Path | R<sub>S</sub> | 100 ns | 200 ns | 500 ns |
|---|---|---|---|---|
| direct | 50 Ω | 0.0019 | 0.0000 | 0.0000 |
| direct | 1 kΩ | 64.7 | 1.98 | 0.0001 |
| direct | 10 kΩ | 1174 | 793 | 245 |
| buffered | 50 Ω | 4.28 | **0.24** | 0.0068 |
| buffered | 1 kΩ | 9.07 | 1.64 | **0.0036** |
| buffered | 10 kΩ | 25.2 | 0.018 (corners: 4.92) | **0.037** (corners: 0.494) |

Bold marks the shortest window that passes at every input-capacitance corner. Full data:
`sar/results/acquisition_matrix.csv` and `sar/results/summary.json`.

**What the results show.**
- **Direct path, an independent check.** It has no op-amp, so its results must match the
  earlier run with the TI model, and they do, within 10⁻⁹ LSB. They also agree with
  an analytic two-capacitor RC solution within 0.02 LSB, which confirms the simulator
  set-up.
- **10 kΩ / 200 ns.** This case passes at nominal values (0.018 LSB), but only by
  cancellation. The kickback that couples into the + input partly cancels the output error.
  A 1 pF change in input capacitance moves the result to +2.8 or −3.9 LSB, so the case is
  not counted as a pass.
- **500 ns window.** The buffered path passes at every source resistance. At 10 kΩ there is
  almost no margin: the worst capacitance corner gives 0.494 LSB. Adding the datasheet's
  maximum offset (−150 µV) to the low common-mode capacitance corner gives 0.70 LSB, a
  fail. The nominal error is 0.037 LSB.
- **Comparison with the TI model.** The earlier buffered run with the TI model gave larger
  errors: 0.047 / 0.023 / 0.101 LSB at 500 ns. Most of the 50 Ω and 1 kΩ values come from
  that model's 34 µV DC offset (0.047 LSB). This model has 5 µV at a 2.5 V common-mode level.

**Step test** (selected design: buffered, 10 kΩ, 500 ns; source 0.5 → 2.5 → 0.5 V):

| | Rising | Falling |
|---|---|---|
| First cycle from which every remaining plateau sample passes | 5 (first after the step) | 13 (first after the step) |
| Last plateau error | −0.037 LSB | −0.006 LSB |

These are the same cycles as the earlier TI-model run. The 0.25 ns and 0.5 ns grids agree
within 0.0002 LSB.

**eSim.** `esim/sar_acquisition_selected` is the selected design with this model behind the
five-port adapter `opa320_esim`. Its netlist gives the same 19 samples as the study. With
eSim's default solver settings, and without PSpice compatibility mode, the plateau samples
agree to three decimal places.

```sh
cd verify && NGSPICE=/path/to/ngspice python3 run.py    # model checks
cd sar && NGSPICE=/path/to/ngspice python3 sar_study.py  # 18-case map, corners, step test
```

## Limits

- Typical datasheet values at 25 °C. Temperature, supply dependence of GBW and slew rate,
  overload recovery, and 1/f noise below about 100 Hz are not modelled.
- The settling doublet is fitted to the two datasheet settling times; the datasheet does
  not specify its physical origin.
- The study covers input acquisition only. It does not include ADC output codes, DNL, INL,
  ENOB, noise, switch charge injection, clock feedthrough, or reference dynamics. The
  switches are ideal, and the ±25% input-capacitance range is an assumption.
