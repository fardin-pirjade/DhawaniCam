# DhwaniCam design notes

Status: design complete, simulation-validated, **not fabricated**. Items marked **VERIFY** are assumptions to confirm on the bench or against the latest datasheet before ordering.

## 1. Requirements

| Item | Target | Why |
|---|---|---|
| Channels | 16, sampled synchronously | Beamforming needs known phase between channels |
| Imaging band | 2–14 kHz | Lower limit set by the 144 mm aperture, upper by fs = 31.25 kHz |
| Field of view | ±37° × ±27° (1.5 m × 1.0 m at 1 m) | Matches a common USB camera |
| Link | Wi-Fi UDP to a PC | 8 Mbit/s is too much for ESP32-S3 full-speed USB (12 Mbit/s bus, about 1 MB/s usable at best) |
| Cost | about ₹6,000 per unit in parts | Versus lakhs for commercial units |

## 2. Key decisions

**Microphone path: PDM mics + ADAU7118, not TDM mics.** The first choice was the TDK ICS-52000, a microphone with a built-in TDM daisy chain (16 mics on one data line, no converter). It was rejected: distributors list it as not recommended for new designs with a last-time-buy date of 15 June 2026. Designing a new board around a part at end of life is a mistake, so the design uses ordinary PDM microphones and two ADAU7118 converters, which Analog Devices lists as recommended for new designs.

**Microphone: Knowles/Syntiant SPH0641LU4H-1.** Bottom port, −26 dBFS ±1 dB sensitivity (tight matching matters for beamforming), 64.3 dBA SNR, and an ultrasonic mode up to 80 kHz for a future leak-detection upgrade. **VERIFY lifecycle:** DigiKey lists it as active under Syntiant, but one reseller lists it as not for new designs. A drop-in check of alternatives (for example Infineon IM69D130, different footprint) is on the review list.

**Sample rate 31 250 Hz, chosen for clock quality.** The ESP32-S3 has no audio PLL. Its I2S clock is 160 MHz divided by a fractional divider, and a fractional divider jitters. The ADAU7118 derives the microphones' PDM clock from BCLK, so that jitter would go straight into the sigma-delta modulators. Choosing fs so that every divider is an integer removes it:

```
160 MHz ÷ 5 = 32 MHz (MCLK = 1024·fs) ÷ 4 = 8 MHz BCLK (= 256·fs = 16 slots × 16 bits) → fs = 31 250 Hz
PDM clock = 64·fs = 2.0 MHz   (microphone standard mode: 1.024–2.475 MHz)
```

A 39 062.5 Hz option (÷4, ÷4) was rejected because its 2.5 MHz PDM clock falls in the gap between the microphone's standard and ultrasonic modes.

**Irregular array.** See `sim/optimise_geometry.py`. Worst-case sidelobe −8.2 dB over 3–14 kHz, against −0.1 dB for a 4×4 grid.

**Bypass capacitors are C0G.** The microphone datasheet says not to use Class-2 dielectrics. Class-2 ceramics (X7R, X5R) are piezoelectric, which matters on a board whose job is to listen.

**Two supply rails.** The ESP32 draws Wi-Fi current bursts, so it has its own 1 A regulator. The microphones and converters sit on a separate low-noise LP5907 rail.

## 3. Datasheet facts the design relies on

