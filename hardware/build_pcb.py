"""Generate the DhwaniCam PCB with the KiCad Python API, autoroute it and run DRC.

    python3 build_pcb.py place    -> dhwanicam.kicad_pcb (placed, planes, unrouted) + dhwanicam.dsn
    (freerouting: dhwanicam.dsn -> dhwanicam.ses)
    python3 build_pcb.py finish   -> imports the routes, pours ground, fills zones, writes drc.rpt
"""
import math
import pathlib
import sys

import pcbnew
from pcbnew import FromMM, ToMM, VECTOR2I

import netlist as N

HERE = pathlib.Path(__file__).parent
LIB = "/usr/share/kicad/footprints/"
OX, OY = 130.0, 110.0                # array centre on the KiCad page
R_BOARD, TAB_W, TAB_Y, R_CAM = 82.0, 32.0, 124.0, 8.0
PCB = str(HERE / "dhwanicam.kicad_pcb")


def P(x, y):
    return VECTOR2I(FromMM(OX + x), FromMM(OY + y))


def xy(v):
    return ToMM(v.x) - OX, ToMM(v.y) - OY


def place():
    b = pcbnew.BOARD()
    b.SetCopperLayerCount(4)
    ds = b.GetDesignSettings()
    ds.SetBoardThickness(FromMM(1.0))
    ds.m_TrackMinWidth = FromMM(0.15); ds.m_MinClearance = FromMM(0.15)
    ds.m_ViasMinSize = FromMM(0.5); ds.m_MinThroughDrill = FromMM(0.2); ds.m_CopperEdgeClearance = FromMM(0.3)
    ds.m_MinResolvedSpokes = 1
    nc = ds.m_NetSettings.m_DefaultNetClass
    nc.SetTrackWidth(FromMM(0.2)); nc.SetClearance(FromMM(0.15)); nc.SetViaDiameter(FromMM(0.6)); nc.SetViaDrill(FromMM(0.3))
    nets = {}
    for name in N.nets():
        ni = pcbnew.NETINFO_ITEM(b, name)
        b.Add(ni); nets[name] = ni

    taken = []                                         # (x, y, r) keep-out discs for the greedy placer

    def inside(x, y, r):
        if math.hypot(x, y) < R_CAM + 2.5 + r:
            return False
        in_circle = math.hypot(x, y) < R_BOARD - 1.5 - r
        in_tab = abs(x) < TAB_W - 1.5 - r and 70 < y < TAB_Y - 8.5 - r
        return in_circle or in_tab

    def free(x, y, r):
        for k in range(4000):                          # spiral outwards from the wanted position
            a, d = k * 0.5, 0.06 * k
            cx, cy = x + d * math.cos(a), y + d * math.sin(a)
            if inside(cx, cy, r) and all(math.hypot(cx - tx, cy - ty) > r + tr for tx, ty, tr in taken):
                return cx, cy
        raise RuntimeError("no room")

    def add(ref, x=None, y=None, rot=0, back=True, want=None, fixed_r=None):
        p = N.PARTS[ref]
        fp = pcbnew.FootprintLoad(LIB + p["fp"][0] + ".pretty", p["fp"][1])
        fp.SetReference(ref); fp.SetValue(p["value"])
        fp.SetFPID(pcbnew.LIB_ID(p["fp"][0], p["fp"][1]))
        b.Add(fp)
        pads = [pd for pd in fp.Pads()]
        ext = max(math.hypot(ToMM(pd.GetPosition().x) + ToMM(pd.GetSizeX()) / 2 * (1 if pd.GetPosition().x >= 0 else -1),
                             ToMM(pd.GetPosition().y) + ToMM(pd.GetSizeY()) / 2 * (1 if pd.GetPosition().y >= 0 else -1)) for pd in pads)
        r = fixed_r or ext + 0.45
        if want is not None:
            x, y = free(want[0], want[1], r)
        fp.SetPosition(P(x, y))
        if back:
            fp.Flip(P(x, y), False)
        fp.SetOrientationDegrees(rot)
        for pd in fp.Pads():
            n = p["pins"].get(pd.GetNumber())
            if n:
                pd.SetNet(nets[n])
        fp.Reference().SetVisible(not ref.startswith(("C1", "MK")) or ref in ("C1", "C10", "C11", "C12", "C13", "C14", "C15"))
        fp.Value().SetVisible(False)
        taken.append((x, y, r))
        return fp

    def pad(fp, num):
        return next(xy(pd.GetPosition()) for pd in fp.Pads() if pd.GetNumber() == str(num))

    # ---- microphones: the acoustic port (the NPTH in the footprint) sits exactly on the design coordinate
    mk = {}
    for s in range(16):
        mx, my = N.SLOT_XY[s][0] * 1e3, -N.SLOT_XY[s][1] * 1e3
        fp = add(f"MK{s + 1}", mx, my, fixed_r=3.5)
        port = next(pd for pd in fp.Pads() if pd.GetNumber() == "" and pd.GetDrillSize().x > 0)
        px, py = xy(port.GetPosition())
        fp.SetPosition(P(2 * mx - px, 2 * my - py))
        taken[-1] = (2 * mx - px, 2 * my - py, 3.5)
        px, py = xy(port.GetPosition())
        assert abs(px - mx) < 1e-3 and abs(py - my) < 1e-3
        mk[s] = fp
        # ground-ring pad -> its own via straight into the GND plane (short return path, no reliance on the pour)
        gx, gy = pad(fp, 3)
        d = math.hypot(gx - px, gy - py)
        vx, vy = gx + (gx - px) / d * 1.35, gy + (gy - py) / d * 1.35
        v = pcbnew.PCB_VIA(b); v.SetPosition(P(vx, vy)); v.SetWidth(FromMM(0.6)); v.SetDrill(FromMM(0.3))
        v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu); v.SetNet(nets["GND"]); b.Add(v)
        t = pcbnew.PCB_TRACK(b); t.SetStart(P(gx, gy)); t.SetEnd(P(vx, vy)); t.SetWidth(FromMM(0.3)); t.SetLayer(pcbnew.B_Cu)
        t.SetNet(nets["GND"]); b.Add(t)
    # ---- mounting holes: best of the 4-fold symmetric positions, clear of every mic
    best = max(range(20, 70), key=lambda a: min(math.hypot(76.5 * math.cos(math.radians(a + 90 * k)) - t[0],
                                                           76.5 * math.sin(math.radians(a + 90 * k)) - t[1]) for k in range(4) for t in taken))
    for k in range(4):
        hx, hy = 76.5 * math.cos(math.radians(best + 90 * k)), 76.5 * math.sin(math.radians(best + 90 * k))
        h = pcbnew.FootprintLoad(LIB + "MountingHole.pretty", "MountingHole_3.2mm_M3")
        h.SetReference(f"H{k + 1}"); h.Reference().SetVisible(False); h.Value().SetVisible(False)
        b.Add(h); h.SetPosition(P(hx, hy)); taken.append((hx, hy, 3.6))
    # ---- mic bypass caps hug the VDD pad
    for s in range(16):
        vx, vy = pad(mk[s], 5)
        cx, cy = xy(mk[s].GetPosition())
        d = math.hypot(vx - cx, vy - cy)
        add(f"C{101 + s}", want=(cx + (vx - cx) / d * 4.6, cy + (vy - cy) / d * 4.6))
    # ---- ESP32 module: antenna end flush with the bottom edge of the tab, copper-free strip under it
    u1 = add("U1", 10.0, TAB_Y - 12.4, rot=0, fixed_r=0.1)
    if pad(u1, 1)[1] < pad(u1, 20)[1]:
        u1.SetOrientationDegrees(180)
    assert pad(u1, 1)[1] > pad(u1, 20)[1], "antenna must point at the board edge"
    taken[-1] = (10.0, TAB_Y - 12.4 - 4, 13.5)
    # ---- USB-C on the left edge of the tab, mouth outwards
    j1 = add("J1", -TAB_W + 4.1, 90.0, fixed_r=6.5)
    for rot in (0, 90, 180, 270):
        j1.SetOrientationDegrees(rot)
        sx = sum(xy(pd.GetPosition())[0] for pd in j1.Pads() if pd.GetNumber() == "S1") / 4
        if sx - pad(j1, "A6")[0] < -1.0:
            break
    # ---- everything else: greedy placement next to what it serves
    add("U2", want=(-20, 90)); add("R2", want=(-22, 82.5)); add("R3", want=(-22, 97.5)); add("C1", want=(-16, 84))
    add("U3", want=(-12, 103), fixed_r=5.2); add("C2", want=(-20, 104)); add("C3", want=(-5, 108))
    add("U4", want=(-8, 90)); add("C7", want=(-12, 93)); add("C8", want=(-4, 87)); add("C9", want=(-3, 92))
    add("U5", want=(4, 84)); add("C10", want=(0, 82)); add("C11", want=(8, 82))
    e2, e3, e4, e5 = pad(u1, 2), pad(u1, 3), pad(u1, 4), pad(u1, 5)
    out = -1 if e2[0] < 10 else 1                      # which side of the module pins 1-14 ended up on
    add("C5", want=(e2[0] + 2.6 * out, e2[1])); add("C4", want=(e2[0] + 5.5 * out, e2[1] + 1))
    add("R1", want=(e3[0] + 2.6 * out, e3[1] - 2)); add("C6", want=(e3[0] + 5.5 * out, e3[1] - 3))
    add("R6", want=(e4[0] + 2.6 * out, e4[1] - 4)); add("R7", want=(e5[0] + 2.6 * out, e5[1] - 6))
    add("R4", want=(14, 86)); add("R5", want=(14, 83)); add("R10", want=(18, 86))
    add("SW1", want=(27, 84), fixed_r=3.2); add("SW2", want=(27, 92), fixed_r=3.2)
    add("D1", want=(21, 79)); add("R12", want=(25, 78)); add("D2", want=(-3, 78)); add("R11", want=(-8, 78))
    add("J2", -27.5, 102.0, back=False, fixed_r=0.1); taken[-1] = (-27.5, 105.8, 5.4)
    add("J3", 27.5, 98.5, back=False, fixed_r=0.1); taken[-1] = (27.5, 104.8, 7.2)
    for g, (u, cc) in enumerate((("U6", (12, 14)), ("U7", (14, 16)))):
        gx = sum(N.SLOT_XY[s][0] for s in range(8 * g, 8 * g + 8)) / 8 * 1e3
        gy = -sum(N.SLOT_XY[s][1] for s in range(8 * g, 8 * g + 8)) / 8 * 1e3
        fp = add(u, want=(gx, gy), fixed_r=3.8)
        ux, uy = xy(fp.GetPosition())
        k1, k4 = pad(fp, 1), pad(fp, 4)                 # PDM clock pins: put each series resistor straight out from its pin
        sx = 1 if k1[0] > ux else -1
        add(f"C{12 + 2 * g}", want=(ux, uy - 4)); add(f"C{13 + 2 * g}", want=(ux, uy + 4))
        add(f"R{8 + g}", want=(ux - 5.2 * sx, uy)); add(f"R{13 + 2 * g}", want=(k1[0] + 3.6 * sx, k1[1] + (k1[1] - k4[1]) * 0.9)); add(f"R{14 + 2 * g}", want=(k4[0] + 3.6 * sx, k4[1] + (k4[1] - k1[1]) * 0.9))

    # ---- outline: disc for the array + tab for the electronics, camera hole in the middle
    def seg(x1, y1, x2, y2, layer=pcbnew.Edge_Cuts, w=0.1):
        s = pcbnew.PCB_SHAPE(b); s.SetShape(pcbnew.SHAPE_T_SEGMENT); s.SetStart(P(x1, y1)); s.SetEnd(P(x2, y2))
        s.SetLayer(layer); s.SetWidth(FromMM(w)); b.Add(s)

    yj = math.sqrt(R_BOARD ** 2 - TAB_W ** 2)
    arc = pcbnew.PCB_SHAPE(b); arc.SetShape(pcbnew.SHAPE_T_ARC)
    arc.SetArcGeometry(P(TAB_W, yj), P(0, -R_BOARD), P(-TAB_W, yj)); arc.SetLayer(pcbnew.Edge_Cuts); arc.SetWidth(FromMM(0.1)); b.Add(arc)
    seg(-TAB_W, yj, -TAB_W, TAB_Y); seg(-TAB_W, TAB_Y, TAB_W, TAB_Y); seg(TAB_W, TAB_Y, TAB_W, yj)
    cam = pcbnew.PCB_SHAPE(b); cam.SetShape(pcbnew.SHAPE_T_CIRCLE); cam.SetCenter(P(0, 0)); cam.SetEnd(P(R_CAM, 0))
    cam.SetLayer(pcbnew.Edge_Cuts); cam.SetWidth(FromMM(0.1)); b.Add(cam)

    # ---- planes and the antenna keep-out
    def zone(layer, net, pts, name=""):
        z = pcbnew.ZONE(b); z.SetLayer(layer)
        if net:
            z.SetNetCode(nets[net].GetNetCode())
        o = z.Outline(); o.NewOutline()
        for px, py in pts:
            o.Append(P(px, py).x, P(px, py).y)
        z.SetZoneName(name); z.SetLocalClearance(FromMM(0.2)); z.SetMinThickness(FromMM(0.2))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
        b.Add(z); return z

    big = [(-R_BOARD - 2, -R_BOARD - 2), (R_BOARD + 2, -R_BOARD - 2), (R_BOARD + 2, TAB_Y + 2), (-R_BOARD - 2, TAB_Y + 2)]
    zone(pcbnew.In1_Cu, "GND", big, "GND plane")
    zone(pcbnew.In2_Cu, "+3V3A", big, "mic rail plane")
    ko = zone(pcbnew.F_Cu, None, [(-TAB_W - 1, TAB_Y - 6.8), (TAB_W + 1, TAB_Y - 6.8), (TAB_W + 1, TAB_Y + 1), (-TAB_W - 1, TAB_Y + 1)], "antenna keep-out")
    ko.SetIsRuleArea(True); ko.SetLayerSet(pcbnew.LSET.AllCuMask(4))
    ko.SetDoNotAllowCopperPour(True); ko.SetDoNotAllowTracks(True); ko.SetDoNotAllowVias(True)
    ko.SetDoNotAllowPads(False); ko.SetDoNotAllowFootprints(False)

    ring = [((R_CAM + 0.9) * math.cos(a * math.pi / 16), (R_CAM + 0.9) * math.sin(a * math.pi / 16)) for a in range(32)]
    kc = zone(pcbnew.F_Cu, None, ring, "camera hole keep-out")
    kc.SetIsRuleArea(True); kc.SetLayerSet(pcbnew.LSET.AllCuMask(4)); kc.SetDoNotAllowCopperPour(False)
    kc.SetDoNotAllowTracks(True); kc.SetDoNotAllowVias(True); kc.SetDoNotAllowPads(False); kc.SetDoNotAllowFootprints(False)

    # ---- silkscreen on the front (the side that faces the sound)
    def text(s, x, y, size=1.5, layer=pcbnew.F_SilkS):
        t = pcbnew.PCB_TEXT(b); t.SetText(s); t.SetPosition(P(x, y)); t.SetLayer(layer)
        t.SetTextSize(VECTOR2I(FromMM(size), FromMM(size))); t.SetTextThickness(FromMM(size * 0.15)); b.Add(t)

    text("DhwaniCam", 0, 88, 3.2); text("16-mic acoustic camera  rev 0.1", 0, 93.5, 1.4)
    text("Design: Fardin Pirjade  VU27FP", 0, 97, 1.2); text("FRONT: this side faces the sound", 0, 101, 1.0)
    for s in range(16):
        text(str(s), N.SLOT_XY[s][0] * 1e3, -N.SLOT_XY[s][1] * 1e3 + 2.6, 1.2)
        c = pcbnew.PCB_SHAPE(b); c.SetShape(pcbnew.SHAPE_T_CIRCLE); c.SetCenter(P(N.SLOT_XY[s][0] * 1e3, -N.SLOT_XY[s][1] * 1e3))
        c.SetEnd(P(N.SLOT_XY[s][0] * 1e3 + 1.4, -N.SLOT_XY[s][1] * 1e3)); c.SetLayer(pcbnew.F_SilkS); c.SetWidth(FromMM(0.15)); b.Add(c)
    b.Save(PCB)
    pcbnew.ExportSpecctraDSN(b, str(HERE / "dhwanicam.dsn"))
    dsn = (HERE / "dhwanicam.dsn").read_text()          # planes stay planes: signals may only use the outer layers
    assert dsn.count("(circuit") >= 1
    dsn = dsn.replace("(circuit", "(circuit\n        (use_layer F.Cu B.Cu)")
    import re                                           # plane nets get their own class, free to drop vias into the planes
    head, cls = dsn[:dsn.index("(class kicad_default")], dsn[dsn.index("(class kicad_default"):]
    cls, n = re.subn(r'(?<=[\s"])(GND|"\+3V3A"|\+3V3A)(?=[\s"])', "", cls, count=2)
    assert n == 2, n
    cls = cls.replace("(class kicad_default", '(class planes GND "+3V3A"\n      (circuit\n        (use_via Via[0-3]_600:300_um)\n      )\n'
                      '      (rule\n        (width 300)\n        (clearance 150.1)\n      )\n    )\n    (class kicad_default', 1)
    dsn = head + cls
    (HERE / "dhwanicam.dsn").write_text(dsn)
    print("placed", len(b.GetFootprints()), "footprints; mounting-hole angle", best)


