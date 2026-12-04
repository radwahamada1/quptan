"""Quptan rendered by the GPU (Qt Quick), with the same behaviour as StageCharacter.

One full-screen transparent window holds everything: the back effects layer, her body, the front
effects layer. The window never moves; she moves inside it. Every body part is a GPU image
transformed by its bone each frame. Frames are driven by Qt Quick's own frame clock (vsync), with
real delta time. Clicks pass through the whole window except where her body is: the window's
click-through style is switched on/off as the cursor enters or leaves her shape.
"""
from __future__ import annotations

import ctypes
import os
import random
import time

from PySide6.QtCore import Property, QObject, QPoint, QPointF, QRect, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QCursor, QGuiApplication, QMatrix4x4, QPainter, QPolygonF, QTransform
from PySide6.QtQml import QQmlComponent, QQmlEngine
from PySide6.QtQuick import QQuickPaintedItem, QQuickView

from ..character.music_fx import draw_blush, draw_tears
from ..tools import winapi
from . import actions as A
from .character import AnimFacade, Director, StageCtx
from .fx_gpu import ASSETS, GpuFx
from .rig import BONES, FEET_Y, ORDER, RIG_DIR, Rig
from .scenes import SCENES, Sequencer

QML = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'qml', 'character.qml')
SRC_H = 1290.0
IMAGE_QML = b'import QtQuick; Image { smooth: true; mipmap: true; antialiasing: true; transform: Matrix4x4 { objectName: "m" } }'


class FaceOverlay(QQuickPaintedItem):
    """Tears and blush, painted in head space (only while they're showing)."""

    def __init__(self, rig, parent):
        super().__init__(parent)
        self.rig = rig
        self.tears = 0.0
        self.blush = 0.0
        self.t = 0.0
        name = 'head'
        self.org = rig.origins[name]
        img = rig.images[name]
        self.setWidth(img.width())
        self.setHeight(img.height())
        self.setAntialiasing(True)

    def paint(self, p: QPainter):
        p.translate(-self.org[0], -self.org[1])
        a = self.rig.anchors
        if self.blush > 0.02:
            draw_blush(p, a['cheek_l'], a['cheek_r'], a['face_w'], self.blush)
        if self.tears > 0.02:
            draw_tears(p, a['lid_l'], a['lid_r'], a['face_w'], self.tears, self.t)


def _url(path) -> str:
    return QUrl.fromLocalFile(str(path)).toString()


