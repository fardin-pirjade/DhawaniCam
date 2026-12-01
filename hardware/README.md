# Hardware

KiCad 7 project for the DhwaniCam board, generated from code so the netlist, schematic, PCB and BOM cannot drift apart.

<img src="../docs/img/06_pcb_back.png" width="420" alt="PCB back"> <img src="../docs/img/07_pcb_front.png" width="420" alt="PCB front">

## Files

| File | |
|---|---|
| `netlist.py` | **Source of truth:** every part, value, MPN, footprint and pin-to-net connection |
| `build_sch.py` | Generates `dhwanicam.kicad_sch` and verifies it against `netlist.py` via KiCad's own netlist export |
| `build_pcb.py` | Places parts with the KiCad API, exports for the autorouter, imports routes, pours planes, runs DRC |
| `dhwanicam.kicad_pro / .kicad_sch / .kicad_pcb` | The KiCad project |
| `mic_positions.json` | Optimised microphone coordinates (from `sim/optimise_geometry.py`) |
| `channel_map.json` | TDM slot → microphone reference and position, used by the host software |
| `bom.csv` | Bill of materials with INR estimates (estimates, not quotes) |
| `drc.rpt` | KiCad DRC report |
| `fab/dhwanicam-gerbers.zip` | Gerbers + drill for fabrication |
| `fab/dhwanicam-pos-back.csv` | Pick-and-place (all parts on the back) |
| `dhwanicam.dsn / .ses` | Autorouter input and output (Freerouting 1.9) |
| `renders/` | SVG plots of front and back |

## Board

- 4 layers, 1.0 mm, about 164 × 206 mm: a round array area plus a handle tab for the electronics.
- Stack-up: front ground pour (faces the sound, no parts) · GND plane · +3V3A microphone-supply plane · back (all parts and signals).
- 77 parts; 16 microphones whose acoustic holes sit exactly on the optimised coordinates.

## Verification

| Check | Result |
|---|---|
| Schematic vs netlist | 275 / 275 pins match |
| Routing | 100 % routed, 781 segments, 182 vias |
| DRC | 0 electrical or clearance violations. Remaining: 81 "footprint not in library table" notices from the headless run, 3 silkscreen warnings near the antenna edge |

## Before ordering

The board is **autorouted**. Do a manual review first; the checklist is in [`docs/DESIGN.md`](../docs/DESIGN.md#9-review-before-ordering-boards). Main items: widen power tracks, check PDM routing near the antenna, confirm the ADAU7118 footprint against its package drawing, and route USB D+/D− through the ESD array in flow-through order (connector → pin 1/3, pin 6/4 → ESP32).

## Regenerate

```bash
python3 netlist.py && python3 build_sch.py            # needs KiCad 7 Python (pcbnew) and kicad-cli
python3 build_pcb.py place                            # → dhwanicam.dsn
java -jar freerouting-1.9.0.jar -de dhwanicam.dsn -do dhwanicam.ses -mp 40
python3 build_pcb.py finish                           # → routed board + drc.rpt
```
