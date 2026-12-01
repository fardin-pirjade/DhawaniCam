# How DhwaniCam works, in plain words

This page explains the whole project from first principles: the idea, every component and why it was chosen, how the parts connect, the clock plan, the array, the PCB, the firmware and the software. For datasheet references, see [DESIGN.md](DESIGN.md).

## Contents
1. [The idea](#1-the-idea)
2. [System overview](#2-system-overview)
3. [Components and why each was chosen](#3-components-and-why-each-was-chosen)
4. [Connections](#4-connections)
5. [The clock plan](#5-the-clock-plan)
6. [The microphone array](#6-the-microphone-array)
7. [Beamforming algorithms](#7-beamforming-algorithms)
8. [PCB design](#8-pcb-design)
9. [Firmware](#9-firmware)
10. [Host software and web demo](#10-host-software-and-web-demo)
11. [Enclosure](#11-enclosure)
12. [Key numbers](#12-key-numbers)
13. [FAQ](#13-faq)

---

## 1. The idea

Sound travels at about **343 m/s**. A sound coming from the left reaches the left microphones a few microseconds before the right ones. With 16 microphones, those tiny time differences tell you the direction.

**Beamforming** works backwards. For every point in the picture, the computer asks: *"If the sound came from here, how much must I delay each microphone so all 16 signals line up?"* It applies those delays and adds the signals. At the true source they add up strongly; everywhere else they partly cancel. Doing this for every point gives a loudness map, which is drawn as a heat-map over the camera image.

**Why synchronous sampling matters.** The direction information lives in microsecond timing differences. If the microphones sampled at slightly different moments, that error would look like a false direction. So the whole design is built around **one shared clock**.

## 2. System overview

```
16 × PDM mics ──► 2 × ADAU7118 ──► ESP32-S3 ──Wi-Fi──► PC
 (hear sound)      (convert and      (collect and        (beamforming
                    combine)          send)               and heat-map)
```

| Stage | Job |
|---|---|
| Microphones | Turn sound into a digital bit-stream |
| ADAU7118 × 2 | Convert each microphone's bit-stream to audio samples and put all 16 channels on one wire |
| ESP32-S3 | Generate the master clocks, receive 16 channels, send them over Wi-Fi |
| PC (Python) | Run the beamforming maths and draw the picture |

The maths runs on the PC because beamforming over thousands of image points at many frequencies is too heavy for a microcontroller. The ESP32 only moves data.

## 3. Components and why each was chosen

### Microphone: SPH0641LU4H-1 (× 16)
- **What:** MEMS microphone with a **PDM** output, a 1-bit stream at about 2 MHz.
- **Why:**
  - Sensitivity matched to **±1 dB**, so all 16 behave almost the same. Matching matters for beamforming.
  - **Digital output**, so long traces across a large board pick up no analog noise.
  - **Bottom port:** sound enters through a hole in the PCB, so the bare front of the board faces the sound.
  - **Ultrasonic mode** up to 80 kHz for a future leak-detection upgrade.
- **Pins:** DATA, SELECT, GND, CLOCK, VDD.
- **Two microphones per data wire.** With SELECT = VDD a microphone drives the line on one clock edge; with SELECT = GND it drives on the other. Two microphones share one wire, so 16 microphones need only 8 data lines.

**Why not the TDK ICS-52000?** It was the first choice: a TDM microphone that daisy-chains 16 units with no converter. It is **at end of life** (last-time-buy June 2026), so the design moved to parts that are still in production.

### PDM-to-TDM converter: ADAU7118 (× 2)
- **What:** takes 8 PDM microphones and outputs them as 16-bit PCM audio on one **TDM** line.
- **Why:** the ESP32-S3 cannot decode 16 PDM microphones at once. The ADAU7118 does the PDM-to-PCM filtering (decimation) in hardware.
- **Two devices:** U6 handles the 8 microphones on the left half, U7 the right half. Each sits near its own microphones to keep the PDM wires short.
- **Sharing one wire:** TDM divides each sample period into 16 time slots. U6 uses slots 0–7 and U7 slots 8–15; in the other device's slots each output goes high-impedance (tri-state).
- **I2C addresses:** U6 = 0x14 (ADDR to GND), U7 = 0x17 (ADDR to 3.3 V).
- **Supplies:** 3.3 V for I/O, 1.8 V for the core. The built-in high-pass filter is enabled to remove DC offset.

### Microcontroller: ESP32-S3-WROOM-1-N16R8
- **What:** dual-core 240 MHz microcontroller with Wi-Fi, 16 MB flash, 8 MB PSRAM, and an I2S peripheral with TDM mode.
- **Why:**
  - It is the **clock master** for the whole system.
  - **Wi-Fi** carries the 8 Mbit/s stream, which is too much for its full-speed USB.
  - **Native USB** handles flashing and the console without a USB-UART chip.
- **A module, not a bare chip:** the antenna and RF matching come pre-tuned.

### Power and support parts

| Part | Job | Why |
|---|---|---|
| USB-C (HRO TYPE-C-31-M-12) | 5 V input, flashing, console | Standard and cheap |
| 2 × 5.1 kΩ on CC1 / CC2 | Tell a USB-C source "I am a device" | Without them a USB-C charger supplies no power |
| USBLC6-2SC6 | ESD protection on D+ / D− | A static spark can kill the ESP32 |
| TLV1117LV33 (1 A LDO) | 3.3 V for the ESP32 | Wi-Fi draws current bursts of about 350 mA |
| LP5907-3.3 (low-noise LDO) | Separate clean 3.3 V for microphones and converter I/O | Keeps Wi-Fi noise out of the audio |
| LP5907-1.8 | 1.8 V for the converter cores | ADAU7118 core range is 1.10–1.98 V |
| C0G 100 nF at each microphone | Local decoupling | Class-2 ceramics (X7R, X5R) are microphonic; the datasheet advises against them |
| 33 Ω series resistors on clocks | Damp ringing on fast edges | Cleaner clocks, less EMI |
| 100 Ω on each converter's data output | Limit current | Protects both chips if they briefly drive the shared line together at start-up |
| 100 kΩ pull-down on PDM_EN | Hold the converters off at power-up | The ESP32 configures them before releasing them |
| 2.2 kΩ I2C pull-ups | Required by I2C | Open-drain bus |
| 10 kΩ + 1 µF on ESP32 EN | Clean power-on reset | Standard ESP32 practice |
| BOOT and RESET buttons | Download mode | Flashing |
| Power and status LEDs | Feedback | Status: slow blink = waiting, solid = streaming, fast blink = fault |
| J2 (UART), J3 (TDM tap) | Debug headers | J3 lets a logic analyser watch the TDM bus |

## 4. Connections

| ESP32-S3 GPIO | Signal | Connected to |
|---|---|---|
| IO4 | BCLK, 8 MHz bit clock | Both ADAU7118 (33 Ω series) |
| IO5 | FSYNC, 31.25 kHz frame start | Both ADAU7118 (33 Ω series) |
| IO6 | SDATA, all 16 channels | Shared output of both ADAU7118 (100 Ω each) |
| IO7 | PDM_EN | EN pin of both ADAU7118 |
| IO15 / IO16 | I2C SDA / SCL | Both ADAU7118 |
| IO17 | Status LED | |
| IO19 / IO20 | USB D− / D+ | USB-C, through the ESD diode array |

Each ADAU7118 has two PDM clock outputs (each drives four microphones) and four PDM data inputs (each shared by two microphones): eight microphones per device. The exact mapping of microphone to TDM slot and position is in [`hardware/channel_map.json`](../hardware/channel_map.json).

## 5. The clock plan

```
ESP32 PLL 160 MHz ÷ 5 = 32 MHz ÷ 4 = 8 MHz BCLK
8 MHz = 16 slots × 16 bits × 31 250  →  sample rate fs = 31.25 kHz
ADAU7118 generates the microphone clock = 64 × fs = 2.0 MHz
```

- **Why not 48 kHz?** The ESP32-S3 has no audio PLL. 48 kHz would need a fractional divider, which adds clock jitter, and that jitter would pass straight into the microphones' modulators. At 31.25 kHz **every divider is a whole number**.
- **2.0 MHz** sits inside the microphone's standard-mode range (1.024–2.475 MHz).
- **Band limit:** at 31.25 kHz the highest frequency captured is about 15.6 kHz (Nyquist), so imaging stops at 14 kHz.

## 6. The microphone array

- **Size:** 16 microphones over a 144 mm aperture on a 164 mm round board, with a 16 mm hole in the centre for the camera.
- **Why not a 4×4 grid?** Regular spacing produces **grating lobes**: ghost sources almost as strong as the real one. In simulation a grid fails above about 4 kHz (worst ghost −0.1 dB).
- **Why irregular helps:** with no repeating spacing, the ghost energy spreads into low-level background instead of one strong fake peak.
- **How the layout was found** ([`sim/optimise_geometry.py`](../sim/optimise_geometry.py)):
  1. Try 1 500 sunflower-spiral (Vogel) layouts and keep the best.
  2. Move one microphone at a time (hill-climbing, 1 200 steps), keeping only improvements.
  3. Rules: at least 16 mm between microphones, clear of the camera hole, inside the board.
- **Result:** worst ghost at −8.2 dB across 3–14 kHz.

**Physics limits**
- Resolution ≈ wavelength ÷ array size. Spot size at 1 m: 54 cm at 4 kHz, 26 cm at 8 kHz, 15 cm at 14 kHz.
- Below 2 kHz the wavelength (17 cm) exceeds the array, so the image is blurry.
- A flat array sees about ±40° in front; it is not 360°.

## 7. Beamforming algorithms

All three start from the **cross-spectral matrix**: a 16 × 16 matrix per frequency that records how each pair of microphones is correlated, computed with FFTs (Welch's method).

| Algorithm | Idea | Strength / weakness |
|---|---|---|
| **Delay-and-sum** | Delay and add, the basic method | Robust and simple, but blurry |
| **MVDR (Capon)** | Adapts its weights to suppress sound from other directions | Much sharper, but sensitive to calibration errors (diagonal loading adds robustness) |
| **CLEAN-SC** | Finds the loudest source, removes it and its ghost pattern, repeats | Cleanest picture; common in aeroacoustics |

**How the simulation tests them** ([`sim/`](../sim/)): it places virtual sources, computes exactly what each microphone would hear (exact fractional delays and distance loss), then adds real-world problems: microphone self-noise, gain mismatch, position error, and 16-bit rounding identical to the firmware's wire format.

## 8. PCB design

| Decision | Reason |
|---|---|
| Round board with a handle tab | The disc holds the array; the tab holds the electronics and serves as a handle |
| All parts on the back | The front faces the sound and stays flat, so nothing reflects sound into the microphones |
| 0.5 mm acoustic hole for each microphone, at its exact optimised position | Position accuracy is image accuracy; the build script asserts every hole is on its coordinate |
| 4 layers: front ground pour · inner GND plane · inner clean 3.3 V plane · back parts and signals | Solid planes give low-noise power and a short return path for every signal |
| Signals on outer layers only | Inner planes stay unbroken |
| A dedicated ground via at every microphone | Shortest ground return for each microphone |
| Each ADAU7118 at the centre of its 8 microphones | Short PDM traces: less noise and skew |
| ESP32 antenna at the board edge over a copper-free strip | Copper near the antenna ruins Wi-Fi range |
| 1.0 mm board thickness | A shorter acoustic hole keeps its resonance above the band |
| Two separate 3.3 V regulators | Wi-Fi current spikes stay off the microphone supply |

**How it was made:** [`hardware/netlist.py`](../hardware/netlist.py) defines every connection. [`build_sch.py`](../hardware/build_sch.py) generates the schematic and verifies it against the netlist (275/275 pins). [`build_pcb.py`](../hardware/build_pcb.py) places parts through the KiCad API, and the Freerouting autorouter routes it. KiCad DRC: 100 % routed, 0 electrical violations. **It is autorouted and needs a manual review before fabrication.**

## 9. Firmware

[`firmware/main/main.c`](../firmware/main/main.c), ESP-IDF v5.3.

**Start-up order (it matters)**
1. Hold both converters off (PDM_EN low).
2. Configure I2S in TDM mode, but do not start the clocks.
3. Enable the converters and configure them over I2C: **U7 first** (moved to slots 8–15), then U6 (slots 0–7). Both start out claiming slots 0–7, so configuring them before any clock runs means they never fight over the shared line.
4. Start the clocks and discard the first 200 ms (microphones need up to 50 ms; the converters need 64 frames).

**Streaming**
- Datagram = 16-byte header + 45 frames × 16 channels × 2 bytes = **1 456 bytes**, which fits one 1 500-byte Wi-Fi packet without fragmentation.
- Header: magic `DHWN`, sequence number, frame counter, overrun flag.
- No IP address is compiled in: the PC sends a "hello" and the board streams to whoever said hello last, stopping after 5 s of silence.
- Capture never blocks: if Wi-Fi falls behind, datagrams are dropped and counted.
- Wi-Fi power-save is off, because modem sleep would stall an 8 Mbit/s stream.
- The top 16 of each 24-bit sample are sent, halving the data rate; the unit test shows this costs under 1 dB of noise floor.

## 10. Host software and web demo

- **[`host/dhwani_host.py`](../host/dhwani_host.py)** receives datagrams, checks sequence numbers, **refuses to beamform across a gap** (missing samples would give a wrong image), runs the beamformer and shows a live map. `--sim` generates packets exactly as the firmware would, so it runs without hardware.
- **[`web/index.html`](../web/index.html)** runs the same beamforming maths in the browser. Drag sources and switch algorithm, band and layout. Try *4×4 grid + 8–14 kHz + Delay+sum* to see grating lobes appear.

## 11. Enclosure

[`enclosure/dhwanicam_enclosure.scad`](../enclosure/dhwanicam_enclosure.scad), parametric OpenSCAD, printable without supports.
- **Rear tray:** M3 posts for the PCB, posts for a 32 mm USB camera module behind the centre hole, a USB-C opening, vent holes near the antenna, and a 1/4"-20 tripod nut trap in the handle.
- **Front bezel:** flared sound ports in front of each microphone and a camera opening.

## 12. Key numbers

| Item | Value |
|---|---|
| Channels | 16, synchronous |
| Sample rate / resolution | 31.25 kHz, 16-bit |
| Bit clock / microphone clock | 8 MHz / 2.0 MHz |
| Data rate | 8 Mbit/s over Wi-Fi UDP |
| Imaging band | 2–14 kHz |
| Aperture | 144 mm |
| Field of view | about ±40° |
| Localisation error (simulated) | ≤ 5 mm at 1 m |
| Worst sidelobe | −8.2 dB (grid: −0.1 dB) |
| Power | about 0.9 W (180 mA at 5 V, estimate) |
| Parts cost | about ₹6,000 per unit (estimate) |

## 13. FAQ

**Why 16 microphones?** More microphones mean lower ghosts and better sensitivity; 16 fills exactly one TDM-16 bus.

**Why not connect I2S microphones straight to the ESP32?** It cannot take 16 synchronous channels directly, and two separate I2S ports would not be exactly in step.

**How are the 16 microphones kept in sync?** One clock source (the ESP32) drives both converters, and the converters drive every microphone clock. All microphones sample on the same edge.

**Why is the image blurry at low frequencies?** Resolution is roughly wavelength divided by array size; at 2 kHz the wavelength is larger than the array.

**MVDR or delay-and-sum?** Delay-and-sum uses fixed weights: robust but wide. MVDR adapts its weights to block other sources: sharper but sensitive to calibration errors.

**What would be calibrated on a real unit?** Per-microphone gain and any fixed timing offset between the two converters, using a speaker at a known position. See [BRINGUP.md](BRINGUP.md).

**Has it been built?** No. It is designed and simulation-validated. The bring-up plan lists the checks to run on the first boards.
