"""Quptan on the desktop: her window, the director that picks scenes, and the effect layers.

StageCharacter keeps the same interface the app used with the old sticker window (signals,
anim.set_emotion / set_talking, set_char_height, ...), so chat, voice and music keep working.
"""
from __future__ import annotations

import math
import os
import random
import time

from PySide6.QtCore import QObject, QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QPainter, QTransform
from PySide6.QtWidgets import QWidget

from ..tools import winapi
from . import actions as A
from .fx_gpu import GpuFx
from .rig import FEET_Y, Rig
from .scenes import SCENES, Sequencer

SRC_H = 1290.0                        # artwork height from hijab top to soles
W_K, ABOVE_K, BELOW_K = 1.6, 1.45, 0.42  # window size relative to her standing height


class StageCtx:
    """What scenes can see and use."""

    def __init__(self, perf):
        self.perf = perf
        self.r = perf.rig
        self.fx = perf.fx
        self.stopping = False
        self.allow_wander = True
        self.analyzer = None

    @property
    def unit(self):
        return self.perf.char_h / 75.0

    @property
    def floor_y(self):
        return self.perf.floor_y()

    def beat_len(self):
        a = self.analyzer
        if a is not None and a.locked and a.bpm:
            return 60.0 / a.bpm
        return 60.0 / 112

    def beat(self):
        now = time.monotonic()
        a = self.analyzer
        if a is not None and a.locked and a.period_s:
            x = (now - a.last_beat_wall) / a.period_s
        else:
            x = now / (60.0 / 112)
        return x % 1.0, int(math.floor(x))

    def energy(self):
        a = self.analyzer
        if a is None or a.silent:
            return 0.8
        return 0.55 + 0.45 * a.level

    # ---------------------------------------------------------------- where to go
    def _screen(self):
        return self.perf.screen_geom()

    def _active_span(self):
        w = self.perf.user_window
        if not w:
            return None
        rect = winapi.window_rect(w.get('hwnd', 0)) if w.get('hwnd') else None
        if not rect:
            return None
        d = self.perf.devicePixelRatioF()
        return rect[0] / d, rect[2] / d

    def spot(self, kind='wander', offset=0.0) -> float:
        s = self._screen()
        margin = self.perf.char_h * 0.45
        lo, hi = s.left() + margin, s.right() - margin
        pf = self.perf
        if kind == 'near':
            return max(lo, min(hi, pf.x + offset * self.unit))
        span = self._active_span()
        best, best_score = pf.x, -1e9
        for _ in range(16):
            x = random.uniform(lo, hi)
            score = 0.0
            if span:  # keep clear of the middle of the window you're working in
                l, r = span
                mid_l, mid_r = l + (r - l) * 0.2, r - (r - l) * 0.2
                if mid_l < x < mid_r:
                    score -= 3.0
            if kind == 'stage':
                score -= abs(x - (s.left() + s.width() * 0.5)) / s.width()
            elif kind == 'quiet':
                score -= min(abs(x - lo), abs(x - hi)) / s.width() * 2
            dist = abs(x - pf.x) / s.width()
            score -= 0.6 * dist if kind != 'wander' else -0.3 * dist
            if score > best_score:
                best, best_score = x, score
        return best

    def ledge(self):
        """Top edge of a visible window (not the one you're using) she could sit on."""
        s = self._screen()
        d = self.perf.devicePixelRatioF()
        active = (self.perf.user_window or {}).get('hwnd')
        cands = []
        for w in winapi.list_windows():
            if w['hwnd'] == active or w['minimized'] or winapi.is_maximized(w['hwnd']):
                continue
            rect = winapi.window_rect(w['hwnd'])
            if not rect:
                continue
            l, t, r, b = (v / d for v in rect)
            if r - l < self.perf.char_h * 0.9 or t < s.top() + self.perf.char_h * 1.5 or t > self.floor_y - self.perf.char_h * 0.4:
                continue
            x = max(l + self.perf.char_h * 0.3, min(r - self.perf.char_h * 0.3, (l + r) / 2 + random.uniform(-80, 80)))
            if s.left() + 50 < x < s.right() - 50:
                cands.append((x, t, w['hwnd']))
        if not cands:
            return None
        x, t, hwnd = random.choice(cands)
        self.perf.ledge_hwnd = hwnd
        return x, t


