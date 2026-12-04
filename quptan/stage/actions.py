"""Action library: reusable poses for Quptan's bone rig.

Stances position the body (stand, walk, run, hop, crouch, sit on an edge, lie down); gestures add
arms on top, aimed with IK at landmarks on her own body (mouth, eyes, chest, hips...). Every
function is pure: (time / progress / beat phase) -> pose dict. Scenes blend between them.
"""
from __future__ import annotations

import math

from .rig import FEET_Y, HANDS_IN, PELVIS, Rig, blend, ease

SIT_DY = FEET_Y - PELVIS[1] - 6          # pelvis on the floor line, legs over the edge
LIE = (-30.0, 492.0, -86.0)               # root offset/rotation for lying on the floor line


# ---------------------------------------------------------------- stances
def stand(t: float = 0.0, sway: float = 1.0) -> dict:
    b = math.sin(t * 2 * math.pi / 3.6)
    return {'root': (0.0, 2.5 * b * sway, 0.6 * math.sin(t * 0.8) * sway), 'head': 1.2 * math.sin(t * 0.7) * sway,
            'torso': (0.0, 1.0, 1.0 + 0.004 * b * sway), 'hide': HANDS_IN}


def walk(phase: float, stride: float = 1.0) -> dict:
    """Hands-in-pockets walk: legs swing, body bobs, shoulders counter-sway."""
    s, c = math.sin(phase * 2 * math.pi), math.cos(phase * 2 * math.pi)
    return {'thigh_l': 14 * s * stride, 'thigh_r': -14 * s * stride, 'shin_l': max(0.0, -16 * c) * stride,
            'shin_r': max(0.0, 16 * c) * stride, 'root': (0.0, -11 * abs(c) * stride, 1.6 * s), 'head': -1.5 * s,
            'arm_l_up': -3 * s, 'arm_r_up': 3 * s, 'hide': HANDS_IN}


def run(r: Rig, phase: float) -> dict:
    s, c = math.sin(phase * 2 * math.pi), math.cos(phase * 2 * math.pi)
    p = {'thigh_l': 26 * s, 'thigh_r': -26 * s, 'shin_l': max(0.0, -34 * c), 'shin_r': max(0.0, 34 * c),
         'root': (0.0, -26 * abs(c), 4.0), 'head': -3.0}
    hl, hr = r.landmark(p, 'hip_l'), r.landmark(p, 'hip_r')
    p = r.ik(p, 'arm_l', (hl[0] - 30 + 60 * s, hl[1] - 60 - 40 * abs(s)), bend=-1)
    return r.ik(p, 'arm_r', (hr[0] + 30 - 60 * s, hr[1] - 60 - 40 * abs(s)), bend=1)


def hop(u: float, height: float = 120.0) -> dict:
    """One hop: crouch (0-0.25), air (0.25-0.8), land (0.8-1)."""
    if u < 0.25:
        k = ease(u / 0.25)
        return {'root': (0.0, 40 * k, 0.0), 'thigh_l': (-8 * k, 1, 1 - 0.12 * k), 'thigh_r': (8 * k, 1, 1 - 0.12 * k),
                'shin_l': 14 * k, 'shin_r': -14 * k, 'hide': HANDS_IN}
    if u < 0.8:
        k = (u - 0.25) / 0.55
        y = 40 - (40 + height) * math.sin(math.pi * k)
        return {'root': (0.0, y, 0.0), 'thigh_l': -10, 'thigh_r': 10, 'shin_l': 22, 'shin_r': -22, 'hide': HANDS_IN}
    k = ease((u - 0.8) / 0.2)
    return {'root': (0.0, 30 * (1 - k), 0.0), 'thigh_l': (-6 * (1 - k), 1, 1 - 0.1 * (1 - k)),
            'thigh_r': (6 * (1 - k), 1, 1 - 0.1 * (1 - k)), 'hide': HANDS_IN}


def crouch(k: float) -> dict:
    return {'root': (0.0, 90 * k, 0.0), 'head': 6 * k, 'thigh_l': (-12 * k, 1, 1 - 0.3 * k), 'thigh_r': (12 * k, 1, 1 - 0.3 * k),
            'shin_l': 20 * k, 'shin_r': -20 * k, 'hide': HANDS_IN}


def sit_edge(k: float, kick: float = 0.0) -> dict:
    """k 0->1: from standing to sitting on the edge she stands on, legs dangling over it."""
    k = ease(k)
    sw = math.sin(kick) * 10
    return {'root': (0.0, SIT_DY * k, 0.0), 'head': 6 * k,
            'thigh_l': (0.0, 1.0, 1 - 0.7 * k), 'thigh_r': (0.0, 1.0, 1 - 0.7 * k),
            'shin_l': 4 * k + sw * k, 'shin_r': -4 * k - sw * k, 'hide': HANDS_IN}


