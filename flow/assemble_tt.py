#!/usr/bin/env python3
"""Assemble the Tiny Tapeout analog top for tt_um_ac_pre_amp.

Takes the TSUMIKI sky130 macro (TOP, 72.07 x 21.06 um, DRC-clean) and places
it inside the TT 1x2 analog frame:

- prBoundary.boundary rect covering the whole 161 x 225.76 um tile
- all 51 DEF-template pins drawn on met4 (drawing + pin + label) at their
  fixed positions
- VDPWR / VGND vertical met4 power stripes (TT magic_init_project convention:
  x=1um / x=4um, 2um wide, y=5..220.76um)
- the macro, plus met4-only routing:
    macro VDD met4 strap  -> VDPWR stripe
    macro GND met4 strap  -> VGND  stripe
    macro IN  met4 pad    -> ua[0]
    macro OUT met4 pad    -> ua[1]

No new via3/met3 geometry: the macro already brings all four ports up to met4.
Outputs gds/tt_um_ac_pre_amp.gds and lef/tt_um_ac_pre_amp.lef.

Run with the klayout python module, e.g.:
  ~/phd/tools/.venv/bin/python3 assemble_tt.py
"""

import os
import re

import klayout.db as kdb

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, ".."))
DEF_FILE = os.path.join(REPO, "frame", "tt_analog_1x2.def")
MACRO_GDS = os.path.join(HERE, "macro.gds")
OUT_GDS = os.path.join(REPO, "gds", "tt_um_ac_pre_amp.gds")
OUT_LEF = os.path.join(REPO, "lef", "tt_um_ac_pre_amp.lef")

TOP = "tt_um_ac_pre_amp"
MACRO_CELL = "TOP"

# Die area from the DEF (nm)
DIE_W = 161000
DIE_H = 225760

# Macro placement: origin (nm). Macro local bbox is (-36035,0)-(36035,21060),
# so with this origin the macro sits at x 20..92.07um, y 100..121.06um,
# clear of the ua pins (y<=1um), the digital pins (y>=224.76um) and the
# power stripes (x<=6.5um).
MACRO_ORIGIN = (56035, 100000)

# met4 shapes of the macro's four ports, verified against the macro's own
# via3/met3 networks (local nm)
VDD_STRAP = (16020, 920, 16620, 20140)   # met4 strap fed by via3 on VDD met3 wire
GND_STRAP = (-31735, 920, -31135, 8660)  # met4 strap fed by via3 on GND met3 wire
IN_PAD = (33235, 1620, 33835, 2120)      # met4 pad fed by via3 on IN met3 wire
OUT_PAD = (33235, 8960, 33835, 11530)    # met4 pad fed by via3 on OUT met3 wire

# Power stripes, following TT's magic_init_project.tcl for the 1x2 template
VDPWR_STRIPE = (1000, 5000, 3000, 220760)
VGND_STRIPE = (4000, 5000, 6000, 220760)
POWER_STRIPE_WIDTH_MIN = 1200

# met4 route width for signal routes (>= met4 min width 0.3um; ua pin is 0.9um)
SIGNAL_ROUTE_W = 900  # nm, matches the ua pin width exactly

L_MET4_DRAW = kdb.LayerInfo(71, 20)
L_MET4_PIN = kdb.LayerInfo(71, 16)
L_MET4_LABEL = kdb.LayerInfo(71, 5)
L_PRBOUND = kdb.LayerInfo(235, 4)


def parse_def_pins(def_file):
    """Parse the TT analog template DEF.

    Returns [(name, (lx,by,rx,ty), direction)] with the rect in nm (global).
    """
    text = open(def_file).read()
    pins = []
    # matches:
    #   - clk + NET clk + DIRECTION INPUT + USE SIGNAL
    #     + PORT
    #       + LAYER met4 ( -150 -500 ) ( 150 500 )
    #       + PLACED ( 143980 225260 ) N ;
    pat = re.compile(
        r"-\s*(\S+)\s*\+\s*NET\s+\S+\s*\+\s*DIRECTION\s+(\S+).*?"
        r"\+\s*PORT\s*\n\s*\+\s*LAYER\s+(\S+)\s*"
        r"\(\s*(-?\d+)\s+(-?\d+)\s*\)\s*\(\s*(-?\d+)\s+(-?\d+)\s*\)\s*"
        r"\+\s*PLACED\s*\(\s*(-?\d+)\s+(-?\d+)\s*\)\s*N\s*;",
        re.S,
    )
    for m in pat.finditer(text):
        name, direction, layer = m.group(1), m.group(2), m.group(3)
        if layer != "met4":
            raise ValueError(f"pin {name} on unexpected layer {layer}")
        lx, by, rx, ty, px, py = (int(m.group(i)) for i in range(4, 10))
        pins.append((name, (px + lx, py + by, px + rx, py + ty), direction))
    if len(pins) != 51:
        raise ValueError(f"expected 51 pins from DEF, got {len(pins)}")
    return pins


