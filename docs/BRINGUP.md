# Bring-up plan

Nothing here has been done yet. Work in order and stop at the first failure.

| # | Check | Pass criterion |
|---|---|---|
| 1 | Bare board: resistance +5V, +3V3, +3V3A, +1V8 to GND | No shorts |
| 2 | Power from a current-limited 5 V supply (200 mA limit), ESP32 held in reset | +3V3 = 3.3 V ±3 %, +3V3A = 3.3 V ±2 %, +1V8 = 1.8 V ±2 %, idle current under 30 mA |
| 3 | USB: board enumerates as "USB JTAG/serial debug unit" | Flash with `idf.py flash monitor` |
| 4 | I2C: firmware log shows both converters | "0x17 ready" and "0x14 ready". If they do not answer before BCLK runs, start the I2S clocks first and configure U7 immediately (code comment in `main.c`) |
| 5 | Logic analyser on J3: BCLK 8.000 MHz, FSYNC 31.25 kHz positive pulse 16 BCLK wide, data MSB one BCLK after the FSYNC rising edge | Matches. If the MSB is early or late by one bit, change `bit_shift` in the slot config |
| 6 | Tap test: tap next to each microphone in turn, watch which channel jumps in `dhwani_host.py` | Slot order matches `hardware/channel_map.json`. If each pair is swapped, exchange the even and odd entries |
| 7 | Calibration: small speaker 1 m in front, broadband noise. Record 5 s | Per-channel gain within ±1 dB; store gains in `CAL`. Check for a fixed delay between slots 0–7 and 8–15 (two converters) and correct it in the host if present |
| 8 | Stream test: 10 minutes at 3 m from the access point | Under 0.1 % lost datagrams. If worse, move to a quieter 2.4 GHz channel or lower fs to 15 625 Hz (÷10, ÷4) |
| 9 | Image test: speaker at known positions | Peak within one spot width of the true position; compare the measured point-spread function with `docs/img/02_resolution.png` |

Safety: 5 V only, no mains. The LDO U3 can get warm; do not enclose it without the vent holes.
