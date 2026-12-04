"""Screen-space effects and props.

Effects live in screen coordinates, not around Quptan: rain falls across the screen, a disco ball
hangs from the top edge, fireworks burst at fixed points. Two click-through layer windows draw
them (behind her and in front of her); each layer sizes itself to what's active and hides when idle.
"""
from __future__ import annotations

import math
import random
import time

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import (QBrush, QColor, QFont, QGuiApplication, QLinearGradient, QPainter, QPainterPath, QPen,
                           QRadialGradient)
from PySide6.QtWidgets import QWidget

MAX_PARTICLES = 700


def _a(c, a):
    c = QColor(c)
    c.setAlphaF(max(0.0, min(1.0, a)))
    return c


def heart_path(x, y, r):
    p = QPainterPath()
    p.moveTo(x, y + r * 0.9)
    p.cubicTo(x - r * 1.6, y - r * 0.2, x - r * 0.8, y - r * 1.3, x, y - r * 0.45)
    p.cubicTo(x + r * 0.8, y - r * 1.3, x + r * 1.6, y - r * 0.2, x, y + r * 0.9)
    return p


def star_path(x, y, r, points=4, inner=0.32, rot=0.0):
    p = QPainterPath()
    for i in range(points * 2):
        a = rot + i * math.pi / points
        rr = r if i % 2 == 0 else r * inner
        pt = QPointF(x + rr * math.sin(a), y - rr * math.cos(a))
        p.moveTo(pt) if i == 0 else p.lineTo(pt)
    p.closeSubpath()
    return p


# ====================================================================== props
class Prop:
    """An object on the desktop: its own position, motion and drawing. Never part of her sprite."""

    def __init__(self, kind, x, y, scale=1.0):
        self.kind, self.x, self.y, self.scale = kind, x, y, scale
        self.rot, self.vy, self.alpha = 0.0, 0.0, 0.0
        self.held = False
        self.state = {}
        self.born = time.monotonic()
        self.dying = None

    def bounds(self, u):
        r = 60 * self.scale * u / 5
        return QRectF(self.x - r * 1.4, self.y - r * 2.6, r * 2.8, r * 2.9)

    def draw(self, p: QPainter, u: float, t: float):
        p.save()
        p.translate(self.x, self.y)
        p.rotate(self.rot)
        s = self.scale * u / 5.0
        p.scale(s, s)
        p.setOpacity(self.alpha)
        DRAW_PROP[self.kind](p, t, self)
        p.restore()


def _teddy(p, t, prop):
    fur, line = QColor('#c98b5a'), QColor('#5a3622')
    p.setPen(QPen(line, 2))
    p.setBrush(fur)
    for ex in (-17, 17):
        p.drawEllipse(QPointF(ex, -82), 9, 9)
    p.drawEllipse(QPointF(0, -32), 24, 27)
    for ax in (-24, 24):
        p.drawEllipse(QPointF(ax, -38), 9, 13)
    for lx in (-13, 13):
        p.drawEllipse(QPointF(lx, -8), 11, 9)
    p.drawEllipse(QPointF(0, -64), 22, 20)
    p.setBrush(QColor('#efc9a6'))
    p.drawEllipse(QPointF(0, -57), 10, 7)
    p.setPen(Qt.NoPen)
    p.setBrush(line)
    p.drawEllipse(QPointF(-8, -68), 2.6, 3)
    p.drawEllipse(QPointF(8, -68), 2.6, 3)
    p.drawEllipse(QPointF(0, -60), 3.4, 2.4)
    p.setBrush(QColor('#e8546b'))
    p.drawEllipse(QPointF(-7, -46), 6, 4)
    p.drawEllipse(QPointF(7, -46), 6, 4)


