"""Music-mood effects drawn around Quptan, plus face overlays (tears, blush) drawn in body space.

Every effect is small particles or shapes near her: big translucent washes would block clicks to
the apps behind her (any non-transparent pixel catches the mouse).
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen, QRadialGradient

from .effects import PURPLE, PURPLE_LIGHT, WHITE, _bubble_text, _star

PINK = QColor('#ff6fa5')
GOLD = QColor('#ffd166')
SKYBLUE = QColor('#8ec9ff')


def _alpha(c: QColor, a: float) -> QColor:
    c = QColor(c)
    c.setAlphaF(max(0.0, min(1.0, a)))
    return c


def _heart(p: QPainter, c: QPointF, r: float, color: QColor):
    path = QPainterPath()
    x, y = c.x(), c.y()
    path.moveTo(x, y + r * 0.9)
    path.cubicTo(x - r * 1.6, y - r * 0.2, x - r * 0.8, y - r * 1.3, x, y - r * 0.45)
    path.cubicTo(x + r * 0.8, y - r * 1.3, x + r * 1.6, y - r * 0.2, x, y + r * 0.9)
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    p.drawPath(path)


def _star5(p: QPainter, c: QPointF, r: float, color: QColor, rot: float = 0.0):
    path = QPainterPath()
    for i in range(10):
        ang = rot + i * math.pi / 5
        rr = r if i % 2 == 0 else r * 0.45
        pt = QPointF(c.x() + rr * math.sin(ang), c.y() - rr * math.cos(ang))
        if i == 0:
            path.moveTo(pt)
        else:
            path.lineTo(pt)
    path.closeSubpath()
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    p.drawPath(path)


def _soft_dot(p: QPainter, c: QPointF, r: float, color: QColor):
    g = QRadialGradient(c, r)
    g.setColorAt(0, color)
    g.setColorAt(1, _alpha(color, 0.0))
    p.setPen(Qt.NoPen)
    p.setBrush(QBrush(g))
    p.drawEllipse(c, r, r)


def fx_hearts(p, t, hx, hy, u, ex):
    for i in range(7):
        ph = (t * 0.22 + i / 7) % 1.0
        side = -1 if i % 2 else 1   # keep hearts beside her face, never across it
        x = hx + side * (6.0 + (i % 3) * 1.7) * u + math.sin(t * 1.5 + i) * u * 0.6
        y = hy + 9 * u - ph * 20 * u
        base = PINK if i % 3 else QColor('#ff3d6e')
        _heart(p, QPointF(x, y), u * (0.8 + 0.25 * ((i * 7) % 3)), _alpha(base, math.sin(math.pi * ph) * 0.95))


def fx_rain(p, t, hx, hy, u, ex):
    cx, cy = hx + 1.5 * u, hy - 15.5 * u + math.sin(t * 0.8) * 0.4 * u
    p.setPen(Qt.NoPen)
    p.setBrush(QColor('#9aa8bd'))
    for dx, dy, r in ((-2.6, 0.5, 1.6), (-0.8, -0.6, 2.1), (1.3, -0.1, 1.8), (2.9, 0.6, 1.3), (0.2, 0.9, 1.7)):
        p.drawEllipse(QPointF(cx + dx * u, cy + dy * u), r * u, r * u)
    for i in range(9):
        ph = (t * 1.3 + i * 0.29) % 1.0
        x = cx + ((i * 37) % 9 - 4) * u * 0.8
        y = cy + 2 * u + ph * 6 * u
        p.setPen(QPen(_alpha(SKYBLUE, 1 - ph), max(1.0, u * 0.22), Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(x, y), QPointF(x - 0.2 * u, y + 0.9 * u))


def fx_disco(p, t, hx, hy, u, ex):
    cx, cy = hx, hy - 16.5 * u
    r = 2.4 * u
    p.setPen(QPen(QColor('#cfd3da'), max(1.0, u * 0.15)))
    p.drawLine(QPointF(cx, cy - r), QPointF(cx, cy - 30 * u))
    p.setPen(Qt.NoPen)
    p.setBrush(QColor('#aeb4bf'))
    p.drawEllipse(QPointF(cx, cy), r, r)
    for row in range(-2, 3):  # spinning mirror tiles
        yy = cy + row * r * 0.38
        half = math.sqrt(max(0.0, r * r - (row * r * 0.38) ** 2))
        for k in range(8):
            ang = (t * 1.6 + k * math.pi / 4 + row * 0.4) % (2 * math.pi)
            if math.cos(ang) < 0:
                continue
            xx = cx + half * math.sin(ang)
            shine = 0.35 + 0.65 * max(0.0, math.cos(ang + t * 3))
            p.setBrush(QColor.fromHsvF((k * 0.13 + t * 0.2) % 1.0, 0.25, 1.0, shine))
            p.drawRect(QRectF(xx - u * 0.35, yy - u * 0.3, u * 0.7, u * 0.6))
    for i in range(6):  # short coloured beams
        ang = t * 0.9 + i * math.pi / 3
        c = QColor.fromHsvF((i / 6 + t * 0.1) % 1.0, 0.8, 1.0, 0.45)
        p.setPen(QPen(c, max(1.0, u * 0.25), Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(cx + math.cos(ang) * r * 1.1, cy + abs(math.sin(ang)) * r * 0.6),
                   QPointF(cx + math.cos(ang) * r * 3.4, cy + abs(math.sin(ang)) * r * 2.2 + r))
    _star(p, QPointF(cx + r * 0.6, cy - r * 0.5), u * (0.6 + 0.4 * math.sin(t * 7)), WHITE)


def fx_lights(p, t, hx, hy, u, ex):
    for i in range(6):
        ang = t * 1.2 + i * math.pi / 3
        p.setPen(Qt.NoPen)
        p.setBrush(QColor.fromHsvF((i / 6 + t * 0.15) % 1.0, 0.9, 1.0, 0.85))
        p.drawEllipse(QPointF(hx + math.cos(ang) * 9 * u, hy + 6 * u + math.sin(ang) * 3 * u), u * 0.55, u * 0.55)


def fx_fireworks(p, t, hx, hy, u, ex):
    t0 = ex.get('drop_time', t)
    for b, (ox, oy, delay) in enumerate(((-8, -12, 0.0), (8, -13, 0.35), (0, -18, 0.7), (-6, -6, 1.05), (7, -5, 1.4))):
        el = t - t0 - delay
        if not 0 <= el < 1.2:
            continue
        rad = (0.5 + el / 1.2 * 4.0) * u
        fade = max(0.0, 1 - el / 1.2)
        p.setPen(Qt.NoPen)
        for k in range(14):
            ang = k * 2 * math.pi / 14 + b
            p.setBrush(QColor.fromHsvF((b * 0.21 + k * 0.01) % 1.0, 0.8, 1.0, fade))
            p.drawEllipse(QPointF(hx + ox * u + math.cos(ang) * rad, hy + oy * u + math.sin(ang) * rad + el * el * u), u * 0.3, u * 0.3)


def fx_stars(p, t, hx, hy, u, ex):
    for i, (ox, oy) in enumerate(((-9, -8), (9, -10), (10, 1), (-10, 3), (0, -14), (-6, -13))):
        s = 0.5 + 0.5 * math.sin(t * 3.5 + i * 1.3)
        _star5(p, QPointF(hx + ox * u, hy + oy * u), u * (0.7 + 0.6 * s), _alpha(GOLD, 0.4 + 0.6 * s), t * 0.6 + i)


def fx_glow(p, t, hx, hy, u, ex):
    for i in range(10):
        ang = t * 0.8 + i * 2 * math.pi / 10
        _soft_dot(p, QPointF(hx + math.cos(ang) * 8.5 * u, hy + math.sin(ang) * 7 * u), u * 1.1, _alpha(GOLD, 0.9))


def fx_particles(p, t, hx, hy, u, ex):
    for i in range(12):
        ph = (t * 0.12 + i / 12) % 1.0
        x = hx + ((i * 41) % 21 - 10) * u + math.sin(t * 0.7 + i) * u
        y = hy + 14 * u - ph * 26 * u
        p.setPen(Qt.NoPen)
        p.setBrush(_alpha(QColor('#ffffff') if i % 2 else QColor('#d9ccff'), 0.75 * math.sin(math.pi * ph)))
        p.drawEllipse(QPointF(x, y), u * 0.35, u * 0.35)


def fx_vein(p, t, hx, hy, u, ex):
    s = 1 + 0.18 * math.sin(t * 10)
    cx, cy = hx + 6.5 * u, hy - 7.5 * u
    p.setPen(QPen(QColor('#e0352b'), max(1.5, u * 0.45), Qt.SolidLine, Qt.RoundCap))
    p.setBrush(Qt.NoBrush)
    for k in range(4):
        ang = k * 90 + 45
        x = cx + math.cos(math.radians(ang)) * u * 0.9 * s
        y = cy + math.sin(math.radians(ang)) * u * 0.9 * s
        p.drawArc(QRectF(x - u * 0.7 * s, y - u * 0.7 * s, u * 1.4 * s, u * 1.4 * s), int((ang + 135) * 16), 90 * 16)


def fx_embers(p, t, hx, hy, u, ex):
    p.setPen(Qt.NoPen)
    for i in range(12):
        ph = (t * 0.45 + i / 12) % 1.0
        x = hx + ((i * 29) % 19 - 9.5) * u + math.sin(t * 3 + i) * 0.6 * u
        y = hy + 12 * u - ph * 22 * u
        p.setBrush(QColor.fromHsvF(0.03 + 0.03 * ((i * 7) % 3), 1.0, 1.0, max(0.0, (1 - ph) * (0.6 + 0.4 * math.sin(t * 15 + i)))))
        p.drawEllipse(QPointF(x, y), u * 0.28, u * 0.28)


def fx_smoke(p, t, hx, hy, u, ex):
    for i in range(7):
        ph = (t * 0.08 + i / 7) % 1.0
        x = hx + ((i * 31) % 19 - 9.5) * u + math.sin(t * 0.5 + i) * 1.5 * u
        y = hy + 10 * u - ph * 14 * u
        _soft_dot(p, QPointF(x, y), (1.2 + ph * 1.8) * u, _alpha(QColor(90, 60, 140), 0.35 * math.sin(math.pi * ph)))


def fx_notes(p, t, hx, hy, u, ex):
    for i in range(3):
        ph = (t * 0.3 + i / 3) % 1.0
        x = hx + (7 + ph * 2.5) * u + math.sin(t * 2 + i) * 0.5 * u
        y = hy - (2 + ph * 9) * u
        _bubble_text(p, QPointF(x, y), '♪' if i % 2 else '♫', 2.6 * u, _alpha(PURPLE, math.sin(math.pi * ph)), outline=True)


MUSIC_EFFECTS = {'hearts': fx_hearts, 'rain': fx_rain, 'disco': fx_disco, 'lights': fx_lights, 'fireworks': fx_fireworks,
                 'stars': fx_stars, 'glow': fx_glow, 'particles': fx_particles, 'vein': fx_vein, 'embers': fx_embers,
                 'smoke': fx_smoke, 'notes': fx_notes}


# ---------------------------------------------------------------------- face overlays (body space)
def draw_blush(p: QPainter, cl: QPointF, cr: QPointF, face_w: float, level: float):
    p.save()
    p.setPen(Qt.NoPen)
    for c in (cl, cr):
        rx, ry = face_w * 0.13, face_w * 0.07
        g = QRadialGradient(c, rx)
        col = QColor(255, 105, 125)
        g.setColorAt(0, _alpha(col, min(0.75, 0.6 * level)))
        g.setColorAt(1, _alpha(col, 0.0))
        p.setBrush(QBrush(g))
        p.drawEllipse(c, rx, ry)
    p.restore()


def draw_tears(p: QPainter, lid_l: list, lid_r: list, face_w: float, level: float, t: float):
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    for side, lid in ((-1, lid_l), (1, lid_r)):
        path = QPainterPath(lid[0])  # watery shine along the lower eyelid
        path.quadTo(lid[1], lid[2])
        p.setPen(QPen(_alpha(QColor(185, 225, 255), 0.75 * level), face_w * 0.035, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        p.setPen(Qt.NoPen)
        p.setBrush(_alpha(WHITE, level))
        p.drawEllipse(QPointF(lid[1].x() + side * face_w * 0.02, lid[1].y() - face_w * 0.008), face_w * 0.011, face_w * 0.008)
        n = 1 + int(level * 2.2)  # tears rolling down from the outer corner
        outer = lid[0] if side < 0 else lid[2]
        start = QPointF(outer.x() * 0.65 + lid[1].x() * 0.35, lid[1].y())
        for k in range(n):
            ph = (t * 0.55 + k / n + (0.3 if side > 0 else 0)) % 1.0
            x = start.x() + side * face_w * 0.03 * ph
            y = start.y() + ph * face_w * 0.5
            p.setPen(QPen(_alpha(QColor(170, 215, 255), 0.35 * level * (1 - ph)), face_w * 0.018, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(start, QPointF(x, y))
            r = face_w * 0.026
            drop = QPainterPath()
            drop.moveTo(x, y - r * 1.9)
            drop.cubicTo(x + r * 1.1, y - r * 0.4, x + r, y + r, x, y + r)
            drop.cubicTo(x - r, y + r, x - r * 1.1, y - r * 0.4, x, y - r * 1.9)
            p.setPen(QPen(_alpha(QColor(90, 150, 220), 0.65 * level * (1 - ph)), max(0.8, face_w * 0.006)))
            p.setBrush(_alpha(QColor(150, 205, 255), 0.95 * level * (1 - ph * ph)))
            p.drawPath(drop)
    p.restore()
