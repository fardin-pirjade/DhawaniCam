"""Generate every figure and the demo video for DhwaniCam from the validated DSP core.

    python run_all.py            # figures -> ../docs/img, video -> ../docs/media, numbers -> results.json
"""
import json
import pathlib
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Circle, FancyBboxPatch, Rectangle

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from dhwani import core  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
IMG = ROOT / "docs" / "img"
MEDIA = ROOT / "docs" / "media"
IMG.mkdir(parents=True, exist_ok=True)
MEDIA.mkdir(parents=True, exist_ok=True)
MICS = np.array(json.loads((ROOT / "hardware" / "mic_positions.json").read_text())["mics"])
Z = 1.0
RES = {}

BG, FG, GRID, ACC = "#0d1117", "#e6edf3", "#30363d", "#f5a524"
plt.rcParams.update({
    "figure.facecolor": BG, "axes.facecolor": BG, "savefig.facecolor": BG, "text.color": FG,
    "axes.labelcolor": FG, "axes.edgecolor": GRID, "xtick.color": FG, "ytick.color": FG,
    "grid.color": GRID, "font.size": 10, "axes.titlesize": 11, "font.family": "DejaVu Sans",
    "legend.facecolor": BG, "legend.edgecolor": GRID,
})
CMAP = "inferno"


def show(ax, m, ax_lin, dr=15, vmax=None, title=None, cbar=False, unit="dB"):
    n = len(ax_lin)
    d = m.reshape(n, n)
    vmax = d.max() if vmax is None else vmax
    im = ax.imshow(d, origin="lower", extent=[ax_lin[0], ax_lin[-1]] * 2, cmap=CMAP, vmin=vmax - dr, vmax=vmax)
    ax.set_xlabel("x (m)")
    ax.set_ylabel("y (m)")
    if title:
        ax.set_title(title)
    if cbar:
        plt.colorbar(im, ax=ax, fraction=0.046, pad=0.03, label=unit)
    return im


def msl(m, f, pts, src, rmax=0.075):
    p = core.psf(m, pts, src, f)
    out = np.linalg.norm(pts[:, :2] - src[:2], axis=1) > 1.5 * (core.C / f) * Z / (2 * rmax)
    return 10 * np.log10(p[out].max() / p.max()) if out.any() else np.nan


# ------------------------------------------------------------------ 1. geometry comparison
def fig_geometry():
    cands = {"4x4 grid (40 mm pitch)": core.grid_array(4, 0.040), "Ring (r = 75 mm)": core.ring_array(16, 0.075),
             "Plain Vogel spiral": core.vogel_array(), "DhwaniCam (optimised)": MICS}
    pts, a = core.scan_plane(Z, 0.9, 121)
    src = np.array([0, 0, Z])
    fr = np.linspace(3000, 14000, 23)
    fig, axs = plt.subplots(3, 4, figsize=(15, 10.5), gridspec_kw={"height_ratios": [1, 1, 0.8]})
    gs = axs[2, 0].get_gridspec()
    for ax in axs[2]:
        ax.remove()
    axm = fig.add_subplot(gs[2, :])
    RES["geometry_worst_msl_db"] = {}
    for k, (name, m) in enumerate(cands.items()):
        ax = axs[0, k]
        ax.add_patch(Circle((0, 0), 80, fill=False, ec=GRID, lw=1))
        ax.add_patch(Circle((0, 0), 8, fill=False, ec=GRID, lw=1, ls=":"))
        ax.scatter(m[:, 0] * 1e3, m[:, 1] * 1e3, s=45, c=ACC, edgecolors="k", zorder=3)
        ax.set_xlim(-90, 90); ax.set_ylim(-90, 90); ax.set_aspect("equal")
        ax.set_title(name); ax.set_xlabel("x (mm)"); ax.set_ylabel("y (mm)")
        show(axs[1, k], 10 * np.log10(core.psf(m, pts, src, 8000) + 1e-12), a, dr=20, vmax=0,
             title="Point-spread function, 8 kHz @ 1 m", cbar=(k == 3))
        c = [msl(m, f, pts, src, np.linalg.norm(m, axis=1).max()) for f in fr]
        RES["geometry_worst_msl_db"][name] = round(float(np.nanmax(c)), 2)
        axm.plot(fr / 1e3, c, lw=2.4 if "Dhwani" in name else 1.4, label=f"{name}  (worst {np.nanmax(c):.1f} dB)",
                 color=ACC if "Dhwani" in name else None)
    axm.set_xlabel("Frequency (kHz)"); axm.set_ylabel("Max sidelobe level (dB re main lobe)")
    axm.set_title("Lower is better: sidelobes are the 'ghost sources' of an acoustic camera")
    axm.grid(alpha=.5); axm.legend(loc="lower right", ncol=2)
    fig.suptitle("Array geometry: why the microphones are not on a grid", fontsize=14, y=0.995)
    fig.tight_layout()
    fig.savefig(IMG / "01_geometry.png", dpi=130)
    plt.close(fig)