def _pillow(p, t, prop):
    p.setPen(QPen(QColor('#8a7fb8'), 2.5))
    g = QLinearGradient(0, -40, 0, 0)
    g.setColorAt(0, QColor('#f3effc'))
    g.setColorAt(1, QColor('#d9d0f2'))
    p.setBrush(QBrush(g))
    path = QPainterPath()
    path.moveTo(-70, -6)
    path.cubicTo(-80, -30, -66, -44, -40, -40)
    path.cubicTo(-10, -48, 10, -48, 40, -40)
    path.cubicTo(66, -44, 80, -30, 70, -6)
    path.cubicTo(40, 2, -40, 2, -70, -6)
    p.drawPath(path)
    p.setPen(QPen(QColor('#b8aee0'), 1.5))
    p.drawLine(QPointF(-40, -24), QPointF(40, -24))


def _gift(p, t, prop):
    opened = prop.state.get('open', 0.0)
    p.setPen(QPen(QColor('#3b2a6b'), 2))
    p.setBrush(QColor('#7c5cd6'))
    p.drawRect(QRectF(-30, -52, 60, 52))
    p.setBrush(QColor('#ffd166'))
    p.drawRect(QRectF(-6, -52, 12, 52))
    p.save()  # lid lifts and tilts off when opened
    p.translate(0, -52 - 40 * opened)
    p.rotate(-35 * opened)
    p.setBrush(QColor('#8d70e0'))
    p.drawRect(QRectF(-34, -12, 68, 12))
    p.setBrush(QColor('#ffd166'))
    p.drawRect(QRectF(-6, -12, 12, 12))
    p.drawEllipse(QPointF(-10, -18), 10, 6)
    p.drawEllipse(QPointF(10, -18), 10, 6)
    p.restore()


def _flowers(p, t, prop):
    p.setPen(QPen(QColor('#3f8a4a'), 3))
    for dx, h in ((-10, 62), (0, 74), (12, 58)):
        p.drawLine(QPointF(0, 0), QPointF(dx, -h))
    p.setPen(QPen(QColor('#7a2a4a'), 1.5))
    for dx, h, col in ((-10, 62, '#ff7aa8'), (0, 74, '#ffd166'), (12, 58, '#c58bff')):
        p.setBrush(QColor(col))
        for k in range(5):
            a = k * 2 * math.pi / 5 + t * 0.3
            p.drawEllipse(QPointF(dx + 7 * math.cos(a), -h + 7 * math.sin(a)), 6, 6)
        p.setBrush(QColor('#fff3b0'))
        p.drawEllipse(QPointF(dx, -h), 4, 4)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor('#e8546b'))
    p.drawRect(QRectF(-8, -18, 16, 8))


def _balloon(p, t, prop):
    col = QColor(prop.state.get('color', '#ff6fa5'))
    p.setPen(QPen(QColor(90, 90, 100), 1.2))
    path = QPainterPath(QPointF(0, 0))
    path.cubicTo(-8, 30, 8, 50, 0, 80)
    p.drawPath(path)
    p.setPen(QPen(col.darker(140), 1.5))
    g = QRadialGradient(QPointF(-8, -30), 40)
    g.setColorAt(0, col.lighter(150))
    g.setColorAt(1, col)
    p.setBrush(QBrush(g))
    p.drawEllipse(QPointF(0, -28), 24, 30)


DRAW_PROP = {'teddy': _teddy, 'pillow': _pillow, 'gift': _gift, 'flowers': _flowers, 'balloon': _balloon}


