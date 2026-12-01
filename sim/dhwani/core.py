"""DhwaniCam core DSP.

Shared by the simulation, the host viewer and the tests, so the algorithm that is
validated in simulation is byte-for-byte the one that will process real packets.

Conventions
-----------
* Array lies in the z = 0 plane, looking along +z. Units: metres, pascals, hertz.
* Time convention e^{+j w t}: a propagation delay tau multiplies the spectrum by e^{-j w tau}.
* A[g, i] is the transfer function from focus point g to mic i, referenced to the
  array centre:  A = (d0 / d_i) * exp(-j k (d_i - d0)).
"""
from __future__ import annotations

import numpy as np

C = 343.0                 # speed of sound, m/s (20 degC)
FS = 31250.0              # Hz. 160 MHz / 5 / 4 / 256: integer dividers on ESP32-S3; PDM clock = 64*FS = 2.0 MHz
NMIC = 16
P_REF = 20e-6             # Pa
# SPH0641LU4H-1: -26 dBFS for a 94 dB SPL (1 Pa rms) sine. 0 dBFS = full-scale sine,
# so 1 Pa *peak* maps to 10^(-26/20) / sqrt(2) of full scale.
SENS_FS_PER_PA = 10 ** (-26 / 20) / np.sqrt(2)
MIC_EIN_DBSPL = 29.7     # equivalent input noise: 94 dB SPL - 64.3 dBA SNR (SPH0641LU4H-1)


# ----------------------------------------------------------------------------- geometry
def vogel_array(n=NMIC, r_min=0.020, r_max=0.075, angle_deg=137.508, power=0.5):
    """Vogel (sunflower) spiral with a hole in the middle for the camera."""
    k = np.arange(n)
    r = r_min + (r_max - r_min) * ((k + 0.5) / n) ** power
    th = np.deg2rad(angle_deg) * k
    return np.c_[r * np.cos(th), r * np.sin(th)]


def grid_array(n_side=4, pitch=0.040):
    a = (np.arange(n_side) - (n_side - 1) / 2) * pitch
    x, y = np.meshgrid(a, a)
    return np.c_[x.ravel(), y.ravel()]


def ring_array(n=NMIC, radius=0.075):
    th = 2 * np.pi * np.arange(n) / n
    return np.c_[radius * np.cos(th), radius * np.sin(th)]


def min_spacing(m):
    d = np.linalg.norm(m[:, None] - m[None], axis=2)
    return d[np.triu_indices(len(m), 1)].min()


def scan_plane(z=1.0, half=0.75, n=61):
    a = np.linspace(-half, half, n)
    x, y = np.meshgrid(a, a)
    return np.c_[x.ravel(), y.ravel(), np.full(x.size, z)], a


# ----------------------------------------------------------------------------- steering
def transfer(mics, pts, f):
    """A[g, i]: point g -> mic i, relative to the array centre. mics (N,2), pts (G,3)."""
    m3 = np.c_[mics, np.zeros(len(mics))]
    d = np.linalg.norm(pts[:, None, :] - m3[None, :, :], axis=2)
    d0 = np.linalg.norm(pts, axis=1)[:, None]
    return (d0 / d) * np.exp(-1j * (2 * np.pi * f / C) * (d - d0))


def psf(mics, pts, src, f):
    """Delay-and-sum point-spread function (linear power, peak = 1 at the source)."""
    A = transfer(mics, pts, f)
    a = transfer(mics, np.atleast_2d(src), f)[0]
    W = A / np.sum(np.abs(A) ** 2, axis=1, keepdims=True)
    return np.abs(W.conj() @ a) ** 2


# ----------------------------------------------------------------------------- beamformers
def das(Cm, A, diag_removal=True):
    """Conventional (delay-and-sum) beamformer. Returns source power at array centre, Pa^2."""
    n2 = np.sum(np.abs(A) ** 2, axis=1, keepdims=True)
    W = A / n2
    if diag_removal:  # drops uncorrelated self-noise / wind noise sitting on the CSM diagonal
        Cm = Cm - np.diag(np.diag(Cm))
        norm = 1 - np.sum(np.abs(A) ** 4, axis=1) / n2[:, 0] ** 2
    else:
        norm = 1.0
    b = np.einsum("gi,ij,gj->g", W.conj(), Cm, W).real / norm
    return np.maximum(b, 0.0)


def mvdr(Cm, A, loading=1e-2):
    """Capon / MVDR with diagonal loading (relative to mean channel power)."""
    n = Cm.shape[0]
    Ci = np.linalg.inv(Cm + loading * np.trace(Cm).real / n * np.eye(n))
    den = np.einsum("gi,ij,gj->g", A.conj(), Ci, A).real
    return 1.0 / np.maximum(den, 1e-30)


