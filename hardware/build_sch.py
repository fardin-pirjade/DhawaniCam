"""Generate dhwanicam.kicad_sch from netlist.py and prove it matches by re-reading KiCad's own netlist export.

Style: every pin carries a net label (no long wires), parts grouped by function. Symbols come from the
KiCad 7 libraries; the ADAU7118 symbol is generated here because the library has none.
"""
import pathlib
import re
import subprocess
import sys
import uuid

import netlist as N

HERE = pathlib.Path(__file__).parent
SYM = pathlib.Path("/usr/share/kicad/symbols")
ROOT = str(uuid.uuid4())
_cache = {}


def U():
    return str(uuid.uuid4())


def block(text, start):
    depth = 0
    for i in range(start, len(text)):
        depth += text[i] == "("
        depth -= text[i] == ")"
        if depth == 0:
            return text[start:i + 1]


def lib_symbol(lib, name):
    """Return (flattened symbol s-expression renamed to lib:name, pin list)."""
    if lib not in _cache:
        _cache[lib] = (SYM / f"{lib}.kicad_sym").read_text()
    t = _cache[lib]
    blk = block(t, t.index(f'(symbol "{name}"'))
    m = re.search(r'\(extends "([^"]+)"\)', blk)
    if m:                                            # derived symbol: use the parent's graphics and pins
        parent = m.group(1)
        blk = block(t, t.index(f'(symbol "{parent}"')).replace(f'(symbol "{parent}_', f'(symbol "{name}_')
        blk = blk.replace(f'(symbol "{parent}"', f'(symbol "{name}"', 1)
    blk = blk.replace(f'(symbol "{name}"', f'(symbol "{lib}:{name}"', 1)
    return blk, pins_of(blk)


def pins_of(blk):
    return [(float(x), float(y), int(a), num) for x, y, a, num in re.findall(
        r'\(pin\s+\w+\s+\w+\s*\(at\s+([-\d.]+)\s+([-\d.]+)\s+(\d+)\)\s*\(length\s+[-\d.]+\).*?\(number\s+"([^"]+)"', blk, re.S)]


def adau_symbol():
    left = [1, 2, 3, 4, 5, 6, 12, 13]
    right = [16, 14, 11, 10, 9, 8, 7, 15, 17]
    f = '(effects (font (size 1.27 1.27)))'
    s = ['(symbol "DhwaniCam:ADAU7118" (in_bom yes) (on_board yes)',
         f'(property "Reference" "U" (at -12.7 13.97 0) {f})', f'(property "Value" "ADAU7118" (at 5.08 13.97 0) {f})',
         '(property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))',
         '(property "Datasheet" "https://www.analog.com/media/en/technical-documentation/data-sheets/ADAU7118.pdf" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))',
         '(symbol "ADAU7118_0_1" (rectangle (start -12.7 12.7) (end 12.7 -12.7) (stroke (width 0.254) (type default)) (fill (type background))))',
         '(symbol "ADAU7118_1_1"']
    for side, x, ang in ((left, -15.24, 0), (right, 15.24, 180)):
        for k, num in enumerate(side):
            typ = "power_in" if num in (14, 15, 16, 17) else "bidirectional"
            s.append(f'(pin {typ} line (at {x} {10.16 - 2.54 * k:.2f} {ang}) (length 2.54) (name "{N.PIN_NAMES_U6[num]}" {f}) (number "{num}" {f}))')
    s.append("))")
    blk = "\n".join(s)
    return blk, pins_of(blk)


LABEL_ANGLE = {0: 180, 180: 0, 90: 270, 270: 90}     # pin direction -> label pointing away from the body
JUST = {0: "left", 180: "right", 90: "left", 270: "right"}


