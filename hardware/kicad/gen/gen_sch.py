#!/usr/bin/env python3
"""Generate ../s21-carrier.kicad_sch. Run: python3 gen_sch.py"""
import math
import os
import uuid

import symlib

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "s21-carrier.kicad_sch")
PROJECT = "s21-carrier"
NS = uuid.UUID("6f1b6a54-2b55-4c6e-9d3e-0a5c5d0f0c61")
ROOT = str(uuid.uuid5(NS, "root"))


def uid(key):
    return str(uuid.uuid5(NS, key))


MODULE_SYMBOL = """(symbol "ESP32C6_Module"
		(pin_names
			(offset 1.016)
		)
		(exclude_from_sim no)
		(in_bom yes)
		(on_board yes)
		(in_pos_files yes)
		(duplicate_pin_numbers_are_jumpers no)
		(property "Reference" "U"
			(at -12.7 11.43 0)
			(effects (font (size 1.27 1.27)) (justify left))
		)
		(property "Value" "ESP32C6_Module"
			(at 12.7 11.43 0)
			(effects (font (size 1.27 1.27)) (justify right))
		)
		(property "Footprint" "s21-carrier:ESP32C6_Module_Socket"
			(at 0 -13.97 0)
			(hide yes)
			(effects (font (size 1.27 1.27)))
		)
		(property "Datasheet" "https://wiki.seeedstudio.com/xiao_esp32c6_getting_started/"
			(at 0 0 0)
			(hide yes)
			(effects (font (size 1.27 1.27)))
		)
		(property "Description" "Seeed Studio XIAO ESP32-C6 on two 1x7 socket strips"
			(at 0 0 0)
			(hide yes)
			(effects (font (size 1.27 1.27)))
		)
		(symbol "ESP32C6_Module_0_1"
			(rectangle
				(start -12.7 10.16)
				(end 12.7 -10.16)
				(stroke (width 0.254) (type default))
				(fill (type background))
			)
		)
		(symbol "ESP32C6_Module_1_1"
%s
		)
		(embedded_fonts no)
	)"""

MODULE_PINS = [  # number, name, type, side
    ("1", "D0/GPIO0", "bidirectional", "L"), ("2", "D1/GPIO1", "bidirectional", "L"),
    ("3", "D2/GPIO2", "bidirectional", "L"), ("4", "D3/GPIO21", "bidirectional", "L"),
    ("5", "D4/GPIO22", "bidirectional", "L"), ("6", "D5/GPIO23", "bidirectional", "L"),
    ("7", "D6/GPIO16", "bidirectional", "L"),
    ("14", "5V", "power_in", "R"), ("13", "GND", "power_in", "R"), ("12", "3V3", "power_out", "R"),
    ("11", "D10/GPIO18", "bidirectional", "R"), ("10", "D9/GPIO20", "bidirectional", "R"),
    ("9", "D8/GPIO19", "bidirectional", "R"), ("8", "D7/GPIO17", "bidirectional", "R"),
]


def module_symbol():
    rows = {"L": 0, "R": 0}
    out = []
    for num, name, typ, side in MODULE_PINS:
        y = 7.62 - 2.54 * rows[side]
        rows[side] += 1
        x, ang = (-15.24, 0) if side == "L" else (15.24, 180)
        out.append(
            f'\t\t\t(pin {typ} line\n\t\t\t\t(at {x} {y:g} {ang})\n\t\t\t\t(length 2.54)\n'
            f'\t\t\t\t(name "{name}" (effects (font (size 1.27 1.27))))\n'
            f'\t\t\t\t(number "{num}" (effects (font (size 1.27 1.27))))\n\t\t\t)'
        )
    return MODULE_SYMBOL % "\n".join(out)


LIBSYMS = {}  # lib_id -> embedded text
PINS = {}     # lib_id -> pins


def use(lib, name):
    lid = f"{lib}:{name}"
    if lid not in LIBSYMS:
        if lib == PROJECT:
            raw = module_symbol()
            LIBSYMS[lid] = raw.replace('(symbol "ESP32C6_Module"', f'(symbol "{lid}"', 1)
        else:
            raw = symlib.raw_symbol(lib, name)
            LIBSYMS[lid] = symlib.embedded(lib, name)
        PINS[lid] = symlib.pins(raw)
    return lid


