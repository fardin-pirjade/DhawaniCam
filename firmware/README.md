# Firmware (ESP-IDF, ESP32-S3)

Captures 16 synchronous channels from two ADAU7118 converters over I2S TDM and streams them over Wi-Fi UDP.

| File | |
|---|---|
| `main/main.c` | Start-up sequence, I2S TDM-16 receiver, Wi-Fi, UDP streaming task |
| `main/adau7118.c/.h` | Minimal ADAU7118 I2C driver: ID check, slot mapping, TDM format, high-pass filter |
| `main/Kconfig.projbuild` | Wi-Fi SSID and password (set in menuconfig) |
| `sdkconfig.defaults` | 240 MHz, 16 MB flash, USB-Serial-JTAG console, Wi-Fi buffers |

## Build

```bash
. $IDF_PATH/export.sh          # ESP-IDF v5.3
idf.py set-target esp32s3
idf.py menuconfig              # DhwaniCam → Wi-Fi SSID / password
idf.py build flash monitor
```

Status: **builds with ESP-IDF v5.3.2 (about 755 kB); never run on hardware.** Follow `docs/BRINGUP.md` on the first board.

## Pins

| GPIO | Signal |
|---|---|
| IO4 | TDM BCLK (8 MHz) |
| IO5 | TDM FSYNC (31.25 kHz) |
| IO6 | TDM SDATA |
| IO7 | Converter enable |
| IO15 / IO16 | I2C SDA / SCL |
| IO17 | Status LED |

## Wire format

Little-endian UDP datagram, 1456 bytes: `u32 magic 'DHWN' | u32 seq | u32 first_frame | u16 n_frames (45) | u8 n_ch (16) | u8 flags (bit0 = I2S overrun)` followed by 45 × 16 `int16` samples, frame-major, TDM slot order.

The host sends `DHWN` to UDP 5005 once a second; the board streams to the last sender and stops after 5 s without a hello.
