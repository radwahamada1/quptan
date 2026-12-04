"""GPU effects: the same API scenes use (start/stop/burst/props), drawn by Qt Quick on Direct3D 11.

Measured on this PC: a full-screen transparent Qt Quick layer with hundreds of GPU particles runs at
~55-60 fps for under 10% of a CPU core, versus ~95% for a CPU-painted layered window.
"""
from __future__ import annotations

import math
import os
import random
import time

from PySide6.QtCore import QMetaObject, QPointF, QRect, QRectF, Qt, QUrl, Q_ARG
from PySide6.QtGui import (QBrush, QColor, QFont, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath, QPen,
                           QRadialGradient)
from PySide6.QtQuick import QQuickView

from ..config import APP_DIR
from .fx import DRAW_PROP, Prop, heart_path, star_path

QML = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'qml', 'fx.qml')
ASSETS = APP_DIR / 'fx_assets'
LEVEL_PROPS = {'rain': 'rainLevel', 'clouds': 'cloudsLevel', 'tint': 'tintLevel', 'glow': 'glowLevel', 'rays': 'raysLevel',
               'confetti': 'confettiLevel', 'hearts': 'heartsLevel', 'sparkles': 'sparkLevel', 'motes': 'motesLevel',
               'zzz': 'zzzLevel', 'notes': 'notesLevel', 'smoke': 'smokeLevel', 'disco': 'discoLevel'}
BACK_ONLY = {'clouds', 'tint', 'glow', 'rays', 'hearts', 'motes', 'notes', 'smoke'}
FRONT_ONLY = {'rain', 'confetti', 'sparkles', 'zzz'}


# ---------------------------------------------------------------- particle images (made once)
def _img(w, h):
    im = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
    im.fill(Qt.transparent)
    p = QPainter(im)
    p.setRenderHint(QPainter.Antialiasing)
    return im, p