# ------------------------------------------------------------------ 2. resolution vs frequency
def fig_resolution():
    pts, a = core.scan_plane(Z, 0.75, 151)
    src = np.array([0, 0, Z])
    fig, axs = plt.subplots(1, 5, figsize=(18, 3.9), gridspec_kw={"width_ratios": [1, 1, 1, 1, 1.25]})
    for ax, f in zip(axs, [2000, 4000, 8000, 14000]):
        show(ax, 10 * np.log10(core.psf(MICS, pts, src, f) + 1e-12), a, dr=20, vmax=0, title=f"{f/1e3:.0f} kHz")
    fr = np.linspace(2000, 14000, 13)
    line = np.c_[np.linspace(-0.75, 0.75, 6001), np.zeros(6001), np.full(6001, Z)]
    bw = []
    for f in fr:
        p = core.psf(MICS, line, src, f)
        x = line[:, 0][p >= 0.5]
        bw.append(x.max() - x.min())           # -3 dB width along x (main lobe is contiguous through 0)
    bw = np.array(bw)
    D = 2 * np.linalg.norm(MICS, axis=1).max()
    ax = axs[4]
    ax.plot(fr / 1e3, bw * 100, "o-", color=ACC, label="simulated −3 dB width")
    ax.plot(fr / 1e3, 1.02 * core.C / fr / D * Z * 100, "--", color="#58a6ff", label=f"1.02·λ·z/D  (D = {D*1e3:.0f} mm)")
    ax.set_xlabel("Frequency (kHz)"); ax.set_ylabel("Spot size at 1 m (cm)"); ax.set_title("Resolution vs frequency")
    ax.grid(alpha=.5); ax.legend()
    RES["beamwidth_cm_at_1m"] = {f"{f/1e3:.0f}kHz": round(b * 100, 1) for f, b in zip(fr, bw)}
    RES["aperture_mm"] = round(D * 1e3, 1)
    fig.suptitle("Delay-and-sum resolution is set by physics: aperture / wavelength", fontsize=13, y=1.0)
    fig.tight_layout()
    fig.savefig(IMG / "02_resolution.png", dpi=130)
    plt.close(fig)


# ------------------------------------------------------------------ 3. algorithms on a realistic scene
SCENE = [dict(pos=(0.28, 0.12, Z), spl=62, band=(2000, 14000)),      # e.g. compressed-air leak
         dict(pos=(-0.22, -0.18, Z), spl=56, band=(2000, 14000)),     # weaker second source, 6 dB down
         dict(pos=(-0.30, 0.30, Z), spl=50, band=(2000, 14000))]      # 12 dB down


def fig_algorithms():
    rng = np.random.default_rng(3)
    x = core.int16_to_pa(core.pa_to_int16(core.synth(MICS, SCENE, 1.0, rng=rng, gain_err_db=0.5, pos_err_m=0.0002)))
    pts, a = core.scan_plane(Z, 0.6, 81)
    maps = {
        "Delay-and-sum": core.broadband_map(x, MICS, pts, "das", diag_removal=False, stride=2),
        "Delay-and-sum + diagonal removal": core.broadband_map(x, MICS, pts, "das", stride=2),
        "MVDR (Capon)": core.broadband_map(x, MICS, pts, "mvdr", stride=2),
        "CLEAN-SC deconvolution": core.broadband_map(x, MICS, pts, "clean", stride=2),
    }
    fig, axs = plt.subplots(1, 4, figsize=(18, 4.9))
    RES["scene_localisation_error_mm"] = {}
    for ax, (name, m) in zip(axs, maps.items()):
        if "CLEAN" in name:      # clean map is a set of deltas: blur with a small beam for display
            from scipy.ndimage import gaussian_filter
            m = gaussian_filter(m.reshape(81, 81), 1.6).ravel() * (2 * np.pi * 1.6 ** 2)   # peak = integrated power
        d = core.db_spl(m)
        show(ax, d, a, dr=15, title=name, cbar=True, unit="dB (15 dB range)")
        for s in SCENE:
            ax.plot(*s["pos"][:2], "+", color="#7ee787", ms=12, mew=1.5)
        errs = []
        for s in SCENE:                       # peak search in a 12 cm window around each true source
            near = np.linalg.norm(pts[:, :2] - np.array(s["pos"][:2]), axis=1) < 0.12
            j = np.flatnonzero(near)[np.argmax(m[near])]
            errs.append(float(np.linalg.norm(pts[j, :2] - np.array(s["pos"][:2])) * 1e3))
        RES["scene_localisation_error_mm"][name] = [round(e, 1) for e in errs]
    fig.suptitle("Three broadband sources (62 / 56 / 50 dB SPL) at 1 m, 1 s of 16-bit data, ±0.5 dB mic mismatch. "
                 "Green + = true positions", fontsize=12, y=1.0)
    fig.tight_layout()
    fig.savefig(IMG / "03_algorithms.png", dpi=130)
    plt.close(fig)


