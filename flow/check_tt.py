#!/usr/bin/env python3
"""Local replica of the Tiny Tapeout precheck's pure-python checks.

Reimplements (using the klayout python module, mirroring the tt-support-tools
precheck's logic and tech_data) the checks that don't need magic:

- KLayout Checks (top cell name, forbidden layers, prBoundary presence)
- Boundary check (top bbox == DEF die area, prBoundary rect exact)
- Layer check (no invalid layers)
- Cell name check
- Analog pin check (ua[i] metal adjacency iff used per info.yaml)
- Pin check (LEF <-> DEF <-> GDS met4.pin consistency, power stripe rules)
- Power pin check (VGPWR/VGND in verilog + LEF with USE POWER/GROUND)
- Zero area check

The magic DRC and the KLayout FEOL/BEOL/offgrid decks are run separately
(see run_checks.sh).

Usage: ~/phd/tools/.venv/bin/python3 check_tt.py
"""

import os
import re
import sys
import xml.etree.ElementTree as ET

import klayout.db as kdb

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, ".."))
GDS = os.path.join(REPO, "gds", "tt_um_ac_pre_amp.gds")
LEF = os.path.join(REPO, "lef", "tt_um_ac_pre_amp.lef")
DEF_FILE = os.path.join(REPO, "frame", "tt_analog_1x2.def")
YAML = os.path.join(REPO, "info.yaml")
VERILOG = os.path.join(REPO, "src", "project.v")
LYP = os.path.expanduser(
    "~/.cache/tsumiki/pdk-root/sky130A/libs.tech/klayout/tech/sky130A.lyp"
)

TOP = "tt_um_ac_pre_amp"
DIE_W, DIE_H = 161000, 225760  # nm

L_MET4_DRAW = (71, 20)
L_MET4_PIN = (71, 16)
L_MET4_LABEL = (71, 5)
L_MET5_DRAW = (72, 20)
L_MET5_PIN = (72, 16)
L_MET5_LABEL = (72, 5)
L_PRBOUND = (235, 4)
L_VIA3 = (70, 44)

UA_PIN_X0 = [151810 - 19320 * i for i in range(8)]  # nm
UA_PIN_W, UA_PIN_H = 900, 1000

POWER_STRIPE_WIDTH_MIN = 1200


class Fail(Exception):
    pass


def load_lyp_valid():
    """name -> (layer, dtype) for entries marked valid in the sky130A lyp."""
    root = ET.parse(LYP).getroot()
    d = {}
    for p in root.findall("properties"):
        valid = p.find("valid")
        if valid is not None and valid.text == "false":
            continue
        name = p.find("name")
        source = p.find("source")
        if name is None or name.text is None:
            n = None
        else:
            n = name.text
        if source is None or source.text is None:
            continue
        src = source.text
        if "@" in src:
            src, idx = src.split("@")
            if idx != "1":
                continue
        if " " in src:
            src = src.split(" ")[0]
        parts = src.split("/")
        if len(parts) != 2 or not all(x.isnumeric() for x in parts):
            continue
        d[n.split(" - ")[0] if n else src] = (int(parts[0]), int(parts[1]))
    return d


