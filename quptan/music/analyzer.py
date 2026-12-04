"""Real-time beat, tempo and energy tracking from audio samples (pure numpy, no I/O).

Feed it mono float blocks with the wall-clock time at the end of each block. It keeps:
  bpm, tempo_conf, locked     tempo estimate (autocorrelation of an onset envelope)
  beat_phase(now)             0..1 position inside the current beat, predicted forward
  level                       0..1 loudness normalised to this track (not absolute volume)
  silent                      no sound playing
  drops                       count of detected energy drops (quiet -> loud jumps)
"""
from __future__ import annotations

import math
import threading
from collections import deque

import numpy as np


class BeatAnalyzer:
    MIN_BPM, MAX_BPM = 70.0, 185.0

    def __init__(self, sr: int = 48000, hop: int = 512, win: int = 1024, history_s: float = 8.0):
        self.sr, self.hop, self.win = sr, hop, win
        self.fps = sr / hop
        self.hist = int(history_s * self.fps)
        self._lock = threading.Lock()
        self._window = np.hanning(win).astype(np.float32)
        self.reset()

    # ------------------------------------------------------------------ state
    def reset(self):
        with self._lock:
            self._buf = np.zeros(0, dtype=np.float32)
            self._prev_mag = None
            self.onset = deque(maxlen=self.hist)
            self.bass = deque(maxlen=self.hist)
            self._prev_bass = 0.0
            self._lvl_max = 1e-6
            self._lvl_floor = None
            self.energy = deque(maxlen=self.hist)
            self.frame_times: deque = deque(maxlen=self.hist)
            self.frames = 0
            self.bpm = 0.0
            self.tempo_conf = 0.0
            self.locked = False
            self._cand_bpm, self._cand_count = 0.0, 0
            self.period_s = 0.0
            self.last_beat_wall = 0.0
            self.level = 0.0
            self._e_smooth = 0.0
            self._e_max = 1e-6
            self._e_floor = None
            self.silent = True
            self._silent_frames = 0
            self.drops = 0
            self.last_drop_wall = -1e9
            self._since_update = 0

    # ------------------------------------------------------------------ input
    def feed(self, block: np.ndarray, wall_end: float):
        """block: mono float32 samples in -1..1; wall_end: time.monotonic() at the block's last sample."""
        with self._lock:
            x = np.asarray(block, dtype=np.float32).ravel()
            self._buf = np.concatenate([self._buf, x])
            n_frames = max(0, (len(self._buf) - self.win) // self.hop + 1)
            if n_frames == 0:
                return
            # wall time of each frame centre
            total = len(self._buf)
            for i in range(n_frames):
                start = i * self.hop
                frame = self._buf[start:start + self.win]
                t_frame = wall_end - (total - (start + self.win // 2)) / self.sr
                self._process(frame, t_frame)
            self._buf = self._buf[n_frames * self.hop:]

    def _process(self, frame: np.ndarray, t: float):
        mag = np.abs(np.fft.rfft(frame * self._window))
        rms = float(np.sqrt(np.mean(frame * frame)))
        # spectral flux, weighted toward bass/low-mids where beats live
        logmag = np.log1p(mag * 10.0)
        if self._prev_mag is None:
            flux = 0.0
        else:
            d = logmag - self._prev_mag
            d[d < 0] = 0
            nb = len(d)
            weights = np.ones(nb, dtype=np.float32)
            weights[: max(1, nb // 12)] = 2.0  # roughly < 2 kHz at 48 kHz/1024
            flux = float(np.dot(d, weights) / nb)
        self._prev_mag = logmag
        # bass (kick) onset, used to place the beat: roughly 40-200 Hz
        nb_all = len(mag)
        hi = max(2, int(200 * self.win / self.sr) + 1)
        bass_e = float(np.log1p(mag[1:hi].sum()))
        self.bass.append(max(0.0, bass_e - self._prev_bass))
        self._prev_bass = bass_e
        self.onset.append(flux)
        self.energy.append(rms)
        self.frame_times.append(t)
        self.frames += 1

        # silence
        if rms < 2e-4:
            self._silent_frames += 1
        else:
            self._silent_frames = 0
        self.silent = self._silent_frames > self.fps * 1.5

        # per-track normalised loudness, from 1-second RMS windows
        win1 = int(self.fps)
        if len(self.energy) >= win1 and not self.silent:
            e1 = float(np.sqrt(np.mean(np.square(np.asarray(list(self.energy)[-win1:])))))
            self._e_smooth = e1
            self._lvl_max = max(self._lvl_max * 0.99997, e1)
            self._lvl_floor = e1 if self._lvl_floor is None else min(self._lvl_floor * 1.0001 + 1e-7, e1)
            span = max(1e-6, self._lvl_max - self._lvl_floor)
            # until the track has shown some dynamics, report a middling level
            dyn = self._lvl_max / max(self._lvl_floor, 1e-6)
            raw = (e1 - self._lvl_floor) / span
            self.level = float(np.clip(raw if dyn > 1.6 else 0.5, 0, 1))
        elif self.silent:
            self.level *= 0.97

        # drop: short-term energy jumps well above the recent average
        if self.frames > self.fps * 4 and not self.silent:
            e = np.asarray(self.energy)
            short = e[-int(self.fps * 0.4):].mean()
            medium = e[-int(self.fps * 6):-int(self.fps * 0.4)].mean() if len(e) > self.fps * 1.2 else short
            if short > 1.8 * medium and self.level > 0.55 and t - self.last_drop_wall > 8.0:
                self.drops += 1
                self.last_drop_wall = t

        self._since_update += 1
        if self._since_update >= int(self.fps * 0.5) and len(self.onset) > self.fps * 4:
            self._since_update = 0
            self._update_tempo()

    # ------------------------------------------------------------------ tempo + phase
    def _update_tempo(self):
        o = np.asarray(self.onset, dtype=np.float64)
        o = o - o.mean()
        if not np.any(o):
            return
        n = len(o)
        f = np.fft.rfft(o, 2 * n)
        ac = np.fft.irfft(f * np.conj(f))[:n]
        ac /= ac[0] + 1e-12
        lag_min = int(self.fps * 60 / self.MAX_BPM)
        lag_max = int(self.fps * 60 / self.MIN_BPM)
        lags = np.arange(lag_min, min(lag_max, n - 1))
        if len(lags) < 3:
            return
        bpms = 60 * self.fps / lags
        # a beat period rarely lands on a whole number of frames: take the best of neighbouring lags
        acp = ac.copy()
        acp[1:-1] = np.maximum(np.maximum(ac[:-2], ac[1:-1]), ac[2:])
        # prefer common tempos (log-gaussian around 118 BPM), and reward agreement at 2x lag
        prior = np.exp(-0.5 * (np.log2(bpms / 118.0) / 0.9) ** 2)
        score = acp[lags] * prior
        double = np.array([acp[min(2 * l, n - 1)] for l in lags])
        score = score + 0.5 * np.clip(double, 0, None) * prior
        i = int(np.argmax(score))
        # parabolic refinement for sub-frame lag precision
        if 0 < i < len(lags) - 1:
            y0, y1, y2 = score[i - 1], score[i], score[i + 1]
            den = (y0 - 2 * y1 + y2)
            shift = 0.5 * (y0 - y2) / den if den else 0.0
        else:
            shift = 0.0
        lag = lags[i] + float(np.clip(shift, -0.5, 0.5))
        bpm = 60 * self.fps / lag
        conf = float(np.clip(ac[lags[i]] / (np.mean(np.abs(ac[lags])) * 4 + 1e-9), 0, 1))

        # hysteresis: only move to a clearly different tempo after it repeats
        if self.bpm == 0 or abs(bpm - self.bpm) / self.bpm < 0.04:
            self.bpm = bpm if self.bpm == 0 else self.bpm * 0.7 + bpm * 0.3
            self._cand_count = 0
        else:
            if abs(bpm - self._cand_bpm) / max(self._cand_bpm, 1) < 0.04:
                self._cand_count += 1
            else:
                self._cand_bpm, self._cand_count = bpm, 1
            if self._cand_count >= 3:
                self.bpm, self._cand_count = bpm, 0
        self.tempo_conf = self.tempo_conf * 0.6 + conf * 0.4
        self.locked = self.tempo_conf > 0.25 and not self.silent
        self.period_s = 60.0 / self.bpm
        self._update_phase()

    def _update_phase(self):
        """Find where beats fall: the comb offset that best lines up with recent onsets."""
        full = np.asarray(self.onset, dtype=np.float64)
        bass = np.asarray(self.bass, dtype=np.float64)
        norm = lambda v: v / (v.max() + 1e-12)
        o = 2.0 * norm(bass) + 0.5 * norm(full) if bass.sum() > 1e-6 else full
        times = np.asarray(self.frame_times)
        p = self.period_s * self.fps
        span = int(min(len(o), self.fps * 4))
        recent, rt = o[-span:], times[-span:]
        best, best_off = -1.0, 0
        steps = max(4, int(p))
        for off in range(steps):
            idx = np.arange(span - 1 - off, -1, -p).astype(int)
            s = recent[idx].sum()
            if s > best:
                best, best_off = s, off
        self.last_beat_wall = float(rt[span - 1 - best_off])

    # ------------------------------------------------------------------ queries
    def beat_phase(self, now: float) -> float:
        """0 at a beat, rising to 1 just before the next. Predicts forward from the last fitted beat."""
        if not self.period_s:
            return 0.0
        return ((now - self.last_beat_wall) / self.period_s) % 1.0

    def snapshot(self, now: float) -> dict:
        return {'bpm': round(self.bpm, 1), 'conf': round(self.tempo_conf, 2), 'locked': self.locked,
                'phase': self.beat_phase(now), 'level': round(self.level, 2), 'silent': self.silent,
                'drops': self.drops, 'last_drop': self.last_drop_wall}
