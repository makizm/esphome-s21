#!/usr/bin/env python3
"""Generate ../s21-carrier.kicad_pcb from the schematic netlist.

Run with KiCad's Python after gen_sch.py:
  kicad-cli sch export netlist -o /tmp/x.net ../s21-carrier.kicad_sch
  <KiCad python3> gen_pcb.py /tmp/x.net
"""
import math
import os
import re
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.normpath(os.path.join(HERE, ".."))
NAME = "s21-carrier"
STOCK = "/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints/"
MM = pcbnew.FromMM
W, H = 22.0, 51.2           # board size
XC, YC = 10.5, 10.4         # XIAO centre; USB faces right, antenna flush with the left edge


def V(x, y):
    return pcbnew.VECTOR2I(MM(x), MM(y))


# ------------------------------------------------------------------ XIAO footprint
def make_module_footprint():
    """Two 1x7 rows, 15.24mm apart, numbered as Seeed does (1-7 down the left, 8-14 up the right, USB at top)."""
    b = pcbnew.BOARD()
    fp = pcbnew.FOOTPRINT(b)
    fp.SetFPID(pcbnew.LIB_ID(NAME, "ESP32C6_Module_Socket"))
    fp.SetReference("U**")
    fp.SetValue("ESP32C6_Module_Socket")
    fp.Reference().SetPosition(V(0, -12.3))
    fp.Value().SetPosition(V(0, 12.3))
    fp.Value().SetLayer(pcbnew.F_Fab)
    fp.SetAttributes(pcbnew.FP_THROUGH_HOLE)
    fp.SetLibDescription("Seeed Studio XIAO on two 1x7 2.54mm socket strips (or soldered pin headers)")
    for i in range(14):
        pad = pcbnew.PAD(fp)
        n = i + 1
        x = -7.62 if n <= 7 else 7.62
        y = -7.62 + 2.54 * i if n <= 7 else 7.62 - 2.54 * (i - 7)
        pad.SetNumber(str(n))
        pad.SetAttribute(pcbnew.PAD_ATTRIB_PTH)
        pad.SetShape(pcbnew.F_Cu, pcbnew.PAD_SHAPE_RECT if n == 1 else pcbnew.PAD_SHAPE_CIRCLE)
        pad.SetSize(pcbnew.F_Cu, pcbnew.VECTOR2I(MM(1.7), MM(1.7)))
        pad.SetDrillSize(pcbnew.VECTOR2I(MM(1.0), MM(1.0)))
        pad.SetLayerSet(pcbnew.PAD.PTHMask())
        pad.SetPosition(V(x, y))
        fp.Add(pad)

    def line(layer, pts, width, closed=True):
        if closed:
            pts = pts + [pts[0]]
        for a, c in zip(pts, pts[1:]):
            s = pcbnew.PCB_SHAPE(fp, pcbnew.SHAPE_T_SEGMENT)
            s.SetStart(V(*a))
            s.SetEnd(V(*c))
            s.SetLayer(layer)
            s.SetWidth(MM(width))
            fp.Add(s)

    body = [(-8.9, -10.5), (8.9, -10.5), (8.9, 10.5), (-8.9, 10.5)]
    line(pcbnew.F_Fab, body, 0.1)
    line(pcbnew.F_SilkS, [(-8.9, -9.9), (-8.9, 9.9)], 0.12, closed=False)
    line(pcbnew.F_SilkS, [(8.9, -9.9), (8.9, 9.9)], 0.12, closed=False)
    line(pcbnew.F_SilkS, [(-4.5, -9.9), (-4.5, -6.5), (4.5, -6.5), (4.5, -9.9)], 0.12, closed=False)  # USB-C
    line(pcbnew.F_CrtYd, [(-9.15, -10.75), (9.15, -10.75), (9.15, 10.75), (-9.15, 10.75)], 0.05)
    for txt, y in (("USB", -8.5), ("ANT", 9.2)):
        t = pcbnew.PCB_TEXT(fp)
        t.SetText(txt)
        t.SetLayer(pcbnew.F_SilkS)
        t.SetPosition(V(0, y))
        t.SetTextSize(pcbnew.VECTOR2I(MM(1), MM(1)))
        t.SetTextThickness(MM(0.15))
        fp.Add(t)
    lib = os.path.join(PROJ, NAME + ".pretty")
    os.makedirs(lib, exist_ok=True)
    io = pcbnew.PCB_IO_KICAD_SEXPR()
    io.FootprintSave(lib, fp)