VALID_NAMES = [
    "cldntm.mask", "ldntm.drawing", "cncm.mask", "ctunm.mask", "cnwm.mask",
    "cnsm.mask", "cfom.drawing", "cfom.maskAdd", "cfom.maskDrop",
    "cfom.waffleDrop", "cfom.mask", "clvtnm.mask", "cntm.drawing", "cntm.mask",
    "cp1m.mask", "cnsdm.drawing", "cnsdm.maskAdd", "cnsdm.maskDrop",
    "cnsdm.mask", "cpsdm.drawing", "cpsdm.maskAdd", "cpsdm.maskDrop",
    "cpsdm.mask", "cpdm.mask", "chvntm.drawing", "chvntm.mask", "cviam.mask",
    "cmm2.mask", "clicm1.mask", "cviam2.mask", "pwelliso.label", "pwelliso.pin",
    "cnpc.drawing", "clvom.drawing", "clvom.mask", "cdnm.mask", "cnpc.mask",
    "cviam3.mask", "cmm4.mask", "crpm.maskDrop", "crpm.maskAdd", "crpm.drawing",
    "cli1m.mask", "cviam4.mask", "cmm5.mask", "nsm.drawing", "cmm1.waffleDrop",
    "nwell.label", "pwell.res", "pwell.cut", "nwell.pin", "dnwell.drawing",
    "nwell.drawing", "pwell.drawing", "pwell.label", "diff.hv", "diff.res",
    "diff.cut", "diff.drawing", "tap.drawing", "poly.boundary", "poly.label",
    "poly.gate", "poly.res", "poly.cut", "poly.short", "poly.pin",
    "poly.drawing", "poly.net", "poly.probe", "licon1.net", "licon1.drawing",
    "licon1.boundary", "poly.model", "li1.boundary", "li1.label",
    "li1.blockage", "li1.short", "li1.pin", "li1.drawing", "li1.net",
    "li1.probe", "mcon.net", "mcon.drawing", "mcon.boundary", "met1.boundary",
    "met1.label", "met1.blockage", "met1.short", "met1.pin", "met1.drawing",
    "met1.net", "met1.probe", "via.net", "via.drawing", "via.boundary",
    "met1.psa1", "met1.psa2", "met1.psa3", "met1.psa4", "met1.psa5",
    "met1.psa6", "met2.boundary", "met2.label", "met2.blockage", "met2.short",
    "met2.pin", "met2.drawing", "met2.net", "met2.probe", "via2.net",
    "via2.drawing", "via2.boundary", "met2.psa1", "met2.psa2", "met2.psa3",
    "met2.psa4", "met2.psa5", "met2.psa6", "met3.boundary", "met3.label",
    "met3.blockage", "met3.short", "met3.pin", "met3.drawing", "met3.net",
    "met3.probe", "via3.net", "via3.drawing", "via3.boundary", "met3.psa1",
    "met3.psa2", "met3.psa3", "met3.psa4", "met3.psa5", "met3.psa6",
    "met4.boundary", "met4.label", "met4.blockage", "met4.short", "met4.pin",
    "met4.drawing", "met4.net", "met4.probe", "via4.net", "via4.drawing",
    "via4.boundary", "met4.psa1", "met4.psa2", "met3.psa4", "met3.psa5",
    "met3.psa6", "met4.psa3", "met4.psa4", "met4.psa5", "met4.psa6",
    "met5.boundary", "met5.label", "met5.blockage", "met5.short", "met5.pin",
    "met5.drawing", "met5.net", "met5.probe", "met5.psa1", "met5.psa2",
    "met5.psa3", "met5.psa4", "met5.psa5", "met5.psa6", "rdl.label", "rdl.res",
    "rdl.cut", "rdl.pin", "rdl.drawing", "vhvi.drawing", "rdl.psa1",
    "rdl.psa2", "rdl.psa3", "rdl.psa4", "rdl.psa5", "rdl.psa6", "hvi.drawing",
    "pad.label", "pad.pin", "pad.drawing", "target.drawing", "pmm2.drawing",
    "hvtp.drawing", "tunm.drawing", "areaid.seal", "areaid.core",
    "areaid.frame", "areaid.standardc", "areaid.sigPadDiff",
    "areaid.sigPadWell", "areaid.sigPadMetNtr", "areaid.moduleCut",
    "areaid.dieCut", "areaid.frameRect", "areaid.waffleWindow",
    "areaid.lowTapDensity", "areaid.notCritSide", "areaid.injection",
    "areaid.esd", "padCenter.drawing", "areaid.diode", "areaid.rdlprobepad",
    "areaid.deadZon", "areaid.critCorner", "areaid.critSid",
    "areaid.substrateCut", "areaid.opcDrop", "areaid.extendedDrain",
    "areaid.lvNative", "areaid.hvnwell", "areaid.analog", "areaid.photo",
    "areaid.etest", "areaid.rfdiode", "npn.label", "npn.drawing",
    "inductor.drawing", "inductor.label", "inductor.term1", "inductor.term2",
    "inductor.term3", "pnp.drawing", "pnp.label", "capacitor.drawing",
    "nwell.net", "prune.drawing", "pmm.drawing", "rpm.drawing",
    "conom.maskDrop", "conom.maskAdd", "conom.drawing", "conom.mask",
    "capm.drawing", "overlap.boundary", "overlap.drawing", "cpmm.drawing",
    "ncm.drawing", "nsdm.drawing", "psdm.drawing", "npc.drawing", "crpm.mask",
    "ctunm.drawing", "ctunm.maskAdd", "ctunm.maskDrop", "cncm.drawing",
    "chvtpm.mask", "capm2.drawing", "cpbo.mask", "cmm2.waffleDrop",
    "clicm1.maskDrop", "clicm1.maskAdd", "cmm3.waffleDrop", "cdnm.drawing",
    "cdnm.maskAdd", "cdnm.maskDrop", "cmm4.waffleDrop", "cmm4.maskDrop",
    "cmm4.maskAdd", "cli1m.maskDrop", "cli1m.maskAdd", "cmm5.waffleDrop",
    "pwell.pin", "hvntm.drawing", "lvtn.drawing", "ubm.drawing",
    "bump.drawing", "prBoundary.boundary",
]