def add_rect(cell, layer_idx, rect):
    cell.shapes(layer_idx).insert(
        kdb.DBox(rect[0] / 1000.0, rect[1] / 1000.0, rect[2] / 1000.0, rect[3] / 1000.0)
    )


def add_label(cell, layer_idx, rect, text):
    cell.shapes(layer_idx).insert(
        kdb.DText(
            text,
            kdb.DTrans(
                kdb.DTrans.R0,
                (rect[0] + rect[2]) / 2000.0,
                (rect[1] + rect[3]) / 2000.0,
            ),
        )
    )


def assemble():
    def_pins = parse_def_pins(DEF_FILE)
    pins_by_name = {name: rect for name, rect, _ in def_pins}

    # We work in database units of 1 nm.
    ly = kdb.Layout()
    ly.dbu = 0.001

    # read the macro
    ly.read(MACRO_GDS)
    macro = ly.cell(MACRO_CELL)
    mb = macro.bbox()  # in dbu == nm here
    if (mb.left, mb.bottom, mb.right, mb.top) != (-36035, 0, 36035, 21060):
        raise ValueError(f"unexpected macro bbox: {mb}")

    top = ly.create_cell(TOP)
    li_draw = ly.layer(L_MET4_DRAW)
    li_pin = ly.layer(L_MET4_PIN)
    li_label = ly.layer(L_MET4_LABEL)
    li_bnd = ly.layer(L_PRBOUND)

    # 1. prBoundary covering the whole tile
    add_rect(top, li_bnd, (0, 0, DIE_W, DIE_H))

    # 2. DEF pins: met4 drawing + pin + label
    for name, rect, _ in def_pins:
        add_rect(top, li_draw, rect)
        add_rect(top, li_pin, rect)
        add_label(top, li_label, rect, name)

    # 3. power stripes: met4 drawing + pin + label
    power_pins = []
    for name, rect in (("VDPWR", VDPWR_STRIPE), ("VGND", VGND_STRIPE)):
        w = rect[2] - rect[0]
        if w < POWER_STRIPE_WIDTH_MIN:
            raise ValueError(f"{name} stripe too narrow")
        add_rect(top, li_draw, rect)
        add_rect(top, li_pin, rect)
        add_label(top, li_label, rect, name)
        power_pins.append((name, rect))

    # 4. macro instance
    ox, oy = MACRO_ORIGIN
    top.insert(
        kdb.CellInstArray(macro.cell_index(), kdb.Trans(kdb.Trans.R0, ox, oy))
    )

    # 5. met4 routing (all rects in nm, global coordinates)
    #
    # Planar routing, no crossings (verified pairwise):
    #  - VDD: vertical inside the VDPWR stripe + horizontal above the VGND
    #    stripe (y 221.3..222.3um) into the strap -> VDPWR.
    #  - GND: strap extension down + horizontal (y 115.5..116.5um) into the
    #    VGND stripe.
    #  - IN:  pad -> short jog left -> climb up along the macro's right edge
    #         (x 88.47..88.87um, clear of the OUT pad) -> horizontal above the
    #         OUT jog (y 115.8..116.7um) -> drop at ua[0]'s x.
    #  - OUT: pad -> jog at the pad top (y 114.4..115.3um) -> drop at ua[1]'s x.
    def g(r):
        return (r[0] + ox, r[1] + oy, r[2] + ox, r[3] + oy)

    ua0 = pins_by_name["ua[0]"]   # (151810, 0, 152710, 1000)
    ua1 = pins_by_name["ua[1]"]   # (132490, 0, 133390, 1000)

    routes = []

    # --- VDD: vertical inside the VDPWR stripe + horizontal above VGND stripe
    vs = g(VDD_STRAP)                       # (72055, 100920, 72655, 120140)
    routes.append((1500, 5000, 2500, 222300))                      # in-stripe link
    routes.append((2000, 221300, vs[2], 222300))                   # to strap
    routes.append((vs[0], vs[1], vs[2], 221800))                   # strap extension

    # --- GND: vertical extension of the strap + horizontal to the VGND stripe
    gs = g(GND_STRAP)                       # (24300, 100920, 24900, 108660)
    routes.append((gs[0], 100000, gs[2], 116500))                  # vertical link
    routes.append((VGND_STRIPE[0] + 1000, 115500, gs[2], 116500))   # to stripe

    # --- IN: jog left + climb + top horizontal + drop at ua[0]
    ip = g(IN_PAD)                          # (89270, 101620, 89870, 102120)
    routes.append((88470, ip[1], ip[2], ip[3]))    # pad-left jog
    routes.append((88470, ip[1], 88870, 116700))   # climb beside the pads
    routes.append((88370, 115800, ua0[2], 116700)) # above the OUT jog
    routes.append((ua0[0], 0, ua0[2], 116700))     # drop to ua[0]

    # --- OUT: jog at the pad top + drop at ua[1]
    # OUT pad global y range is 108960..111530 (local 8960..11530 + oy)
    op = g(OUT_PAD)                         # (89270, 108960, 89870, 111530)
    routes.append((op[0], 110630, ua1[2], 111530))  # jog at pad top
    routes.append((ua1[0], 0, ua1[2], 111530))      # drop to ua[1]

    for r in routes:
        add_rect(top, li_draw, r)
        add_rect(top, li_pin, r)

    # labels on the routed nets
    add_label(top, li_label, (1500, 221300, 2500, 222300), "VDPWR")
    add_label(top, li_label, (5000, 115500, 6000, 116500), "VGND")
    add_label(top, li_label, (147000, 115800, 152710, 116700), "IN")
    add_label(top, li_label, (127000, 110630, 133390, 111530), "OUT")

    # sanity: everything inside the die, bbox exactly the die area
    tb = top.bbox()
    if (tb.left, tb.bottom, tb.right, tb.top) != (0, 0, DIE_W, DIE_H):
        raise ValueError(f"top bbox {tb} != die area")

    os.makedirs(os.path.dirname(OUT_GDS), exist_ok=True)
    os.makedirs(os.path.dirname(OUT_LEF), exist_ok=True)
    ly.write(OUT_GDS)
    write_lef(OUT_LEF, def_pins, power_pins)
    print(f"wrote {OUT_GDS}")
    print(f"wrote {OUT_LEF}")