| Part | Fact | Used for |
|---|---|---|
| SPH0641LU4H-1 | Pins: 1 DATA, 2 SELECT, 3 GND, 4 CLOCK, 5 VDD | Netlist |
| | SELECT = VDD: data asserted on rising edge, latched on falling. SELECT = GND: the opposite | Two mics per data line |
| | VDD 1.62–3.6 V; 620 µA typ in standard mode (at 1.8 V); power-up 50 ms max | Power budget, start-up delay |
| | Sensitivity −26 dBFS (−27 to −25); SNR 64.3 dBA; AOP 120 dB SPL | Simulation scaling and noise floor |
| | Clock 1.024–2.475 MHz standard, 3.072–4.8 MHz ultrasonic; do not power up into ultrasonic mode | Clock plan |
| ADAU7118 | Pins 1–16 as in `hardware/netlist.py`; exposed pad to ground | Netlist |
| | IOVDD 1.70–3.63 V, DVDD 1.10–1.98 V; IOVDD first or together | Rails |
| | I2C address 0x14 (ADDR to GND) to 0x17 (ADDR to IOVDD); ADDR open = hardware mode | Two converters on one bus |
| | BCLK/FSYNC ratio 64–512, auto-detected; PDM clock = 64·fs by default; no MCLK pin | Clock plan |
| | TDM: positive FSYNC pulse at least one BCLK wide; slot width 16/24/32; up to TDM-16; unused slots tri-stated | Shared SDATA |
| | Falling-edge PDM data → even channel, rising-edge → odd channel | Slot map |
| | Register map 0x00–0x12 as used in `firmware/main/adau7118.c` | Driver |
| | Start-up 64 FSYNC cycles; group delay 4.47 FSYNC cycles at 64× | Start-up discard |
| ESP-IDF v5.3.2 | TDM master: bclk = fs·slots·bits; bclk_div must be above 2 for multi-slot receive (`i2s_tdm.c`) | mclk_multiple = 1024 |

Sources are listed at the end.

## 4. Pin and slot tables

**ESP32-S3-WROOM-1-N16R8 (U1)**

| Module pin | GPIO | Net | Function |
|---|---|---|---|
| 4 | IO4 | TDM_BCLK | 8 MHz bit clock out, 33 Ω series (R6) |
| 5 | IO5 | TDM_FSYNC | 31.25 kHz frame pulse out, 33 Ω series (R7) |
| 6 | IO6 | TDM_SDATA | Data in, shared by U6 and U7 through 100 Ω each |
| 7 | IO7 | PDM_EN | Converter enable, 100 kΩ pull-down (R10) |
| 8 | IO15 | I2C_SDA | 2.2 kΩ pull-up to +3V3A |
| 9 | IO16 | I2C_SCL | 2.2 kΩ pull-up to +3V3A |
| 10 | IO17 | LED_STAT | Status LED, 1 kΩ |
| 13 / 14 | IO19 / IO20 | USB_DM / USB_DP | Native USB: flashing and console |
| 27 | IO0 | BOOT | Button to ground |
| 3 | EN | ESP_EN | 10 kΩ pull-up, 1 µF, reset button |
| 36 / 37 | RXD0 / TXD0 | UART | Debug header J2 |

GPIO35–37 are left free because the N16R8 module uses them for its octal PSRAM. Strapping pins IO3, IO45 and IO46 are unconnected.

**TDM slots.** Slot *n* = microphone MK*n+1*. Slots 0–7 come from U6 (left half of the array), 8–15 from U7. Within a pair, the SELECT = VDD microphone is the even slot. Positions per slot are in `hardware/channel_map.json`. **VERIFY** the even/odd order with a tap test (bring-up step 6).

## 5. Power budget (5 V USB input)

| Load | Rail | Typical | Peak | Note |
|---|---|---|---|---|
| 16 microphones | +3V3A | 10–16 mA | 16 mA | 620 µA typ each at 1.8 V; allow 1 mA at 3.3 V |
| 2 × ADAU7118 I/O | +3V3A | 4 mA | 6 mA | 2 mA each at 3.3 V, 48 kHz, datasheet |
| 2 × ADAU7118 core | +1V8 (from +3V3A) | 2.4 mA | 2.8 mA | |
| ESP32-S3, Wi-Fi streaming | +3V3 | about 150 mA | about 350 mA | Typical figures from the Espressif datasheet. **VERIFY** on the bench |
| LEDs | +3V3 | 3 mA | 3 mA | |
| **Total at 5 V** | | **about 180 mA (0.9 W)** | **about 380 mA** | Inside the 500 mA USB 2.0 budget |

