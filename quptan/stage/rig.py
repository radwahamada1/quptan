"""Quptan's bone rig: parts cut from her approved artwork, posed by bones, with her face patches.

Coordinates are source-artwork pixels (assets/quptan_cutout.png). A pose is a dict:
    {bone: rot_deg | (rot, sx, sy), 'root': (dx, dy, rot), 'order': [...], 'hide': (...)}
"""
from __future__ import annotations

import json
import math
import os

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QTransform

from ..config import PROJECT_DIR

RIG_DIR = PROJECT_DIR / 'assets' / 'character' / 'quptan_rig'
FACE_DIR = PROJECT_DIR / 'assets' / 'character' / 'quptan'
BASE_OFF = (349, 10)  # face patches/anchors are stored relative to the cropped base image

BONES = {
    'torso': (None, 'pelvis', 'torso'),
    'hips': ('torso', 'pelvis', 'hips'),
    'head': ('torso', 'neck', 'head'),
    'arm_l_up': ('torso', 'shoulder_l', 'arm_l_up'), 'arm_l_lo': ('arm_l_up', 'elbow_l', 'arm_l_lo'), 'hand_l': ('arm_l_lo', 'wrist_l', 'hand_l'),
    'arm_r_up': ('torso', 'shoulder_r', 'arm_r_up'), 'arm_r_lo': ('arm_r_up', 'elbow_r', 'arm_r_lo'), 'hand_r': ('arm_r_lo', 'wrist_r', 'hand_r'),
    'thigh_l': ('torso', 'hip_l', 'thigh_l'), 'shin_l': ('thigh_l', 'knee_l', 'shin_l'), 'boot_l': ('shin_l', 'ankle_l', 'boot_l'),
    'thigh_r': ('torso', 'hip_r', 'thigh_r'), 'shin_r': ('thigh_r', 'knee_r', 'shin_r'), 'boot_r': ('shin_r', 'ankle_r', 'boot_r'),
}
ORDER = ['thigh_l', 'thigh_r', 'shin_l', 'shin_r', 'boot_l', 'boot_r', 'hips', 'torso',
         'hand_l', 'arm_l_lo', 'arm_l_up', 'hand_r', 'arm_r_lo', 'arm_r_up', 'head']
CHAINS = {'arm_l': ('arm_l_up', 'arm_l_lo', 'shoulder_l', 'elbow_l', 'wrist_l'),
          'arm_r': ('arm_r_up', 'arm_r_lo', 'shoulder_r', 'elbow_r', 'wrist_r'),
          'leg_l': ('thigh_l', 'shin_l', 'hip_l', 'knee_l', 'ankle_l'),
          'leg_r': ('thigh_r', 'shin_r', 'hip_r', 'knee_r', 'ankle_r')}
HANDS_IN = ('hand_l', 'hand_r')
FEET_Y = 1300.0     # soles in the artwork
PELVIS = (575.0, 712.0)
# landmarks on bones (source px) used to aim hands
LANDMARKS = {
    'mouth': ('head', (537, 238)), 'nose': ('head', (533, 212)), 'eye_l': ('head', (500, 172)), 'eye_r': ('head', (600, 184)),
    'cheek_l': ('head', (488, 208)), 'cheek_r': ('head', (618, 222)), 'chin': ('head', (545, 262)), 'ear_r': ('head', (650, 175)),
    'head_top': ('head', (560, 30)), 'chest': ('torso', (565, 470)), 'heart': ('torso', (560, 430)), 'belly': ('torso', (565, 560)),
    'hip_l': ('torso', (470, 610)), 'hip_r': ('torso', (680, 610)), 'lap': ('torso', (575, 760)),
}


def _vec(v):
    return (v, 1.0, 1.0) if isinstance(v, (int, float)) else tuple((list(v) + [1.0, 1.0])[:3])