def import_ses(b, text):
    """Read the autorouter's Specctra session: wires and vias per net. Units are 0.1 um, y points up."""
    import re
    tok = re.findall(r'"[^"]*"|[()]|[^\s()]+', text[text.index("(network_out"):])
    q = lambda v: round(v / 20000)                      # 20 um buckets
    have = {(q(t.GetStart().x), q(t.GetStart().y), q(t.GetEnd().x), q(t.GetEnd().y)) for t in b.GetTracks()}
    i, net, n_w, n_v = 0, None, 0, 0   # 'have': pre-placed mic ground vias/stubs, which the session file repeats
    while i < len(tok):
        if tok[i] == "net" and tok[i - 1] == "(":
            net = b.FindNet(tok[i + 1].strip('"')); i += 2
        elif tok[i] == "path":
            layer, width = b.GetLayerID(tok[i + 1]), int(tok[i + 2]) * 100
            i += 3; pts = []
            while tok[i] != ")":
                pts.append(VECTOR2I(int(tok[i]) * 100, -int(tok[i + 1]) * 100)); i += 2
            for a, c in zip(pts, pts[1:]):
                if (q(a.x), q(a.y), q(c.x), q(c.y)) in have or (q(c.x), q(c.y), q(a.x), q(a.y)) in have:
                    continue
                t = pcbnew.PCB_TRACK(b); t.SetStart(a); t.SetEnd(c); t.SetWidth(width); t.SetLayer(layer); t.SetNet(net); b.Add(t); n_w += 1
        elif tok[i] == "via" and tok[i - 1] == "(":
            vp = VECTOR2I(int(tok[i + 2]) * 100, -int(tok[i + 3]) * 100)
            if (q(vp.x), q(vp.y), q(vp.x), q(vp.y)) in have:
                i += 4; continue
            v = pcbnew.PCB_VIA(b); v.SetPosition(vp)
            v.SetWidth(FromMM(0.6)); v.SetDrill(FromMM(0.3)); v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu); v.SetNet(net); b.Add(v); n_v += 1; i += 4
        else:
            i += 1
    print("imported", n_w, "segments,", n_v, "vias")