# ====================================================================== effects engine
class FxEngine:
    def __init__(self):
        self.particles: list[dict] = []
        self.emitters: dict[str, dict] = {}
        self.props: dict[str, Prop] = {}
        self.u = 5.0                    # size unit (about char height / 75)
        self.floor_y = 900.0
        self.screen = QRect(0, 0, 1920, 1080)
        self.t = time.monotonic()
        self.quality = 'full'           # full | reduced | off

    # -------------------------------------------------------- control
    def start(self, name, **params):
        e = self.emitters.get(name)
        if e is None:
            e = {'t0': time.monotonic(), 'level': 0.0}
            self.emitters[name] = e
        e.update(params)
        e['on'] = True
        e.pop('until', None)
        return e

    def stop(self, name):
        if name in self.emitters:
            self.emitters[name]['on'] = False

    def stop_all(self, keep=()):
        for n in list(self.emitters):
            if n not in keep:
                self.stop(n)

    def burst(self, name, duration, **params):
        e = self.start(name, **params)
        e['until'] = time.monotonic() + duration
        return e

    def add_prop(self, key, kind, x, y, scale=1.0):
        p = Prop(kind, x, y, scale)
        self.props[key] = p
        return p

    def remove_prop(self, key):
        if key in self.props:
            self.props[key].dying = time.monotonic()

    def active(self) -> bool:
        return bool(self.particles) or any(e['level'] > 0.01 for e in self.emitters.values()) or bool(self.props)

    def spawn(self, **p):
        if len(self.particles) < MAX_PARTICLES:
            p.setdefault('age', 0.0)
            self.particles.append(p)

    # -------------------------------------------------------- simulation
    def step(self, dt):
        now = time.monotonic()
        dt = min(dt, 0.1)
        if self.quality == 'off':
            self.particles.clear()
        for name, e in list(self.emitters.items()):
            if e.get('until') and now > e['until']:
                e['on'] = False
            target = 1.0 if e['on'] else 0.0
            e['level'] += (target - e['level']) * min(1.0, dt * (1.5 if e['on'] else 1.0))
            if not e['on'] and e['level'] < 0.01:
                del self.emitters[name]
                continue
            if self.quality != 'off':
                EMIT.get(name, lambda *a: None)(self, e, dt, now)
        alive = []
        for p in self.particles:
            p['age'] += dt
            p['x'] += p.get('vx', 0.0) * dt
            p['y'] += p.get('vy', 0.0) * dt
            p['vy'] = p.get('vy', 0.0) + p.get('g', 0.0) * dt
            p['vx'] = p.get('vx', 0.0) * (1 - p.get('drag', 0.0) * dt)
            if p['age'] < p['life'] and (p.get('kind') != 'rain' or p['y'] < self.floor_y):
                alive.append(p)
            elif p.get('kind') == 'rain' and random.random() < 0.25:
                self.spawn(kind='splash', x=p['x'], y=self.floor_y, life=0.35, layer='front')
        self.particles = alive
        for key, pr in list(self.props.items()):
            if pr.dying:
                pr.alpha -= dt * 2.5
                if pr.alpha <= 0:
                    del self.props[key]
                    continue
            else:
                pr.alpha = min(1.0, pr.alpha + dt * 2.5)
            if pr.kind == 'balloon' and not pr.held:
                pr.y -= 40 * dt * pr.scale
                pr.x += math.sin(now * 1.3 + pr.born) * 12 * dt
                pr.rot = 6 * math.sin(now * 1.1 + pr.born)
                if pr.y < self.screen.top() - 120:
                    del self.props[key]

    # -------------------------------------------------------- bounds per layer
    def bounds(self, layer) -> QRect:
        full = self.screen
        r = QRectF()
        for name, e in self.emitters.items():
            b = EMIT_BOUNDS.get(name, {}).get(layer)
            if b == 'full':
                return QRect(full)
            if callable(b):
                r = r.united(b(self, e))
        for p in self.particles:
            if p.get('layer', 'back') == layer:
                s = p.get('r', 6) * 6 + 20
                r = r.united(QRectF(p['x'] - s, p['y'] - s, 2 * s, 2 * s))
        if layer == 'back':
            for pr in self.props.values():
                if not pr.held:
                    r = r.united(pr.bounds(self.u))
        if r.isEmpty():
            return QRect()
        return r.toAlignedRect().adjusted(-8, -8, 8, 8).intersected(full)

    # -------------------------------------------------------- drawing
    def draw(self, p: QPainter, layer: str):
        t = time.monotonic()
        for name, e in self.emitters.items():
            DRAW_EMITTER.get((name, layer), lambda *a: None)(self, p, e, t)
        for q in self.particles:
            if q.get('layer', 'back') == layer:
                DRAW_PARTICLE[q['kind']](self, p, q, t)
        if layer == 'back':
            for pr in self.props.values():
                if not pr.held:
                    pr.draw(p, self.u, t)


