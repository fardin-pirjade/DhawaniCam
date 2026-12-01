"""DhwaniCam netlist-as-code: the single source of truth for schematic, PCB, BOM and channel map.

Every part: value, MPN, footprint, schematic symbol and {pad number: net}.
Datasheet facts used here are listed with their source in docs/DESIGN.md.
"""
import json
import pathlib

import numpy as np

HERE = pathlib.Path(__file__).parent
MICS = np.array(json.loads((HERE / "mic_positions.json").read_text())["mics"])  # metres, front view, y up

PARTS = {}


def part(ref, value, mpn, fp, sym, pins, desc=""):
    PARTS[ref] = dict(value=value, mpn=mpn, fp=fp, sym=sym, pins={str(k): v for k, v in pins.items()}, desc=desc)


R0603, C0603, C0805 = ("Resistor_SMD", "R_0603_1608Metric"), ("Capacitor_SMD", "C_0603_1608Metric"), ("Capacitor_SMD", "C_0805_2012Metric")


def R(ref, val, a, b, desc=""):
    part(ref, val, f"0603 1% {val}", R0603, ("Device", "R"), {1: a, 2: b}, desc)


def Cap(ref, val, a, b="GND", fp=C0603, mpn=None, desc=""):
    part(ref, val, mpn or f"{val} X7R", fp, ("Device", "C"), {1: a, 2: b}, desc)


# ------------------------------------------------------------------ microphone grouping
# Left 8 mics -> U6, right 8 -> U7. Inside a group, nearest neighbours share one PDM data line.
def _groups():
    order = np.argsort(MICS[:, 0])
    out = {}
    for g, idx in enumerate((order[:8], order[8:])):
        left, pairs = list(idx), []
        while left:
            best = min(((np.linalg.norm(MICS[a] - MICS[b]), a, b) for i, a in enumerate(left) for b in left[i + 1:]))
            pairs.append((best[1], best[2]))
            left.remove(best[1]); left.remove(best[2])
        pairs.sort(key=lambda p: -(MICS[p[0]][1] + MICS[p[1]][1]))      # top pairs -> DAT0/1 (CLK0)
        for dat, (a, b) in enumerate(pairs):
            out[8 * g + 2 * dat] = int(a)        # SELECT = VDD: latched on falling edge -> even channel
            out[8 * g + 2 * dat + 1] = int(b)    # SELECT = GND: latched on rising edge  -> odd channel
    return out


SLOT_TO_MIC = _groups()                                           # TDM slot -> index into mic_positions.json
SLOT_XY = [MICS[SLOT_TO_MIC[s]].tolist() for s in range(16)]      # metres, slot order (what the host uses)

for slot in range(16):
    g, ch = divmod(slot, 8)
    u = "AB"[g]
    dat, odd = divmod(ch, 2)
    part(f"MK{slot + 1}", "SPH0641LU4H-1", "SPH0641LU4H-1", ("Sensor_Audio", "Knowles_LGA-5_3.5x2.65mm"),
         ("Sensor_Audio", "SPH0641LU4H-1"),
         {1: f"{u}_DAT{dat}", 2: "GND" if odd else "+3V3A", 3: "GND", 4: f"{u}_CLK{dat // 2}_R", 5: "+3V3A"},
         f"PDM MEMS mic, TDM slot {slot}")
    Cap(f"C{101 + slot}", "100n C0G", "+3V3A", mpn="C1608C0G1E104J080AC (C0G: non-microphonic)",
        desc="Mic bypass. Datasheet: do not use Class-2 dielectric")

