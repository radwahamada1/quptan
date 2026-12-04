"""Beat analyzer on synthetic tracks with known tempo (no sound played)."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from quptan.music.analyzer import BeatAnalyzer

SR = 48000


def synth(bpm, seconds, intro_s=10.0, offset=0.1, seed=1):
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    t = np.arange(n) / SR
    x = 0.01 * rng.standard_normal(n).astype(np.float32)       # room noise
    x += 0.03 * np.sin(2 * np.pi * 220 * t).astype(np.float32)  # pad
    period = 60.0 / bpm
    kick_len = int(0.12 * SR)
    kt = np.arange(kick_len) / SR
    kick = (np.sin(2 * np.pi * (110 * np.exp(-kt * 18)) * kt) * np.exp(-kt * 25)).astype(np.float32)
    beats = np.arange(offset, seconds, period)
    for b in beats:
        i = int(b * SR)
        quiet = b < intro_s or 22.0 <= b < 26.0   # quiet intro and a quiet break
        amp = 0.08 if quiet else 0.7
        seg = kick[: max(0, min(kick_len, n - i))]
        x[i:i + len(seg)] += amp * seg
        if not quiet:  # off-beat hats in the loud parts
            j = int((b + period / 2) * SR)
            h = (0.15 * rng.standard_normal(int(0.03 * SR)) * np.exp(-np.arange(int(0.03 * SR)) / 300)).astype(np.float32)
            x[j:j + len(h)] += h[: max(0, min(len(h), n - j))]
    return x, beats


def run(bpm, seconds=30.0, intro_s=10.0):
    x, beats = synth(bpm, seconds, intro_s)
    a = BeatAnalyzer(SR)
    levels = {}
    for start in range(0, len(x), 1024):
        blk = x[start:start + 1024]
        a.feed(blk, (start + len(blk)) / SR)
        sec = int((start + len(blk)) / SR)
        levels[sec] = a.level
    # phase error at the beats in the final 5 seconds
    late = beats[(beats > seconds - 3)]
    errs = []
    for b in late:
        ph = a.beat_phase(b)
        errs.append(min(ph, 1 - ph) * a.period_s)
    return a, levels, float(np.median(errs))


def test_tempo_phase_energy():
    for bpm in (92, 128, 150):
        a, levels, err = run(bpm)
        print(f'{bpm} BPM -> estimated {a.bpm:.1f}, conf {a.tempo_conf:.2f}, locked {a.locked}, phase error {err * 1000:.0f} ms, '
              f'level loud {levels[20]:.2f} / quiet break {levels[25]:.2f} / loud again {levels[29]:.2f}, drops {a.drops}')
        assert abs(a.bpm - bpm) / bpm < 0.03, a.bpm
        assert a.locked
        assert err < 0.06
        assert levels[25] < 0.4 < 0.6 < levels[20]
        assert levels[29] > 0.6
        assert a.drops >= 1


def test_silence():
    a = BeatAnalyzer(SR)
    z = np.zeros(1024, np.float32)
    for i in range(200):
        a.feed(z, (i + 1) * 1024 / SR)
    assert a.silent and not a.locked


if __name__ == '__main__':
    test_tempo_phase_energy()
    test_silence()
    print('PASS music analyzer')