items = []
placed = {}  # ref -> (lid, x, y, rot, mirror)
pwr_count = [0]


def r2(v):
    return round(v + 0.0, 4)


def pin_xy(ref, num):
    lid, x, y, rot, mirror = placed[ref]
    px, py, _, _ = PINS[lid][str(num)]
    if mirror == "y":
        px = -px
    t = math.radians(rot)
    rx = px * math.cos(t) - py * math.sin(t)
    ry = px * math.sin(t) + py * math.cos(t)
    return (r2(x + rx), r2(y - ry))


def prop(name, value, x, y, hide=False, justify=None, rot=0):
    j = f"\n\t\t\t\t(justify {justify})" if justify else ""
    h = "\n\t\t\t(hide yes)" if hide else ""
    return (f'\t\t(property "{name}" "{value}"\n\t\t\t(at {r2(x)} {r2(y)} {rot}){h}\n\t\t\t(show_name no)\n'
            f'\t\t\t(do_not_autoplace no)\n\t\t\t(effects\n\t\t\t\t(font\n\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t){j}\n\t\t\t)\n\t\t)')


def sym(lib, name, ref, value, x, y, rot=0, mirror=None, footprint="", fields=None,
        ref_at=(2.54, -1.27), val_at=(2.54, 1.27), justify="left", power=False,
        desc="", board=True, hide_value=False):
    lid = use(lib, name)
    if power:
        pwr_count[0] += 1
        ref = f"#PWR{pwr_count[0]:02d}" if name != "PWR_FLAG" else f"#FLG{pwr_count[0]:02d}"
    placed[ref] = (lid, x, y, rot, mirror)
    m = f"\n\t\t(mirror {mirror})" if mirror else ""
    s = [f'\t(symbol\n\t\t(lib_id "{lid}")\n\t\t(at {r2(x)} {r2(y)} {rot}){m}\n\t\t(unit 1)\n\t\t(body_style 1)\n'
         f'\t\t(exclude_from_sim no)\n\t\t(in_bom {"no" if power else "yes"})\n\t\t(on_board {"yes" if board else "no"})\n'
         f'\t\t(in_pos_files yes)\n\t\t(dnp no)\n\t\t(uuid "{uid("sym" + ref)}")']
    prot = 90 if rot in (90, 270) else 0  # cancels the symbol rotation so text stays horizontal
    if rot == 90 and justify:  # justification is applied in the symbol's rotated frame
        justify = {"left": "right", "right": "left"}[justify]
    s.append(prop("Reference", ref, x + ref_at[0], y + ref_at[1], hide=power, justify=justify, rot=prot))
    s.append(prop("Value", value, x + val_at[0], y + val_at[1], justify=justify,
                  hide=(name == "PWR_FLAG" or hide_value), rot=prot))
    s.append(prop("Footprint", footprint, x, y, hide=True))
    s.append(prop("Datasheet", "", x, y, hide=True))
    s.append(prop("Description", desc, x, y, hide=True))
    for k, v in (fields or {}).items():
        s.append(prop(k, v, x, y, hide=True))
    for num in PINS[lid]:
        s.append(f'\t\t(pin "{num}"\n\t\t\t(uuid "{uid("pin" + ref + num)}")\n\t\t)')
    s.append(f'\t\t(instances\n\t\t\t(project "{PROJECT}"\n\t\t\t\t(path "/{ROOT}"\n\t\t\t\t\t(reference "{ref}")\n'
             f'\t\t\t\t\t(unit 1)\n\t\t\t\t)\n\t\t\t)\n\t\t)\n\t)')
    items.append("\n".join(s))
    return ref


wn = [0]


def wire(*pts):
    for a, b in zip(pts, pts[1:]):
        wn[0] += 1
        items.append(f'\t(wire\n\t\t(pts\n\t\t\t(xy {r2(a[0])} {r2(a[1])}) (xy {r2(b[0])} {r2(b[1])})\n\t\t)\n'
                     f'\t\t(stroke\n\t\t\t(width 0)\n\t\t\t(type default)\n\t\t)\n\t\t(uuid "{uid("w%d" % wn[0])}")\n\t)')