for g, (ref, u, addr) in enumerate((("U6", "A", "GND"), ("U7", "B", "+3V3A"))):
    part(ref, "ADAU7118", "ADAU7118ACPZRL", ("Package_CSP", "LFCSP-16-1EP_3x3mm_P0.5mm_EP1.6x1.6mm"), None,
         {1: f"{u}_CLK0", 2: f"{u}_DAT0", 3: f"{u}_DAT1", 4: f"{u}_CLK1", 5: f"{u}_DAT2", 6: f"{u}_DAT3",
          7: "I2C_SCL", 8: "I2C_SDA", 9: "TDM_FSYNC_R", 10: "TDM_BCLK_R", 11: f"SDATA_{u}", 12: addr,
          13: "PDM_EN", 14: "+1V8", 15: "GND", 16: "+3V3A", 17: "GND"},
         f"8-ch PDM to TDM, I2C 0x{0x14 if g == 0 else 0x17:02X}, slots {8 * g}-{8 * g + 7}")
    Cap(f"C{12 + 2 * g}", "100n", "+3V3A", desc=f"{ref} IOVDD")
    Cap(f"C{13 + 2 * g}", "100n", "+1V8", desc=f"{ref} DVDD")
    R(f"R{8 + g}", "100R", f"SDATA_{u}", "TDM_SDATA", "Limits contention current if both drive before I2C config")
    R(f"R{13 + 2 * g}", "33R", f"{u}_CLK0", f"{u}_CLK0_R", "PDM clock source termination")
    R(f"R{14 + 2 * g}", "33R", f"{u}_CLK1", f"{u}_CLK1_R", "PDM clock source termination")

PIN_NAMES_U6 = {1: "PDM_CLK0", 2: "PDM_DAT0", 3: "PDM_DAT1", 4: "PDM_CLK1", 5: "PDM_DAT2", 6: "PDM_DAT3", 7: "SCL", 8: "SDA",
                9: "FSYNC", 10: "BCLK", 11: "SDATA", 12: "ADDR", 13: "EN", 14: "DVDD", 15: "GND", 16: "IOVDD", 17: "EP"}

# ------------------------------------------------------------------ controller
part("U1", "ESP32-S3-WROOM-1-N16R8", "ESP32-S3-WROOM-1-N16R8", ("RF_Module", "ESP32-S3-WROOM-1"), ("RF_Module", "ESP32-S3-WROOM-1"),
     {1: "GND", 40: "GND", 41: "GND", 2: "+3V3", 3: "ESP_EN", 4: "TDM_BCLK", 5: "TDM_FSYNC", 6: "TDM_SDATA", 7: "PDM_EN",
      8: "I2C_SDA", 9: "I2C_SCL", 10: "LED_STAT", 13: "USB_DM", 14: "USB_DP", 27: "BOOT", 36: "UART_RX", 37: "UART_TX"},
     "Wi-Fi MCU. IO4 BCLK, IO5 FSYNC, IO6 SDATA, IO7 EN, IO15 SDA, IO16 SCL, IO17 LED, IO19/20 USB")
Cap("C4", "22u", "+3V3", fp=C0805, desc="ESP32 bulk")
Cap("C5", "100n", "+3V3", desc="ESP32 bypass")
R("R1", "10k", "+3V3", "ESP_EN", "EN pull-up")
Cap("C6", "1u", "ESP_EN", desc="EN power-on delay")
R("R6", "33R", "TDM_BCLK", "TDM_BCLK_R", "Series termination at source")
R("R7", "33R", "TDM_FSYNC", "TDM_FSYNC_R", "Series termination at source")
R("R4", "2k2", "+3V3A", "I2C_SDA", "I2C pull-up")
R("R5", "2k2", "+3V3A", "I2C_SCL", "I2C pull-up")
R("R10", "100k", "PDM_EN", "GND", "Holds both ADAU7118 disabled until firmware is ready")
SW = ("Button_Switch_SMD", "SW_SPST_B3U-1000P-B")
part("SW1", "BOOT", "B3U-1000P-B", SW, ("Switch", "SW_Push"), {1: "BOOT", 2: "GND"}, "Hold while resetting for download mode")
part("SW2", "RESET", "B3U-1000P-B", SW, ("Switch", "SW_Push"), {1: "ESP_EN", 2: "GND"})
LED = ("LED_SMD", "LED_0603_1608Metric")
part("D1", "PWR green", "0603 green LED", LED, ("Device", "LED"), {1: "GND", 2: "LED_PWR_A"})
R("R12", "2k2", "+3V3", "LED_PWR_A")
part("D2", "STAT amber", "0603 amber LED", LED, ("Device", "LED"), {1: "GND", 2: "LED_STAT_A"})
R("R11", "1k", "LED_STAT", "LED_STAT_A")