class GpuStageCharacter(QQuickView):
    clicked = Signal()
    doubleClicked = Signal()
    menuRequested = Signal(QPoint)
    moved = Signal(QPoint)
    resized = Signal(int)

    def __init__(self, height: int = 380, fps: int = 60):
        super().__init__()
        self.setFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.NoDropShadowWindowHint)
        from PySide6.QtGui import QColor
        self.setColor(QColor(0, 0, 0, 0))
        self.setTitle('Quptan')
        self.setSource(QUrl.fromLocalFile(QML))
        self.root = self.rootObject()
        self.rig = Rig()
        self.rig.states = {k: None for k in ('happy', 'party', 'sad', 'heartbreak', 'romantic', 'calm', 'sleepy',
                                             'surprised', 'annoyed', 'motivational', 'nostalgic', 'gift')}
        self.fx = GpuFx(host=self)
        self.fx.on_shown = lambda: None   # one window: layer order is just z inside it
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
        self._wg = QRect()                # the window = the whole screen she's on
        self._polys = []                  # her parts, in window coordinates (for hit-testing)
        self._click_through = None
        self._build_items()
        self.ctx = StageCtx(self)
        self.seq = Sequencer(self.ctx)
        self.director = Director(self)
        self.anim = AnimFacade(self)
        # frames: Qt Quick's render loop calls afterAnimating once per frame (vsync-paced) and we ask
        # for the next frame while she's moving. When calm, a slow timer asks instead (30 fps), and
        # when hidden nothing runs at all.
        self.afterAnimating.connect(self._on_frame)
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self._timer_frame)
        self._continuous = False
        self._due = True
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

    # ---------------------------------------------------------------- GPU items
    def _build_items(self):
        comp = QQmlComponent(self.engine())
        comp.setData(IMAGE_QML, QUrl())
        ASSETS.mkdir(parents=True, exist_ok=True)
        for hand in ('hand_l', 'hand_r'):
            path = ASSETS / f'{hand}.png'
            self.rig.images[hand].save(str(path))
        self.items, self.mats = {}, {}

        def make(src, w, h):
            it = comp.create()
            QQmlEngine.setObjectOwnership(it, QQmlEngine.CppOwnership)
            it.setParent(self.root)
            it.setParentItem(self.root)
            mat = it.findChild(QObject, 'm')
            if mat is not None:
                QQmlEngine.setObjectOwnership(mat, QQmlEngine.CppOwnership)
            it.setProperty('source', src)
            it.setProperty('width', w)
            it.setProperty('height', h)
            return it, mat

        # her body lives in one container between the back (z -1000) and front (z 1000) effects
        bc = QQmlComponent(self.engine())
        bc.setData(b'import QtQuick; Item { z: 0 }', QUrl())
        self.body = bc.create()
        QQmlEngine.setObjectOwnership(self.body, QQmlEngine.CppOwnership)
        self.body.setParent(self.root)
        self.body.setParentItem(self.root)
        _make = make

        def make(src, w, h):
            it, mat = _make(src, w, h)
            it.setParentItem(self.body)
            return it, mat

        for bone, (_, _, name) in BONES.items():
            img = self.rig.images[name]
            src = _url(ASSETS / f'{name}.png') if name.startswith('hand') else _url(RIG_DIR / f'{name}.png')
            self.items[bone], self.mats[bone] = make(src, img.width(), img.height())
        self.face_items = {}
        for g in ('brows', 'eyes', 'mouth'):
            it, m = make('', 10, 10)
            it.setProperty('visible', False)
            self.face_items[g] = (it, m, [None])
        self.overlay = FaceOverlay(self.rig, self.body)
        self.held_item, self.held_mat = make('', 240, 280)
        self.held_item.setProperty('visible', False)

    # ---------------------------------------------------------------- compatibility helpers
    def devicePixelRatioF(self):
        return self.devicePixelRatio()

    def _get_opacity(self):
        return self.opacity()

    def _set_opacity(self, v):
        self.setOpacity(v)

    windowOpacity = Property(float, _get_opacity, _set_opacity)

    def setWindowOpacity(self, v):
        self.setOpacity(v)

    @property
    def scale(self):
        return self.char_h / SRC_H

    def set_fps(self, fps: int):
        self.max_fps = max(10, fps)
        self._cur_fps = None
        self._apply_fps(self.max_fps)

    def _apply_fps(self, fps):
        """60 (or more) = every display frame, paced by vsync; lower = a timer asks for frames."""
        if fps == getattr(self, '_cur_fps', None):
            return
        self._cur_fps = fps
        self._continuous = fps >= 55
        if self._continuous:
            self.timer.stop()
            self.update()
        else:
            self.timer.start(max(8, int(1000 / fps)))

    def set_char_height(self, h: int):
        h = max(200, min(800, int(h)))
        if h != self.char_h:
            self.char_h = h
            self.fx.u = h / 75.0
            self.resized.emit(h)

    def screen_geom(self) -> QRect:
        scr = QGuiApplication.screenAt(QPoint(int(self.x), int(self.floor) - 10)) or QGuiApplication.primaryScreen()
        return scr.availableGeometry()

    def floor_y(self) -> float:
        return float(self.screen_geom().bottom())

    def base_transform(self) -> QTransform:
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
        w = self.char_h * 0.55
        top = self.floor - self.char_h + self.lift
        return QRect(int(self.x - w / 2), int(top), int(w), int(self.char_h))

    def frameGeometry(self) -> QRect:
        return self.body_rect()

    def feet_global(self) -> QPoint:
        return QPoint(int(self.x), int(self.floor))

    def move_feet_to(self, pt: QPoint):
        s = self.screen_geom()
        self.x = max(s.left() + 40, min(s.right() - 40, pt.x()))
        self.floor = self.floor_y()

    def head_global(self) -> QPoint:
        return QPoint(int(self.x), int(self.floor - self.char_h * 0.85))

    def keep_on_screen(self):
        s = self.screen_geom()
        self.x = max(s.left() + 40, min(s.right() - 40, self.x))

    def dock_default(self):
        s = self.screen_geom()
        self.x = s.right() - self.char_h * 0.6
        self.floor = self.floor_y()

    def walk_to(self, x: float):
        from .scenes import hold, walk_to

        def scene(ctx):
            yield walk_to(ctx, x, {})
            yield hold(1.0, lambda lt: A.stand(lt), {'eyes': 'happy', 'mouth': 'smile'})
        self.director.requested = None
        self.seq.play('walk', scene, urgent=True)
        self.director.current_key = 'walk'

    def play_scene(self, name: str, seconds: float = 25.0) -> bool:
        if name not in SCENES:
            return False
        self.director.requested = (name, time.monotonic() + seconds)
        return True

    # ---------------------------------------------------------------- per frame
    def _on_frame(self):
        """Once per rendered frame (GUI thread, just before the scene syncs to the render thread)."""
        # calm (timer) mode advances from the timer instead: ticking here too would mark the scene dirty
        # again and pull a second, identical frame for every pose step
        if not self.isVisible() or not self._continuous:
            return
        self._tick()
        self.update()               # ask for the next frame; the render loop paces it to vsync

    def _timer_frame(self):
        """Calm mode: one pose step; the changed items schedule exactly one frame by themselves."""
        if self.isVisible() and not self._continuous:
            self._tick()

    def _tick(self):
        now = time.monotonic()
        dt = min(0.05, max(0.0, now - self._last))
        self._last = now
        if self.falling:
            self.vy += 2600 * dt
            self.floor += self.vy * dt
            if self.floor >= self._fall_target:
                self.floor, self.falling, self.vy = self._fall_target, False, 0.0
                self.director.reaction = ('surprised', now + 1.5)
        self._frame = self.seq.update(dt)
        self._render(now)
        calm = (self.director.current_key in ('idle', 'calm', 'sleepy', 'nostalgic', 'thinking', 'listening', 'working')
                and not (self.seq.step and self.seq.step.move) and not self.talking and not self.dragging and not self.falling)
        self._apply_fps(min(self.max_fps, 30) if calm else self.max_fps)

    def _render(self, now):
        f = self._frame
        pose = f['pose']
        face = dict(f.get('face') or {})
        if 'eyes' not in face:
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
        tfs = self.rig.world(pose)
        base = self.base_transform()
        held = f.get('held')
        self._ensure_screen()
        wr = self._wg
        bw = base * QTransform.fromTranslate(-wr.x(), -wr.y())
        flip = f.get('flip')
        if flip is not None:
            cx = self.x - wr.x()
            bw = bw * QTransform().translate(cx, 0).scale(max(0.05, abs(flip)) * (1 if flip >= 0 else -1), 1).translate(-cx, 0)
        order = list(pose.get('order', ORDER))
        hide = set(pose.get('hide', ()))
        if held is not None:  # forearms and hands go in front of a held prop
            fore = [b_ for b_ in order if b_ in ('arm_l_lo', 'hand_l', 'arm_r_lo', 'hand_r')]
            order = [b_ for b_ in order if b_ not in fore] + ['__held__'] + fore
        polys = []
        for z, bone in enumerate(order):
            if bone == '__held__':
                self._place_held(held, tfs, bw, z)
                continue
            it, m = self.items[bone], self.mats[bone]
            if bone in hide:
                it.setProperty('visible', False)
                continue
            name = BONES[bone][2]
            ox, oy = self.rig.origins[name]
            t = QTransform.fromTranslate(ox, oy) * tfs[bone] * bw
            m.setProperty('matrix', QMatrix4x4(t))
            it.setProperty('z', z)
            it.setProperty('visible', True)
            img = self.rig.images[name]
            polys.append(t.map(QPolygonF(QRectF(0, 0, img.width(), img.height()))))
            if bone == 'head':
                self._place_face(face, tfs['head'] * bw, z, f.get('tears', 0.0), f.get('blush', 0.0), now)
        if held is None:
            self.held_item.setProperty('visible', False)
        self._polys = polys
        self._update_click_through()

    # ---------------------------------------------------------------- one window, clicks only on her
    def _ensure_screen(self):
        """The window covers the whole screen she's on; it only changes when she changes screens."""
        scr = QGuiApplication.screenAt(QPoint(int(self.x), int(self.floor) - 10)) or QGuiApplication.primaryScreen()
        g = scr.geometry()
        if g != self._wg:
            self._wg = QRect(g)
            self.setGeometry(g)

    def _set_click_through(self, on: bool):
        if on == self._click_through or not self.isVisible():
            return
        self._click_through = on
        u = ctypes.windll.user32
        u.GetWindowLongPtrW.restype = ctypes.c_ssize_t
        hw = int(self.winId())
        s = u.GetWindowLongPtrW(hw, -20)
        s = (s | 0x20 | 0x80000) if on else (s & ~0x20)      # WS_EX_TRANSPARENT (| WS_EX_LAYERED)
        u.SetWindowLongPtrW(hw, -20, ctypes.c_ssize_t(s))

    def over_body(self, gp: QPointF) -> bool:
        p = QPointF(gp.x() - self._wg.x(), gp.y() - self._wg.y())
        return any(poly.containsPoint(p, Qt.OddEvenFill) for poly in self._polys)

    def _update_click_through(self):
        if self.dragging or self._press is not None:
            self._set_click_through(False)
            return
        self._set_click_through(not self.over_body(QPointF(QCursor.pos())))

    def _place_face(self, face, head_tf, z, tears, blush, now):
        for g, (it, m, cur) in self.face_items.items():
            v = face.get(g)
            key = (g, v)
            if not v or key not in self.rig.patches:
                it.setProperty('visible', False)
                continue
            img, at = self.rig.patches[key]
            if cur[0] != key:
                cur[0] = key
                spec = self.rig.patch_files[key] if hasattr(self.rig, 'patch_files') else None
                it.setProperty('source', _url(spec) if spec else '')
                it.setProperty('width', img.width())
                it.setProperty('height', img.height())
            m.setProperty('matrix', QMatrix4x4(QTransform.fromTranslate(at.x(), at.y()) * head_tf))
            it.setProperty('z', z + 0.1)
            it.setProperty('visible', True)
        ox, oy = self.overlay.org
        if tears > 0.02 or blush > 0.02:
            self.overlay.setVisible(True)
            self.overlay.setZ(z + 0.2)
            self.overlay.tears, self.overlay.blush, self.overlay.t = tears, blush, now
            t = QTransform.fromTranslate(ox, oy) * head_tf
            # QQuickPaintedItem has no matrix child: position it with a Matrix4x4 set via transform list
            self._set_item_matrix(self.overlay, t)
            self.overlay.update()
        else:
            self.overlay.setVisible(False)

    def _set_item_matrix(self, item, t: QTransform):
        if not hasattr(self, '_overlay_mat'):
            comp = QQmlComponent(self.engine())
            comp.setData(b'import QtQuick; Matrix4x4 { }', QUrl())
            self._overlay_mat = comp.create()
            QQmlEngine.setObjectOwnership(self._overlay_mat, QQmlEngine.CppOwnership)
            self._overlay_mat.setParent(item)
            from PySide6.QtQml import QQmlListReference
            QQmlListReference(item, 'transform').append(self._overlay_mat)
        self._overlay_mat.setProperty('matrix', QMatrix4x4(t))

    def _place_held(self, held_fn, tfs, bw, z):
        """The held prop: find it through the scene's callback and draw it between body and forearms."""
        key = getattr(held_fn, 'prop_key', None)
        prop = self.fx.props.get(key) if key else None
        if prop is None:
            self.held_item.setProperty('visible', False)
            return
        lift = getattr(held_fn, 'lift', 0.0)
        q = (tfs['torso'] * bw).map(QPointF(565, 690 - lift))
        idx = 0
        src = _url(ASSETS / f'prop_{prop.kind}_{idx}.png')
        k = 1.25 * prop.scale * self.fx.u / 5.0 / 1.6
        w, h = 240 * k, 280 * k
        self.held_item.setProperty('source', src)
        self.held_item.setProperty('width', w)
        self.held_item.setProperty('height', h)
        self.held_mat.setProperty('matrix', QMatrix4x4(QTransform.fromTranslate(q.x() - w / 2, q.y() - h + 10 * k * 1.6)))
        self.held_item.setProperty('z', z)
        self.held_item.setProperty('visible', True)
        wr = self._wg
        prop.x, prop.y = q.x() + wr.x(), q.y() + wr.y()

    def _tick_fx(self):
        scr = QGuiApplication.screenAt(QPoint(int(self.x), int(self.floor) - 10)) or QGuiApplication.primaryScreen()
        self.fx.screen = scr.geometry()
        self.fx.floor_y = self.floor_y()
        if self.isVisible():
            self._update_click_through()
        if not self.effects_enabled or not self.isVisible():
            self.fx.hide()
            return
        now = time.monotonic()
        dt = min(0.1, now - getattr(self, '_fx_last', now - 0.033))
        self._fx_last = now
        self.fx.step(dt)

    def _order_layers(self):
        pass  # one window: the effects layers are items above/below her body

    # ---------------------------------------------------------------- surfaces
    def start_fall(self):
        self._fall_target = self._surface_below()
        self.falling, self.vy = True, 0.0

    def _surface_below(self) -> float:
        floor = self.floor_y()
        d = self.devicePixelRatio()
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
        if self.dragging or self.falling or abs(self.floor - self.floor_y()) < 3 or self.lift:
            return
        if self.seq.step and self.seq.step.move:
            return
        d = self.devicePixelRatio()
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
                self.dragging = True     # the (full-screen) window keeps the mouse while dragging
                self.director.update()
            if self.dragging:
                self.x = gp.x() + self._drag_off.x()
                self.floor = gp.y() + self._drag_off.y() + self.char_h * 0.15
                self.moved.emit(QPoint(int(self.x), int(self.floor)))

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
                self.moved.emit(QPoint(int(self.x), int(self.floor)))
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
        self.timer.stop()           # paused: no frames are requested while she's hidden
        self._cur_fps = None
        self._click_through = None
        super().hideEvent(e)

    def showEvent(self, e):
        super().showEvent(e)
        self._ensure_screen()
        self._last = time.monotonic()
        self._click_through = None
        self._set_click_through(True)
        self._apply_fps(getattr(self, 'max_fps', 60))
