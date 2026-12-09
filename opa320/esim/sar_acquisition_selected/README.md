# SAR acquisition, selected design (eSim project)

Open `sar_acquisition_selected.proj` in eSim. The circuit is the selected buffered
drive: a 10 kΩ source, an OPA320 follower (`opa320_esim`, the model in `../../model`),
27 Ω isolation, and 240 pF on the ADC pin. The ADC block (`adc_acq_eq`) is the sampled
input equivalent, not a converter. It exposes the hold-capacitor node `SH`.

- `VS`: 0.5 → 2.5 → 0.5 V, with 10 ns ramps at 4.5 µs and 12.5 µs.
- `VG`: a 500 ns acquisition window every 1 µs.
- `VR`: resets the hold capacitor outside the window.

The error is read from `SH` 0.1 ns before each window closes. Transient: 0.25 ns step,
20 µs. Symbols are in `SARAcq.kicad_sym`, and the subcircuits are in the
`opa320_esim/` and `adc_acq_eq/` folders, all with relative paths. The netlist gives the
same samples as `sar/sar_study.py`, with or without the study's tighter solver tolerances.