def ease(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def blend(a: dict, b: dict, t: float) -> dict:
    out = {}
    for k in set(a) | set(b):
        if k in ('order', 'hide'):
            v = (b if t >= 0.5 else a).get(k)
            if v is None:
                v = (a if t >= 0.5 else b).get(k)
            if v is not None:
                out[k] = v
            continue
        da = (0.0, 0.0, 0.0) if k == 'root' else 0.0
        ta = _vec(a.get(k, da)) if k != 'root' else tuple(a.get(k, da))
        tb = _vec(b.get(k, da)) if k != 'root' else tuple(b.get(k, da))
        if k != 'root':
            # rotate the short way round
            ra, rb = ta[0], tb[0]
            d = (rb - ra + 180) % 360 - 180
            out[k] = (ra + d * t, ta[1] + (tb[1] - ta[1]) * t, ta[2] + (tb[2] - ta[2]) * t)
        else:
            out[k] = tuple(x + (y - x) * t for x, y in zip(ta, tb))
    return out


def make_hands(skin=(244, 200, 180), line=(78, 44, 44), cuff=(28, 24, 28)):
    out = {}
    for name, flip in (('hand_l', False), ('hand_r', True)):
        img = QImage(64, 84, QImage.Format_ARGB32_Premultiplied)
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        if flip:
            p.translate(64, 0)
            p.scale(-1, 1)
        path = QPainterPath()
        path.moveTo(20, 22)
        path.cubicTo(10, 34, 12, 66, 30, 72)
        path.cubicTo(46, 76, 54, 60, 50, 40)
        path.cubicTo(58, 38, 62, 30, 56, 26)
        path.cubicTo(52, 22, 46, 28, 44, 24)
        path.closeSubpath()
        p.setPen(QPen(QColor(*line), 3.2))
        p.setBrush(QColor(*skin))
        p.drawPath(path)
        p.setPen(QPen(QColor(*line), 1.8))
        p.drawLine(QPointF(24, 52), QPointF(40, 50))
        p.setPen(QPen(QColor(10, 8, 10), 3))
        p.setBrush(QColor(*cuff))
        p.drawRoundedRect(QRectF(8, 2, 48, 24), 9, 9)
        p.setPen(QPen(QColor(90, 84, 92), 2))
        p.drawLine(QPointF(14, 9), QPointF(48, 9))
        p.end()
        out[name] = img
    return out


class Rig:
    def __init__(self):
        meta = json.loads((RIG_DIR / 'rig.json').read_text())
        self.joints = {k: tuple(v) for k, v in meta['joints'].items()}
        self.joints['pelvis'] = PELVIS
        self.images, self.origins = {}, {}
        for name, org in meta['origins'].items():
            self.images[name] = QImage(str(RIG_DIR / f'{name}.png'))
            self.origins[name] = tuple(org)
        for name, img in make_hands().items():
            self.images[name] = img
            wx, wy = self.joints['wrist_l' if name == 'hand_l' else 'wrist_r']
            self.origins[name] = (wx - 32, wy - 12)
        fm = json.loads((FACE_DIR / 'manifest.json').read_text(encoding='utf-8'))
        self.patches = {}
        self.patch_files = {}
        for g, vs in fm['parts'].items():
            for v, spec in vs.items():
                if spec:
                    self.patch_files[(g, v)] = FACE_DIR / spec['file']
                    self.patches[(g, v)] = (QImage(str(FACE_DIR / spec['file'])),
                                            QPointF(spec['offset'][0] + BASE_OFF[0], spec['offset'][1] + BASE_OFF[1]))
        a = fm.get('anchors', {})
        s = lambda pt: QPointF(pt[0] + BASE_OFF[0], pt[1] + BASE_OFF[1])
        self.anchors = {'cheek_l': s(a['cheek_l']), 'cheek_r': s(a['cheek_r']), 'face_w': a['face_w'],
                        'lid_l': [s(q) for q in a['lid_l']], 'lid_r': [s(q) for q in a['lid_r']]}
        self.talk_cycle = fm.get('talk_cycle', ['talk_a', 'talk_b', 'talk_a', 'default', 'talk_o'])

    def prepare(self, k: float):
        """Pre-scale all images by k (display px per artwork px), so drawing them each frame is cheap."""
        if getattr(self, '_k', None) == round(k, 4):
            return
        self._k = round(k, 4)
        self._pre = {}
        for name, img in self.images.items():
            w, h = max(1, round(img.width() * k)), max(1, round(img.height() * k))
            self._pre[name] = img.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        self._pre_patch = {}
        for key, (img, at) in self.patches.items():
            w, h = max(1, round(img.width() * k)), max(1, round(img.height() * k))
            self._pre_patch[key] = img.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)

    def bounds(self, tfs, base: QTransform, hide=()) -> QRectF:
        """Screen-space box around every visible part."""
        r = QRectF()
        for bone, (_, _, name) in BONES.items():
            if bone in hide or name not in self.images:
                continue
            ox, oy = self.origins[name]
            img = self.images[name]
            r = r.united((tfs[bone] * base).mapRect(QRectF(ox, oy, img.width(), img.height())))
        return r

    # ---------------------------------------------------------------- transforms
    def world(self, pose: dict) -> dict:
        root = tuple(pose.get('root', (0.0, 0.0, 0.0))) + (0.0,) * 3
        out = {}

        def tf(bone):
            if bone in out:
                return out[bone]
            parent, joint, _ = BONES[bone]
            jx, jy = self.joints[joint]
            rot, sx, sy = _vec(pose.get(bone, 0.0))
            m = QTransform()
            m.translate(jx, jy)
            if parent is None:
                m.translate(root[0], root[1])
                m.rotate(root[2])
            m.rotate(rot)
            m.scale(sx, sy)
            m.translate(-jx, -jy)
            out[bone] = m * tf(parent) if parent else m
            return out[bone]

        for b in BONES:
            tf(b)
        return out

    def landmark(self, pose: dict, name: str, tfs=None):
        bone, xy = LANDMARKS[name]
        q = (tfs or self.world(pose))[bone].map(QPointF(*xy))
        return (q.x(), q.y())

    def ik(self, pose: dict, chain: str, target, bend: int = 1) -> dict:
        """Two-bone IK: aim the chain's end at `target` (source coords, including the root offset)."""
        up, lo, j0, j1, j2 = CHAINS[chain]
        parent = BONES[up][0]
        inv, _ = self.world(pose)[parent].inverted()
        t = inv.map(QPointF(*target))
        (sx, sy), (ex, ey), (wx, wy) = self.joints[j0], self.joints[j1], self.joints[j2]
        u_rot, u_sx, u_sy = _vec(pose.get(up, 0.0))
        l_rot, l_sx, l_sy = _vec(pose.get(lo, 0.0))
        l1 = math.hypot(ex - sx, ey - sy) * u_sy
        l2 = math.hypot(wx - ex, wy - ey) * l_sy
        dx, dy = t.x() - sx, t.y() - sy
        d = max(1e-3, min(l1 + l2 - 1e-3, math.hypot(dx, dy)))
        a_t = math.atan2(dy, dx)
        a_off = math.acos(max(-1.0, min(1.0, (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d))))
        a_up = a_t - bend * a_off
        nex, ney = sx + l1 * math.cos(a_up), sy + l1 * math.sin(a_up)
        a_lo = math.atan2(t.y() - ney, t.x() - nex)
        r_up = math.degrees(a_up - math.atan2(ey - sy, ex - sx))
        r_lo = math.degrees(a_lo - math.atan2(wy - ey, wx - ex)) - r_up
        norm = lambda a: (a + 180) % 360 - 180
        pose = dict(pose)
        pose[up] = (norm(r_up), u_sx, u_sy)
        pose[lo] = (norm(r_lo), l_sx, l_sy)
        return pose

    # ---------------------------------------------------------------- drawing
    def render(self, p: QPainter, pose: dict, base: QTransform, face: dict | None = None,
               tears: float = 0.0, blush: float = 0.0, t: float = 0.0, held=None):
        """Draw her. `held(p, tfs, base)` draws a held prop between her body and her forearms."""
        from ..character.music_fx import draw_blush, draw_tears
        tfs = self.world(pose)
        order = pose.get('order', ORDER)
        hide = set(pose.get('hide', ()))
        front_from = None
        if held is not None:  # forearms and hands go in front of a held prop
            front_from = {'arm_l_lo', 'hand_l', 'arm_r_lo', 'hand_r'}
        later = []
        for bone in order:
            if bone in hide:
                continue
            if front_from and bone in front_from:
                later.append(bone)
                continue
            self._draw_bone(p, tfs, bone, base)
            if bone == 'head':
                self._draw_face(p, tfs['head'] * base, face or {}, tears, blush, t, draw_blush, draw_tears)
        if held is not None:
            held(p, tfs, base)
            for bone in later:
                self._draw_bone(p, tfs, bone, base)
        p.resetTransform()
        return tfs

    def _draw_bone(self, p, tfs, bone, base):
        name = BONES[bone][2]
        ox, oy = self.origins[name]
        pre = getattr(self, '_pre', None)
        if pre and name in pre:
            k = self._k
            p.setTransform(QTransform.fromScale(1 / k, 1 / k) * tfs[bone] * base)
            p.drawImage(QPointF(ox * k, oy * k), pre[name])
            return
        img = self.images.get(name)
        if img is None:
            return
        p.setTransform(tfs[bone] * base)
        p.drawImage(QPointF(ox, oy), img)

    def _draw_face(self, p, head_tf, face, tears, blush, t, draw_blush, draw_tears):
        pre = getattr(self, '_pre_patch', None)
        for g in ('brows', 'eyes', 'mouth'):
            v = face.get(g)
            if v and (g, v) in self.patches:
                img, at = self.patches[(g, v)]
                if pre and (g, v) in pre:
                    k = self._k
                    p.setTransform(QTransform.fromScale(1 / k, 1 / k) * head_tf)
                    p.drawImage(QPointF(at.x() * k, at.y() * k), pre[(g, v)])
                else:
                    p.setTransform(head_tf)
                    p.drawImage(at, img)
        p.setTransform(head_tf)
        a = self.anchors
        if blush > 0.02:
            draw_blush(p, a['cheek_l'], a['cheek_r'], a['face_w'], blush)
        if tears > 0.02:
            draw_tears(p, a['lid_l'], a['lid_r'], a['face_w'], tears, t)