# ---------------------------------------------------------------- emitters
def _e_rain(fx, e, dt, now):
    n = int((90 if e.get('heavy') else 45) * e['level'] * dt * 10 * (0.5 if fx.quality == 'reduced' else 1))
    s = fx.screen
    for _ in range(n):
        fx.spawn(kind='rain', x=random.uniform(s.left(), s.right() + 60), y=random.uniform(s.top() - 40, s.top()),
                 vx=-50, vy=random.uniform(650, 820) * (1.2 if e.get('heavy') else 1.0), life=4.0, layer='front')


def _e_confetti(fx, e, dt, now):
    s = fx.screen
    for _ in range(int(25 * e['level'] * dt * 10 * (0.5 if fx.quality == 'reduced' else 1))):
        fx.spawn(kind='confetti', x=random.uniform(s.left(), s.right()), y=s.top() - 10, vx=random.uniform(-40, 40),
                 vy=random.uniform(110, 190), life=9.0, spin=random.uniform(-500, 500), layer='front',
                 col=random.choice(['#ff6fa5', '#ffd166', '#7c5cd6', '#5ec2ff', '#ffffff', '#7be0a8']))


def _e_sparkles(fx, e, dt, now):
    cx, cy, rad = e.get('cx', 800), e.get('cy', 600), e.get('radius', 300)
    if random.random() < 8 * dt * e['level']:
        fx.spawn(kind='sparkle', x=cx + random.uniform(-rad, rad), y=cy + random.uniform(-rad, rad * 0.4), life=1.1,
                 r=random.uniform(0.8, 1.8) * fx.u, layer='front')


def _e_hearts(fx, e, dt, now):
    s = fx.screen
    if random.random() < 9 * dt * e['level']:
        fx.spawn(kind='heart', x=random.uniform(s.left(), s.right()), y=fx.floor_y + 10, vx=random.uniform(-12, 12),
                 vy=random.uniform(-80, -45), life=9.0, r=random.uniform(1.0, 2.2) * fx.u, layer='back',
                 col=random.choice(['#ff6fa5', '#ff3d6e', '#ffb3cf']))
    if random.random() < 14 * dt * e['level']:
        fx.spawn(kind='dot', x=random.uniform(s.left(), s.right()), y=random.uniform(s.top(), fx.floor_y), vy=-8,
                 life=3.0, r=random.uniform(1.5, 3.0), col='#ffb0d0', layer='back')


def _e_motes(fx, e, dt, now):
    cx, rad = e.get('cx', 800), e.get('radius', 500)
    col = e.get('color', '#ffd9a0')
    if random.random() < 10 * dt * e['level']:
        fx.spawn(kind='dot', x=cx + random.uniform(-rad, rad), y=fx.floor_y - random.uniform(0, rad * 1.2),
                 vx=random.uniform(-6, 6), vy=random.uniform(-12, -4), life=6.0, r=random.uniform(1.2, 2.6), col=col, layer='back')


def _e_zzz(fx, e, dt, now):
    if random.random() < 0.9 * dt * e['level']:
        fx.spawn(kind='z', x=e['x'], y=e['y'], vx=random.uniform(10, 22), vy=-28, life=3.2, r=fx.u * 2.6, layer='front')


def _e_notes(fx, e, dt, now):
    if random.random() < 1.2 * dt * e['level']:
        fx.spawn(kind='note', x=e['x'] + random.uniform(-60, 60), y=e['y'], vx=random.uniform(-10, 10), vy=-40,
                 life=3.0, r=fx.u * 2.6, layer='back', glyph=random.choice(['♪', '♫']))


def _e_fireworks(fx, e, dt, now):
    s = fx.screen
    if random.random() < e.get('rate', 1.6) * dt * e['level']:
        x = random.uniform(s.left() + s.width() * 0.08, s.right() - s.width() * 0.08)
        top = random.uniform(s.top() + s.height() * 0.1, s.top() + s.height() * 0.45)
        fx.spawn(kind='rocket', x=x, y=fx.floor_y, vy=-(fx.floor_y - top) / 0.9, life=0.9, layer='front',
                 col=QColor.fromHsvF(random.random(), 0.75, 1.0).name())