def lie(k: float, breathe: float = 0.0) -> dict:
    k = ease(k)
    return {'root': (LIE[0] * k, LIE[1] * k, LIE[2] * k), 'head': -14 * k + 2 * math.sin(breathe),
            'thigh_l': 4 * k, 'thigh_r': -2 * k, 'shin_l': -6 * k, 'torso': (0.0, 1.0, 1.0 + 0.006 * math.sin(breathe)),
            'hide': HANDS_IN}


# ---------------------------------------------------------------- gestures (arms on top of a stance)
def _arms(r: Rig, p: dict, left=None, right=None, bl=-1, br=1) -> dict:
    p = dict(p)
    if left is not None:
        p = r.ik(p, 'arm_l', left, bend=bl)
    if right is not None:
        p = r.ik(p, 'arm_r', right, bend=br)
    p['hide'] = tuple(h for h, a in (('hand_l', left), ('hand_r', right)) if a is None)
    return p


FRONT_BOTH = ['thigh_l', 'thigh_r', 'shin_l', 'shin_r', 'boot_l', 'boot_r', 'hips', 'torso',
              'arm_l_up', 'arm_r_up', 'head', 'arm_l_lo', 'hand_l', 'arm_r_lo', 'hand_r']
FRONT_R = ['thigh_l', 'thigh_r', 'shin_l', 'shin_r', 'boot_l', 'boot_r', 'hips', 'torso',
           'hand_l', 'arm_l_lo', 'arm_l_up', 'arm_r_up', 'head', 'arm_r_lo', 'hand_r']


def _front(p, order):
    """Hands near the face are drawn in front of her head."""
    p['order'] = order
    return p


def _off(pt, dx=0.0, dy=0.0):
    return (pt[0] + dx, pt[1] + dy)


def wave(r: Rig, p: dict, t: float) -> dict:
    top = r.landmark(p, 'head_top')
    return _arms(r, p, right=_off(top, 230 + 40 * math.sin(t * 9), 40 + 20 * math.cos(t * 9)))


def point(r: Rig, p: dict, side: int = 1) -> dict:
    ch = r.landmark(p, 'chest')
    if side > 0:
        return _arms(r, p, right=_off(ch, 330, -80))
    return _arms(r, p, left=_off(ch, -330, -80))


def clap(r: Rig, p: dict, t: float, rate: float = 4.0) -> dict:
    ch = r.landmark(p, 'chest')
    k = abs(math.sin(t * rate * math.pi))
    return _arms(r, p, left=_off(ch, -10 - 50 * k, -40), right=_off(ch, 10 + 50 * k, -40))


def heart_hands(r: Rig, p: dict, t: float = 0.0) -> dict:
    h = r.landmark(p, 'heart')
    return _arms(r, p, left=_off(h, -22, -10 + 4 * math.sin(t * 3)), right=_off(h, 22, -10 + 4 * math.sin(t * 3)))


def blow_kiss(r: Rig, p: dict, u: float) -> dict:
    """0-0.45 hand to lips, 0.45-1 throw it toward the viewer."""
    m = r.landmark(p, 'mouth')
    if u < 0.45:
        k = ease(u / 0.45)
        start = r.landmark(p, 'hip_r')
        return _front(_arms(r, p, right=(start[0] + (m[0] + 15 - start[0]) * k, start[1] + (m[1] + 10 - start[1]) * k)), FRONT_R)
    k = ease((u - 0.45) / 0.55)
    q = _arms(r, p, right=(m[0] + 15 + 260 * k, m[1] + 10 - 120 * k))
    return _front(q, FRONT_R) if k < 0.4 else q


def victory(r: Rig, p: dict, t: float = 0.0) -> dict:
    top = r.landmark(p, 'head_top')
    w = 6 * math.sin(t * 6)
    return _arms(r, p, left=_off(top, -240, -60 + w), right=_off(top, 240, -60 - w), bl=1, br=-1)


def arms_up_pump(r: Rig, p: dict, phase: float) -> dict:
    top = r.landmark(p, 'head_top')
    k = abs(math.sin(phase * math.pi))
    return _arms(r, p, left=_off(top, -200, 120 - 220 * k), right=_off(top, 200, 120 - 220 * k), bl=1, br=-1)


def hands_on_hips(r: Rig, p: dict) -> dict:
    hl, hr = r.landmark(p, 'hip_l'), r.landmark(p, 'hip_r')
    return _arms(r, p, left=_off(hl, 10, 0), right=_off(hr, -10, 0), bl=1, br=-1)


