# OPA380 transimpedance amplifier and photodiode receiver

An ngspice/eSim model of the TI OPA380 (90 MHz, auto-zero precision transimpedance
amplifier), written from the datasheet (SBOS291G: Electrical Characteristics and the
voltage-noise curve). It is used here to re-run a photodiode receiver study natively,
including its noise. No manufacturer model is used.

Port order: `+IN -IN V+ V- OUT`, in subcircuit `OPA380` (SO-8 pins 3, 2, 7, 4, 6).
The parameter `VOS` (default 0) adds an input offset.

## Model

| Block | Datasheet basis |
|---|---|
| Open-loop gain 130 dB, GBW 90 MHz, slew 80 V/µs; second pole at 250 MHz (assumed) | EC table |
| CMRR 110 dB, PSRR 2.4 µV/V, I<sub>B</sub> 3 pA, input capacitance 3 pF / 1.1 pF | EC table |
| Output: 40 Ω small-signal open-loop impedance, 150 mA short-circuit current, swing 400 mV / 60 mV from the rails (2 kΩ load) | EC table |
| **Voltage noise**: three generators fitted to the datasheet curve, from 140 nV/√Hz at low frequency to 67 nV/√Hz at 10 kHz and 5.8 nV/√Hz above 1 MHz. All 11 digitised points are within 4.1%. | EC table, noise figure |
| **Current noise** 10 fA/√Hz, from a resistor in a loop that carries no DC current | EC table |
| I<sub>Q</sub> 7.5 mA | EC table |

All noise comes from real noise resistors, so ngspice `.noise` reproduces the
datasheet spectra directly.

## Verification

`verify/run.py` runs 16 checks: **16/16 pass**. Full table: [`results.md`](results.md).
Highlights:
- open-loop gain 130 dB; unity crossover 85 MHz (GBW 90 MHz, with the second pole)
- slew rate 78 V/µs
- CMRR 110 dB
- voltage noise 67.0 nV/√Hz at 10 kHz and 5.85 nV/√Hz at 3 MHz
- current noise 10.0 fA/√Hz

The TI model, run in the same ngspice set-up for the earlier study, gave 141 fA/√Hz input
current noise against the datasheet's 10 fA/√Hz. That excess came from noise in its internal
networks.

## Photodiode receiver study (`tia/`)

The receiver is a BPW34 detector (`tia/bpw34_eq.sub`: 2/3 A/W at 950 nm, capacitance fitted
from the datasheet's 70 pF / 25 pF values). The circuit uses R<sub>F</sub> = 1 MΩ and
C<sub>F</sub> = 0.47 pF + 0.2 pF stray, a 5 V detector bias, and a 2 kΩ ∥ 50 pF load.

| Result | Value |
|---|---|
| DC transimpedance, 0–2.5 µW | 0.6667 V/µW; summing-node error ≤ 8.4 µV |
| Compensation matrix (bias 0/3/5 V × C<sub>F</sub> 0/0.47/2.2/10 pF) | without C<sub>F</sub>: 1.5–5.6 dB peaking; selected 0.47 pF at 5 V: no peaking, 263 kHz bandwidth |
| Detection limit (SNR = 3, 1 kHz, 10 Hz–20 kHz) at 0 / 100 nA / 1 µA background | **116.3 / 162.6 / 377.8 pW RMS** |
| NEP at 1 kHz, 100 nA background | 0.394 pW/√Hz |

The detection limits now come from one native ngspice noise analysis: amplifier, R<sub>F</sub>,
detector dark-shot and shunt noise, plus the background and signal shot noise (2qI), since the
controlled photocurrent source is itself noiseless. They agree with the earlier separate
datasheet-based calculation within 1.4%, 0.7% and 0.1% (114.7, 161.5 and 377.5 pW), so the
two independent methods confirm each other. The 0 nA and 1 µA results no longer need the
earlier constant-input-admittance scaling assumption, because each is simulated directly.

**eSim.** `esim/photodiode_tia_selected` is the selected receiver project with the new model
behind the same five-port adapter (`opa380_esim`). Its converted DC sweep gives 0.6667 V/µW.

```sh
cd verify && NGSPICE=/path/to/ngspice python3 run.py      # model checks
cd tia && NGSPICE=/path/to/ngspice python3 tia_study.py   # receiver study
```

## Limits

- The auto-zero behaviour itself is not modelled: chopping ripple, the 2 µs settling time
  and the 100 ns overload recovery are absent. So are temperature effects, 1/f noise below
  10 Hz, and noise correlation between inputs.
- The second pole at 250 MHz is an assumption chosen for realistic phase margin; the
  datasheet does not give it.
- The detector model's dark current (2 nA at 5 V) and shunt resistance (1 TΩ) are
  assumptions, as recorded in the detector notes. No hardware sensitivity is claimed.