def _e_poppers(fx, e, dt, now):
    if not e.get('fired'):
        e['fired'] = True
        s = fx.screen
        for side in (-1, 1):
            x0 = s.left() + 40 if side < 0 else s.right() - 40
            for _ in range(60):
                a = math.radians(random.uniform(55, 80))
                v = random.uniform(500, 900)
                fx.spawn(kind='confetti', x=x0, y=fx.floor_y, vx=(1 if side < 0 else -1) * v * math.cos(a),
                         vy=-v * math.sin(a), g=420, drag=0.6, life=5.0, spin=random.uniform(-600, 600), layer='front',
                         col=random.choice(['#ff6fa5', '#ffd166', '#7c5cd6', '#5ec2ff', '#ffffff']))


def _e_flash(fx, e, dt, now):
    pass


def _e_balloons(fx, e, dt, now):
    s = fx.screen
    if random.random() < 0.5 * dt * e['level'] and sum(1 for p in fx.props.values() if p.kind == 'balloon') < 7:
        k = f'balloon{int(now * 1000)}'
        b = fx.add_prop(k, 'balloon', random.uniform(s.left() + 80, s.right() - 80), fx.floor_y + 40, random.uniform(0.9, 1.3))
        b.state['color'] = random.choice(['#ff6fa5', '#ffd166', '#7c5cd6', '#5ec2ff', '#7be0a8'])


def _e_smoke(fx, e, dt, now):
    cx, rad = e.get('cx', 800), e.get('radius', 400)
    if random.random() < 4 * dt * e['level']:
        fx.spawn(kind='smoke', x=cx + random.uniform(-rad, rad), y=fx.floor_y - random.uniform(0, 80), vx=random.uniform(-8, 8),
                 vy=-14, life=6.0, r=fx.u * random.uniform(3, 6), layer='back')


EMIT = {'rain': _e_rain, 'confetti': _e_confetti, 'sparkles': _e_sparkles, 'hearts': _e_hearts, 'motes': _e_motes,
        'zzz': _e_zzz, 'notes': _e_notes, 'fireworks': _e_fireworks, 'poppers': _e_poppers, 'flash': _e_flash,
        'balloons': _e_balloons, 'smoke': _e_smoke}

_full = {'back': 'full'}
_front_full = {'front': 'full'}


def _disco_bounds(fx, e):
    x = e.get('x', 800)
    return QRectF(x - 60, fx.screen.top(), 120, 220)


EMIT_BOUNDS = {
    'rain': {'front': 'full', 'back': 'full'}, 'clouds': {'back': 'full'}, 'tint': {'back': 'full'},
    'confetti': {'front': 'full'}, 'hearts': {'back': 'full'}, 'glow': {'back': 'full'}, 'rays': {'back': 'full'},
    'fireworks': {'front': 'full'}, 'poppers': {'front': 'full'}, 'flash': {'front': 'full'},
    'disco': {'front': _disco_bounds, 'back': 'full'}, 'balloons': {'back': 'full'},
}


# ---------------------------------------------------------------- emitter drawing (continuous visuals)
def _d_tint(fx, p, e, t):
    c = QColor(e.get('color', '#4a6eb4'))
    p.fillRect(fx.screen, _a(c, e.get('alpha', 0.10) * e['level']))


def _d_clouds(fx, p, e, t):
    s = fx.screen
    k = e['level']
    for i, (fx_, fy, sc) in enumerate(((0.15, 0.08, 1.0), (0.45, 0.05, 1.4), (0.75, 0.1, 1.1), (0.92, 0.04, 0.8))):
        cx = s.left() + s.width() * fx_ + 30 * math.sin(t * 0.2 + i)
        cy = s.top() + s.height() * fy
        p.setPen(Qt.NoPen)
        p.setBrush(_a(QColor(120, 132, 152), 0.85 * k))
        u = fx.u * 2.2 * sc
        for dx, dy, r in ((-4, 0.5, 3.0), (-1, -1, 4.0), (2.6, 0, 3.4), (5, 0.8, 2.4)):
            p.drawEllipse(QPointF(cx + dx * u, cy + dy * u), r * u, r * u * 0.85)


