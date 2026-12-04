"""Small vector effects drawn around the character's head (sparkles, zzz, thought dots...)."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QBrush

PURPLE = QColor('#7c5cd6')
PURPLE_LIGHT = QColor('#b9a6f2')
INK = QColor('#231d29')
WHITE = QColor('#ffffff')


def _star(p: QPainter, c: QPointF, r: float, color: QColor):
    path = QPainterPath()
    for i in range(8):
        ang = i * math.pi / 4
        rr = r if i % 2 == 0 else r * 0.32
        pt = QPointF(c.x() + rr * math.sin(ang), c.y() - rr * math.cos(ang))
        path.moveTo(pt) if i == 0 else path.lineTo(pt)
    path.closeSubpath()
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    p.drawPath(path)


def _bubble_text(p: QPainter, c: QPointF, text: str, size: float, color: QColor, outline=True):
    f = QFont('Segoe UI', 10)
    f.setBold(True)
    f.setPixelSize(max(8, int(size)))
    p.setFont(f)
    path = QPainterPath()
    path.addText(c, f, text)
    if outline:
        p.setPen(QPen(WHITE, max(2.0, size * 0.18), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    p.drawPath(path)


def draw_effect(p: QPainter, kind: str | None, t: float, since: float, head: QPointF, u: float,
                alpha: float = 1.0, ex: dict | None = None):
    """u = one 'unit' in px (about 1/10 of the face width). alpha fades the whole effect in/out."""
    if not kind or alpha <= 0.01:
        return
    from .music_fx import MUSIC_EFFECTS
    if kind in MUSIC_EFFECTS:
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setOpacity(max(0.0, min(1.0, alpha)))
        MUSIC_EFFECTS[kind](p, t, head.x(), head.y(), u, ex or {})
        p.restore()
        return
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.setOpacity(max(0.0, min(1.0, alpha)))
    hx, hy = head.x(), head.y()
    if kind == 'sparkle':
        for i, (ox, oy, ph) in enumerate(((-7.5, -5, 0), (7.8, -6.5, 1.7), (8.6, 2.5, 3.1), (-8.4, 3, 4.4))):
            s = 0.5 + 0.5 * math.sin(t * 4 + ph)
            _star(p, QPointF(hx + ox * u, hy + oy * u), u * (0.6 + 0.9 * s), PURPLE if i % 2 else PURPLE_LIGHT)
    elif kind == 'confetti':
        cols = [PURPLE, INK, PURPLE_LIGHT, QColor('#f2c94c'), WHITE]
        for i in range(14):
            ph = (since * 0.55 + i * 0.137) % 1.0
            x = hx + (((i * 37) % 19) - 9.5) * u * 1.1 + math.sin(since * 3 + i) * u
            y = hy - 9 * u + ph * 16 * u
            p.save()
            p.translate(x, y)
            p.rotate((since * 220 + i * 40) % 360)
            p.setPen(Qt.NoPen)
            c = QColor(cols[i % len(cols)])
            c.setAlphaF(max(0.0, 1 - ph ** 3))
            p.setBrush(c)
            p.drawRect(QRectF(-u * 0.35, -u * 0.18, u * 0.7, u * 0.36))
            p.restore()
        _star(p, QPointF(hx + 7 * u, hy - 7 * u), u * (1 + 0.4 * math.sin(t * 6)), PURPLE)
    elif kind == 'sweat':
        y = hy - 4 * u + (since * 2 % 1.5) * u
        path = QPainterPath()
        x = hx + 6.5 * u
        path.moveTo(x, y - u * 1.2)
        path.cubicTo(x + u * 0.9, y, x + u * 0.7, y + u * 0.9, x, y + u * 0.9)
        path.cubicTo(x - u * 0.7, y + u * 0.9, x - u * 0.9, y, x, y - u * 1.2)
        p.setPen(QPen(QColor('#4a90d9'), max(1.0, u * 0.15)))
        p.setBrush(QColor('#bfe1ff'))
        p.drawPath(path)
    elif kind == 'think':
        base = QPointF(hx + 6 * u, hy - 7.5 * u)
        p.setPen(QPen(INK, max(1.0, u * 0.14)))
        p.setBrush(WHITE)
        p.drawEllipse(QPointF(hx + 4.2 * u, hy - 4.2 * u), u * 0.45, u * 0.45)
        p.drawEllipse(QPointF(hx + 5.0 * u, hy - 5.6 * u), u * 0.7, u * 0.7)
        p.drawRoundedRect(QRectF(base.x() - 0.6 * u, base.y() - 2.6 * u, 5.2 * u, 2.6 * u), 1.3 * u, 1.3 * u)
        for i in range(3):
            a = 0.25 + 0.75 * max(0.0, math.sin(t * 5 - i * 0.9))
            c = QColor(PURPLE)
            c.setAlphaF(a)
            p.setPen(Qt.NoPen)
            p.setBrush(c)
            p.drawEllipse(QPointF(base.x() + (0.7 + i * 1.3) * u, base.y() - 1.3 * u), u * 0.42, u * 0.42)
    elif kind == 'gear':
        c = QPointF(hx + 7 * u, hy - 6.5 * u)
        p.save()
        p.translate(c)
        p.rotate((t * 90) % 360)
        p.setPen(Qt.NoPen)
        p.setBrush(PURPLE)
        for i in range(8):
            p.save(); p.rotate(i * 45)
            p.drawRect(QRectF(-u * 0.35, -u * 1.55, u * 0.7, u * 0.6))
            p.restore()
        p.drawEllipse(QPointF(0, 0), u * 1.15, u * 1.15)
        p.setBrush(WHITE)
        p.drawEllipse(QPointF(0, 0), u * 0.45, u * 0.45)
        p.restore()
    elif kind == 'exclaim':
        s = 1 + 0.25 * math.exp(-5 * since) * math.sin(since * 20)
        _bubble_text(p, QPointF(hx + 6 * u, hy - 5 * u), '!', 4.2 * u * s, PURPLE)
    elif kind == 'question':
        y = hy - 5 * u + math.sin(t * 3) * 0.4 * u
        _bubble_text(p, QPointF(hx + 6 * u, y), '?', 4.0 * u, PURPLE)
    elif kind == 'zzz':
        for i in range(3):
            ph = (since * 0.35 + i / 3) % 1.0
            c = QColor(PURPLE)
            c.setAlphaF(math.sin(math.pi * ph))
            _bubble_text(p, QPointF(hx + (5 + ph * 3) * u, hy - (3 + ph * 6) * u), 'z', (1.6 + ph * 1.6) * u, c, outline=False)
    elif kind == 'listen':
        c = QPointF(hx + 6.8 * u, hy - 1 * u)
        for i in range(3):
            a = 0.3 + 0.7 * max(0.0, math.sin(t * 6 - i * 0.8))
            col = QColor(PURPLE)
            col.setAlphaF(a)
            p.setPen(QPen(col, max(1.5, u * 0.3), Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            r = (1 + i * 0.9) * u
            p.drawArc(QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r), -40 * 16, 80 * 16)
    p.restore()