class Director(QObject):
    """Chooses what she does: chat reactions > requested scenes > the music's mood > idle."""

    MUSIC_MAP = {'sad': 'sad', 'heartbreak': 'heartbreak', 'romantic': 'romantic', 'happy': 'happy', 'party': 'party',
                 'calm': 'calm', 'motivational': 'motivational', 'angry': 'annoyed', 'nostalgic': 'nostalgic',
                 'dreamy': 'dreamy', 'dark': 'dark', 'neutral': 'neutral'}
    CHAT = {'thinking': 'thinking', 'working': 'working', 'listening': 'listening', 'concerned': 'concerned',
            'excited': 'excited', 'happy': 'greet', 'surprised': 'surprised', 'confused': 'confused',
            'sad': 'concerned', 'sleepy': 'sleepy', 'asleep': 'sleepy'}

    def __init__(self, perf):
        super().__init__(perf)
        self.perf = perf
        self.music = None             # MusicController
        self.reaction = None          # (scene, until or None)
        self.requested = None         # (scene, until)
        self.last_variant = {}
        self.current_key = None
        self.idle_state = 'awake'
        self._drops = 0
        self._hb_key, self._hb = None, False
        self._asking_since = None

    def pick(self, name):
        variants = SCENES.get(name) or SCENES['idle']
        last = self.last_variant.get(name)
        choices = [v for v in variants if v is not last] or variants
        v = random.choice(choices)
        self.last_variant[name] = v
        if name not in ('idle',):
            print(f"[stage] {time.strftime('%H:%M:%S')} scene {name} -> {getattr(v, '__name__', v)}", flush=True)
        return v

    def music_scene(self):
        m = self.music
        if m is None or not m.playing:
            return None
        if m.info is None:
            # still asking the AI about a new song: keep the current music scene for a few seconds
            # instead of a neutral blip, then fall back to neutral if the answer is slow
            if self._asking_since is None:
                self._asking_since = time.monotonic()
            if self.current_key in self.MUSIC_MAP.values() and time.monotonic() - self._asking_since < 8:
                return self.current_key
        else:
            self._asking_since = None
        mood = m.reactor.mood()
        info = m.info or {}
        if mood == 'sad':
            # decide once per song, or she'd flicker between the two every frame
            key = (info.get('reason'), info.get('confidence'))
            if self._hb_key != key:
                self._hb_key = key
                self._hb = info.get('secondary_mood') == 'heartbreak' or (info.get('confidence', 0) >= 0.95 and random.random() < 0.4)
            if self._hb:
                mood = 'heartbreak'
        if mood == 'calm' and (time.localtime().tm_hour >= 23 or time.localtime().tm_hour < 5):
            mood = 'sleepy'
        return self.MUSIC_MAP.get(mood, 'neutral')

    def want(self):
        now = time.monotonic()
        if self.perf.dragging:
            return 'held', True
        if self.reaction:
            name, until = self.reaction
            if until is None or now < until:
                return name, True
            self.reaction = None
        if self.requested:
            name, until = self.requested
            if now < until:
                return name, False
            self.requested = None
        ms = self.music_scene()
        if ms:
            return ms, False
        if self.idle_state in ('sleepy', 'asleep'):
            return 'sleepy', False
        return 'idle', False

    def update(self):
        name, urgent = self.want()
        seq = self.perf.seq
        if name != self.current_key:
            self.current_key = name
            seq.play(name, self.pick(name), urgent=urgent or seq.name in ('held', 'thinking', 'working', 'listening', None))
        elif seq.gen is None:  # a short scene ended on its own: play the base again
            self.current_key = None
            if self.reaction and self.reaction[1] is not None:
                self.reaction = None
        # beat drops: fireworks during upbeat scenes
        m = self.music
        if m is not None and m.playing:
            a = m.watcher.analyzer
            if a.drops > self._drops:
                self._drops = a.drops
                if name in ('party', 'happy', 'motivational'):
                    self.perf.fx.burst('fireworks', 3.0, rate=3.0)
                    self.perf.fx.burst('flash', 0.3)