def junction(p):
    wn[0] += 1
    items.append(f'\t(junction\n\t\t(at {r2(p[0])} {r2(p[1])})\n\t\t(diameter 0)\n\t\t(color 0 0 0 0)\n'
                 f'\t\t(uuid "{uid("j%d" % wn[0])}")\n\t)')


def nc(p):
    wn[0] += 1
    items.append(f'\t(no_connect\n\t\t(at {r2(p[0])} {r2(p[1])})\n\t\t(uuid "{uid("nc%d" % wn[0])}")\n\t)')


def label(name, p, side="right"):
    """Net label at p; side is where the text extends."""
    wn[0] += 1
    ang, just = (0, "left bottom") if side == "right" else (180, "right bottom")
    items.append(f'\t(label "{name}"\n\t\t(at {r2(p[0])} {r2(p[1])} {ang})\n\t\t(effects\n\t\t\t(font\n'
                 f'\t\t\t\t(size 1.27 1.27)\n\t\t\t)\n\t\t\t(justify {just})\n\t\t)\n\t\t(uuid "{uid("l%d" % wn[0])}")\n\t)')


def text(s, p, size=1.27, bold=False):
    wn[0] += 1
    b = "\n\t\t\t\t(bold yes)" if bold else ""
    s = s.replace("\n", "\\n")
    items.append(f'\t(text "{s}"\n\t\t(exclude_from_sim no)\n\t\t(at {r2(p[0])} {r2(p[1])} 0)\n\t\t(effects\n'
                 f'\t\t\t(font\n\t\t\t\t(size {size} {size}){b}\n\t\t\t)\n\t\t\t(justify left bottom)\n\t\t)\n'
                 f'\t\t(uuid "{uid("t%d" % wn[0])}")\n\t)')


def gnd(p):
    sym("power", "GND", None, "GND", p[0], p[1], power=True, ref_at=(0, 6.35), val_at=(0, 3.81), justify=None)


def pwr(name, p):
    sym("power", name, None, name, p[0], p[1], power=True, ref_at=(0, -6.35), val_at=(0, -3.556), justify=None)


def flag(p):
    sym("power", "PWR_FLAG", None, "PWR_FLAG", p[0], p[1], power=True, ref_at=(0, -5), val_at=(0, -5), justify=None)


FP_R = "Resistor_SMD:R_0805_2012Metric_Pad1.20x1.40mm_HandSolder"
FP_C = "Capacitor_SMD:C_1206_3216Metric_Pad1.33x1.80mm_HandSolder"


def src(manufacturer, mpn, mouser="", note=""):
    """BOM fields of a part. bom.csv is exported from these by build.sh: change parts here, never in the CSV."""
    f = {"Manufacturer": manufacturer, "MPN": mpn, "Mouser": mouser, "Note": note}
    return {k: v for k, v in f.items() if v}


F_R10K = src("YAGEO", "RC0805FR-0710KL", "603-RC0805FR-0710KL")
F_R100K = src("YAGEO", "RC0805FR-07100KL", "603-RC0805FR-07100KL", "Q2 gate pull-down (not on the Faikout)")
F_CAP = src("Murata Electronics", "GRM31CR71E106MA12L", "81-GRM31CR71E106MA2L",
            "Regulator input and output. Limits the input to 20V")
F_ELEC = src("Panasonic", "EEU-FR1H470", "667-EEU-FR1H470",
             "Input damping on VIN. Stops the hot-plug overshoot that C1 alone would see on a long lead")
F_SCH = src("onsemi", "MBR0520LT1G", "863-MBR0520LT1G", "D1 5V feed to XIAO / D4 pull-up isolation")
F_TVS = src("Nexperia", "PESD5V0S1BAF", "771-PESD5V0S1BAF",
            "Same function as Faikout D2/D3 (GOODWORK ES05D1MC10 in DFN1006, not sold by Mouser)")
