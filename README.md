# AC preamp — Tiny Tapeout analog project

Single-stage AC-coupled common-source preamplifier in sky130A, submitted as a
custom-GDS analog project to a Tiny Tapeout SKY130 shuttle.

- **Top module**: `tt_um_ac_pre_amp`
- **Tiles**: 1x2 (161 x 225.76 um)
- **Analog pins**: 2 — `ua[0]` = `IN`, `ua[1]` = `OUT`
- **PDK**: sky130A (no metal5 used)

## How it works

The on-die macro (from the [`mp_pre_amp`](../..) project's `com_src_amp` core,
laid out with the TSUMIKI analog flow) contains:

- one NMOS common-source amplifier (`sky130_fd_pr__nfet_01v8`, 16 um / 1.5 um)
  whose gate is DC-biased by an on-die resistive divider from the 1.8 V supply,
- a poly load resistor (`res_high_po_0p69`) from `VDPWR` to the drain,
- a source degeneration resistor (AC-bypassed off-chip), so the operating
  point is set by resistor ratios only.

The signal input and the final output are AC-coupled through external
capacitors on the test PCB, so the amplifier's DC bias point is independent of
source and load DC levels. See [docs/info.md](docs/info.md) for the datasheet.

## Repo layout

- `gds/` / `lef/` — the submitted files (`tt_um_ac_pre_amp.gds` / `.lef`)
- `flow/` — regeneration + verification flow (see [flow/README.md](flow/README.md))
- `frame/` — TT's official 1x2 analog pin template DEF
- `check/` — TT DRC decks/Tcl scripts and local run reports
- `src/project.v` — Verilog stub blackboxing the analog macro
- `info.yaml`, `docs/` — project info and datasheet

## Verification

Everything the Tiny Tapeout CI precheck runs was executed locally with the
same tools and decks (KLayout full DRC, pin/label deck, Magic DRC `drc(full)`,
Magic LEF read, and python replicas of every non-magic check), plus a Magic
extraction proving the `VDD -> VDPWR`, `GND -> VGND`, `IN -> ua[0]`,
`OUT -> ua[1]` port mapping. All green — see [flow/README.md](flow/README.md).