def write_lef(path, def_pins, power_pins):
    lines = [
        "VERSION 5.8 ;",
        'BUSBITCHARS "[]" ;',
        'DIVIDERCHAR "/" ;',
        "",
        "UNITS",
        "  DATABASE MICRONS 1000 ;",
        "END UNITS",
        "",
        f"MACRO {TOP}",
        "  CLASS BLOCK ;",
        "  ORIGIN 0 0 ;",
        f"  SIZE {DIE_W / 1000:.3f} BY {DIE_H / 1000:.3f} ;",
        "",
    ]
    for name, (lx, by, rx, ty), direction in sorted(def_pins):
        use = "SIGNAL"
        emit(lines, name, direction, use, (lx, by, rx, ty))
    for name, rect in power_pins:
        if name == "VDPWR":
            emit(lines, name, "INOUT", "POWER", rect)
        else:
            emit(lines, name, "INOUT", "GROUND", rect)
    lines += [f"END {TOP}", "END LIBRARY", ""]
    open(path, "w").write("\n".join(lines))


def emit(lines, name, direction, use, rect):
    lx, by, rx, ty = rect
    lines += [
        f"  PIN {name}",
        f"    DIRECTION {direction} ;",
        f"    USE {use} ;",
        "    PORT",
        "      LAYER met4 ;",
        f"      RECT {lx / 1000:.3f} {by / 1000:.3f} {rx / 1000:.3f} {ty / 1000:.3f} ;",
        "    END",
        f"  END {name}",
        "",
    ]


if __name__ == "__main__":
    assemble()