F_FET = src("onsemi", "BSS138LT1G", "863-BSS138LT1G", "Replaces the dual BSS138PS (SOT-363) of the Faikout")
F_REG = src("RECOM Power", "R-78E5.0-0.5", "919-R-78E5.0-0.5", "7-28V in")
F_J1 = src("JST", "S5B-EH(LF)(SN)", "306-S5B-EHLFSN", "Same part as Faikout J1 (LCSC C265103)")
F_MODULE = src("Seeed Studio", "113991254", "", "Already owned. Mouser 713-113991254 if you need one")
# Not on the board: the socket strips share U1's footprint, the rest makes the lead to the aircon
F_SOCKET = src("Samtec", "SSW-107-01-T-S", "200-SSW10701TS",
               "The XIAO plugs into these. Omit if soldering the XIAO to the board")
F_PLUG = src("JST", "EHR-5", "306-EHR-5",
             "One at each end of the lead, wired pin 1 to pin 1. Check the socket on your indoor unit first")
F_CRIMP = src("JST", "SEH-001T-P0.6", "306-SEH-001T-P0.6", "Crimp contacts for P1 and P2. Order a few spare")
D_R = "Resistor 1%, 0805"
D_SCH = "Schottky 20V 0.5A, SOD-123"
D_TVS = "ESD diode 5V bidirectional, SOD-323"
D_FET = "N-MOSFET 50V, SOT-23"
D_CAP = "Ceramic capacitor X7R, 1206"

# ---------------------------------------------------------------- S21 connector
text("S21 connector", (38.1, 86.36), 2, True)
sym("Connector_Generic", "Conn_01x05", "J1", "S21", 50.8, 101.6, mirror="y",
    footprint="Connector_JST:JST_EH_S5B-EH_1x05_P2.50mm_Horizontal",
    fields=F_J1, desc="S21 connector, JST EH 5 way 2.5mm right angle",
    ref_at=(0, -8.89), val_at=(0, 8.89), justify=None)
for num, net in ((1, "S21_5V"), (2, "S21_FROM_AC"), (3, "S21_TO_AC"), (4, "VIN")):
    p = pin_xy("J1", num)
    wire(p, (p[0] + 5.08, p[1]))
    label(net, (p[0] + 5.08, p[1]))
p = pin_xy("J1", 5)
wire(p, (60.96, p[1]), (60.96, 109.22))
gnd((60.96, 109.22))
text("1  5V reference\n2  data from aircon\n3  data to aircon\n4  supply, about 12V\n5  GND", (38.1, 127))

# ---------------------------------------------------------------- power
Y = 50.8
text("5V supply", (101.6, 30.48), 2, True)
text("If the aircon gives only 5V on S21 pin 4: leave PS1 unfitted\nand link its pads 1 and 3 with a wire", (127, 39.37))
label("VIN", (101.6, Y), "left")
sym("Device", "C_Polarized", "C3", "47u 50V", 111.76, Y + 3.81,
    footprint="Capacitor_THT:CP_Radial_D6.3mm_P2.50mm",
    fields=F_ELEC, desc="Electrolytic capacitor, radial 6.3x11.2mm, 2.5mm pitch",
    ref_at=(-2.54, -1.27), val_at=(-2.54, 1.27), justify="right")
sym("Device", "C", "C1", "10u 25V", 121.92, Y + 3.81, footprint=FP_C, fields=F_CAP, desc=D_CAP)
sym("Converter_DCDC", "R-78E5.0-0.5", "PS1", "R-78E5.0-0.5", 139.7, Y,
    footprint="Converter_DCDC:Converter_DCDC_RECOM_R-78E-0.5_THT",
    fields=F_REG, desc="5V 0.5A switching regulator module, SIP-3",
    ref_at=(-6.35, -7.62), val_at=(0, -5.715), justify=None)
sym("Device", "C", "C2", "10u 25V", 154.94, Y + 3.81, footprint=FP_C, fields=F_CAP, desc=D_CAP)
sym("Device", "D_Schottky", "D1", "MBR0520", 175.26, Y, rot=180, footprint="Diode_SMD:D_SOD-123",
    fields=F_SCH, desc=D_SCH, ref_at=(0, -5.08), val_at=(0, -2.794), justify=None)
wire((101.6, Y), pin_xy("PS1", 1))
wire(pin_xy("PS1", 3), pin_xy("D1", 2))
for ref in ("C3", "C1", "C2"):
    junction(pin_xy(ref, 1))
    gnd(pin_xy(ref, 2))
