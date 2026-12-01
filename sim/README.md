# Simulation

The DSP core and every figure in this repository.

| File | What it does |
|---|---|
| `dhwani/core.py` | Array geometry, steering vectors, cross-spectral matrix, delay-and-sum / MVDR / CLEAN-SC, signal synthesis with exact fractional delays, the 16-bit wire format |
| `optimise_geometry.py` | Random search + hill-climbing for the 16-microphone layout; writes `hardware/mic_positions.json` |
| `run_all.py` | Generates `docs/img/01`–`05` and `docs/media/demo.*`; writes `results.json` |
| `test_core.py` | 4 tests: localisation, level calibration (60 dB in = 60 ± 1 dB out), all algorithms, 16-bit penalty |
| `results.json` | The numbers quoted in the README |

```bash
pip install -r ../requirements.txt
python test_core.py
python run_all.py                    # all figures + video, about 10 minutes
python run_all.py geometry algorithms   # just some of them
```

The host viewer (`host/`) imports this same `core.py`, so the code validated here is the code that would process real packets.

Model limits: free-field point sources, no reflections or diffraction, microphone self-noise as white noise, no microphone phase mismatch (not specified by the manufacturer).
