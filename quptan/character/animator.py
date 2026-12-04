"""Emotion state machine: picks the face, body motion and effect for every frame."""
from __future__ import annotations

import math
import random
import time

from PySide6.QtCore import QObject, Signal

EMOTIONS = ['idle', 'happy', 'excited', 'sad', 'concerned', 'thinking', 'working',
            'surprised', 'confused', 'sleepy', 'asleep', 'listening']


def _motion(kind: str, t: float, since: float) -> dict:
    """Body transform for a motion type. t = seconds running, since = seconds in this state."""
    m = dict(dx=0.0, dy=0.0, rot=0.0, sx=1.0, sy=1.0)
    tau = 2 * math.pi
    if kind in ('breathe', 'breathe_fast', 'breathe_slow'):
        period = {'breathe': 3.6, 'breathe_fast': 2.2, 'breathe_slow': 5.2}[kind]
        b = math.sin(tau * t / period)
        m['sy'] = 1 + 0.007 * b
        m['sx'] = 1 - 0.002 * b
        m['rot'] = 0.35 * math.sin(tau * t / (period * 2.3))
        if kind == 'breathe_slow':
            m['rot'] += 1.2
    elif kind == 'bounce_soft':
        h = abs(math.sin(tau * t * 0.8))
        m['dy'] = -0.012 * h
        m['sy'] = 1 + 0.01 * h
    elif kind == 'hop':
        ph = (t * 1.4) % 1.0
        h = math.sin(math.pi * ph)
        m['dy'] = -0.045 * h
        land = max(0.0, 1 - ph * 6) + max(0.0, (ph - 0.88) * 8)
        m['sy'] = 1 + 0.02 * h - 0.025 * min(1, land)
        m['sx'] = 1 + 0.02 * min(1, land)
        m['rot'] = 2.5 * math.sin(tau * t * 0.7)
    elif kind == 'droop':
        m['sy'] = 0.985 + 0.004 * math.sin(tau * t / 4.5)
        m['rot'] = -1.6
        m['dy'] = 0.004
    elif kind == 'sway':
        m['rot'] = 2.2 * math.sin(tau * t / 3.2)
        m['sy'] = 1 + 0.005 * math.sin(tau * t / 3.6)
    elif kind == 'tilt':
        m['rot'] = 4.0 + 1.0 * math.sin(tau * t / 2.4)
    elif kind == 'jolt':
        e = math.exp(-6 * since)
        m['dx'] = 0.012 * math.sin(45 * since) * e
        m['dy'] = -0.02 * math.exp(-9 * since)
        m['sy'] = 1 + 0.004 * math.sin(tau * t / 3.6)
    elif kind == 'lean':
        m['rot'] = -2.2 + 0.6 * math.sin(tau * t / 3.0)
        m['sy'] = 1 + 0.006 * math.sin(tau * t / 3.6)
    elif kind == 'shake':
        m['dx'] = 0.01 * math.sin(30 * since) * math.exp(-3 * since)
    return m


class Animator(QObject):
    changed = Signal()
    emotionChanged = Signal(str)

    def __init__(self, rig, parent=None):
        super().__init__(parent)
        self.rig = rig
        self.state = 'idle'
        self.talking = False
        self.t0 = time.monotonic()
        self.state_since = self.t0
        self.revert_at: float | None = None
        self.next_blink = self.t0 + random.uniform(2, 5)
        self.blink_until = 0.0
        self.talk_index = 0
        self.next_talk = 0.0
        self.cur = dict(dx=0.0, dy=0.0, rot=0.0, sx=1.0, sy=1.0)
        self.animations_enabled = True
        self.intensity = 1.0
        self.music = None   # MusicReactor, set by the app

    # ---- control ----
    def set_emotion(self, name: str, hold: float | None = None):
        """Switch emotion. hold = seconds before returning to idle (None = stay)."""
        if name not in self.rig.states:
            name = 'idle'
        now = time.monotonic()
        if name != self.state:
            self.state = name
            self.state_since = now
            self.emotionChanged.emit(name)
        self.revert_at = now + hold if hold else None

    def set_talking(self, on: bool):
        self.talking = on
        if not on:
            self.talk_index = 0

    # ---- per frame ----
    def tick(self) -> tuple[dict, dict, list, float, dict]:
        """Returns (face, transform, [(effect, alpha)], seconds in state, extras for overlays)."""
        now = time.monotonic()
        if self.revert_at and now >= self.revert_at:
            self.revert_at = None
            self.set_emotion('idle')
        spec = self.rig.states.get(self.state, self.rig.states.get('idle', {}))
        face = {k: v for k, v in spec.get('face', {}).items()}
        effects = [(spec['effect'], 1.0)] if spec.get('effect') else []
        extras: dict = {}
        # music is the base layer: it shows whenever no other emotion is in charge
        mus = self.music.frame(now) if self.music else None
        music_motion = None
        if mus and self.state == 'idle':
            face = dict(mus['face'])
            effects = list(mus['effects'])
            music_motion = mus['transform']
            extras = {'tint': mus['tint'], 'tears': mus['tears'], 'blush': mus['blush'],
                      'drop_time': mus['drop_time'], 'phase': mus['phase'], 'mood': mus['mood']}
            spec = dict(spec, blink='eyes' not in face)
        elif mus:  # another emotion is showing: keep the music's tears/blush faintly so it doesn't jump
            extras = {'tears': mus['tears'] * 0.5, 'blush': mus['blush'] * 0.5}
        # blinking
        if spec.get('blink', True) and self.animations_enabled:
            if now >= self.next_blink:
                self.blink_until = now + 0.13
                self.next_blink = now + random.uniform(2.5, 6.0)
                if random.random() < 0.15:  # occasional double blink
                    self.next_blink = now + 0.35
            if now < self.blink_until:
                face['eyes'] = 'closed'
        # talking mouth
        if self.talking:
            if now >= self.next_talk:
                self.talk_index = (self.talk_index + 1) % len(self.rig.talk_cycle)
                self.next_talk = now + random.uniform(0.08, 0.16)
            face['mouth'] = self.rig.talk_cycle[self.talk_index]
        # motion
        target = _motion(spec.get('motion', 'breathe'), now - self.t0, now - self.state_since)
        if music_motion is not None:
            breath = target
            target = dict(music_motion)
            target['sy'] *= breath['sy']
        if self.talking:
            target['dy'] += -0.002 * abs(math.sin(now * 9))
        if not self.animations_enabled:
            target = dict(dx=0.0, dy=0.0, rot=0.0, sx=1.0, sy=1.0)
        k = 0.35 if spec.get('motion') in ('jolt', 'hop', 'shake') else 0.18
        if music_motion is not None:
            k = 0.55  # follow the beat closely
        for key, v in target.items():
            base = 1.0 if key in ('sx', 'sy') else 0.0
            v = base + (v - base) * self.intensity
            self.cur[key] += (v - self.cur[key]) * k
        return face, dict(self.cur), effects, now - self.state_since, extras