# ------------------------------------------------------------------ netlist
def read_netlist(path):
    t = open(path).read()
    comps = {}
    for blk in re.split(r"\(comp\s", t[t.index("(components") + 11:t.index("(libparts")])[1:]:
        ref = re.search(r'\(ref "([^"]+)"', blk).group(1)
        comps[ref] = dict(
            value=re.search(r'\(value "([^"]*)"', blk).group(1),
            footprint=re.search(r'\(footprint "([^"]*)"', blk).group(1),
            tstamp=re.search(r'\(tstamps? "([^"]+)"', blk).group(1),
            fields=dict(re.findall(r'\(name "(Manufacturer|MPN|Mouser|Note)"\)\s*"([^"]*)"', blk)),
        )
        desc = re.search(r'\(description "([^"]*)"', blk)  # the symbol's, ahead of the library's
        if desc and desc.group(1):
            comps[ref]["fields"]["Description"] = desc.group(1)
    nets = {}
    for blk in re.split(r"\(net\s+\(code", t[t.index("(nets"):])[1:]:
        name = re.search(r'\(name "([^"]*)"', blk).group(1)
        for ref, pin in re.findall(r'\(node\s*\(ref "([^"]+)"\)\s*\(pin "([^"]+)"', blk):
            nets[(ref, pin)] = name
    return comps, nets


# reference: (x, y, rotation) - x/y is the footprint origin
PLACE = {
    "U1": (XC, YC, 270),
    "J1": (16.0, 44.0, 180),
    "PS1": (11.2, 39.0, 0),
    "C3": (2.5, 36.5, 0),
    "C1": (5.0, 31.2, 0),
    "C2": (19.3, 29.2, 270),
    "D1": (19.3, 24.0, 270),
    "Q2": (5.5, 23.6, 270),
    "R4": (8.4, 23.2, 270),
    "D2": (3.0, 27.9, 0),
    "R1": (8.6, 28.7, 180),
    "R3": (11.77, 20.9, 180),
    "Q1": (12.2, 24.8, 90),
    "R2": (15.3, 21.9, 270),
    "D4": (15.3, 26.3, 90),
    "D3": (15.6, 30.2, 180),
}


# reference: (x, y, rotation) of the silkscreen designator, placed by hand so none sits on a pad
REFTEXT = {
    "U1": (11.0, 6.0, 0), "J1": (1.7, 44.6, 0), "PS1": (13.7, 35.5, 0), "C3": (3.75, 40.4, 0),
    "C1": (5.7, 33.0, 0), "C2": (20.95, 32.4, 90), "D1": (20.3, 20.5, 0),
    "Q2": (2.0, 24.8, 0), "R4": (9.4, 26.65, 0), "D2": (2.0, 29.5, 0), "R1": (8.4, 30.3, 0),
    "R3": (14.0, 19.9, 0), "Q1": (12.3, 28.25, 0), "R2": (16.9, 21.9, 90), "D4": (17.3, 25.5, 90),
    "D3": (15.3, 31.75, 0),
}


