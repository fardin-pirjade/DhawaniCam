"""Sanity tests for the DSP core. Run: python test_core.py"""
import json
import pathlib
import numpy as np
from dhwani import core

MICS = np.array(json.loads((pathlib.Path(__file__).resolve().parents[1] / "hardware" / "channel_map.json").read_text())["slot_xy"])
pts, ax = core.scan_plane(1.0, 0.6, 61)


def peak(m):
    return pts[np.argmax(m), :2]


def test_psf_peaks_on_source():
    for f in (2000, 6000, 14000):
        assert np.allclose(peak(core.psf(MICS, pts, np.array([0.2, -0.1, 1.0]), f)), [0.2, -0.1], atol=0.011)


def test_level_is_calibrated():                      # a 60 dB SPL source must read 60 dB, through the int16 wire format
    x = core.int16_to_pa(core.pa_to_int16(core.synth(MICS, [dict(pos=(0.1, 0.1, 1.0), spl=60)], 1.0)))
    for method in ("das", "mvdr"):
        lvl = core.db_spl(core.broadband_map(x, MICS, pts, method, stride=4).max())
        assert abs(lvl - 60) < 1.0, (method, lvl)
    assert abs(core.db_spl(core.broadband_map(x, MICS, pts, "clean", stride=4).sum()) - 60) < 1.0


def test_all_methods_localise():
    x = core.synth(MICS, [dict(pos=(-0.3, 0.2, 1.0), spl=55)], 0.5, gain_err_db=0.5)
    for method in ("das", "mvdr", "clean"):
        assert np.linalg.norm(peak(core.broadband_map(x, MICS, pts, method, stride=4)) - [-0.3, 0.2]) < 0.025, method


def test_wire_format_noise_penalty():                 # 16-bit truncation must cost < 1 dB of noise floor
    rng = np.random.default_rng(0)
    n = rng.normal(0, core.P_REF * 10 ** (core.MIC_EIN_DBSPL / 20), 200000)
    q = core.int16_to_pa(core.pa_to_int16(n))
    assert 20 * np.log10(q.std() / n.std()) < 1.0


if __name__ == "__main__":
    for k, v in list(globals().items()):
        if k.startswith("test_"):
            v(); print("ok  ", k)