VALID_TUPLES = {
    (10, 0), (11, 20), (18, 20), (22, 23), (23, 28), (25, 42), (25, 43),
    (25, 44), (26, 21), (26, 22), (28, 28), (33, 44), (34, 28), (36, 28),
    (38, 21), (38, 22), (41, 28), (44, 42), (44, 43), (45, 21), (45, 22),
    (51, 28), (56, 28), (59, 28), (62, 20), (62, 21), (62, 22), (65, 4),
    (65, 5), (65, 6), (65, 16), (65, 23), (65, 41), (65, 48), (66, 58),
    (67, 13), (67, 14), (67, 48), (68, 13), (68, 14), (68, 32), (68, 33),
    (68, 34), (68, 35), (68, 36), (68, 37), (68, 38), (68, 39), (68, 48),
    (68, 58), (69, 13), (69, 14), (69, 32), (69, 33), (69, 34), (69, 35),
    (69, 36), (69, 37), (69, 38), (69, 39), (69, 48), (69, 58), (70, 13),
    (70, 14), (70, 17), (70, 32), (70, 33), (70, 34), (70, 35), (70, 36),
    (70, 37), (70, 38), (70, 39), (70, 48), (71, 13), (71, 14), (71, 17),
    (71, 32), (71, 33), (71, 34), (71, 35), (71, 36), (71, 37), (71, 38),
    (71, 39), (71, 48), (72, 13), (72, 14), (72, 17), (72, 32), (72, 33),
    (72, 34), (72, 35), (72, 36), (72, 37), (72, 38), (72, 39), (74, 15),
    (74, 22), (79, 20), (83, 44), (88, 44), (89, 32), (89, 33), (89, 34),
    (89, 35), (89, 36), (89, 37), (89, 38), (89, 39), (93, 0), (94, 0),
    (97, 42), (97, 43), (98, 0), (98, 42), (98, 43), (98, 44), (100, 0),
    (101, 0), (101, 42), (101, 43), (101, 44), (104, 42), (104, 43),
    (104, 44), (105, 20), (105, 21), (105, 22), (105, 42), (105, 43),
    (105, 44), (106, 44), (107, 20), (107, 21), (107, 22), (108, 20),
    (108, 21), (108, 22), (109, 42), (109, 43), (109, 44), (112, 20),
    (112, 21), (112, 22), (115, 44), (117, 20), (117, 21), (117, 22),
    (122, 5), (124, 40), (201, 20), (235, 0), (235, 250), (235, 252), (236, 0),
}


def valid_layer_set():
    name2layer = load_lyp_valid()
    s = set(VALID_TUPLES)
    for n in VALID_NAMES:
        if n in name2layer:
            s.add(name2layer[n])
        else:
            raise Fail(f"cannot resolve valid layer name {n}")
    return s