# ------------------------------------------------------------------ USB and power
part("J1", "USB-C", "HRO TYPE-C-31-M-12", ("Connector_USB", "USB_C_Receptacle_HRO_TYPE-C-31-M-12"),
     ("Connector", "USB_C_Receptacle_USB2.0_16P"),
     {"A1": "GND", "A12": "GND", "B1": "GND", "B12": "GND", "S1": "GND", "A4": "+5V", "A9": "+5V", "B4": "+5V", "B9": "+5V",
      "A5": "CC1", "B5": "CC2", "A6": "USB_DP", "B6": "USB_DP", "A7": "USB_DM", "B7": "USB_DM"}, "Power, flashing, console")
R("R2", "5k1", "CC1", "GND", "USB-C sink Rd")
R("R3", "5k1", "CC2", "GND", "USB-C sink Rd")
part("U2", "USBLC6-2SC6", "USBLC6-2SC6", ("Package_TO_SOT_SMD", "SOT-23-6"), ("Power_Protection", "USBLC6-2SC6"),
     {1: "USB_DP", 6: "USB_DP", 3: "USB_DM", 4: "USB_DM", 2: "GND", 5: "+5V"}, "USB ESD protection")
Cap("C1", "10u", "+5V", fp=C0805, desc="VBUS bulk")
part("U3", "TLV1117LV33", "TLV1117LV33DCYR", ("Package_TO_SOT_SMD", "SOT-223-3_TabPin2"), ("Regulator_Linear", "TLV1117-33"),
     {1: "GND", 2: "+3V3", 3: "+5V"}, "1 A LDO for the ESP32 (Wi-Fi bursts)")
Cap("C2", "10u", "+5V", fp=C0805, desc="U3 in")
Cap("C3", "10u", "+3V3", fp=C0805, desc="U3 out")
part("U4", "LP5907-3.3", "LP5907MFX-3.3/NOPB", ("Package_TO_SOT_SMD", "SOT-23-5"), ("Regulator_Linear", "LP5907MFX-3.3"),
     {1: "+5V", 2: "GND", 3: "+5V", 5: "+3V3A"}, "Low-noise LDO: quiet rail for mics and ADAU7118 I/O")
Cap("C7", "1u", "+5V", desc="U4 in")
Cap("C8", "1u", "+3V3A", desc="U4 out")
Cap("C9", "10u", "+3V3A", fp=C0805, desc="Mic rail bulk")
part("U5", "LP5907-1.8", "LP5907MFX-1.8/NOPB", ("Package_TO_SOT_SMD", "SOT-23-5"), ("Regulator_Linear", "LP5907MFX-1.8"),
     {1: "+3V3A", 2: "GND", 3: "+3V3A", 5: "+1V8"}, "ADAU7118 core supply (1.10-1.98 V)")
Cap("C10", "1u", "+3V3A", desc="U5 in")
Cap("C11", "1u", "+1V8", desc="U5 out")
part("J2", "UART", "1x4 2.54 mm header", ("Connector_PinHeader_2.54mm", "PinHeader_1x04_P2.54mm_Vertical"),
     ("Connector_Generic", "Conn_01x04"), {1: "GND", 2: "+3V3", 3: "UART_TX", 4: "UART_RX"}, "Debug UART0")
part("J3", "TDM TAP", "1x6 2.54 mm header", ("Connector_PinHeader_2.54mm", "PinHeader_1x06_P2.54mm_Vertical"),
     ("Connector_Generic", "Conn_01x06"),
     {1: "GND", 2: "TDM_BCLK_R", 3: "TDM_FSYNC_R", 4: "TDM_SDATA", 5: "I2C_SDA", 6: "I2C_SCL"}, "Logic-analyser tap for bring-up")


def nets():
    out = {}
    for ref, p in PARTS.items():
        for pad, n in p["pins"].items():
            out.setdefault(n, []).append((ref, pad))
    return out


if __name__ == "__main__":
    n = nets()
    single = {k: v for k, v in n.items() if len(v) < 2}
    print(len(PARTS), "parts,", len(n), "nets; single-pin nets:", single)
    (HERE / "channel_map.json").write_text(json.dumps(
        {"note": "TDM slot order. xy in metres, seen from the front (source side), +x right, +y up",
         "slot_xy": SLOT_XY, "slot_to_refdes": [f"MK{s + 1}" for s in range(16)]}, indent=1))