gnd(pin_xy("PS1", 2))
label("+5V_REG", (157.48, Y))
wire(pin_xy("D1", 1), (187.96, Y))
pwr("+5V", (187.96, Y))
flag((182.88, Y))
junction((182.88, Y))
flag((104.14, Y))
junction((104.14, Y))
wire((66.04, 109.22), (60.96, 109.22))
flag((66.04, 109.22))

# ---------------------------------------------------------------- from aircon (RX)
Y = 101.6
text("From aircon (inverting)", (101.6, 78.74), 2, True)
label("S21_FROM_AC", (101.6, Y), "left")
sym("Transistor_FET", "BSS138", "Q1", "BSS138", 139.7, Y,
    footprint="Package_TO_SOT_SMD:SOT-23_Handsoldering", fields=F_FET, desc=D_FET, ref_at=(5.08, -1.27), val_at=(5.08, 1.27))
wire((101.6, Y), pin_xy("Q1", 1))
sym("Device", "D_TVS", "D3", "PESD5V0S1BA", 109.22, Y + 3.81, rot=90,
    footprint="Diode_SMD:D_SOD-323_HandSoldering", fields=F_TVS, desc=D_TVS, ref_at=(-2.54, -1.27), val_at=(-2.54, 1.27),
    justify="right")
junction((109.22, Y))
gnd((109.22, Y + 7.62))
sym("Device", "D_Schottky", "D4", "MBR0520", 121.92, Y - 3.81, rot=90, footprint="Diode_SMD:D_SOD-123",
    fields=F_SCH, desc=D_SCH)
junction((121.92, Y))
sym("Device", "R", "R2", "10k", 121.92, Y - 11.43, footprint=FP_R, fields=F_R10K, desc=D_R)
pwr("+3V3", pin_xy("R2", 1))
gnd(pin_xy("Q1", 2))
sym("Device", "R", "R3", "10k", 142.24, Y - 13.97, footprint=FP_R, fields=F_R10K, desc=D_R)
pwr("+3V3", pin_xy("R3", 1))
wire(pin_xy("Q1", 3), pin_xy("R3", 2))
junction((142.24, Y - 7.62))
wire((142.24, Y - 7.62), (154.94, Y - 7.62))
label("RX", (154.94, Y - 7.62))
text("D4 keeps the aircon's 5V off the 3.3V rail", (114.3, 115.57))

# ---------------------------------------------------------------- to aircon (TX)
Y = 149.86
text("To aircon (inverting)", (101.6, 124.46), 2, True)
label("TX", (116.84, Y), "left")
sym("Transistor_FET", "BSS138", "Q2", "BSS138", 139.7, Y,
    footprint="Package_TO_SOT_SMD:SOT-23_Handsoldering", fields=F_FET, desc=D_FET, ref_at=(5.08, -1.27), val_at=(5.08, 1.27))
wire((116.84, Y), pin_xy("Q2", 1))
sym("Device", "R", "R4", "100k", 127, Y + 3.81, footprint=FP_R, fields=F_R100K, desc=D_R)
junction((127, Y))
gnd(pin_xy("R4", 2))
gnd(pin_xy("Q2", 2))
d = pin_xy("Q2", 3)
wire(d, (d[0], Y - 10.16), (167.64, Y - 10.16))
label("S21_TO_AC", (167.64, Y - 10.16))
sym("Device", "R", "R1", "10k", 149.86, Y - 13.97, footprint=FP_R, fields=F_R10K, desc=D_R)
junction((149.86, Y - 10.16))
p = pin_xy("R1", 1)
wire(p, (p[0], p[1] - 2.54))
label("S21_5V", (p[0], p[1] - 2.54))
sym("Device", "D_TVS", "D2", "PESD5V0S1BA", 160.02, Y - 6.35, rot=90,
    footprint="Diode_SMD:D_SOD-323_HandSoldering", fields=F_TVS, desc=D_TVS)
junction((160.02, Y - 10.16))
gnd((160.02, Y - 2.54))
text("R4 holds Q2 off while the ESP32 boots", (101.6, 165.1))