def make_assets(force=False):
    ASSETS.mkdir(parents=True, exist_ok=True)
    if (ASSETS / 'v4.ok').exists() and not force:
        return
    im, p = _img(8, 48)  # rain streak
    g = QLinearGradient(0, 0, 0, 48)
    g.setColorAt(0, QColor(180, 210, 245, 0))
    g.setColorAt(1, QColor(190, 220, 250, 200))
    p.setPen(QPen(QBrush(g), 2.4))
    p.drawLine(QPointF(5, 0), QPointF(3, 48))
    p.end(); im.save(str(ASSETS / 'rain.png'))
    im, p = _img(24, 12)
    p.fillRect(0, 0, 24, 12, QColor('white')); p.end(); im.save(str(ASSETS / 'confetti.png'))
    im, p = _img(64, 64)
    p.setPen(Qt.NoPen); p.setBrush(QColor('white')); p.drawPath(heart_path(32, 30, 20)); p.end(); im.save(str(ASSETS / 'heart.png'))
    im, p = _img(128, 128)  # the flying kiss heart is a plain image (not GPU-tinted), so it's drawn red
    g = QRadialGradient(54, 44, 70)
    g.setColorAt(0, QColor('#ff7a9a')); g.setColorAt(1, QColor('#e8264f'))
    p.setPen(QPen(QColor('#b5163a'), 3)); p.setBrush(QBrush(g)); p.drawPath(heart_path(64, 60, 40)); p.end(); im.save(str(ASSETS / 'heart_red.png'))
    im, p = _img(48, 48)
    p.setPen(Qt.NoPen); p.setBrush(QColor('white')); p.drawPath(star_path(24, 24, 22)); p.end(); im.save(str(ASSETS / 'star.png'))
    im, p = _img(32, 32)
    rg = QRadialGradient(16, 16, 16)
    rg.setColorAt(0, QColor(255, 255, 255, 255)); rg.setColorAt(0.5, QColor(255, 255, 255, 200)); rg.setColorAt(1, QColor(255, 255, 255, 0))
    p.setPen(Qt.NoPen); p.setBrush(QBrush(rg)); p.drawEllipse(0, 0, 32, 32); p.end(); im.save(str(ASSETS / 'dot.png'))
    im, p = _img(64, 64)
    rg = QRadialGradient(32, 32, 32)
    rg.setColorAt(0, QColor(90, 60, 140, 110)); rg.setColorAt(1, QColor(90, 60, 140, 0))
    p.setPen(Qt.NoPen); p.setBrush(QBrush(rg)); p.drawEllipse(0, 0, 64, 64); p.end(); im.save(str(ASSETS / 'smoke.png'))
    for name, glyph in (('note', '♪'), ('z', 'z')):
        im, p = _img(64, 64)
        f = QFont('Segoe UI'); f.setBold(True); f.setPixelSize(50)
        path = QPainterPath(); path.addText(QPointF(14, 50), f, glyph)
        p.setPen(QPen(QColor('white'), 5)); p.drawPath(path)
        p.setPen(Qt.NoPen); p.setBrush(QColor('#7c5cd6')); p.drawPath(path); p.end(); im.save(str(ASSETS / f'{name}.png'))
    im, p = _img(240, 120)  # cloud
    p.setPen(Qt.NoPen); p.setBrush(QColor(122, 134, 156, 235))
    for cx, cy, r in ((60, 75, 40), (110, 55, 52), (165, 70, 44), (200, 85, 30), (120, 90, 40)):
        p.drawEllipse(QPointF(cx, cy), r, r * 0.85)
    p.end(); im.save(str(ASSETS / 'cloud.png'))
    im, p = _img(512, 512)
    rg = QRadialGradient(256, 256, 256)
    rg.setColorAt(0, QColor(255, 150, 200, 60)); rg.setColorAt(1, QColor(255, 150, 200, 0))
    p.setPen(Qt.NoPen); p.setBrush(QBrush(rg)); p.drawRect(0, 0, 512, 512); p.end(); im.save(str(ASSETS / 'glow.png'))
    im, p = _img(128, 512)  # light ray: narrow at the top, wide and faded at the bottom
    lg = QLinearGradient(0, 0, 0, 512)
    lg.setColorAt(0, QColor(255, 236, 170, 70)); lg.setColorAt(1, QColor(255, 236, 170, 0))
    path = QPainterPath(); path.moveTo(56, 0); path.lineTo(72, 0); path.lineTo(128, 512); path.lineTo(0, 512); path.closeSubpath()
    p.setPen(Qt.NoPen); p.setBrush(QBrush(lg)); p.drawPath(path); p.end(); im.save(str(ASSETS / 'ray.png'))
    for i, hue in enumerate((0.0, 0.15, 0.33, 0.55, 0.8)):
        im, p = _img(160, 512)
        c = QColor.fromHsvF(hue, 0.7, 1.0)
        lg = QLinearGradient(0, 0, 0, 512)
        c0, c1 = QColor(c), QColor(c)
        c0.setAlpha(80); c1.setAlpha(12)
        lg.setColorAt(0, c0); lg.setColorAt(1, c1)
        path = QPainterPath(); path.moveTo(78, 0); path.lineTo(82, 0); path.lineTo(160, 512); path.lineTo(0, 512); path.closeSubpath()
        p.setPen(Qt.NoPen); p.setBrush(QBrush(lg)); p.drawPath(path)
        p.setBrush(QColor(c.red(), c.green(), c.blue(), 60)); p.drawEllipse(QRectF(20, 486, 120, 24)); p.end()
        im.save(str(ASSETS / f'beam{i}.png'))
    im, p = _img(128, 128)  # disco ball
    p.setPen(Qt.NoPen); p.setBrush(QColor('#8f97a6')); p.drawEllipse(4, 4, 120, 120)
    for row in range(-5, 6):
        y = 64 + row * 10.5
        half = math.sqrt(max(0.0, 58 ** 2 - (row * 10.5) ** 2))
        n = max(3, int(half / 9))
        for k in range(-n, n + 1):
            x = 64 + k * half / n
            p.setBrush(QColor.fromHsvF(random.random(), 0.15, random.uniform(0.6, 1.0)))
            p.drawRect(QRectF(x - 4, y - 4, 8, 8))
    p.end(); im.save(str(ASSETS / 'disco.png'))
    # props
    for kind, variants in (('teddy', [{}]), ('pillow', [{}]), ('flowers', [{}]), ('gift', [{'open': 0.0}, {'open': 1.0}]),
                           ('balloon', [{'color': c} for c in ('#ff6fa5', '#ffd166', '#7c5cd6', '#5ec2ff', '#7be0a8')])):
        for i, st in enumerate(variants):
            im, p = _img(240, 280)
            p.translate(120, 270)
            p.scale(1.6, 1.6)
            pr = Prop(kind, 0, 0)
            pr.state = st
            DRAW_PROP[kind](p, 0.0, pr)
            p.end()
            im.save(str(ASSETS / f'prop_{kind}_{i}.png'))
    (ASSETS / 'v4.ok').write_text('ok')