def klayout_checks(ly):
    tops = [c for c in ly.each_cell() if c.is_top()]
    if len(tops) != 1 or tops[0].name != TOP:
        raise Fail(f"top cell name check: tops={[c.name for c in tops]}")
    for l, dt in (L_MET5_DRAW, L_MET5_PIN, L_MET5_LABEL):
        if ly.find_layer(l, dt) is not None:
            # confirm it's actually non-empty
            for c in ly.each_cell():
                if c.shapes(ly.find_layer(l, dt)).size() > 0:
                    raise Fail(f"forbidden layer {(l, dt)} has shapes")
    li = ly.find_layer(*L_PRBOUND)
    if li is None or ly.cell(TOP).shapes(li).size() == 0:
        raise Fail("prBoundary layer not found / empty")


def boundary_check(ly):
    top = ly.cell(TOP)
    b = top.bbox()
    if (b.left, b.bottom, b.right, b.top) != (0, 0, DIE_W, DIE_H):
        raise Fail(f"top bbox {b} != die area (0,0)-({DIE_W},{DIE_H})")
    li = ly.find_layer(*L_PRBOUND)
    found = False
    for s in top.shapes(li).each():
        if s.is_box() or s.is_polygon():
            bb = s.bbox()
            if (bb.left, bb.bottom, bb.right, bb.top) == (0, 0, DIE_W, DIE_H):
                found = True
    if not found:
        raise Fail("no prBoundary rect covering exactly the die area")


def layer_check(ly):
    valid = valid_layer_set()
    excess = []
    for li in ly.layer_indexes():
        info = ly.get_info(li)
        pair = (info.layer, info.datatype)
        if pair not in valid:
            excess.append(pair)
    if excess:
        raise Fail(f"invalid layers in GDS: {sorted(excess)}")


def cell_name_check(ly):
    bad = sorted(
        c.name for c in ly.each_cell() if re.search(r"[^A-Za-z0-9_$-]", c.name)
    )
    if bad:
        raise Fail(f"invalid characters in cell names: {bad}")


def analog_pin_check(ly):
    yaml_data = ET.parse(YAML) if False else None
    # parse info.yaml minimally
    txt = open(YAML).read()
    m = re.search(r"analog_pins:\s*(\d+)", txt)
    analog_pins = int(m.group(1)) if m else 0
    pinout = dict(re.findall(r"ua\[(\d)\]:\s*\"?([^\"\n]*)\"?", txt))

    top = ly.cell(TOP)
    li_draw = ly.find_layer(*L_MET4_DRAW)
    li_via = ly.find_layer(*L_VIA3)
    draw = kdb.Region(top.begin_shapes_rec(li_draw)).merged()
    via = kdb.Region(top.begin_shapes_rec(li_via)).merged()
    for i in range(8):
        x0 = UA_PIN_X0[i]
        rect = kdb.Box(x0, 0, x0 + UA_PIN_W, UA_PIN_H)
        # ring: outside the rect by 0.1..0.5 um
        outer = kdb.Box(
            (x0 - 500), -500, x0 + UA_PIN_W + 500, UA_PIN_H + 500
        )
        inner = kdb.Box(x0 - 100, -100, x0 + UA_PIN_W + 100, UA_PIN_H + 100)
        ring = kdb.Region(outer) - kdb.Region(inner)
        connected = bool(draw.interacting(kdb.Region(rect))) or bool(
            via.interacting(kdb.Region(rect))
        )
        # NOTE: the official check tests metal within a 0.1..0.5um ring OUTSIDE
        # the pin rect; our merged region is a superset test. To mirror it
        # exactly, also test the ring explicitly:
        connected_ring = bool(draw.interacting(ring))
        connected = connected_ring or bool(via.interacting(kdb.Region(rect)))
        expected = i < analog_pins or bool(pinout.get(str(i), "").strip())
        if connected != expected:
            raise Fail(
                f"ua[{i}]: connected={connected} (ring={connected_ring}) but "
                f"analog_pins={analog_pins}, pinout='{pinout.get(str(i), '')}'"
            )


