# TT top assembly flow

This directory regenerates the submitted `gds/tt_um_ac_pre_amp.gds` and
`lef/tt_um_ac_pre_amp.lef` from the sky130 analog macro (`flow/macro.gds`,
cell `TOP`, 72.07 x 21.06 um, produced by the TSUMIKI layout flow of the
`com_src_amp` core in the `mp_pre_amp` project).

- `tt_analog_1x2.def` (in `../frame/`) — Tiny Tapeout's official 1x2 analog
  pin template (from tt-support-tools), defining the 161 x 225.76 um tile and
  the fixed met4 pin positions.
- `assemble_tt.py` — builds the top cell `tt_um_ac_pre_amp`:
  - `prBoundary.boundary` rect over the whole tile
  - all 51 DEF pins on met4 (drawing + pin + label) at their fixed positions
  - `VDPWR` / `VGND` vertical met4 power stripes (TT `magic_init_project`
    convention: x = 1 um / 4 um, 2 um wide, y = 5..220.76 um)
  - the macro placed at (20..92.07, 100..121.06) um
  - met4-only routing (no new vias; the macro already brings VDD/GND up to
    met4 straps and IN/OUT out on met4 pads):
    - macro VDD strap -> VDPWR stripe (horizontal above the VGND stripe top)
    - macro GND strap -> VGND stripe
    - macro IN pad -> ua[0] (climbs over the OUT jog to keep the two nets planar)
    - macro OUT pad -> ua[1]
- `check_tt.py` — local replica of the Tiny Tapeout precheck's python checks
  (top cell name, forbidden layers, prBoundary, bounding box == die area,
  valid sky130 layers, cell names, ua-pin connectivity vs `analog_pins`,
  LEF <-> DEF <-> GDS pin consistency, power stripe rules, power pins in
  verilog + LEF, zero-area shapes).
- `../check/` — TT's own DRC decks (`tech-files/`) and Tcl scripts, plus
  `reports/` with the local run evidence.

## Regenerate

```bash
~/phd/tools/.venv/bin/python3 flow/assemble_tt.py   # klayout python module
~/phd/tools/.venv/bin/python3 flow/check_tt.py
```

## Full verification (mirrors the TT CI precheck)

Run inside the `tsumiki:modern-eda` docker image (klayout + magic 8.3.623),
with the pinned sky130A snapshot mounted at `/tmp/tsumiki-pdk-root`
(`~/.cache/tsumiki/pdk-root`, prepared by the tsumiki wrapper) and the ciel
store mounted read-only at its identical host path:

```bash
docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp \
  -v "$PWD":/work -w /work \
  -v "$HOME/.cache/tsumiki/pdk-root":/tmp/tsumiki-pdk-root:ro \
  -v "$HOME/.ciel":/home/niels/.ciel:ro \
  -e PDK_ROOT=/tmp/tsumiki-pdk-root -e PDK=sky130A \
  tsumiki:modern-eda bash -c '
  # KLayout full DRC (feol + beol + offgrid)
  klayout -b -rd input=/work/gds/tt_um_ac_pre_amp.gds \
    -rd report=/work/check/reports/drc_sky130.xml \
    -rd feol=true -rd beol=true -rd offgrid=true -rd thr=1 \
    -r /work/check/tech-files/sky130A_mr.drc
  # pin/label purposes deck
  klayout -b -rd input=/work/gds/tt_um_ac_pre_amp.gds \
    -rd top_cell_name=tt_um_ac_pre_amp \
    -rd report=/work/check/reports/pin_label.xml \
    -r /work/check/tech-files/pin_label_purposes_overlapping_drawing.rb.drc
  # Magic DRC (drc(full), euclidean)
  "$MAGIC_BIN" -noconsole -dnull \
    -rcfile "$PDK_ROOT/sky130A/libs.tech/magic/sky130A.magicrc" \
    /work/check/magic_drc.tcl /work/gds/tt_um_ac_pre_amp.gds \
    tt_um_ac_pre_amp "$PDK_ROOT" \
    /work/check/reports/magic_drc.txt /work/check/reports/magic_drc.mag
  # Magic LEF read (techlef + project lef)
  "$MAGIC_BIN" -noconsole -dnull \
    -rcfile "$PDK_ROOT/sky130A/libs.tech/magic/sky130A.magicrc" \
    /work/check/magic_lef_read.tcl \
    "$PDK_ROOT/sky130A/libs.ref/sky130_fd_sc_hd/techlef/sky130_fd_sc_hd__nom.tlef" \
    /work/lef/tt_um_ac_pre_amp.lef tt_um_ac_pre_amp'
```

Last run results (2026-12-20): KLayout deck 0 violations, pin/label deck
0 errors, Magic DRC count 0, Magic LEF read clean, all `check_tt.py`
replicas pass.

## Connectivity proof

Magic extraction of the top cell confirms the port mapping (see
`../check/reports/tt_extract.sp`):

```
.subckt tt_um_ac_pre_amp ... VDPWR VGND IN OUT
XTOP_0 VDPWR VGND IN OUT TOP
.ends
```

i.e. macro `VDD -> VDPWR`, `GND -> VGND`, `IN -> ua[0]`, `OUT -> ua[1]`.
The extractor's "Ports X and Y are electrically shorted" warnings are the
intended merges of the route labels (IN/OUT) with the DEF pin labels
(ua[0]/ua[1]) on the same nets.