def reach_down(r: Rig, p: dict, target, k: float) -> dict:
    hl, hr = r.landmark(p, 'hip_l'), r.landmark(p, 'hip_r')
    tl = (hl[0] + (target[0] - 35 - hl[0]) * k, hl[1] + (target[1] - hl[1]) * k)
    tr = (hr[0] + (target[0] + 35 - hr[0]) * k, hr[1] + (target[1] - hr[1]) * k)
    return _arms(r, p, left=tl, right=tr)


def hold_chest(r: Rig, p: dict) -> dict:
    """Arms wrapped around something held against her chest (a teddy, a gift)."""
    ch = r.landmark(p, 'chest')
    return _arms(r, p, left=_off(ch, 55, 40), right=_off(ch, -55, 50))


def hold_out(r: Rig, p: dict) -> dict:
    ch = r.landmark(p, 'belly')
    return _arms(r, p, left=_off(ch, -60, -20), right=_off(ch, 60, -20))


def yawn(r: Rig, p: dict, u: float) -> dict:
    m = r.landmark(p, 'mouth')
    k = math.sin(math.pi * min(1.0, u))
    return _front(_arms(r, p, right=_off(m, 20 + 200 * (1 - k), 10 + 300 * (1 - k))), FRONT_R)


def stretch(r: Rig, p: dict, u: float) -> dict:
    top = r.landmark(p, 'head_top')
    k = math.sin(math.pi * min(1.0, u))
    hl, hr = r.landmark(p, 'hip_l'), r.landmark(p, 'hip_r')
    tl = (hl[0] + (top[0] - 70 - hl[0]) * k, hl[1] + (top[1] - 120 - hl[1]) * k)
    tr = (hr[0] + (top[0] + 70 - hr[0]) * k, hr[1] + (top[1] - 120 - hr[1]) * k)
    p = dict(p, root=(p.get('root', (0, 0, 0))[0], p.get('root', (0, 0, 0))[1] - 20 * k, 0.0))
    return _arms(r, p, left=tl, right=tr, bl=1, br=-1)


def rub_eyes(r: Rig, p: dict, t: float) -> dict:
    el, er = r.landmark(p, 'eye_l'), r.landmark(p, 'eye_r')
    w = 8 * math.sin(t * 14)
    return _front(_arms(r, p, left=_off(el, w, 15), right=_off(er, -w, 15)), list(FRONT_BOTH))


def cover_face(r: Rig, p: dict) -> dict:
    el, er = r.landmark(p, 'eye_l'), r.landmark(p, 'eye_r')
    p = _arms(r, p, left=_off(el, 5, 10), right=_off(er, -5, 8))
    p['order'] = ['thigh_l', 'thigh_r', 'shin_l', 'shin_r', 'boot_l', 'boot_r', 'hips', 'torso',
                  'arm_l_up', 'arm_r_up', 'head', 'arm_l_lo', 'hand_l', 'arm_r_lo', 'hand_r']
    return p


def wipe_tears(r: Rig, p: dict, u: float, side: int = 1) -> dict:
    k = math.sin(math.pi * min(1.0, u))
    cheek = r.landmark(p, 'cheek_r' if side > 0 else 'cheek_l')
    rest = r.landmark(p, 'lap' if p.get('root', (0, 0, 0))[1] > 300 else ('hip_r' if side > 0 else 'hip_l'))
    tgt = (rest[0] + (cheek[0] - rest[0]) * k, rest[1] + (cheek[1] - rest[1]) * k + 6 * math.sin(u * 30) * k)
    p = _arms(r, p, right=tgt) if side > 0 else _arms(r, p, left=tgt)
    if k > 0.6:
        order = list(p.get('order', ['thigh_l', 'thigh_r', 'shin_l', 'shin_r', 'boot_l', 'boot_r', 'hips', 'torso',
                                      'hand_l', 'arm_l_lo', 'arm_l_up', 'hand_r', 'arm_r_lo', 'arm_r_up', 'head']))
        for b in (('arm_r_lo', 'hand_r') if side > 0 else ('arm_l_lo', 'hand_l')):
            order.remove(b)
            order.append(b)
        p['order'] = order
    return p


def hands_in_lap(r: Rig, p: dict) -> dict:
    lap = r.landmark(p, 'lap')
    return _arms(r, p, left=_off(lap, -35, -10), right=_off(lap, 30, -10))


def hand_to_chin(r: Rig, p: dict) -> dict:
    c = r.landmark(p, 'chin')
    return _front(_arms(r, p, right=_off(c, 10, 30)), FRONT_R)