class AnimFacade:
    """The old animator's interface, so the app doesn't need to change."""

    def __init__(self, perf):
        self.perf = perf
        self.state = 'idle'
        self.music = None
        self.animations_enabled = True
        self.intensity = 1.0

    def set_emotion(self, name: str, hold: float | None = None):
        self.state = name
        d = self.perf.director
        if name not in ('sleepy', 'asleep'):
            d.idle_state = 'awake'
        if name == 'idle':
            d.reaction = None
            return
        scene = d.CHAT.get(name)
        if scene is None:
            return
        if name in ('sleepy', 'asleep'):
            d.idle_state = name
            return
        d.reaction = (scene, time.monotonic() + hold if hold else None)

    def set_talking(self, on: bool):
        self.perf.talking = on


class StageCharacter(QWidget):
    clicked = Signal()
    doubleClicked = Signal()
    menuRequested = Signal(QPoint)
    moved = Signal(QPoint)
    resized = Signal(int)

    def __init__(self, height: int = 380, fps: int = 60):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setWindowTitle('Quptan')
        self.rig = Rig()
        self.rig.states = {k: None for k in ('happy', 'party', 'sad', 'heartbreak', 'romantic', 'calm', 'sleepy',
                                             'surprised', 'annoyed', 'motivational', 'nostalgic', 'gift')}
        self.fx = GpuFx()
        self.fx.on_shown = self._order_layers
        self.char_h = int(height)
        self.x = 800.0
        self.floor = 900.0
        self.lift = 0.0
        self.vy = 0.0
        self.falling = False
        self._fall_target = 900.0
        self.dragging = False
        self.talking = False
        self.user_window = None
        self.ledge_hwnd = None
        self.effects_enabled = True
        self._frame = {'pose': A.stand(0), 'face': {}}
        self._blink_until = 0.0
        self._next_blink = time.monotonic() + 3
        self._talk_i, self._next_talk = 0, 0.0
        self._last = time.monotonic()
        self._drag_off = None
        self._press = None
        self.ctx = StageCtx(self)
        self.seq = Sequencer(self.ctx)
        self.director = Director(self)
        self.anim = AnimFacade(self)
        self._apply_size()
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self._tick)
        self.fx_timer = QTimer(self)
        self.fx_timer.setTimerType(Qt.PreciseTimer)
        self.fx_timer.timeout.connect(self._tick_fx)
        self.fx_timer.start(33)
        self.dir_timer = QTimer(self)
        self.dir_timer.timeout.connect(self.director.update)
        self.dir_timer.start(250)
        self.ledge_timer = QTimer(self)
        self.ledge_timer.timeout.connect(self._check_ledge)
        self.ledge_timer.start(800)
        self.set_fps(fps)

    # ---------------------------------------------------------------- geometry
    @property
    def scale(self):
        return self.char_h / SRC_H

    def _apply_size(self):
        self.fx.u = self.char_h / 75.0
        self.rig.prepare(self.scale * self.devicePixelRatioF())
        self.win_rect = QRect()
        self._place()

    def set_fps(self, fps: int):
        self.timer.start(max(8, int(1000 / max(10, fps))))

    def set_char_height(self, h: int):
        h = max(200, min(800, int(h)))
        if h != self.char_h:
            self.char_h = h
            self._apply_size()
            self.resized.emit(h)

    def screen_geom(self) -> QRect:
        scr = QGuiApplication.screenAt(QPoint(int(self.x), int(self.floor) - 10)) or QGuiApplication.primaryScreen()
        return scr.availableGeometry()

    def floor_y(self) -> float:
        return float(self.screen_geom().bottom())

    def _place(self):
        """Size and move the window to just fit her current pose (smaller window = cheaper frames)."""
        f = getattr(self, '_frame', None)
        if f is None:
            return
        try:
            tfs = self.rig.world(f['pose'])
            b = self.rig.bounds(tfs, self.base_transform(), f['pose'].get('hide', ()))
        except Exception:
            return
        pad = self.char_h * 0.06
        if f.get('held') is not None:
            b = b.united(QRectF(self.x - self.char_h * 0.35, self.floor - self.char_h * 0.95, self.char_h * 0.7, self.char_h * 0.7))
        if f.get('flip') is not None:
            b = QRectF(self.x - self.char_h * 0.6, b.top(), self.char_h * 1.2, b.height())
        need = b.adjusted(-pad, -pad, pad, pad).toAlignedRect()
        cur = self.win_rect
        if cur.isNull() or not cur.contains(need) or cur.width() * cur.height() > 1.7 * need.width() * need.height():
            grow = int(self.char_h * 0.08)
            self.win_rect = need.adjusted(-grow, -grow, grow, grow)
            self.setGeometry(self.win_rect)

    def base_transform(self) -> QTransform:
        """Artwork px -> screen px."""
        s = self.scale
        return QTransform().translate(self.x - 575 * s, self.floor + self.lift - FEET_Y * s).scale(s, s)

    def to_screen(self, q: QPointF):
        return q.x(), q.y()

    def to_screen_src(self, src_pt):
        q = self.base_transform().map(QPointF(*src_pt))
        return q.x(), q.y()

    def screen_to_src(self, sx, sy):
        inv, _ = self.base_transform().inverted()
        q = inv.map(QPointF(sx, sy))
        return q.x(), q.y()

    def body_rect(self) -> QRect:
        """Her body on screen (for placing the chat and bubbles), not the whole window."""
        w = self.char_h * 0.55
        top = self.floor - self.char_h + self.lift
        return QRect(int(self.x - w / 2), int(top), int(w), int(self.char_h))

    # compatibility with the old window API
    def feet_global(self) -> QPoint:
        return QPoint(int(self.x), int(self.floor))

    def move_feet_to(self, pt: QPoint):
        s = self.screen_geom()
        self.x = max(s.left() + 40, min(s.right() - 40, pt.x()))
        self.floor = self.floor_y()
        self._place()

    def head_global(self) -> QPoint:
        return QPoint(int(self.x), int(self.floor - self.char_h * 0.85))

    def keep_on_screen(self):
        s = self.screen_geom()
        self.x = max(s.left() + 40, min(s.right() - 40, self.x))
        self._place()

    def dock_default(self):
        s = self.screen_geom()
        self.x = s.right() - self.char_h * 0.6
        self.floor = self.floor_y()
        self._place()

    def walk_to(self, x: float):
        self.director.requested = None
        from .scenes import walk_to, hold

        def scene(ctx):
            yield walk_to(ctx, x, {})
            yield hold(1.0, lambda lt: A.stand(lt), {'eyes': 'happy', 'mouth': 'smile'})
        self.seq.play('walk', scene, urgent=True)
        self.director.current_key = 'walk'

    def play_scene(self, name: str, seconds: float = 25.0) -> bool:
        if name not in SCENES:
            return False
        self.director.requested = (name, time.monotonic() + seconds)
        return True

    # ---------------------------------------------------------------- per frame
    def _tick(self):
        if not self.isVisible():
            return
        now = time.monotonic()
        dt = min(0.05, now - self._last)
        self._last = now
        if self.falling:
            self.vy += 2600 * dt
            self.floor += self.vy * dt
            target = self._fall_target
            if self.floor >= target:
                self.floor, self.falling, self.vy = target, False, 0.0
                self.director.reaction = ('surprised', now + 1.5)
        self._frame = self.seq.update(dt)
        self._place()
        self.update()

    def _tick_fx(self):
        scr = QGuiApplication.screenAt(QPoint(int(self.x), int(self.floor) - 10)) or QGuiApplication.primaryScreen()
        self.fx.screen = scr.geometry()          # effects cover the whole screen, taskbar included
        self.fx.floor_y = self.floor_y()
        if not self.effects_enabled or not self.isVisible():
            self.fx.hide()
            return
        self.fx.step(0.033)

    def _order_layers(self):
        """Keep the layer order: back effects < Quptan < front effects < bubbles."""
        self.fx.views['back'].raise_()
        self.raise_()
        self.fx.views['front'].raise_()

    def paintEvent(self, _):
        f = self._frame
        now = time.monotonic()
        face = dict(f.get('face') or {})
        if 'eyes' not in face:  # blink
            if now >= self._next_blink:
                self._blink_until = now + 0.13
                self._next_blink = now + random.uniform(2.5, 6.0)
            if now < self._blink_until:
                face['eyes'] = 'closed'
        if self.talking:
            if now >= self._next_talk:
                self._talk_i = (self._talk_i + 1) % len(self.rig.talk_cycle)
                self._next_talk = now + random.uniform(0.08, 0.15)
            face['mouth'] = self.rig.talk_cycle[self._talk_i]
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setRenderHint(QPainter.Antialiasing)
        g = self.geometry()
        k = self.scale * self.devicePixelRatioF()
        if getattr(self.rig, '_k', None) != round(k, 4):
            self.rig.prepare(k)
        base = self.base_transform() * QTransform.fromTranslate(-g.x(), -g.y())
        flip = f.get('flip')
        if flip is not None:
            cx = self.x - self.geometry().x()
            base = base * QTransform().translate(cx, 0).scale(max(0.05, abs(flip)) * (1 if flip >= 0 else -1), 1).translate(-cx, 0)
        self.rig.render(p, f['pose'], base, face, f.get('tears', 0.0), f.get('blush', 0.0), now, f.get('held'))
        p.end()

    # ---------------------------------------------------------------- surfaces
    def start_fall(self):
        self._fall_target = self._surface_below()
        self.falling, self.vy = True, 0.0

    def _surface_below(self) -> float:
        floor = self.floor_y()
        d = self.devicePixelRatioF()
        best = floor
        for w in winapi.list_windows():
            if winapi.is_maximized(w['hwnd']) or w['minimized']:
                continue
            rect = winapi.window_rect(w['hwnd'])
            if not rect:
                continue
            l, t, r, b = (v / d for v in rect)
            if l + 30 < self.x < r - 30 and self.floor - 5 <= t < best and t > self.screen_geom().top() + self.char_h:
                best = t
                self.ledge_hwnd = w['hwnd']
        return best

    def _check_ledge(self):
        """If the window she's standing on moves or closes, she falls."""
        if self.dragging or self.falling or abs(self.floor - self.floor_y()) < 3 or self.lift:
            return
        if self.seq.step and self.seq.step.move:
            return
        d = self.devicePixelRatioF()
        rect = winapi.window_rect(self.ledge_hwnd) if self.ledge_hwnd else None
        ok = False
        if rect:
            l, t, r, b = (v / d for v in rect)
            ok = abs(t - self.floor) < 6 and l < self.x < r
        if not ok:
            self.start_fall()

    # ---------------------------------------------------------------- mouse
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._press = e.globalPosition().toPoint()
            self._drag_off = QPointF(self.x, self.floor) - e.globalPosition()
        elif e.button() == Qt.RightButton:
            self.menuRequested.emit(e.globalPosition().toPoint())

    def mouseMoveEvent(self, e):
        if self._press is not None and e.buttons() & Qt.LeftButton:
            gp = e.globalPosition()
            if not self.dragging and (gp.toPoint() - self._press).manhattanLength() > 6:
                self.dragging = True
                self.director.update()
            if self.dragging:
                self.x = gp.x() + self._drag_off.x()
                self.floor = gp.y() + self._drag_off.y() + self.char_h * 0.15
                self._place()
                self.moved.emit(self.pos())

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            if self.dragging:
                self.dragging = False
                s = self.screen_geom()
                self.x = max(s.left() + 40, min(s.right() - 40, self.x))
                target = self._surface_below()
                if self.floor < target - 2:
                    self.start_fall()
                else:
                    self.floor = target
                self.director.update()
                self.moved.emit(self.pos())
            else:
                QTimer.singleShot(0, self.clicked.emit)
            self._press = None

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.doubleClicked.emit()

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            self.set_char_height(self.char_h + (20 if e.angleDelta().y() > 0 else -20))

    def hideEvent(self, e):
        self.fx.hide()
        super().hideEvent(e)
