<div align="center">

# DhwaniCam

### An open-source 16-microphone acoustic camera

*Dhwani (ध्वनि) = sound.* DhwaniCam shows **where sound comes from**, as a heat-map over a camera image.

![Status](https://img.shields.io/badge/status-designed%20%26%20simulation--validated-f5a524)
![Hardware](https://img.shields.io/badge/hardware-not%20yet%20fabricated-lightgrey)
![KiCad](https://img.shields.io/badge/KiCad-7-314CB0)
![ESP-IDF](https://img.shields.io/badge/ESP--IDF-v5.3-E7352C)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB)
![License](https://img.shields.io/badge/license-MIT%20%7C%20CERN--OHL--P--2.0-blue)

<img src="docs/media/demo.gif" alt="Simulated DhwaniCam image: an air leak on a pipe flange and a motor bearing light up as heat-map spots" width="720">

<sub>Simulation: synthetic scene, processed by the real DSP pipeline on the same 16-bit packets the firmware sends.</sub>

</div>

---

> [!IMPORTANT]
> **Project status:** the design is complete and validated in simulation. **The hardware has not been fabricated or measured yet.**
> Every performance number in this repository comes from simulation or from tool checks (KiCad DRC, compiler), and each one says which.

## Contents

- [Why](#why) · [How it works](#how-it-works) · [Hardware](#hardware) · [Simulated results](#simulated-results)
- [Repository layout](#repository-layout) · [Quick start](#quick-start) · [Limits](#honest-limits) · [Roadmap](#roadmap)
- Deep dives: [How it works, in plain words](docs/HOW_IT_WORKS.md) · [Design notes and datasheet sources](docs/DESIGN.md) · [Bring-up plan](docs/BRINGUP.md)

## Why

Finding a hissing compressed-air leak or a failing bearing in a noisy plant by ear is slow, and commercial acoustic cameras cost several lakh rupees. DhwaniCam is an open design that targets **about ₹6,000 in parts** (estimate) while keeping the parts of a real instrument: synchronous sampling, an optimised array, and modern beamforming.

| Use | What it finds |
|---|---|
| Compressed-air and gas leaks | The hiss from a flange, fitting or hose |
| Predictive maintenance | Which bearing, gearbox or fan is the loud one |
| Squeak and rattle | Noise sources inside vehicle cabins and appliances |
| Robotics | The direction of a voice or event, within the front field of view |

## How it works

```mermaid
flowchart LR
    A["16 × PDM MEMS mics<br/>SPH0641LU4H-1"] -->|"8 shared PDM data lines<br/>2.0 MHz clock"| B["2 × ADAU7118<br/>PDM → TDM-16"]
    B -->|"one TDM line<br/>8 MHz BCLK, 31.25 kHz"| C["ESP32-S3<br/>I2S TDM master"]
    C -->|"Wi-Fi UDP<br/>8 Mbit/s"| D["PC (Python)<br/>beamforming + heat-map"]
```

1. **Sixteen microphones sample at the same instant.** One clock tree drives every microphone, so the tiny arrival-time differences between them carry the direction of the sound.
2. **Two ADAU7118 converters** turn the microphones' 1-bit PDM streams into 16-bit audio and put all 16 channels on one shared TDM data line.
3. **The ESP32-S3** generates the master clocks, captures the TDM stream and sends it over Wi-Fi as sequence-numbered UDP datagrams.
4. **The PC forms the image.** For each point in the scene it undoes the travel-time differences to the 16 microphones and measures how much sound adds up coherently. Three algorithms are implemented: delay-and-sum, MVDR and CLEAN-SC.

A full, plain-language walkthrough (every component, every connection and the reason for each) is in **[docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md)**.

## Hardware

<table>
<tr>
<td width="50%"><img src="docs/img/06_pcb_back.png" alt="PCB back side: all parts and routing"></td>
<td width="50%"><img src="docs/img/08_enclosure.png" alt="Exploded enclosure render: rear tray, PCB and front bezel"></td>
</tr>
<tr>
<td align="center"><sub>4-layer PCB, back side: all parts and signal routing</sub></td>
<td align="center"><sub>3D-printable enclosure: rear tray, PCB, front bezel</sub></td>
</tr>
</table>

| Block | Part | Why this part |
|---|---|---|
| Microphones | 16 × Knowles/Syntiant **SPH0641LU4H-1** | Bottom port, ±1 dB sensitivity matching, 64.3 dBA SNR, ultrasonic mode for a future upgrade |
| PDM → TDM | 2 × Analog Devices **ADAU7118** | 8 PDM mics each, hardware decimation, two devices share one TDM-16 line |
| Controller | **ESP32-S3-WROOM-1-N16R8** | I2S TDM master, Wi-Fi for the 8 Mbit/s stream, native USB |
| Power | TLV1117LV33 + 2 × LP5907 | Separate low-noise rail for the microphones; Wi-Fi bursts stay on their own regulator |
| Protection | USBLC6-2SC6 | ESD protection on the USB data lines |

**Key design decisions**

- **Integer clock plan.** The ESP32-S3 has no audio PLL, so a 48 kHz rate would need a jittery fractional divider. `160 MHz ÷ 5 ÷ 4 = 8 MHz BCLK = 256 × fs` gives **fs = 31.25 kHz** with whole-number dividers and a 2.0 MHz microphone clock.
- **Irregular array.** A regular grid produces ghost sources (grating lobes). The layout was optimised by random search and hill-climbing to keep every ghost at least 8.2 dB below the real source.
- **End-of-life part avoided.** The first-choice TDM microphone (TDK ICS-52000) is at end of life, so the front end was redesigned around in-production parts before layout.
- **Board built for listening.** All parts are on the back; the bare front faces the sound. C0G bypass capacitors (Class-2 ceramics are microphonic), solid ground and microphone-supply planes, and the Wi-Fi antenna over a copper-free edge.

Schematic: [`docs/dhwanicam_schematic.pdf`](docs/dhwanicam_schematic.pdf) · Bill of materials: [`hardware/bom.csv`](hardware/bom.csv) · Details: [`hardware/`](hardware/)

## Simulated results

At 1 m, 2–14 kHz band, with ±0.5 dB microphone gain mismatch and 16-bit quantisation unless stated.

| Metric | Result |
|---|---|
| Localisation error, 3 sources at 62 / 56 / 50 dB SPL | **≤ 5 mm** with MVDR and CLEAN-SC |
| Worst-case sidelobe (ghost source), 3–14 kHz | **−8.2 dB** (4×4 grid: −0.1 dB, ring: −7.9 dB, plain spiral: −6.2 dB) |
| Delay-and-sum spot size | 54 cm at 4 kHz · 26 cm at 8 kHz · 15 cm at 14 kHz |
| Weakest locatable source, 0.25 s snapshot | about 15 dB SPL (median error 13 mm); only microphone self-noise modelled |
| Tolerance to assembly error | median error under 15 mm with 5 mm position error or 6 dB gain mismatch |
| Level accuracy | a 60 dB SPL source reads 60 ± 1 dB through the full wire format (unit-tested) |

<details>
<summary><b>Array geometry: why the microphones are not on a grid</b></summary>

![Geometry comparison](docs/img/01_geometry.png)
</details>

<details>
<summary><b>Resolution versus frequency</b></summary>

![Resolution](docs/img/02_resolution.png)
</details>

<details open>
<summary><b>Delay-and-sum vs MVDR vs CLEAN-SC on a three-source scene</b></summary>

![Algorithms](docs/img/03_algorithms.png)
</details>

<details>
<summary><b>Monte-Carlo robustness</b></summary>

![Robustness](docs/img/04_robustness.png)
</details>

## Repository layout

| Folder | Contents | How it was checked |
|---|---|---|
| [`sim/`](sim/) | Beamforming core, geometry optimiser, figures, demo video | 4 unit tests pass |
| [`web/`](web/) | Interactive browser demo: drag sources, switch algorithm, band and layout | Loads with no console errors |
| [`hardware/`](hardware/) | Netlist-as-code, KiCad 7 schematic and 4-layer PCB, Gerbers, BOM | Schematic 275/275 pins match the netlist; PCB 100 % routed, 0 electrical DRC violations |
| [`firmware/`](firmware/) | ESP-IDF firmware: ADAU7118 driver, 16-channel TDM capture, UDP streaming | Builds for ESP32-S3 with ESP-IDF v5.3.2; not yet run on hardware |
| [`host/`](host/) | Python receiver and live viewer, with a no-hardware simulator mode | Runs end to end on simulated packets |
| [`enclosure/`](enclosure/) | Parametric OpenSCAD case and STL files | Exports cleanly; not yet printed |
| [`docs/`](docs/) | How it works, design notes with datasheet sources, bring-up plan, images | — |

## Quick start

```bash
git clone https://github.com/fardin-pirjade/DhawaniCam.git
cd DhawaniCam
pip install -r requirements.txt

cd sim
python test_core.py          # 4 tests: localisation, level calibration, all algorithms, wire format
python run_all.py            # regenerates every figure and the demo video (about 10 min)

cd ../host
python dhwani_host.py --sim  # live viewer on simulated packets, no hardware needed
```

**Interactive demo:** open [`web/index.html`](web/index.html) in a browser. With GitHub Pages enabled it is at `https://fardin-pirjade.github.io/DhawaniCam/web/`.

**Hardware:** open `hardware/dhwanicam.kicad_pro` in KiCad 7 or newer. **Firmware:** see [`firmware/README.md`](firmware/README.md).

## Honest limits

- **Front-facing only.** A flat array sees roughly ±40° in front; it is not a 360° device.
- **Low frequencies are blurry.** A 144 mm array cannot resolve much below 2 kHz. That is physics, not a bug.
- **Simulation is free-field.** Room echoes, diffraction around the board and the bezel's sound ports are not modelled.
- **The PCB is autorouted.** It passes DRC but needs a human layout review before ordering ([checklist](docs/DESIGN.md#9-review-before-ordering-boards)).
- **Firmware timing is unproven** until a logic analyser confirms it ([bring-up plan](docs/BRINGUP.md)).

## Roadmap

- [x] Architecture, part selection and datasheet checks
- [x] DSP simulation and array optimisation
- [x] Schematic, 4-layer PCB, Gerbers
- [x] Firmware (compiles), host viewer, enclosure
- [ ] Manual layout review, then fabricate 5 boards
- [ ] Bring-up and per-channel calibration with a reference source
- [ ] Measure the real point-spread function and compare with simulation
- [ ] Live camera overlay in the host viewer
- [ ] Ultrasonic mode (microphones respond to 80 kHz) for leak detection

## Author

Designed by **Fardin Pirjade** (VU27FP), Electronics & Telecommunication Engineering, Mumbai.

## License

Software (`sim/`, `host/`, `firmware/`, `web/`) is released under the [MIT License](LICENSE). Hardware design files (`hardware/`, `enclosure/`) are released under the [CERN Open Hardware Licence v2, Permissive](https://ohwr.org/cern_ohl_p_v2.txt).