class _HostedLayer:
    """An effects layer living inside the character's own full-screen window (same API as a view)."""

    def __init__(self, item):
        self.item = item
        self._g = QRect()

    def rootObject(self):
        return self.item

    def geometry(self):
        return self._g

    def setGeometry(self, g):
        self._g = QRect(g)
        self.item.setProperty('width', g.width())
        self.item.setProperty('height', g.height())

    def show(self):
        self.item.setProperty('visible', True)

    def hide(self):
        self.item.setProperty('visible', False)

    def raise_(self):
        pass


class GpuFx:
    """Drop-in replacement for FxEngine whose drawing happens on the GPU.

    With `host` (a QQuickView whose window covers the screen), both layers are items inside that one
    window: back layer under her body, front layer over it. Without it, each layer is its own
    click-through window (the old way, kept for the benches)."""

    def __init__(self, host=None):
        make_assets()
        if host is not None:
            self._init_hosted(host)
            return
        self.emitters: dict[str, dict] = {}
        self.props: dict[str, Prop] = {}
        self.particles = []           # (kept for API compatibility; the GPU owns the particles)
        self.u = 5.0
        self.floor_y = 900.0
        self.screen = QRect(0, 0, 1920, 1080)
        self.quality = 'full'
        self._fw_next = 0.0
        self._pending_booms = []
        self.views = {}
        for layer in ('back', 'front'):
            v = QQuickView()
            v.setFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowTransparentForInput)
            v.setColor(QColor(0, 0, 0, 0))
            v.setResizeMode(QQuickView.SizeRootObjectToView)
            v.setTitle(f'Quptan effects ({layer})')
            v.setSource(QUrl.fromLocalFile(QML))
            root = v.rootObject()
            if root is None:
                raise RuntimeError('Effects layer failed to load: ' + '; '.join(e.toString() for e in v.errors()))
            root.setProperty('fxLayer', layer)
            root.setProperty('assets', QUrl.fromLocalFile(str(ASSETS)).toString())
            self.views[layer] = v
        self._shown = False
        self._cache = {}
        self._pending_calls = []

    def _init_hosted(self, host):
        from PySide6.QtQml import QQmlComponent, QQmlEngine
        self._common_state()
        comp = QQmlComponent(host.engine(), QUrl.fromLocalFile(QML))
        root = host.rootObject()
        for layer, z in (('back', -1000), ('front', 1000)):
            item = comp.create()
            if item is None:
                raise RuntimeError('Effects layer failed to load: ' + '; '.join(e.toString() for e in comp.errors()))
            QQmlEngine.setObjectOwnership(item, QQmlEngine.CppOwnership)
            item.setParent(root)
            item.setParentItem(root)
            item.setProperty('z', z)
            item.setProperty('visible', False)
            item.setProperty('fxLayer', layer)
            item.setProperty('assets', QUrl.fromLocalFile(str(ASSETS)).toString())
            self.views[layer] = _HostedLayer(item)

    def _common_state(self):
        self.emitters, self.props, self.particles = {}, {}, []
        self.u, self.floor_y, self.screen, self.quality = 5.0, 900.0, QRect(0, 0, 1920, 1080), 'full'
        self._fw_next, self._pending_booms, self.views = 0.0, [], {}
        self._shown, self._cache, self._pending_calls = False, {}, []

    # -------------------------------------------------------- scene API (same as FxEngine)
    def start(self, name, **params):
        e = self.emitters.get(name)
        if e is None:
            e = {'t0': time.monotonic(), 'level': 0.0}
            self.emitters[name] = e
        e.update(params)
        if name == 'disco' and 'x' in params:  # keep the ball where its light sweep stays on screen
            s = self.screen
            e['x'] = min(max(params['x'], s.left() + s.width() * 0.2), s.right() - s.width() * 0.2)
        e['on'] = True
        e.pop('until', None)
        # one-shot effects fire once the layers are sized and on screen (next push)
        if name == 'poppers':
            self._pending_calls.append(('front', 'poppers', ()))
        elif name == 'flash':
            self._pending_calls.append(('front', 'flash', ()))
        elif name == 'flying_heart':
            self._pending_calls.append(('front', 'flyingHeart', ('screen', e.get('x', 0), e.get('y', 0))))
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
        if kind == 'balloon':
            p.state['color_i'] = random.randrange(5)
        self.props[key] = p
        return p

    def remove_prop(self, key):
        if key in self.props:
            self.props[key].dying = time.monotonic()

    def spawn(self, **p):
        pass

    def active(self) -> bool:
        return any(e['level'] > 0.01 or e['on'] for e in self.emitters.values()) or bool(self.props)

    # -------------------------------------------------------- per tick
    def _call(self, layer, fn, *args):
        root = self.views[layer].rootObject()
        if root is not None:
            QMetaObject.invokeMethod(root, fn, *[Q_ARG('QVariant', a) for a in args])

    def step(self, dt):
        now = time.monotonic()
        for name, e in list(self.emitters.items()):
            if e.get('until') and now > e['until']:
                e['on'] = False
            target = 1.0 if (e['on'] and self.quality != 'off') else 0.0
            if self.quality == 'reduced' and name in ('confetti', 'rain', 'hearts', 'rays', 'glow', 'tint', 'clouds'):
                target *= 0.5
            e['level'] += (target - e['level']) * min(1.0, dt * (1.6 if e['on'] else 1.1))
            if not e['on'] and e['level'] < 0.01 and name not in ('flying_heart',):
                del self.emitters[name]
            elif name == 'flying_heart' and not e['on'] and now - e['t0'] > 2.6:
                del self.emitters[name]
        # fireworks: rockets rise, then burst where they peak
        fw = self.emitters.get('fireworks')
        if fw and fw['on'] and self.quality != 'off' and now >= self._fw_next:
            s = self.screen
            x = random.uniform(s.left() + s.width() * 0.08, s.right() - s.width() * 0.08) - s.left()
            y = random.uniform(s.height() * 0.1, s.height() * 0.45)
            self._call('front', 'rocket', x, y)
            self._pending_booms.append((now + 0.9, x, y))
            self._fw_next = now + 1.0 / max(0.2, fw.get('rate', 1.6)) * random.uniform(0.5, 1.4)
        for b in list(self._pending_booms):
            if now >= b[0]:
                self._call('front', 'burstAt', b[1], b[2])
                self._pending_booms.remove(b)
        for key, pr in list(self.props.items()):
            if pr.dying:
                pr.alpha -= dt * 2.5
                if pr.alpha <= 0:
                    del self.props[key]
                    self._call('back', 'removeProp', key)
                    continue
            else:
                pr.alpha = min(1.0, pr.alpha + dt * 2.5)
            if pr.kind == 'balloon' and not pr.held:
                pr.y -= 40 * dt * pr.scale
                pr.x += math.sin(now * 1.3 + pr.born) * 12 * dt
                pr.rot = 6 * math.sin(now * 1.1 + pr.born)
                if pr.y < self.screen.top() - 160:
                    del self.props[key]
                    self._call('back', 'removeProp', key)
        # balloons emitter spawns balloon props
        bl = self.emitters.get('balloons')
        if bl and bl['on'] and random.random() < 0.5 * dt and sum(1 for p in self.props.values() if p.kind == 'balloon') < 7:
            s = self.screen
            self.add_prop(f'balloon{int(now * 1000)}', 'balloon', random.uniform(s.left() + 80, s.right() - 80), self.floor_y + 60, random.uniform(0.9, 1.3))
        self._push()

    def _set(self, root, layer, name, value):
        cache = self._cache.setdefault(layer, {})
        if cache.get(name) != value:
            cache[name] = value
            root.setProperty(name, value)

    def _push(self):
        s = self.screen
        show = self.active()
        if not show and not self._shown:
            return  # nothing on screen: no work at all
        for layer, v in self.views.items():
            if v.geometry() != s:
                v.setGeometry(s)
            root = v.rootObject()
            S = lambda n, val, root=root, layer=layer: self._set(root, layer, n, val)
            S('u', self.u)
            S('floorY', self.floor_y - s.top())
            for name, prop in LEVEL_PROPS.items():
                e = self.emitters.get(name)
                lvl = e['level'] if e else 0.0
                if (layer == 'front' and name in BACK_ONLY) or (layer == 'back' and name in FRONT_ONLY):
                    lvl = 0.0
                S(prop, round(lvl, 3))
            for name, e in self.emitters.items():
                if name == 'rain':
                    S('rainHeavy', bool(e.get('heavy')))
                elif name == 'tint':
                    S('tintColor', QColor(e.get('color', '#4a6eb4')))
                    S('tintAlpha', float(e.get('alpha', 0.1)))
                elif name == 'rays':
                    S('raysX', e.get('cx', s.center().x()) - s.left())
                elif name == 'sparkles':
                    S('sparkX', e.get('cx', 0) - s.left())
                    S('sparkY', e.get('cy', 0) - s.top())
                    S('sparkR', e.get('radius', 200))
                elif name == 'motes':
                    S('motesX', e.get('cx', 0) - s.left())
                    S('motesR', e.get('radius', 300))
                    S('motesColor', QColor(e.get('color', '#ffd9a0')))
                elif name == 'zzz':
                    S('zzzX', e.get('x', 0) - s.left())
                    S('zzzY', e.get('y', 0) - s.top())
                elif name == 'notes':
                    S('notesX', e.get('x', 0) - s.left())
                    S('notesY', e.get('y', 0) - s.top())
                elif name == 'smoke':
                    S('smokeX', e.get('cx', 0) - s.left())
                    S('smokeR', e.get('radius', 300))
                elif name == 'disco':
                    S('discoX', e.get('x', 0) - s.left())
                    S('discoT', time.monotonic() - e['t0'])
        for key, pr in self.props.items():
            if pr.held:
                if self._cache.get(('prop', key)) != 'held':
                    self._cache[('prop', key)] = 'held'
                    self._call('back', 'setProp', key, '', 0, 0, 1, 1, 0, 0.0)
                continue
            idx = (1 if pr.state.get('open', 0) > 0.5 else 0) if pr.kind == 'gift' else pr.state.get('color_i', 0) if pr.kind == 'balloon' else 0
            src = QUrl.fromLocalFile(str(ASSETS / f'prop_{pr.kind}_{idx}.png')).toString()
            k = pr.scale * self.u / 5.0 / 1.6
            args = (src, round(pr.x - s.left(), 1), round(pr.y - s.top() + 10 * k * 1.6, 1), 240 * k, 280 * k, round(pr.rot, 1), round(pr.alpha, 2))
            if self._cache.get(('prop', key)) != args:
                self._cache[('prop', key)] = args
                self._call('back', 'setProp', key, *args)
        if show and not self._shown:
            for v in self.views.values():
                v.show()
            self._shown = True
            self.on_shown()
        if self._shown and self._pending_calls:
            for layer, fn, args in self._pending_calls:
                if args and args[0] == 'screen':  # convert screen coords to layer coords
                    args = (args[1] - s.left(), args[2] - s.top())
                self._call(layer, fn, *args)
            self._pending_calls.clear()
        elif not show and self._shown and not any(e['level'] > 0.005 for e in self.emitters.values()):
            for v in self.views.values():
                v.hide()
            self._shown = False

    def on_shown(self):
        """Overridden by the character so layer order stays back < Quptan < front."""

    def hide(self):
        for v in self.views.values():
            v.hide()
        self._shown = False

    def close(self):
        for v in self.views.values():
            v.close()