# ------------------------------------------------------------------ 4. robustness (Monte Carlo)
def fig_robustness():
    pts, a = core.scan_plane(Z, 0.6, 61)
    rng = np.random.default_rng(11)

    def trial(spl, gain=0.0, pos=0.0, dur=0.25):
        p = np.r_[rng.uniform(-0.4, 0.4, 2), Z]
        x = core.int16_to_pa(core.pa_to_int16(core.synth(MICS, [dict(pos=p, spl=spl)], dur, rng=rng,
                                                         gain_err_db=gain, pos_err_m=pos)))
        m = core.broadband_map(x, MICS, pts, "das", stride=6)
        return np.linalg.norm(pts[np.argmax(m), :2] - p[:2]) * 1e3

    spls = np.arange(0, 41, 5)
    e_spl = [np.median([trial(s) for _ in range(24)]) for s in spls]
    pos = np.array([0, 0.5, 1, 2, 3, 5]) * 1e-3
    e_pos = [np.median([trial(50, pos=p) for _ in range(24)]) for p in pos]
    gains = [0, 1, 2, 3, 4, 6]
    e_gain = [np.median([trial(50, gain=g) for _ in range(24)]) for g in gains]
    grid_floor = (a[1] - a[0]) * 1e3 * 0.38      # median error of an ideal peak on this scan grid
    fig, axs = plt.subplots(1, 3, figsize=(15, 4.2))
    for ax, xs, ys, xl, tt in [
        (axs[0], spls, e_spl, "Source level at the array (dB SPL, 2–14 kHz)", "Sensitivity (0.25 s snapshot)"),
        (axs[1], pos * 1e3, e_pos, "Mic position error, 1σ (mm)", "Assembly tolerance"),
        (axs[2], gains, e_gain, "Mic gain mismatch, 1σ (dB)", "Sensitivity mismatch")]:
        ax.plot(xs, ys, "o-", color=ACC)
        ax.axhline(grid_floor, color="#58a6ff", ls="--", lw=1, label="scan-grid quantisation floor")
        ax.set_xlabel(xl); ax.set_ylabel("Median localisation error (mm)"); ax.set_title(tt)
        ax.grid(alpha=.5); ax.set_ylim(0, max(60, max(ys) * 1.1)); ax.legend()
    RES["robustness"] = {"median_err_mm_vs_spl": dict(zip(map(int, spls), np.round(e_spl, 1).tolist())),
                         "median_err_mm_vs_pos_err_mm": dict(zip((pos * 1e3).tolist(), np.round(e_pos, 1).tolist())),
                         "median_err_mm_vs_gain_err_db": dict(zip(gains, np.round(e_gain, 1).tolist()))}
    fig.suptitle("Monte-Carlo robustness: one source at a random position, 1 m away, mic self-noise 29.7 dB SPL", fontsize=12, y=1.0)
    fig.tight_layout()
    fig.savefig(IMG / "04_robustness.png", dpi=130)
    plt.close(fig)


# ------------------------------------------------------------------ 5. demo video
def draw_scene(ax):
    """A stylised plant-room wall. Purely illustrative background for the simulated overlay."""
    ax.set_xlim(-0.75, 0.75); ax.set_ylim(-0.5, 0.5); ax.set_aspect("equal"); ax.axis("off")
    ax.add_patch(Rectangle((-0.75, -0.5), 1.5, 1.0, fc="#1b2330", ec="none"))
    ax.add_patch(Rectangle((-0.75, -0.5), 1.5, 0.12, fc="#141a24", ec="none"))
    pipe = dict(fc="#5d6b7c", ec="#2b3440", lw=1.2)
    ax.add_patch(Rectangle((-0.75, 0.10), 1.5, 0.05, **pipe))                 # horizontal air line
    ax.add_patch(Rectangle((0.26, -0.38), 0.045, 0.50, **pipe))               # drop leg
    for xj in (-0.45, -0.05, 0.28):
        ax.add_patch(Rectangle((xj - 0.012, 0.085), 0.024, 0.08, fc="#8b98a8", ec="#2b3440"))   # flanges
    ax.add_patch(FancyBboxPatch((-0.42, -0.36), 0.36, 0.26, boxstyle="round,pad=0.01", fc="#3b4a5e", ec="#2b3440", lw=1.5))
    ax.add_patch(Circle((-0.24, -0.23), 0.085, fc="#2a3646", ec="#8b98a8", lw=1.5))        # motor end bell
    ax.add_patch(Circle((-0.24, -0.23), 0.018, fc="#8b98a8", ec="none"))
    ax.add_patch(Rectangle((-0.46, -0.40), 0.44, 0.04, fc="#2b3440", ec="none"))
    ax.add_patch(FancyBboxPatch((0.45, -0.30), 0.2, 0.3, boxstyle="round,pad=0.01", fc="#31405a", ec="#2b3440", lw=1.5))
    for k in range(3):
        ax.add_patch(Circle((0.50 + 0.05 * k, -0.06), 0.012, fc=["#7ee787", "#f5a524", "#ff7b72"][k], ec="none"))