def main(netfile):
    make_module_footprint()
    comps, pinnets = read_netlist(netfile)
    board = pcbnew.BOARD()
    ds = board.GetDesignSettings()
    ds.SetCopperLayerCount(2)

    nets = {}
    for name in sorted(set(pinnets.values())):
        ni = pcbnew.NETINFO_ITEM(board, name)
        board.Add(ni)
        nets[name] = ni

    fps = {}
    for ref, c in sorted(comps.items()):
        if not c["footprint"]:  # in the BOM only: socket strips, cable parts
            continue
        lib, fpname = c["footprint"].split(":")
        libpath = os.path.join(PROJ, lib + ".pretty") if lib == NAME else STOCK + lib + ".pretty"
        fp = pcbnew.FootprintLoad(libpath, fpname)
        fp.SetFPID(pcbnew.LIB_ID(lib, fpname))
        fp.SetReference(ref)
        fp.SetValue(c["value"])
        fp.SetPath(pcbnew.KIID_PATH("/" + c["tstamp"]))
        for k, val in c["fields"].items():
            fp.SetField(k, val)
            fp.GetField(k).SetVisible(False)
        if ref == "PS1":  # its ground pin sits between two bottom-side tracks; a solid joint keeps it well tied
            for pad in fp.Pads():
                if pad.GetNumber() == "2":
                    pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
        x, y, rot = PLACE[ref]
        board.Add(fp)
        fp.SetPosition(V(x, y))
        fp.SetOrientationDegrees(rot)
        for pad in fp.Pads():
            n = pinnets.get((ref, pad.GetNumber()))
            if n:
                pad.SetNet(nets[n])
        fps[ref] = fp
        tx, ty, trot = REFTEXT[ref]
        r = fp.Reference()
        r.SetLayer(pcbnew.F_SilkS)
        r.SetVisible(True)
        r.SetKeepUpright(False)
        r.SetTextSize(pcbnew.VECTOR2I(MM(0.8), MM(0.8)))
        r.SetTextThickness(MM(0.12))
        r.SetTextAngleDegrees(trot)
        r.SetPosition(V(tx, ty))
        if ref == "U1":  # the module gets a name instead of its designator, see the silkscreen notes below
            r.SetVisible(False)

    def P(ref, num):
        for pad in fps[ref].Pads():
            if pad.GetNumber() == str(num):
                p = pad.GetPosition()
                return (pcbnew.ToMM(p.x), pcbnew.ToMM(p.y))
        raise KeyError((ref, num))

    def track(net, pts, width=0.3, layer=pcbnew.F_Cu):
        for a, c in zip(pts, pts[1:]):
            t = pcbnew.PCB_TRACK(board)
            t.SetStart(V(*a))
            t.SetEnd(V(*c))
            t.SetWidth(MM(width))
            t.SetLayer(layer)
            t.SetNet(nets[net])
            board.Add(t)

    def via(net, x, y):
        v = pcbnew.PCB_VIA(board)
        v.SetPosition(V(x, y))
        v.SetWidth(pcbnew.F_Cu, MM(0.8))
        v.SetDrill(MM(0.4))
        v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
        v.SetNet(nets[net])
        board.Add(v)
        return (x, y)

    B = pcbnew.B_Cu
    PW = 0.5  # power track width

    # --- supply: S21 pin 4 -> C3, C1, PS1 -> C2, D1 -> XIAO 5V
    VIN = "/VIN"
    track(VIN, [P("J1", 4), (8.5, 41.6)], PW)
    track(VIN, [(2.5, 41.6), (11.2, 41.6), P("PS1", 1)], PW)
    track(VIN, [(2.5, 41.6), P("C3", 1), (2.5, 31.2), P("C1", 1)], PW)
    REG = "/+5V_REG"
    track(REG, [P("PS1", 3), (16.28, 41.6), (20.9, 41.6), (20.9, 28.4), (20.14, 27.64), P("C2", 1)], PW)
    track(REG, [P("C2", 1), P("D1", 2)], PW)
    track("+5V", [P("D1", 1), (19.3, 20.4), (18.12, 19.22), P("U1", 14)], PW)
    track("GND", [P("C1", 2), (6.56, 33.6), (5.0, 35.16), P("C3", 2)], PW)

    # --- to aircon: XIAO D9 -> Q2 gate / R4, Q2 drain -> D2, R1 -> S21 pin 3
    TX = "/TX"
    track(TX, [P("U1", 10), (7.96, 20.6), (6.45, 20.6), P("Q2", 1)])
    track(TX, [(7.96, 20.6), (8.4, 21.04), P("R4", 1)])
    TO = "/S21_TO_AC"
    track(TO, [P("Q2", 3), (5.5, 27.9), P("D2", 2)])
    track(TO, [(5.5, 27.9), (6.3, 28.7), P("R1", 2)])
    v = via(TO, 7.0, 26.6)
    track(TO, [(5.5, 26.6), v])
    track(TO, [v, (7.0, 31.5), (9.6, 34.1), (9.6, 41.8), (11.0, 43.2), P("J1", 3)], layer=B)
    S5 = "/S21_5V"
    v = via(S5, 9.6, 30.3)
    track(S5, [P("R1", 1), v])
    track(S5, [v, (10.6, 29.3), (14.21, 29.3), (15.01, 30.1), (15.01, 41.6), (16.0, 42.6), P("J1", 1)], layer=B)

    # --- from aircon: S21 pin 2 -> D3, D4, Q1 gate; Q1 drain -> R3, XIAO D10
    FR = "/S21_FROM_AC"
    v = via(FR, 12.47, 30.8)
    track(FR, [P("J1", 2), (13.5, 42.6), (12.47, 41.57), v], layer=B)
    track(FR, [v, (11.25, 29.58), P("Q1", 1)])
    track(FR, [v, (13.07, 30.2), P("D3", 2)])
    track(FR, [P("D4", 1), (15.3, 28.9), (14.35, 29.6), P("D3", 2)])
    RX = "/RX"
    track(RX, [P("U1", 11), (10.5, 20.9), P("R3", 2)])
    track(RX, [P("R3", 2), (10.77, 22.57), (11.5, 23.3), P("Q1", 3)])
    track("+3V3", [P("U1", 12), (13.04, 20.9), P("R3", 1)])
    track("+3V3", [P("R3", 1), P("R2", 1)])
    track("Net-(D4-A)", [P("R2", 2), P("D4", 2)])

    # --- ground stitching next to the SMD ground pads
    for ref, pin, vx, vy in (("Q2", 2, 3.0, 22.1), ("R4", 2, 8.4, 25.7), ("D2", 1, 1.75, 26.3),
                             ("Q1", 2, 13.9, 27.6), ("D3", 1, 17.6, 31.3)):
        v = via("GND", vx, vy)
        track("GND", [P(ref, pin), v], 0.4)
    track("GND", [(17.6, 31.3), (18.76, 31.3), P("C2", 2)], 0.4)

    # --- outline
    r = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_RECT)
    r.SetStart(V(0, 0))
    r.SetEnd(V(W, H))
    r.SetLayer(pcbnew.Edge_Cuts)
    r.SetWidth(MM(0.1))
    board.Add(r)

    # --- no copper under the XIAO antenna (left end of the module)
    ko = pcbnew.ZONE(board)
    ko.SetIsRuleArea(True)
    ko.SetDoNotAllowZoneFills(True)
    ko.SetDoNotAllowTracks(False)
    ko.SetDoNotAllowVias(False)
    ko.SetDoNotAllowPads(False)
    ko.SetDoNotAllowFootprints(False)
    ko.SetLayerSet(pcbnew.LSET.AllCuMask())
    ko.SetZoneName("antenna keepout")
    o = ko.Outline()
    o.NewOutline()
    for x, y in ((-0.5, -0.5), (6.6, -0.5), (6.6, 19.6), (-0.5, 19.6)):
        o.Append(MM(x), MM(y))
    board.Add(ko)

    # --- ground pours, both sides
    for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
        z = pcbnew.ZONE(board)
        z.SetLayer(layer)
        z.SetNet(nets["GND"])
        z.SetZoneName("GND")
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
        z.SetMinThickness(MM(0.25))
        z.SetLocalClearance(MM(0.3))
        o = z.Outline()
        o.NewOutline()
        for x, y in ((0, 0), (W, 0), (W, H), (0, H)):
            o.Append(MM(x), MM(y))
        board.Add(z)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())

    # --- silkscreen notes
    def silk(txt, x, y, size=1.0, layer=pcbnew.F_SilkS, angle=0):
        t = pcbnew.PCB_TEXT(board)
        t.SetText(txt)
        t.SetLayer(layer)
        t.SetPosition(V(x, y))
        t.SetTextSize(pcbnew.VECTOR2I(MM(size), MM(size)))
        t.SetTextThickness(MM(size * 0.15))
        t.SetTextAngleDegrees(angle)
        if layer == pcbnew.B_SilkS:
            t.SetMirrored(True)
        board.Add(t)

    silk("ESP32-C6", XC, YC, 1.0)  # in place of U1, centred under the module
    silk("S21 for ESPHome", W / 2, YC, 1.0, pcbnew.B_SilkS)  # centred across the board, between the socket rows
    # J1 pin functions, under each pin; RX and TX are as seen from the board (RX = data from the aircon)
    for num, txt in (("1", "5V"), ("2", "RX"), ("3", "TX"), ("4", "12V"), ("5", "GND")):
        silk(txt, P("J1", num)[0], 47.6, 0.8, pcbnew.B_SilkS, angle=90)

    out = os.path.join(PROJ, NAME + ".kicad_pcb")
    pcbnew.SaveBoard(out, board)
    print("wrote", out)
    for ref in sorted(fps):
        print(ref, [(p.GetNumber(), round(P(ref, p.GetNumber())[0], 2), round(P(ref, p.GetNumber())[1], 2)) for p in fps[ref].Pads()][:14])


if __name__ == "__main__":
    main(sys.argv[1])
