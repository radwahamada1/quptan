"""Turns (song mood, beat, loudness) into Quptan's music layer for every frame.

The layer sits *under* the emotion system: chatting, working or listening override it, and when
those end she falls back into the music instead of idle.
"""
from __future__ import annotations

import colorsys
import math
import random
import time

DROP_FACE = {'eyes': 'happy', 'mouth': 'smile', 'brows': 'raised'}
SUBTLE_CONF = 0.45   # below this, react only to the beat (no emotional effects)


def bump(p: float, width: float = 0.16) -> float:
    """Peak of 1 right on the beat (p=0/1), falling off quickly."""
    return math.exp(-(p / width) ** 2) + math.exp(-((p - 1) / width) ** 2)


def dance(style: str, p: float, beats: int, inten: float, t: float) -> dict:
    """Body transform for a dance style. p = beat phase 0..1, beats = whole beats so far."""
    m = dict(dx=0.0, dy=0.0, rot=0.0, sx=1.0, sy=1.0)
    b2 = ((beats % 2) + p) / 2          # 0..1 over two beats
    b4 = ((beats % 4) + p) / 4          # 0..1 over four beats
    side = math.sin(math.pi * (beats % 2 + p))  # left/right each beat
    k = bump(p)
    if style == 'bob':
        m['dy'] = 0.006 * inten * k
        m['sy'] = 1 - 0.008 * inten * k
    elif style == 'bounce':
        m['dy'] = -0.022 * inten * abs(math.sin(math.pi * p))
        m['sy'] = 1 - 0.02 * inten * k + 0.008 * inten * abs(math.sin(math.pi * p))
    elif style == 'hop':
        m['dy'] = -0.05 * inten * math.sin(math.pi * b2)
        m['rot'] = 3.0 * inten * math.sin(math.pi * 2 * b4)
        m['sy'] = 1 - 0.025 * inten * bump(b2, 0.08)
    elif style == 'groove':
        m['rot'] = 4.5 * inten * side
        m['dy'] = 0.008 * inten * k
        m['sx'] = 1 + 0.01 * inten * k
    elif style == 'side_step':
        m['dx'] = 0.022 * inten * side
        m['dy'] = -0.012 * inten * abs(math.sin(math.pi * p))
        m['rot'] = -2.0 * inten * side
    elif style == 'droop_sway':
        m['rot'] = -1.6 + 2.0 * inten * math.sin(math.pi * 2 * b4)
        m['sy'] = 0.986
        m['dy'] = 0.004
    elif style in ('gentle_sway', 'heart_sway'):
        m['rot'] = 2.6 * inten * math.sin(math.pi * 2 * b4)
        m['dy'] = -0.004 * inten * (1 - math.cos(math.pi * 2 * b2)) / 2
    elif style == 'slow_sway':
        m['rot'] = 1.8 * inten * math.sin(math.pi * 2 * ((beats % 8) + p) / 8)
        m['sy'] = 1 + 0.004 * math.sin(t * 1.4)
    elif style == 'float':
        m['dy'] = -0.012 * (1 + math.sin(t * 1.8)) / 2
        m['rot'] = 1.5 * math.sin(t * 0.9)
    elif style == 'stomp':
        m['dy'] = 0.014 * inten * k
        m['sy'] = 1 - 0.02 * inten * k
        m['rot'] = 1.8 * inten * (1 if beats % 2 else -1) * k
        m['dx'] = 0.004 * inten * math.sin(t * 40) * k
    return m