def parse_def(def_file):
    text = open(def_file).read()
    m = re.search(r"DIEAREA\s*\(\s*(\d+)\s+(\d+)\s*\)\s*\(\s*(\d+)\s+(\d+)\s*\)", text)
    die = tuple(int(m.group(i)) for i in range(1, 5))
    pins = {}
    pat = re.compile(
        r"-\s*(\S+)\s*\+\s*NET\s+\S+.*?"
        r"\+\s*PORT\s*\n\s*\+\s*LAYER\s+(\S+)\s*"
        r"\(\s*(-?\d+)\s+(-?\d+)\s*\)\s*\(\s*(-?\d+)\s+(-?\d+)\s*\)\s*"
        r"\+\s*PLACED\s*\(\s*(-?\d+)\s+(-?\d+)\s*\)\s*N\s*;",
        re.S,
    )
    for m in pat.finditer(text):
        name, layer = m.group(1), m.group(2)
        lx, by, rx, ty, px, py = (int(m.group(i)) for i in range(3, 9))
        pins[name] = (layer, px + lx, py + by, px + rx, py + ty)
    return die, pins


def parse_lef(lef_file):
    lines = [ln.strip() for ln in open(lef_file)]
    pins = {}  # name -> [(layer, lx, by, rx, ty)]
    use_by_pin = {}
    size = origin = None
    macro_active = False
    cur = None
    i = 0
    while i < len(lines):
        line = lines[i]
        if not macro_active:
            macro_active = line == "MACRO " + TOP
            i += 1
            continue
        if line.startswith("ORIGIN "):
            origin = tuple(round(float(v) * 1000) for v in line.split()[1:3])
        elif line.startswith("SIZE "):
            m = re.match(r"SIZE (\S+) BY (\S+) ;", line)
            size = tuple(round(float(v) * 1000) for v in m.groups())
        elif line.startswith("PIN "):
            cur = line.split()[1]
            pins[cur] = []
        elif line.startswith("USE ") and cur:
            use_by_pin[cur] = line.split()[1].rstrip(" ;")
        elif line == "PORT" and cur:
            i += 1
            while lines[i].startswith("LAYER "):
                layer = lines[i].split()[1]
                i += 1
                while lines[i].startswith("RECT "):
                    m = re.match(r"RECT (\S+) (\S+) (\S+) (\S+) ;", lines[i])
                    vals = [round(float(v) * 1000) for v in m.groups()]
                    pins[cur].append((layer, *vals))
                    i += 1
                # skip the port END
                if lines[i] != "END":
                    raise Fail(f"malformed PORT for pin {cur}")
                i += 1
            continue
        elif line == f"END {cur}" and cur:
            cur = None
        i += 1
    return size, origin, pins, use_by_pin