def finish():
    b = pcbnew.LoadBoard(PCB)
    import_ses(b, (HERE / "dhwanicam.ses").read_text())
    gnd = b.FindNet("GND").GetNetCode()
    for layer in (pcbnew.F_Cu, pcbnew.B_Cu):           # ground pours on both outer layers
        z = pcbnew.ZONE(b); z.SetLayer(layer); z.SetNetCode(gnd)
        o = z.Outline(); o.NewOutline()
        for px, py in [(-R_BOARD - 2, -R_BOARD - 2), (R_BOARD + 2, -R_BOARD - 2), (R_BOARD + 2, TAB_Y + 2), (-R_BOARD - 2, TAB_Y + 2)]:
            o.Append(P(px, py).x, P(px, py).y)
        z.SetLocalClearance(FromMM(0.25)); z.SetMinThickness(FromMM(0.2)); z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS); b.Add(z)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.BuildConnectivity()
    b.Save(PCB)
    pcbnew.WriteDRCReport(b, str(HERE / "drc.rpt"), pcbnew.EDA_UNITS_MILLIMETRES, True)
    tr = [t for t in b.GetTracks()]
    vias = sum(1 for t in tr if t.Type() == pcbnew.PCB_VIA_T)
    length = sum(t.GetLength() for t in tr if t.Type() != pcbnew.PCB_VIA_T)
    print("segments on plane layers:", sum(1 for t in tr if t.Type() != pcbnew.PCB_VIA_T and t.GetLayer() in (pcbnew.In1_Cu, pcbnew.In2_Cu)))
    print(f"tracks {len(tr) - vias}, vias {vias}, routed length {ToMM(length):.0f} mm, unconnected {b.GetConnectivity().GetUnconnectedCount(False)}")


if __name__ == "__main__":
    {"place": place, "finish": finish}[sys.argv[1]]()