class MusicReactor:
    FADE_IN, FADE_OUT = 1.0, 1.6

    def __init__(self, rig):
        self.rig = rig
        self.styles = rig.manifest.get('music', {})
        self.analyzer = None
        self.playing = False
        self.enabled = True
        self.effects_level = 'full'      # full | reduced | off
        self.quiet = False               # "just listen with me": calm, no comments
        self.mood_info = None            # classifier result for the current song
        self.override = None             # user-forced mood for this song
        self.presence = 0.0
        self._last = time.monotonic()
        self._effect_alpha: dict[str, float] = {}
        self._tears = 0.0
        self._blush = 0.0
        self._style_i = 0
        self._style_order: list[str] = []
        self._last_style_switch = 0
        self._drops_seen = 0
        self.drop_time = -1e9
        self.transition = None           # (start, kind)
        self._prev_mood = 'neutral'
        self.song_start = 0.0
        self._fake_beat0 = time.monotonic()

    # ------------------------------------------------------------------ control
    def mood(self) -> str:
        if self.override:
            return self.override
        if not self.mood_info or not self.mood_info.get('is_music', True):
            return 'neutral'
        if self.quiet:
            return 'calm' if self.mood_info.get('mood') not in ('sad',) else 'sad'
        if self.mood_info.get('confidence', 0) < SUBTLE_CONF:
            return 'neutral'
        return self.mood_info.get('mood', 'neutral')

    def set_song(self, info: dict | None):
        old = self.mood()
        self.mood_info = info
        self.override = None
        self.song_start = time.monotonic()
        self._new_song_styles()
        self._start_transition(old, self.mood())

    def set_override(self, mood: str | None):
        old = self.mood()
        self.override = mood
        self._new_song_styles()
        self._start_transition(old, self.mood())

    def _new_song_styles(self):
        st = self.styles.get(self.mood(), self.styles.get('neutral', {}))
        order = list(st.get('dance', ['bob']))
        random.shuffle(order)
        self._style_order = order
        self._style_i = 0
        self._last_style_switch = 0

    def _start_transition(self, old: str, new: str):
        if old == new:
            return
        if old == 'sad' and new != 'sad':
            kind = 'wipe_tears'       # eyes squeeze shut, tears dry, then a little surprise
        elif new == 'sad':
            kind = 'sink'
        else:
            kind = 'switch'
        self.transition = (time.monotonic(), kind)
        self._prev_mood = old

    def is_active(self) -> bool:
        return self.enabled and self.presence > 0.01

    # ------------------------------------------------------------------ per frame
    def frame(self, now: float) -> dict | None:
        dt = max(0.0, min(0.1, now - self._last))
        self._last = now
        target = 1.0 if (self.enabled and self.playing) else 0.0
        rate = dt / (self.FADE_IN if target > self.presence else self.FADE_OUT)
        self.presence += max(-rate, min(rate, target - self.presence))
        if self.presence <= 0.01:
            self._effect_alpha.clear()
            self._tears = self._blush = 0.0
            return None

        mood = self.mood()
        st = self.styles.get(mood, self.styles.get('neutral', {}))
        a = self.analyzer
        snap = a.snapshot(now) if a else {'locked': False, 'level': 0.5, 'phase': 0.0, 'drops': 0, 'silent': True, 'bpm': 0}
        level = snap['level'] if not snap['silent'] else 0.3
        if snap['locked']:
            phase = snap['phase']
            period = 60.0 / max(snap['bpm'], 1)
            beats = int((now - (a.last_beat_wall if a else 0)) / period) if a else 0
        else:  # no tempo yet: sway to an easy 96 BPM
            period = 60 / 96
            x = (now - self._fake_beat0) / period
            phase, beats = x % 1.0, int(x)
        if self.quiet:
            level *= 0.6

        # drops: quiet -> loud jumps (beat drops, choruses)
        if a and snap['drops'] > self._drops_seen:
            self._drops_seen = snap['drops']
            if now - self.song_start > 6:
                self.drop_time = now
        drop_on = now - self.drop_time < 2.5 and mood in ('party', 'happy', 'motivational', 'neutral', 'angry')

        # dance style rotates every 16 beats so she doesn't repeat one move all song
        if beats - self._last_style_switch >= 16 and len(self._style_order) > 1:
            self._last_style_switch = beats
            self._style_i = (self._style_i + 1) % len(self._style_order)
        style = self._style_order[self._style_i] if self._style_order else 'bob'
        if drop_on and mood in ('party', 'happy', 'motivational'):
            style = 'hop'
        inten = self.presence * (0.35 + 0.65 * level)
        if mood == 'neutral':
            inten *= 0.6 if snap['locked'] else 0.3
        transform = dance(style, phase, beats, inten, now)

        # face: quiet parts vs loud parts (choruses), drop excitement
        face = dict(st.get('loud_face', st.get('face', {})) if level > 0.72 else st.get('face', {}))
        if drop_on:
            face = dict(DROP_FACE) if mood != 'angry' else {'brows': 'angry', 'mouth': 'talk_b'}

        # transitions between songs / moods
        tears_target = (0.45 + 0.55 * level) if st.get('tears') else 0.0
        if self.transition:
            t0, kind = self.transition
            el = now - t0
            if kind == 'wipe_tears' and el < 2.2:
                face = {'eyes': 'closed', 'brows': 'worried', 'mouth': 'flat'} if el < 1.1 else {'eyes': 'wide', 'brows': 'raised', 'mouth': 'talk_o'}
                tears_target = 0.0
                transform = dict(dx=0.0, dy=0.0, rot=-2.0 if el < 1.1 else 0.0, sx=1.0, sy=1.0)
            elif kind == 'sink' and el < 1.4:
                face = {'brows': 'worried', 'mouth': 'talk_o'} if el < 0.7 else {'brows': 'worried', 'mouth': 'frown'}
            elif kind == 'switch' and el < 0.7:
                face = {'eyes': 'wide', 'brows': 'raised'}
            elif el >= 2.2:
                self.transition = None

        # smooth tears / blush
        self._tears += (tears_target - self._tears) * min(1, dt * (3 if tears_target < self._tears else 0.8))
        self._blush += (float(st.get('blush', 0.0)) - self._blush) * min(1, dt * 1.5)

        # effects cross-fade in and out
        wanted = list(st.get('effects', []))
        if self.effects_level == 'reduced':
            wanted = wanted[:1]
        elif self.effects_level == 'off' or self.quiet and mood != 'sad':
            wanted = [] if self.effects_level == 'off' else [e for e in wanted if e in ('particles', 'notes')][:1]
        if drop_on and st.get('drop_effect') and self.effects_level == 'full':
            wanted.append(st['drop_effect'])
        if drop_on and 'confetti' not in wanted and self.effects_level == 'full' and mood in ('party', 'happy'):
            wanted.append('confetti')
        for e in set(list(self._effect_alpha) + wanted):
            tgt = self.presence if e in wanted else 0.0
            cur = self._effect_alpha.get(e, 0.0)
            cur += (tgt - cur) * min(1, dt * 2.2)
            if cur < 0.02 and tgt == 0:
                self._effect_alpha.pop(e, None)
            else:
                self._effect_alpha[e] = cur

        # tint: her own pixels only (never paints the empty space around her)
        tint = None
        tspec = st.get('tint')
        if tspec and self.effects_level == 'full':
            if tspec == 'party':
                hue = (beats * 0.17 + phase * 0.05) % 1.0
                r, g, b = colorsys.hsv_to_rgb(hue, 0.85, 1.0)
                tint = (int(r * 255), int(g * 255), int(b * 255), (0.05 + 0.07 * bump(phase, 0.22)) * self.presence)
            else:
                tint = (tspec[0], tspec[1], tspec[2], tspec[3] * self.presence * (0.7 + 0.3 * level))

        return {'face': face, 'transform': transform, 'effects': sorted(self._effect_alpha.items()),
                'tint': tint, 'tears': self._tears * self.presence, 'blush': self._blush * self.presence,
                'phase': phase, 'level': level, 'beats': beats, 'drop_time': self.drop_time, 'mood': mood,
                'locked': snap['locked']}