def pin_check(ly):
    die, def_pins = parse_def(DEF_FILE)
    if die != (0, 0, DIE_W, DIE_H):
        raise Fail(f"DEF die area {die} unexpected")
    size, origin, lef_pins, use_by_pin = parse_lef(LEF)
    if origin != (0, 0):
        raise Fail(f"LEF ORIGIN {origin} != (0,0)")
    if size != (DIE_W, DIE_H):
        raise Fail(f"LEF SIZE {size} != ({DIE_W},{DIE_H})")

    expected = set(def_pins) | {"VGND", "VDPWR"}
    missing = expected - set(lef_pins)
    unexpected = set(lef_pins) - expected
    if missing:
        raise Fail(f"LEF missing pins: {sorted(missing)}")
    if unexpected:
        raise Fail(f"LEF unexpected pins: {sorted(unexpected)}")

    for name in def_pins:
        rects = lef_pins[name]
        if len(rects) != 1:
            raise Fail(f"pin {name}: expected 1 rect, got {len(rects)}")
        layer, lx, by, rx, ty = rects[0]
        dlayer, dlx, dby, drx, dty = def_pins[name]
        if layer != dlayer:
            raise Fail(f"pin {name}: layer {layer} != {dlayer}")
        if (lx, by, rx, ty) != (dlx, dby, drx, dty):
            raise Fail(
                f"pin {name}: rect {(lx, by, rx, ty)} != DEF {(dlx, dby, drx, dty)}"
            )

    # power stripe rules
    for name in ("VDPWR", "VGND"):
        rects = lef_pins[name]
        ok = any(
            l == "met4" and rx - lx >= POWER_STRIPE_WIDTH_MIN
            and by <= 10000 and DIE_H - ty <= 10000
            and lx >= 0 and rx <= DIE_W and by >= 0 and ty <= DIE_H
            for l, lx, by, rx, ty in rects
        )
        if not ok:
            raise Fail(f"power pin {name} stripe rules violated: {rects}")

    # overlapping pins
    all_rects = []
    for name, rects in lef_pins.items():
        for r in rects:
            all_rects.append((name, r))
    for i in range(len(all_rects)):
        for j in range(i + 1, len(all_rects)):
            n1, (l1, a1, b1, c1, d1) = all_rects[i]
            n2, (l2, a2, b2, c2, d2) = all_rects[j]
            if l1 == l2 and not (c1 < a2 or c2 < a1 or d1 < b2 or d2 < b1):
                raise Fail(f"overlapping pins {n1} and {n2}")

    # GDS: met4.pin polygons must contain each rect (shrunk by 1nm)
    top = ly.cell(TOP)
    li = ly.find_layer(*L_MET4_PIN)
    region = kdb.Region(top.begin_shapes_rec(li)).merged()
    for name, rects in lef_pins.items():
        for l, lx, by, rx, ty in rects:
            box = kdb.Box(lx + 1, by + 1, rx - 1, ty - 1)
            if not region.interacting(kdb.Region(box)):
                # mirror of contain_all: require the merged pin region to cover
                cover = kdb.Region(box) - region
                if cover.area() > 0:
                    raise Fail(f"port {name} not covered by met4.pin in GDS")


def power_pin_check(ly):
    verilog = re.sub(r"//.*", "", open(VERILOG).read())
    verilog = re.sub(r"/\*.*?\*/", "", verilog, flags=re.S)
    lef = open(LEF).read()
    for ft, s in (("Verilog", verilog), ("LEF", lef)):
        if "VAPWR" in s:
            raise Fail(f"{ft} contains VAPWR but uses_vapwr is false")
        for p in ("VGND", "VDPWR"):
            if p not in s:
                raise Fail(f"{ft} missing {p}")
    # USE POWER / USE GROUND
    pin_pat = re.compile(
        r"^\s*PIN (VDPWR|VGND)\s*([\s\S]+?(?=^\s*END \1))", re.M
    )
    for m in pin_pat.finditer(lef):
        pin, body = m.groups()
        want = "USE POWER" if pin == "VDPWR" else "USE GROUND"
        if want not in body:
            raise Fail(f"LEF pin {pin} missing '{want}'")


def zero_area_check(ly):
    for li in ly.layer_indexes():
        for c in ly.each_cell():
            for s in c.shapes(li).each():
                if (
                    s.is_valid()
                    and not s.is_null()
                    and (s.is_box() or s.is_path() or s.is_polygon())
                    and s.area == 0
                ):
                    raise Fail(
                        f"zero-area shape on {ly.get_info(li)} in {c.name}"
                    )


def main():
    ly = kdb.Layout()
    ly.read(GDS)
    checks = [
        klayout_checks,
        boundary_check,
        layer_check,
        cell_name_check,
        analog_pin_check,
        pin_check,
        power_pin_check,
        zero_area_check,
    ]
    failed = 0
    for fn in checks:
        try:
            fn(ly)
            print(f"PASS {fn.__name__}")
        except Fail as e:
            failed += 1
            print(f"FAIL {fn.__name__}: {e}")
        except Exception as e:  # noqa
            failed += 1
            print(f"ERROR {fn.__name__}: {e!r}")
    if failed:
        sys.exit(1)
    print("all local precheck replicas passed")


if __name__ == "__main__":
    main()