def hand_to_ear(r: Rig, p: dict) -> dict:
    e = r.landmark(p, 'ear_r')
    return _front(_arms(r, p, right=_off(e, 25, 10)), FRONT_R)


def hands_over_mouth(r: Rig, p: dict) -> dict:
    m = r.landmark(p, 'mouth')
    p = _arms(r, p, left=_off(m, -18, 12), right=_off(m, 18, 14))
    p['order'] = ['thigh_l', 'thigh_r', 'shin_l', 'shin_r', 'boot_l', 'boot_r', 'hips', 'torso',
                  'arm_l_up', 'arm_r_up', 'head', 'arm_l_lo', 'hand_l', 'arm_r_lo', 'hand_r']
    return p


def held_up(r: Rig, p: dict, t: float) -> dict:
    """Dangling while you drag her: arms up, legs swinging."""
    top = r.landmark(p, 'head_top')
    p = dict(p, thigh_l=6 * math.sin(t * 5), thigh_r=-6 * math.sin(t * 5), shin_l=10 + 8 * math.sin(t * 5 + 1), shin_r=-10)
    return _arms(r, p, left=_off(top, -120, -40), right=_off(top, 120, -40), bl=1, br=-1)


# ---------------------------------------------------------------- dance moves (beat phase p 0..1, beat count b)
def _bump(p, w=0.16):
    return math.exp(-(p / w) ** 2) + math.exp(-((p - 1) / w) ** 2)


def dance_groove(r: Rig, p: float, b: int, e: float = 1.0) -> dict:
    side = math.sin(math.pi * ((b % 2) + p))
    pose = {'root': (34 * side * e, -10 * abs(math.sin(math.pi * p)) * e, -3 * side * e), 'head': 5 * side * e,
            'thigh_l': -5 + 12 * max(0.0, side) * e, 'thigh_r': 5 - 12 * max(0.0, -side) * e,
            'shin_l': 8 * max(0.0, side) * e, 'shin_r': 8 * max(0.0, -side) * e}
    hl, hr = r.landmark(pose, 'hip_l'), r.landmark(pose, 'hip_r')
    up_l, up_r = max(0.0, -side), max(0.0, side)
    return _arms(r, pose, left=(hl[0] - 90 - 120 * up_l, hl[1] - 40 - 260 * up_l), right=(hr[0] + 90 + 120 * up_r, hr[1] - 40 - 260 * up_r))


def dance_step_point(r: Rig, p: float, b: int, e: float = 1.0) -> dict:
    side = 1 if (b // 2) % 2 == 0 else -1
    k = _bump(p)
    pose = {'root': (20 * side * e, 8 * k * e, -2 * side), 'head': 6 * side,
            ('thigh_r' if side > 0 else 'thigh_l'): -16 * side * e, ('shin_r' if side > 0 else 'shin_l'): 10 * side}
    pose = point(r, pose, side)
    return pose


def dance_bounce_clap(r: Rig, p: float, b: int, e: float = 1.0) -> dict:
    k = abs(math.sin(math.pi * p))
    pose = {'root': (0.0, -18 * k * e, 0.0), 'thigh_l': -4 - 4 * k, 'thigh_r': 4 + 4 * k, 'head': 3 * math.sin(math.pi * (b % 2 + p))}
    return clap(r, pose, p, rate=1.0)


def dance_pump(r: Rig, p: float, b: int, e: float = 1.0) -> dict:
    k = _bump(p)
    pose = {'root': (0.0, 14 * k * e, 0.0), 'thigh_l': (-6 * k, 1, 1 - 0.08 * k), 'thigh_r': (6 * k, 1, 1 - 0.08 * k),
            'shin_l': 10 * k, 'shin_r': -10 * k, 'head': -4 * k}
    return arms_up_pump(r, pose, p)


def dance_hop(r: Rig, p: float, b: int, e: float = 1.0) -> dict:
    u = ((b % 2) + p) / 2
    pose = hop(u, 110 * e)
    return victory(r, pose, u * 6)


def stomp(r: Rig, p: float, b: int) -> dict:
    side = 1 if b % 2 else -1
    k = _bump(p, 0.12)
    pose = {'root': (0.0, 10 * k, 1.5 * side * k), ('thigh_r' if side > 0 else 'thigh_l'): -18 * side * (1 - k),
            ('shin_r' if side > 0 else 'shin_l'): 20 * side * (1 - k), 'head': 3 * side}
    return hands_on_hips(r, pose)


DANCES = {'groove': dance_groove, 'step_point': dance_step_point, 'bounce_clap': dance_bounce_clap,
          'pump': dance_pump, 'hop': dance_hop}