def video():
    import imageio.v2 as imageio
    from scipy.ndimage import gaussian_filter
    n = 91
    xs = np.linspace(-0.75, 0.75, n)
    ys = np.linspace(-0.5, 0.5, 61)
    gx, gy = np.meshgrid(xs, ys)
    pts = np.c_[gx.ravel(), gy.ravel(), np.full(gx.size, Z)]
    rng = np.random.default_rng(5)
    frames, nfr, fps = [], 150, 15
    for k in range(nfr):
        t = k / nfr
        src = []
        if t > 0.12:                                           # leak at the flange opens up
            src.append(dict(pos=(0.28, 0.125, Z), spl=58 * min(1, (t - 0.12) / 0.08), band=(4000, 14000)))
        if 0.45 < t < 0.95:                                    # motor bearing fault fades in
            src.append(dict(pos=(-0.24, -0.23, Z), spl=54, band=(2000, 8000)))
        src.append(dict(pos=(0.9 - 2.4 * t, -1.2, 1.6), spl=38, band=(2000, 6000)))   # passing background noise, out of view
        x = core.int16_to_pa(core.pa_to_int16(core.synth(MICS, src, 1 / fps, rng=rng, gain_err_db=0.5)))
        m = core.broadband_map(x, MICS, pts, "clean", nfft=256, stride=3, n_iter=12)
        m = gaussian_filter(m.reshape(len(ys), n), 2.0) * (2 * np.pi * 2.0 ** 2)
        d = core.db_spl(m)
        fig = plt.figure(figsize=(9.6, 6.4), dpi=100)
        ax = fig.add_axes([0, 0, 1, 1])
        draw_scene(ax)
        peak = d.max()
        thr = 45.0                                              # display floor, dB
        if peak > thr:
            alpha = np.clip((d - (peak - 10)) / 10, 0, 1) ** 0.8 * 0.85
            alpha[d < thr] = 0
            ax.imshow(d, origin="lower", extent=[-0.75, 0.75, -0.5, 0.5], cmap="turbo", alpha=alpha,
                      vmin=peak - 10, vmax=peak, interpolation="bilinear", zorder=5)
            j = np.unravel_index(np.argmax(d), d.shape)
            ax.plot(xs[j[1]], ys[j[0]], "+", color="w", ms=14, mew=1.6, zorder=6)
            ax.text(xs[j[1]] + 0.03, ys[j[0]] + 0.03, f"{peak:.0f} dB", color="w", fontsize=11, weight="bold", zorder=6)
        ax.text(-0.73, 0.455, "DhwaniCam", color="w", fontsize=15, weight="bold", zorder=7)
        ax.text(-0.73, 0.415, "16-mic acoustic camera · CLEAN-SC · 2–14 kHz · 1 m", color="#c9d1d9", fontsize=9, zorder=7)
        ax.text(0.73, -0.485, "SIMULATION — synthetic scene, real DSP pipeline on 16-bit packets", color="#f5a524",
                fontsize=8.5, ha="right", zorder=7)
        fig.canvas.draw()
        frames.append(np.asarray(fig.canvas.buffer_rgba())[..., :3].copy())
        plt.close(fig)
    imageio.mimsave(MEDIA / "demo.mp4", frames, fps=fps, quality=8, macro_block_size=16)
    imageio.mimsave(MEDIA / "demo.gif", [f[::2, ::2] for f in frames[::2]], duration=2 / fps, loop=0)
    imageio.imwrite(IMG / "05_demo_frame.png", frames[int(nfr * 0.7)])


if __name__ == "__main__":
    which = sys.argv[1:] or ["geometry", "resolution", "algorithms", "robustness", "video"]
    for w in which:
        {"geometry": fig_geometry, "resolution": fig_resolution, "algorithms": fig_algorithms,
         "robustness": fig_robustness, "video": video}[w]()
        print("done", w, flush=True)
    p = ROOT / "sim" / "results.json"
    old = json.loads(p.read_text()) if p.exists() else {}
    old.update(RES)
    p.write_text(json.dumps(old, indent=1))
