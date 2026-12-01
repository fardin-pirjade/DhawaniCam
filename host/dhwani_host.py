"""DhwaniCam host: receive the 16-channel UDP stream and show a live acoustic image.

    python dhwani_host.py --ip 192.168.1.50            # live board
    python dhwani_host.py --sim                        # no hardware: packets come from the simulator
    python dhwani_host.py --sim --frames 5 --save out.png   # headless self-test

The DSP is sim/dhwani/core.py, the same code the figures and the tests use.
Per-channel gain/delay calibration (docs/BRINGUP.md step 7) goes in CAL below.
"""
import argparse
import json
import pathlib
import socket
import struct
import sys
import time

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sim"))
from dhwani import core  # noqa: E402

MAGIC, PORT, HDR = 0x4E574844, 5005, struct.Struct("<IIIHBB")
MICS = np.array(json.loads((ROOT / "hardware" / "channel_map.json").read_text())["slot_xy"])   # TDM slot order
CAL = np.ones(16)                                     # linear gain per slot; fill in after calibration


def sim_packets(fps_block=0.1):
    """Yield datagrams exactly as the firmware would send them."""
    rng, seq, frame, t = np.random.default_rng(1), 0, 0, 0.0
    while True:
        src = [dict(pos=(0.3 * np.cos(t), 0.2 * np.sin(t), 1.0), spl=60)]
        q = core.pa_to_int16(core.synth(MICS, src, fps_block, rng=rng))
        for k in range(0, len(q) - 44, 45):
            yield HDR.pack(MAGIC, seq, frame, 45, 16, 0) + q[k:k + 45].tobytes()
            seq += 1; frame += 45
        t += 0.25


def udp_packets(ip):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 << 20)
    s.bind(("", PORT)); s.settimeout(1.0)
    last = 0.0
    while True:
        if time.time() - last > 1.0:                  # hello / keep-alive: the board streams to whoever says hello
            s.sendto(struct.pack("<I", MAGIC), (ip, PORT)); last = time.time()
        try:
            yield s.recv(2048)
        except socket.timeout:
            print("waiting for the board...")


def blocks(packets, n_frames):
    """Group datagrams into blocks of n_frames; report lost datagrams instead of hiding them."""
    buf, expect, lost = [], None, 0
    for d in packets:
        if len(d) < HDR.size:
            continue
        magic, seq, frame, nfr, nch, flags = HDR.unpack_from(d)
        if magic != MAGIC or nch != 16 or len(d) != HDR.size + nfr * nch * 2:
            continue
        if expect is not None and seq != expect:
            lost += (seq - expect) & 0xFFFFFFFF
            buf = []                                  # never beamform across a gap
        expect = (seq + 1) & 0xFFFFFFFF
        buf.append(np.frombuffer(d, "<i2", offset=HDR.size).reshape(nfr, nch))
        if sum(len(b) for b in buf) >= n_frames:
            yield core.int16_to_pa(np.concatenate(buf)[:n_frames]) * CAL, lost
            buf = []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ip"); ap.add_argument("--sim", action="store_true")
    ap.add_argument("--method", default="clean", choices=["das", "mvdr", "clean"])
    ap.add_argument("--z", type=float, default=1.0, help="focus distance, m")
    ap.add_argument("--frames", type=int, default=0, help="stop after N images (0 = run forever)")
    ap.add_argument("--save")
    a = ap.parse_args()
    if not a.sim and not a.ip:
        ap.error("give --ip or --sim")
    import matplotlib
    if a.save:
        matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from scipy.ndimage import gaussian_filter
    xs, ys = np.linspace(-0.75, 0.75, 61) * a.z, np.linspace(-0.5, 0.5, 41) * a.z
    gx, gy = np.meshgrid(xs, ys)
    pts = np.c_[gx.ravel(), gy.ravel(), np.full(gx.size, a.z)]
    fig, ax = plt.subplots(figsize=(9, 6))
    im = ax.imshow(np.zeros(gx.shape), origin="lower", extent=[xs[0], xs[-1], ys[0], ys[-1]], cmap="inferno")
    ax.set_xlabel("x (m)"); ax.set_ylabel("y (m)")
    for n, (x, lost) in enumerate(blocks(sim_packets() if a.sim else udp_packets(a.ip), 3105), 1):   # ~0.1 s
        m = core.broadband_map(x, MICS, pts, a.method, nfft=256, stride=3)
        if a.method == "clean":
            m = gaussian_filter(m.reshape(gx.shape), 1.5).ravel() * (2 * np.pi * 1.5 ** 2)
        d = core.db_spl(m).reshape(gx.shape)
        j = np.unravel_index(np.argmax(d), d.shape)
        im.set_data(d); im.set_clim(d.max() - 12, d.max())
        ax.set_title(f"{a.method.upper()}  peak {d.max():.0f} dB at x={xs[j[1]]:+.2f} m, y={ys[j[0]]:+.2f} m   lost datagrams: {lost}")
        if a.frames and n >= a.frames:
            break
        if not a.save:
            plt.pause(0.001)
    print(ax.get_title())
    if a.save:
        fig.savefig(a.save, dpi=90)


if __name__ == "__main__":
    main()