def _d_glow(fx, p, e, t):
    s = fx.screen
    g = QRadialGradient(QPointF(e.get('cx', s.center().x()), e.get('cy', s.center().y())), s.width() * 0.45)
    c = QColor(e.get('color', '#ff96c8'))
    g.setColorAt(0, _a(c, 0.14 * e['level']))
    g.setColorAt(1, _a(c, 0.0))
    p.fillRect(s, QBrush(g))


def _d_rays(fx, p, e, t):
    s = fx.screen
    cx = e.get('cx', s.center().x())
    for i in range(6):
        ang = -60 + i * 24 + 10 * math.sin(t * 0.6 + i)
        g = QLinearGradient(cx, s.top(), cx + 800 * math.sin(math.radians(ang)), fx.floor_y)
        g.setColorAt(0, _a(QColor(255, 236, 170), 0.12 * e['level']))
        g.setColorAt(1, _a(QColor(255, 236, 170), 0.0))
        path = QPainterPath()
        path.moveTo(cx - 12, s.top())
        path.lineTo(cx + 12, s.top())
        h = fx.floor_y - s.top()
        path.lineTo(cx + h * math.tan(math.radians(ang + 5)), fx.floor_y)
        path.lineTo(cx + h * math.tan(math.radians(ang - 5)), fx.floor_y)
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(g))
        p.drawPath(path)


def _disco_pos(fx, e, t):
    drop = min(1.0, (t - e['t0']) / 1.6)
    k = 1 - (1 - drop) ** 3
    return e.get('x', 800), fx.screen.top() - 60 + 170 * k


def _d_disco_front(fx, p, e, t):
    x, y = _disco_pos(fx, e, t)
    r = fx.u * 4.2
    p.setPen(QPen(QColor('#cfd3da'), 1.5))
    p.drawLine(QPointF(x, fx.screen.top()), QPointF(x, y - r))
    p.setPen(Qt.NoPen)
    p.setBrush(QColor('#9aa1ad'))
    p.drawEllipse(QPointF(x, y), r, r)
    for row in range(-3, 4):
        yy = y + row * r * 0.27
        half = math.sqrt(max(0.0, r * r - (row * r * 0.27) ** 2))
        for k in range(12):
            ang = (t * 1.8 + k * math.pi / 6 + row * 0.35) % (2 * math.pi)
            if math.cos(ang) < 0:
                continue
            xx = x + half * math.sin(ang)
            shine = 0.3 + 0.7 * max(0.0, math.cos(ang + t * 3))
            p.setBrush(QColor.fromHsvF((k * 0.11 + t * 0.15) % 1.0, 0.2, 1.0, shine * e['level']))
            p.drawRect(QRectF(xx - r * 0.1, yy - r * 0.1, r * 0.2, r * 0.18))
    p.setBrush(_a(QColor('#ffffff'), e['level']))
    p.drawPath(star_path(x + r * 0.5, y - r * 0.45, fx.u * (0.8 + 0.5 * math.sin(t * 8))))


def _d_disco_back(fx, p, e, t):
    """Sweeping spotlights and lasers coming from the ball."""
    x, y = _disco_pos(fx, e, t)
    k = e['level'] * min(1.0, (t - e['t0']) / 1.6)
    for i in range(5):
        ang = math.sin(t * 0.7 + i * 1.3) * 55
        hue = (i / 5 + t * 0.07) % 1.0
        h = fx.floor_y - y
        g = QLinearGradient(x, y, x + h * math.tan(math.radians(ang)), fx.floor_y)
        c = QColor.fromHsvF(hue, 0.7, 1.0)
        g.setColorAt(0, _a(c, 0.22 * k))
        g.setColorAt(1, _a(c, 0.04 * k))
        path = QPainterPath(QPointF(x, y))
        path.lineTo(x + h * math.tan(math.radians(ang - 6)), fx.floor_y)
        path.lineTo(x + h * math.tan(math.radians(ang + 6)), fx.floor_y)
        path.closeSubpath()
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(g))
        p.drawPath(path)
        lx = x + h * math.tan(math.radians(ang))
        p.setBrush(_a(c, 0.25 * k))
        p.drawEllipse(QPointF(lx, fx.floor_y - 6), 60, 12)
    for i in range(4):  # thin lasers
        ang = math.sin(t * 1.9 + i * 2.1) * 70
        c = QColor.fromHsvF((0.3 + i * 0.22 + t * 0.1) % 1.0, 1.0, 1.0)
        p.setPen(QPen(_a(c, 0.55 * k), 1.6))
        h = fx.floor_y - y
        p.drawLine(QPointF(x, y), QPointF(x + h * math.tan(math.radians(ang)), fx.floor_y))