def clean_sc(Cm, A, n_iter=40, loop_gain=0.6):
    """CLEAN-SC deconvolution (Sijtsma, 2007). Returns a sparse 'clean' power map, Pa^2."""
    W = A / np.sum(np.abs(A) ** 2, axis=1, keepdims=True)
    D = Cm.astype(complex).copy()
    out = np.zeros(len(A))
    for _ in range(n_iter):
        b = np.einsum("gi,ij,gj->g", W.conj(), D, W).real
        j = int(np.argmax(b))
        pmax = b[j]
        if pmax <= 0:
            break
        h = D @ W[j] / pmax                     # coherent source component
        Dn = D - loop_gain * pmax * np.outer(h, h.conj())
        if np.linalg.norm(Dn) >= np.linalg.norm(D):
            break
        out[j] += loop_gain * pmax
        D = Dn
    return out


# ----------------------------------------------------------------------------- signals
def csm(x, fs=FS, nfft=512, band=(2000.0, 14000.0)):
    """Welch cross-spectral matrices. x: (samples, N) in Pa.

    Returns (freqs, C[f, N, N]) scaled so that sum_f trace(C)/N = in-band mean-square pressure.
    """
    hop = nfft // 2
    w = np.hanning(nfft)
    nfr = (len(x) - nfft) // hop + 1
    idx = np.arange(nfft)[None, :] + hop * np.arange(nfr)[:, None]
    X = np.fft.rfft(x[idx] * w[None, :, None], axis=1)       # (frames, bins, N)
    f = np.fft.rfftfreq(nfft, 1 / fs)
    sel = (f >= band[0]) & (f <= band[1])
    X = X[:, sel, :]
    Cm = np.einsum("tfi,tfj->fij", X, X.conj()) / nfr
    return f[sel], Cm * 2.0 / (nfft * np.sum(w ** 2))


def broadband_map(x, mics, pts, method="das", fs=FS, nfft=512, band=(2000.0, 14000.0), stride=1, **kw):
    """Sum narrowband maps across the band. Returns Pa^2 per grid point."""
    f, Cm = csm(x, fs, nfft, band)
    fn = {"das": das, "mvdr": mvdr, "clean": clean_sc}[method]
    out = np.zeros(len(pts))
    for k in range(0, len(f), stride):
        out += fn(Cm[k], transfer(mics, pts, f[k]), **kw) * stride
    return out


def synth(mics, sources, dur, fs=FS, rng=None, self_noise_spl=MIC_EIN_DBSPL,
          gain_err_db=0.0, pos_err_m=0.0):
    """Synthesise mic pressures (Pa) for point sources with exact fractional delays.

    sources: list of dicts {pos:(x,y,z), spl: dB SPL at array centre,
                            kind:'noise'|'tone', band:(lo,hi) | f: Hz}
    Imperfections: per-mic gain error (dB, 1 sigma) and position error (m, 1 sigma).
    """
    rng = rng or np.random.default_rng(0)
    n = int(round(dur * fs))
    f = np.fft.rfftfreq(n, 1 / fs)
    t = np.arange(n) / fs
    true_m = mics + rng.normal(0, pos_err_m, mics.shape) if pos_err_m else mics
    m3 = np.c_[true_m, np.zeros(len(mics))]
    X = np.zeros((len(f), len(mics)), complex)
    for s in sources:
        if s.get("kind", "noise") == "tone":
            sig = np.sqrt(2) * np.sin(2 * np.pi * s["f"] * t + rng.uniform(0, 2 * np.pi))
        else:
            S = np.fft.rfft(rng.normal(size=n))
            lo, hi = s.get("band", (2000.0, 14000.0))
            S[(f < lo) | (f > hi)] = 0
            sig = np.fft.irfft(S, n)
            sig /= sig.std()
        sig *= P_REF * 10 ** (s["spl"] / 20)
        p = np.asarray(s["pos"], float)
        d = np.linalg.norm(p[None, :] - m3, axis=1)
        d0 = np.linalg.norm(p)
        X += np.fft.rfft(sig)[:, None] * (d0 / d)[None, :] * np.exp(-2j * np.pi * f[:, None] * (d - d0)[None, :] / C)
    x = np.fft.irfft(X, n, axis=0)
    x += rng.normal(0, P_REF * 10 ** (self_noise_spl / 20), x.shape)
    if gain_err_db:
        x *= 10 ** (rng.normal(0, gain_err_db, len(mics)) / 20)[None, :]
    return x


# ----------------------------------------------------------------------------- wire format
def pa_to_int16(x):
    """What the firmware sends: top 16 bits of the mic's 24-bit word."""
    return np.clip(np.round(x * SENS_FS_PER_PA * 32768), -32768, 32767).astype("<i2")


def int16_to_pa(q):
    return q.astype(np.float64) / 32768 / SENS_FS_PER_PA


def db_spl(p2):
    return 10 * np.log10(np.maximum(p2, 1e-30) / P_REF ** 2)