# ---------------------------------------------------------------- XIAO
text("Seeed Studio XIAO ESP32-C6", (205.74, 78.74), 2, True)
sym(PROJECT, "ESP32C6_Module", "U1", "XIAO ESP32-C6", 228.6, 96.52,
    footprint=f"{PROJECT}:ESP32C6_Module_Socket",
    fields=F_MODULE, desc="Seeed Studio XIAO ESP32-C6 module, plugs into H1 and H2",
    ref_at=(-12.7, -11.43), val_at=(12.7, -11.43), justify=None)
for num in range(1, 10):
    nc(pin_xy("U1", num))
for num, net in ((11, "RX"), (10, "TX")):
    p = pin_xy("U1", num)
    wire(p, (p[0] + 5.08, p[1]))
    label(net, (p[0] + 5.08, p[1]))
p = pin_xy("U1", 14)
wire(p, (p[0] + 7.62, p[1]), (p[0] + 7.62, p[1] - 2.54))
pwr("+5V", (p[0] + 7.62, p[1] - 2.54))
p = pin_xy("U1", 12)
wire(p, (p[0] + 17.78, p[1]), (p[0] + 17.78, p[1] - 7.62))
pwr("+3V3", (p[0] + 17.78, p[1] - 7.62))
p = pin_xy("U1", 13)
wire(p, (p[0] + 27.94, p[1]), (p[0] + 27.94, p[1] + 2.54))
gnd((p[0] + 27.94, p[1] + 2.54))
text("TX = D9 = GPIO20, RX = D10 = GPIO18\nBoth UART pins are inverted in the ESPHome config", (205.74, 114.3))

# ---------------------------------------------------------------- not on the board
# Parts that are in the BOM but have no footprint of their own
text("Not on the board", (205.74, 30.48), 2, True)
HOUSING = dict(footprint="", board=False, justify="left")
for i, ref in enumerate(("H1", "H2")):
    sym("Mechanical", "Housing", ref, "1x7 socket", 212 + 35 * i, 38, fields=F_SOCKET,
        desc="1x7 socket strip 2.54mm, through hole, in U1's footprint", ref_at=(5.08, -1.27), val_at=(5.08, 1.27),
        **HOUSING)
for i, ref in enumerate(("P1", "P2")):
    sym("Mechanical", "Housing", ref, "EHR-5", 212 + 35 * i, 47, fields=F_PLUG,
        desc="JST EH 5 way plug housing for the lead to the aircon", ref_at=(5.08, -1.27), val_at=(5.08, 1.27),
        **HOUSING)
for i in range(10):
    sym("Mechanical", "Housing", f"CT{i + 1}", "SEH-001T-P0.6", 212 + 14 * (i % 5), 56 + 8.5 * (i // 5),
        fields=F_CRIMP, desc="JST EH crimp contact", ref_at=(3.81, -2.54), val_at=(3.81, 0), hide_value=True,
        **HOUSING)
text("CT1 to CT10: SEH-001T-P0.6 crimp contacts", (205.74, 71.5))

head = f"""(kicad_sch
	(version 20260306)
	(generator "eeschema")
	(generator_version "10.0")
	(uuid "{ROOT}")
	(paper "A4")
	(title_block
		(title "Daikin S21 carrier")
		(rev "1")
		(comment 1 "Hand-solderable derivative of ESP32-Faikout (codeberg.org/RevK/ESP32-Faikout)")
	)
	(lib_symbols
"""
body = head + "\n".join("\t\t" + LIBSYMS[k] for k in sorted(LIBSYMS)) + "\n\t)\n" + "\n".join(items)
body += '\n\t(sheet_instances\n\t\t(path "/"\n\t\t\t(page "1")\n\t\t)\n\t)\n\t(embedded_fonts no)\n)\n'
open(OUT, "w").write(body)

# Project library holding the XIAO symbol, so it is not an orphan in the schematic
lib = ('(kicad_symbol_lib\n\t(version 20251024)\n\t(generator "gen_sch.py")\n\t(generator_version "10.0")\n\t'
       + module_symbol() + "\n)\n")
open(os.path.join(HERE, "..", PROJECT + ".kicad_sym"), "w").write(lib)
print("wrote", os.path.normpath(OUT))
