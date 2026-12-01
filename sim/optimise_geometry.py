"""Choose the 16-mic layout: random search over spiral parameters, then per-mic hill climbing.

Cost = worst-case maximum sidelobe level (dB) of the delay-and-sum point-spread function over
3-15 kHz for an on-axis and an off-axis source, subject to mechanical constraints
(camera hole, board radius, minimum part spacing). Writes hardware/mic_positions.json.
"""
import json
import pathlib
import sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from dhwani import core  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
Z = 1.0
FREQS = [3000, 6000, 9000, 12000, 14000]
SRCS = [np.array([0.0, 0.0, Z]), np.array([0.35, 0.25, Z])]
R_MIN, R_MAX, MIN_SP = 0.020, 0.075, 0.016
PTS, AX = core.scan_plane(Z, 0.9, 49)


def msl_db(m, f, src):
    """Maximum sidelobe level outside the main lobe, dB relative to the peak."""
    p = core.psf(m, PTS, src, f)
    r_ml = 1.5 * (core.C / f) * Z / (2 * R_MAX)          # generous first-null radius
    out = np.linalg.norm(PTS[:, :2] - src[:2], axis=1) > r_ml
    return 10 * np.log10(p[out].max() / p.max())


def cost(m):
    return max(msl_db(m, f, s) for f in FREQS for s in SRCS)


def feasible(m):
    r = np.linalg.norm(m, axis=1)
    return r.min() >= R_MIN and r.max() <= R_MAX and core.min_spacing(m) >= MIN_SP


def main():
    rng = np.random.default_rng(7)
    best, best_c = None, 1e9
    for _ in range(1500):                                  # stage 1: spiral family
        m = core.vogel_array(core.NMIC, rng.uniform(0.020, 0.035), R_MAX,
                             rng.uniform(95, 175), rng.uniform(0.45, 1.0))
        if feasible(m):
            c = cost(m)
            if c < best_c:
                best, best_c = m, c
    print(f"best spiral: worst-case MSL {best_c:.2f} dB")
    sig = 0.004
    for it in range(1200):                                 # stage 2: jitter one mic at a time
        m = best.copy()
        m[rng.integers(core.NMIC)] += rng.normal(0, sig, 2)
        if feasible(m):
            c = cost(m)
            if c < best_c:
                best, best_c = m, c
        if it % 300 == 299:
            sig *= 0.7
    print(f"after hill climb: worst-case MSL {best_c:.2f} dB, min spacing {core.min_spacing(best)*1e3:.1f} mm")
    best = np.round(best, 4)                               # 0.1 mm placement grid
    # order mics as a short open tour (nearest neighbour) = TDM daisy-chain / slot order
    order, left = [int(np.argmin(best[:, 1] + 0 * best[:, 0]))], set(range(core.NMIC))
    left.remove(order[0])
    while left:
        j = min(left, key=lambda k: np.linalg.norm(best[k] - best[order[-1]]))
        order.append(j)
        left.remove(j)
    best = best[order]
    out = {"units": "m", "note": "index = TDM slot = daisy-chain order; origin = camera axis; viewed from the FRONT (source side), +x right, +y up",
           "worst_case_msl_db": round(float(cost(best)), 2), "mics": best.tolist()}
    (ROOT / "hardware").mkdir(exist_ok=True)
    (ROOT / "hardware" / "mic_positions.json").write_text(json.dumps(out, indent=1))
    print("final cost", out["worst_case_msl_db"])


if __name__ == "__main__":
    main()
