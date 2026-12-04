"""The floating, transparent, always-on-top character window."""
from __future__ import annotations

import time

from PySide6.QtCore import QPoint, QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPixmap, QTransform
from PySide6.QtWidgets import QWidget

from .animator import Animator
from .effects import draw_effect
from .music_fx import draw_blush, draw_tears


class CharacterWindow(QWidget):
    clicked = Signal()
    doubleClicked = Signal()
    menuRequested = Signal(QPoint)
    moved = Signal(QPoint)
    resized = Signal(int)

    SIDE, TOP, BOTTOM = 0.11, 0.17, 0.01  # margins as a fraction of character height

    def __init__(self, rig, height: int = 380, fps: int = 30):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setWindowTitle('Quptan')
        self.rig = rig
        self.anim = Animator(rig, self)
        self.char_h = height
        self._drag_from: QPoint | None = None
        self._dragging = False
        self._face, self._motion, self._effects, self._since, self._extras = {}, {}, [], 0.0, {}
        self.effects_enabled = True
        self._apply_size()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.set_fps(fps)

    # ---- geometry ----
    def set_fps(self, fps: int):
        self.timer.start(max(10, int(1000 / max(5, fps))))

    def _apply_size(self):
        bw, bh = self.rig.size
        self.char_w = int(bw * self.char_h / bh)
        self.m_side = int(self.SIDE * self.char_h)
        self.m_top = int(self.TOP * self.char_h)
        self.m_bottom = int(self.BOTTOM * self.char_h) + 2
        self.setFixedSize(self.char_w + 2 * self.m_side, self.char_h + self.m_top + self.m_bottom)

    def set_char_height(self, h: int):
        h = max(160, min(900, int(h)))
        if h == self.char_h:
            return
        feet = self.feet_global()
        self.char_h = h
        self._apply_size()
        self.move_feet_to(feet)
        self.rig.clear_cache()
        self.resized.emit(h)
        self.update()

    def feet_global(self) -> QPoint:
        return self.mapToGlobal(QPoint(self.width() // 2, self.height() - self.m_bottom))

    def move_feet_to(self, pt: QPoint):
        self.move(pt.x() - self.width() // 2, pt.y() - (self.height() - self.m_bottom))
        self.keep_on_screen()

    def head_global(self) -> QPoint:
        s = self.char_h / self.rig.size[1]
        return self.mapToGlobal(QPoint(int(self.m_side + self.rig.head[0] * s), int(self.m_top + self.rig.head[1] * s)))

    def keep_on_screen(self):
        scr = QGuiApplication.screenAt(self.frameGeometry().center()) or QGuiApplication.primaryScreen()
        ag = scr.availableGeometry()
        x = min(max(self.x(), ag.left() - self.m_side), ag.right() - self.width() + self.m_side)
        y = min(max(self.y(), ag.top() - self.m_top), ag.bottom() - self.height() + self.m_bottom)
        if (x, y) != (self.x(), self.y()):
            super().move(x, y)

    def dock_default(self):
        scr = QGuiApplication.primaryScreen().availableGeometry()
        self.move(scr.right() - self.width() - 40, scr.bottom() - self.height() + self.m_bottom)

    # ---- animation ----
    def _tick(self):
        if not self.isVisible():
            return
        self._face, self._motion, self._effects, self._since, self._extras = self.anim.tick()
        self.update()

    def paintEvent(self, _):
        if not self._motion:
            self._face, self._motion, self._effects, self._since, self._extras = self.anim.tick()
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setRenderHint(QPainter.Antialiasing)
        dpr = self.devicePixelRatioF()
        pm = self.rig.frame(self._face, self.char_h, dpr)
        m = self._motion
        s = self.char_h / self.rig.size[1]
        ax = self.m_side + self.rig.anchor[0] * s
        ay = self.m_top + self.rig.anchor[1] * s
        tr = QTransform()
        tr.translate(ax + m['dx'] * self.char_h, ay + m['dy'] * self.char_h)
        tr.rotate(m['rot'])
        tr.scale(m['sx'], m['sy'])
        tr.translate(-ax, -ay)
        ex = self._extras or {}
        tint = ex.get('tint') if self.effects_enabled else None
        if tint and tint[3] > 0.005:
            pm = self._tinted(pm, tint)
        p.setTransform(tr)
        p.drawPixmap(QPointF(self.m_side, self.m_top), pm)
        now = time.monotonic()
        anchors = self.rig.manifest.get('anchors')
        if anchors:  # face overlays move with her body
            to = lambda pt: QPointF(self.m_side + pt[0] * s, self.m_top + pt[1] * s)
            if ex.get('blush', 0) > 0.02:
                draw_blush(p, to(anchors['cheek_l']), to(anchors['cheek_r']), anchors['face_w'] * s, ex['blush'])
            if ex.get('tears', 0) > 0.02:
                draw_tears(p, [to(q) for q in anchors['lid_l']], [to(q) for q in anchors['lid_r']], anchors['face_w'] * s, ex['tears'], now)
        if self.effects_enabled and self._effects:
            head = tr.map(QPointF(self.m_side + self.rig.head[0] * s, self.m_top + self.rig.head[1] * s))
            p.resetTransform()
            u = self.char_h * 0.0135
            for kind, alpha in self._effects:
                draw_effect(p, kind, now, self._since, head, u, alpha, ex)
        p.end()

    def _tinted(self, pm, tint):
        """Colour her own pixels (SourceAtop), so the empty space around her stays click-through."""
        out = QPixmap(pm.size())
        out.setDevicePixelRatio(pm.devicePixelRatio())
        out.fill(Qt.transparent)
        q = QPainter(out)
        q.drawPixmap(0, 0, pm)
        q.setCompositionMode(QPainter.CompositionMode_SourceAtop)
        q.fillRect(out.rect(), QColor(tint[0], tint[1], tint[2], int(max(0, min(1, tint[3])) * 255)))
        q.end()
        return out

    # ---- mouse ----
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag_from = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self._press_at = e.globalPosition().toPoint()
            self._dragging = False
        elif e.button() == Qt.RightButton:
            self.menuRequested.emit(e.globalPosition().toPoint())

    def mouseMoveEvent(self, e):
        if self._drag_from is not None and e.buttons() & Qt.LeftButton:
            gp = e.globalPosition().toPoint()
            if not self._dragging and (gp - self._press_at).manhattanLength() > 5:
                self._dragging = True
                self.anim.set_emotion('surprised', hold=0.8)
            if self._dragging:
                self.move(gp - self._drag_from)
                self.moved.emit(self.pos())

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            if self._dragging:
                self.keep_on_screen()
                self.moved.emit(self.pos())
            else:
                QTimer.singleShot(0, self.clicked.emit)
            self._drag_from = None
            self._dragging = False

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.doubleClicked.emit()

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            step = 20 if e.angleDelta().y() > 0 else -20
            self.set_char_height(self.char_h + step)
