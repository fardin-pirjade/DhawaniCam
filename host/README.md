# Host viewer

Receives the board's UDP stream and shows a live acoustic map.

```bash
python dhwani_host.py --sim                      # no hardware: simulated packets, a source moving in an ellipse
python dhwani_host.py --ip 192.168.1.50          # live board
python dhwani_host.py --ip 192.168.1.50 --method mvdr --z 2.0
python dhwani_host.py --sim --frames 5 --save out.png   # headless self-test
```

- Sends a "hello" to the board on UDP 5005 every second; the board streams back to the sender.
- Checks sequence numbers and never beamforms across a lost datagram; the title bar shows the loss count.
- Per-channel gain calibration goes in `CAL` (see `docs/BRINGUP.md`, step 7).