def build():
    libs, body = {}, []
    for ref, p in N.PARTS.items():
        key = "DhwaniCam:ADAU7118" if p["sym"] is None else f'{p["sym"][0]}:{p["sym"][1]}'
        if key not in libs:
            libs[key] = adau_symbol() if p["sym"] is None else lib_symbol(*p["sym"])

    def put(ref, x, y):
        p = N.PARTS[ref]
        key = "DhwaniCam:ADAU7118" if p["sym"] is None else f'{p["sym"][0]}:{p["sym"][1]}'
        pins = libs[key][1]
        top = max(py for _, py, _, _ in pins) + 5.08
        out = [f'(symbol (lib_id "{key}") (at {x:.2f} {y:.2f} 0) (unit 1) (in_bom yes) (on_board yes) (dnp no) (uuid {U()})',
               f'(property "Reference" "{ref}" (at {x - 2.54:.2f} {y - top:.2f} 0) (effects (font (size 1.27 1.27)) (justify right)))',
               f'(property "Value" "{p["value"]}" (at {x + 2.54:.2f} {y - top:.2f} 0) (effects (font (size 1.27 1.27)) (justify left)))',
               f'(property "Footprint" "{p["fp"][0]}:{p["fp"][1]}" (at {x:.2f} {y:.2f} 0) (effects (font (size 1.27 1.27)) hide))',
               f'(property "MPN" "{p["mpn"]}" (at {x:.2f} {y:.2f} 0) (effects (font (size 1.27 1.27)) hide))']
        out += [f'(pin "{num}" (uuid {U()}))' for num in sorted({n for *_, n in pins})]
        out.append(f'(instances (project "dhwanicam" (path "/{ROOT}" (reference "{ref}") (unit 1)))))')
        body.append("\n".join(out))
        seen = set()
        for px, py, ang, num in pins:
            sx, sy = round(x + px, 2), round(y - py, 2)
            net = p["pins"].get(num)
            if net is None:
                if (sx, sy) not in seen:
                    body.append(f'(no_connect (at {sx} {sy}) (uuid {U()}))')
            elif (sx, sy, net) not in seen:
                body.append(f'(label "{net}" (at {sx} {sy} {LABEL_ANGLE[ang]}) (fields_autoplaced) '
                            f'(effects (font (size 1.27 1.27)) (justify {JUST[LABEL_ANGLE[ang]]} bottom)) (uuid {U()}))')
                seen.add((sx, sy, net))
            seen.add((sx, sy))

    def note(s, x, y, size=3.0):
        body.append(f'(text "{s}" (at {x} {y} 0) (effects (font (size {size} {size}) (thickness {size / 6:.2f}) bold) (justify left bottom)) (uuid {U()}))')

    g = lambda v: round(v / 2.54) * 2.54               # keep everything on the 100-mil grid
    note("MICROPHONE ARRAY: 16 x SPH0641LU4H-1, two per PDM data line (SELECT high = even TDM slot). Bypass caps are C0G: Class-2 ceramics are microphonic.", 25, 30)
    for s in range(16):
        x, y = g(50 + (s % 8) * 96), g(60 + (s // 8) * 62)
        put(f"MK{s + 1}", x, y); put(f"C{101 + s}", g(x + 40), y)
    note("PDM TO TDM-16: 2 x ADAU7118. U6 = I2C 0x14, slots 0-7. U7 = I2C 0x17, slots 8-15. Shared SDATA through 100R.", 25, 185)
    for k, (u, c1, c2, r1, r2, r3) in enumerate((("U6", "C12", "C13", "R8", "R13", "R14"), ("U7", "C14", "C15", "R9", "R15", "R16"))):
        x = g(80 + k * 390)
        put(u, x, g(225))
        for j, r in enumerate((c1, c2, r1, r2, r3)):
            put(r, g(x + 70 + j * 48), g(225))
    note("CONTROLLER: ESP32-S3 is TDM master. 160 MHz / 5 / 4 = 8 MHz BCLK = 256 fs, fs = 31.25 kHz, PDM clock 2.0 MHz.", 25, 285)
    put("U1", g(90), g(360))
    for j, r in enumerate(("C4", "C5", "R1", "C6", "R6", "R7", "R4", "R5", "R10")):
        put(r, g(190 + j * 48), g(325))
    for j, r in enumerate(("SW1", "SW2", "D1", "R12", "D2", "R11", "J2", "J3")):
        put(r, g(190 + j * 58), g(395))
    note("USB-C AND POWER: 5 V in. U3 feeds the ESP32 (Wi-Fi bursts). U4 is a separate low-noise rail for the mics. U5 = 1.8 V converter core.", 25, 455)
    put("J1", g(70), g(510))
    for j, r in enumerate(("R2", "R3", "U2", "C1", "U3", "C2", "C3")):
        put(r, g(150 + j * 52), g(505))
    for j, r in enumerate(("U4", "C7", "C8", "C9", "U5", "C10", "C11")):
        put(r, g(530 + j * 42), g(505))
    head = (f'(kicad_sch (version 20230121) (generator dhwanicam_build_sch)\n(uuid {ROOT})\n(paper "A1")\n'
            '(title_block (title "DhwaniCam: 16-microphone acoustic camera") (rev "0.1") (company "Fardin Pirjade")\n'
            '(comment 1 "Generated from hardware/netlist.py. Design complete, not yet fabricated."))\n')
    sch = head + "(lib_symbols\n" + "\n".join(b for b, _ in libs.values()) + "\n)\n" + "\n".join(body) + \
        '\n(sheet_instances (path "/" (page "1")))\n)\n'
    (HERE / "dhwanicam.kicad_sch").write_text(sch)


def verify():
    subprocess.run(["kicad-cli", "sch", "export", "netlist", "-o", "/tmp/dh.net", str(HERE / "dhwanicam.kicad_sch")], check=True, capture_output=True)
    t = pathlib.Path("/tmp/dh.net").read_text()
    got = {}
    for nb in re.finditer(r'\(net \(code "?\d+"?\) \(name "([^"]+)"\)', t):
        blk = block(t, nb.start())
        for ref, pin in re.findall(r'\(node \(ref "([^"]+)"\) \(pin "([^"]+)"\)', blk):
            got[(ref, pin)] = nb.group(1).lstrip("/")
    want = {(ref, pad): net for ref, p in N.PARTS.items() for pad, net in p["pins"].items()}
    bad = [(k, want[k], got.get(k)) for k in want if got.get(k) != want[k]]
    extra = [(k, v) for k, v in got.items() if k not in want and not v.startswith("unconnected-")]
    print(f"schematic check: {len(want)} pins expected, {len(bad)} mismatches, {len(extra)} unexpected connections")
    for b in (bad + extra)[:12]:
        print("  ", b)
    return not bad and not extra


if __name__ == "__main__":
    build()
    sys.exit(0 if verify() else 1)