U3 dissipates (5 − 3.3) V × 0.15 A ≈ 0.26 W on average, comfortable for SOT-223 with its tab on copper. U4 carries about 25 mA of its 250 mA rating.

## 6. Data link

16 ch × 16 bit × 31 250 Hz = 8.0 Mbit/s. One datagram = 16-byte header + 45 frames = 1456 bytes, so it fits a 1500-byte MTU without fragmentation; 694 datagrams per second. Sending the top 16 of the 24 bits costs under 1 dB of noise floor (unit-tested). The stream never blocks capture: if Wi-Fi cannot keep up, datagrams are dropped and counted, and the host refuses to beamform across a gap.

## 7. PCB

- 4 layers, 1.0 mm, about 164 × 206 mm. Stack: front copper (ground pour, faces the sound, no parts), GND plane, +3V3A plane, back copper (all parts and signals).
- Each microphone's acoustic port sits exactly on its design coordinate (asserted in `build_pcb.py`), and its ground ring has its own via into the ground plane.
- Signals are restricted to the outer layers so the planes stay unbroken.
- The ESP32 antenna sits at the bottom edge over a copper-free strip on all layers, with about 23 mm of clear board on each side.
- 1.0 mm board: the port is a 0.5 mm hole through the PCB, and a shorter hole keeps its acoustic resonance further above the band. **VERIFY** against the Knowles SiSonic design guide.

## 8. Bill of materials (estimates)

Prices are rough single-unit estimates in INR for planning, not quotes. The only price taken from a source is the ADAU7118 1 k list price (from US$2.97). The full line-by-line list is `hardware/bom.csv`.

| Group | Est. ₹ |
|---|---|
| 16 × SPH0641LU4H-1 | 1,900 |
| 2 × ADAU7118 | 900 |
| ESP32-S3-WROOM-1-N16R8 | 500 |
| Regulators, USB-C, ESD, buttons, LEDs, passives | 700 |
| 4-layer PCB (one of five) | 700 |
| USB camera module (32 × 32 mm) | 900 |
| Printed enclosure, screws | 400 |
| **Total per unit** | **about 6,000** |

Buying five bare PCBs and a stencil up front adds roughly ₹3,500–4,500 to the first build. GST and import duty are not included.

## 9. Review before ordering boards

1. **Layout review.** The board is autorouted. Check PDM clock and data routing near the Wi-Fi module, and widen the +5V and +3V3 tracks (0.2–0.3 mm now) or replace them with pours.
2. **ADAU7118 footprint.** The KiCad LFCSP-16 3×3 mm footprint has a 1.6 mm exposed pad. Check against the CP-16-22 package drawing; the datasheet text quotes both 0.40 and 0.50 mm pitch.
3. **Microphone lifecycle** (section 2).
4. **Bezel ports.** The flared openings in front of each microphone will change the high-frequency response. Measure, or run without the bezel first.
5. **No protection beyond USB ESD.** No fuse, no reverse-polarity protection, no EMC work.

## 10. What the simulation does not cover

Room reflections, diffraction around the PCB, microphone phase mismatch (not specified in the datasheet), wind and handling noise, and a moving camera. Expect the real image to be worse than the simulated one until calibration is done.

## Sources

- Knowles SPH0641LU4H-1 datasheet, Rev. B: https://akizukidenshi.com/goodsaffix/SPH0641LU4H-1.PDF
- Analog Devices ADAU7118 datasheet, Rev. A: https://www.analog.com/en/products/ADAU7118.html
- TDK InvenSense ICS-52000 datasheet (rejected part): https://www.farnell.com/datasheets/2632667.pdf
- ICS-52000 lifecycle: https://octopart.com/part/invensense/ICS-52000
- ESP-IDF v5.3.2 `components/esp_driver_i2s/i2s_tdm.c`: https://github.com/espressif/esp-idf/tree/v5.3.2