def _d_flash(fx, p, e, t):
    el = t - e['t0']
    p.fillRect(fx.screen, _a(QColor('#ffffff'), max(0.0, 0.45 * (1 - el / 0.35))))


def _d_flying_heart(fx, p, e, t):
    el = t - e['t0']
    if el > 2.4:
        return
    k = 1 - (1 - min(1.0, el / 2.0)) ** 2
    s = fx.screen
    x = e['x'] + (s.center().x() - e['x']) * k
    y = e['y'] + (s.center().y() - e['y']) * k
    r = fx.u * (1.5 + 30 * k ** 2.2)
    p.setPen(Qt.NoPen)
    p.setBrush(_a(QColor('#ff3d6e'), 0.95 * max(0.0, 1 - max(0.0, el - 1.7) / 0.7)))
    p.drawPath(heart_path(x, y, r))


DRAW_EMITTER = {('tint', 'back'): _d_tint, ('clouds', 'back'): _d_clouds, ('glow', 'back'): _d_glow,
                ('rays', 'back'): _d_rays, ('disco', 'front'): _d_disco_front, ('disco', 'back'): _d_disco_back,
                ('flash', 'front'): _d_flash, ('flying_heart', 'front'): _d_flying_heart}
EMIT_BOUNDS['flying_heart'] = {'front': 'full'}


# ---------------------------------------------------------------- particle drawing
def _p_fade(q, fadein=0.15):
    return min(1.0, (q['life'] - q['age']) / 0.5, q['age'] / fadein if fadein else 1.0)


def _p_rain(fx, p, q, t):
    p.setPen(QPen(_a(QColor(175, 205, 240), 0.55), 1.4))
    p.drawLine(QPointF(q['x'], q['y']), QPointF(q['x'] - 2.5, q['y'] + 16))


def _p_splash(fx, p, q, t):
    p.setPen(QPen(_a(QColor(190, 215, 245), 0.6 * (1 - q['age'] / q['life'])), 1.2))
    p.setBrush(Qt.NoBrush)
    r = 2 + q['age'] * 22
    p.drawEllipse(QPointF(q['x'], q['y']), r, r * 0.3)


def _p_confetti(fx, p, q, t):
    p.save()
    p.translate(q['x'], q['y'])
    p.rotate(q['age'] * q['spin'])
    p.setPen(Qt.NoPen)
    p.setBrush(_a(QColor(q['col']), _p_fade(q, 0)))
    w = fx.u * 1.4
    p.drawRect(QRectF(-w / 2, -w / 4, w, w / 2))
    p.restore()


def _p_sparkle(fx, p, q, t):
    k = math.sin(math.pi * q['age'] / q['life'])
    p.setPen(Qt.NoPen)
    p.setBrush(_a(QColor(255, 240, 200), k))
    p.drawPath(star_path(q['x'], q['y'], q['r'] * (0.6 + 0.4 * k)))


def _p_heart(fx, p, q, t):
    p.setPen(Qt.NoPen)
    p.setBrush(_a(QColor(q['col']), 0.8 * _p_fade(q, 0.6)))
    p.drawPath(heart_path(q['x'] + math.sin(q['age'] * 1.7 + q['r']) * 8, q['y'], q['r']))


def _p_dot(fx, p, q, t):
    p.setPen(Qt.NoPen)
    p.setBrush(_a(QColor(q['col']), 0.7 * math.sin(math.pi * q['age'] / q['life'])))
    p.drawEllipse(QPointF(q['x'] + math.sin(q['age'] * 1.3 + q['x']) * 6, q['y']), q['r'], q['r'])


def _p_text(fx, p, q, t, text, col):
    f = QFont('Segoe UI')
    f.setBold(True)
    f.setPixelSize(max(8, int(q['r'] * (0.7 + 0.5 * q['age'] / q['life']))))
    path = QPainterPath()
    path.addText(QPointF(q['x'], q['y']), f, text)
    k = math.sin(math.pi * q['age'] / q['life'])
    p.setPen(QPen(_a(QColor('#ffffff'), k), 2.5))
    p.setBrush(Qt.NoBrush)
    p.drawPath(path)
    p.setPen(Qt.NoPen)
    p.setBrush(_a(QColor(col), k))
    p.drawPath(path)


def _p_z(fx, p, q, t):
    _p_text(fx, p, q, t, 'z', '#7c5cd6')


def _p_note(fx, p, q, t):
    _p_text(fx, p, q, t, q.get('glyph', '♪'), '#7c5cd6')


def _p_rocket(fx, p, q, t):
    p.setPen(QPen(_a(QColor(q['col']), 0.9), 2.2))
    p.drawLine(QPointF(q['x'], q['y']), QPointF(q['x'], q['y'] + 18))
    if q['life'] - q['age'] < 0.03 and not q.get('boom'):
        q['boom'] = True
        for k in range(40):
            a = k * 2 * math.pi / 40
            v = random.uniform(160, 260)
            fx.spawn(kind='spark', x=q['x'], y=q['y'], vx=v * math.cos(a), vy=v * math.sin(a), g=120, drag=0.9,
                     life=1.4, col=q['col'], layer='front')


def _p_spark(fx, p, q, t):
    p.setPen(Qt.NoPen)
    p.setBrush(_a(QColor(q['col']), 1 - q['age'] / q['life']))
    p.drawEllipse(QPointF(q['x'], q['y']), 2.4, 2.4)


def _p_smoke(fx, p, q, t):
    g = QRadialGradient(QPointF(q['x'], q['y']), q['r'] * (1 + q['age'] / q['life']))
    g.setColorAt(0, _a(QColor(90, 60, 140), 0.3 * math.sin(math.pi * q['age'] / q['life'])))
    g.setColorAt(1, _a(QColor(90, 60, 140), 0.0))
    p.setPen(Qt.NoPen)
    p.setBrush(QBrush(g))
    rr = q['r'] * (1 + q['age'] / q['life'])
    p.drawEllipse(QPointF(q['x'], q['y']), rr, rr)


DRAW_PARTICLE = {'rain': _p_rain, 'splash': _p_splash, 'confetti': _p_confetti, 'sparkle': _p_sparkle, 'heart': _p_heart,
                 'dot': _p_dot, 'z': _p_z, 'note': _p_note, 'rocket': _p_rocket, 'spark': _p_spark, 'smoke': _p_smoke}


# ====================================================================== layer windows
class FxLayer(QWidget):
    """A click-through transparent window that draws one effects layer, sized to what's active."""

    def __init__(self, engine: FxEngine, layer: str):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool |
                         Qt.WindowTransparentForInput | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setWindowTitle(f'Quptan effects ({layer})')
        self.engine, self.layer = engine, layer
        self.region = QRect()

    def sync(self):
        """Resize to what's active; hide when there's nothing to draw. Returns True if visible."""
        b = self.engine.bounds(self.layer)
        if b.isEmpty():
            if self.isVisible():
                self.hide()
            return False
        # grow quickly, shrink lazily (resizing a layered window costs a full repaint)
        if not self.region.contains(b) or self.region.width() * self.region.height() > 2.5 * max(1, b.width() * b.height()):
            self.region = b
            self.setGeometry(b)
        if not self.isVisible():
            self.show()
        self.update()
        return True

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(-self.region.x(), -self.region.y())
        self.engine.draw(p, self.layer)
        p.end()
