"""Scene sequencer and the mood scenes.

A scene is a generator that yields Steps. Each Step eases in from the previous pose, so nothing
cuts or teleports. Scenes check `ctx.stopping` between loop iterations and play their outro.
Each mood has at least two variants; the director picks one that differs from last time.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Callable

from . import actions as A
from .rig import ease

FaceFn = Callable[[float, float], dict]


@dataclass
class Step:
    dur: float
    fn: FaceFn                       # (lt, dur) -> {'pose', 'face', 'tears', 'blush', 'held', 'flip'}
    blend: float = 0.35
    move: tuple | None = None        # ('walk'|'jump', x, y) -> performer travels during the step
    start: Callable | None = None    # called once when the step begins
    end: Callable | None = None      # called once when it ends


class Sequencer:
    def __init__(self, ctx):
        self.ctx = ctx
        self.gen = None
        self.name = None
        self.step: Step | None = None
        self.lt = 0.0
        self.from_pose = None
        self.last = {'pose': A.stand(0), 'face': {}}
        self.queued = None
        self.move_from = None
        self.stop_asked = 0.0
        self.next_blend = None

    def play(self, name: str, scene, urgent: bool = False):
        """Start a scene. Non-urgent: the current scene finishes its outro first."""
        if self.gen is None or urgent:
            self._start(name, scene)
        else:
            if self.queued is None:
                self.stop_asked = __import__('time').monotonic()
            self.queued = (name, scene)
            self.ctx.stopping = True

    def _start(self, name, scene):
        if self.gen is not None:
            try:
                self.gen.close()
            except Exception:
                pass
            if self.step and self.step.end:
                self.step.end()
            self._cleanup()
        self.ctx.stopping = False
        self.name = name
        self.gen = scene(self.ctx)
        self.step = None
        self.queued = None
        self._next()

    def _next(self):
        if self.step and self.step.end:
            self.step.end()
        try:
            self.step = next(self.gen)
        except StopIteration:
            self._cleanup()
            self.step, self.gen, self.name = None, None, None
            if self.queued:
                n, s = self.queued
                self._start(n, s)
            return
        self.lt = 0.0
        self.from_pose = self.last
        self.step.blend = max(0.2, self.step.blend)   # every change crossfades for at least 0.2 s
        if self.next_blend:  # after cutting a scene short, ease out of whatever pose she was in
            self.step.blend = max(self.step.blend, self.next_blend)
            self.next_blend = None
        pf = self.ctx.perf
        self.move_from = (pf.x, pf.floor)
        if self.step.start:
            self.step.start()

    def _cleanup(self):
        """A scene that ends or is cut short takes its effects and props with it."""
        fx = self.ctx.fx
        fx.stop_all()
        for key, pr in list(fx.props.items()):
            pr.held = False
            if pr.kind != 'balloon':
                fx.remove_prop(key)

    def update(self, dt: float) -> dict:
        if self.step is None:
            return self.last
        # a new song or request is waiting and this scene is still in its intro: don't make it wait long
        if self.queued and self.ctx.stopping and __import__('time').monotonic() - self.stop_asked > 2.0:
            n, s = self.queued
            self.next_blend = 1.1
            self._start(n, s)
            if self.step is None:
                return self.last
        st = self.step
        self.lt += dt
        out = st.fn(min(self.lt, st.dur), st.dur)
        if st.move:  # travel: walking is linear (no foot sliding), jumps follow an arc
            kind, tx, ty = st.move
            u = min(1.0, self.lt / max(st.dur, 1e-3))
            x0, y0 = self.move_from
            pf = self.ctx.perf
            if kind == 'walk':
                pf.x = x0 + (tx - x0) * walk_progress(self.lt, st.dur)
            else:
                k = 0.0 if u < 0.25 else min(1.0, (u - 0.25) / 0.55)
                pf.x = x0 + (tx - x0) * ease(k)
                arc = -max(160.0, abs(ty - y0) * 0.35) * math.sin(math.pi * k)
                pf.floor = y0 + (ty - y0) * ease(k)
                pf.lift = arc
        if self.lt < st.blend and self.from_pose is not None:
            from .rig import blend
            k = ease(self.lt / st.blend)
            out = dict(out, pose=blend(self.from_pose['pose'], out['pose'], k))
        self.last = out
        if self.lt >= st.dur:
            if st.move:
                self.ctx.perf.lift = 0.0
            self._next()
        return out


# ====================================================================== step builders
def F(**kw):
    return kw


def hold(dur, pose_fn, face=None, blend=0.35, **extra):
    """A step whose pose comes from pose_fn(lt) (or a fixed pose)."""
    def fn(lt, d):
        pose = pose_fn(lt) if callable(pose_fn) else pose_fn
        out = {'pose': pose, 'face': face(lt) if callable(face) else (face or {})}
        for k, v in extra.items():
            out[k] = v if k == 'held' or not callable(v) else v(lt)
        return out
    return Step(dur, fn, blend)


WALK_RAMP = 0.3   # seconds to reach full walking speed, and to slow to a stop


def walk_progress(lt, dur):
    """0..1 along the path: speeds up over WALK_RAMP, cruises, slows down over WALK_RAMP (no velocity jumps)."""
    r = min(WALK_RAMP, dur / 2)
    cruise = dur - 2 * r
    total = cruise + r          # distance in "full-speed seconds" (each ramp covers r/2)
    t = max(0.0, min(dur, lt))
    if t < r:
        s = t * t / (2 * r)
    elif t < r + cruise:
        s = r / 2 + (t - r)
    else:
        q = dur - t
        s = total - q * q / (2 * r)
    return s / total if total > 0 else 1.0


def walk_to(ctx, x, face=None, run=False, **extra):
    pf = ctx.perf
    x0 = pf.x
    dist = abs(x - pf.x)
    speed = ctx.unit * (65 if run else 30)            # px/s, scaled to her size
    dur = max(0.5, dist / speed) + WALK_RAMP          # the ramps cost a little time
    cycle = ctx.unit * (26 if run else 21)           # px per full stride cycle
    r = ctx.r

    def fn(lt, d):
        ph = dist * walk_progress(lt, d) / cycle     # stride follows the distance covered: no foot sliding
        pose = A.run(r, ph) if run else A.walk(ph)
        out = {'pose': pose, 'face': face or {}}
        out.update({k: (v if k == 'held' or not callable(v) else v(lt)) for k, v in extra.items()})
        return out
    return Step(dur, fn, 0.3, move=('walk', x, pf.floor))


def jump_to(ctx, x, y, face=None, **extra):
    def fn(lt, d):
        u = lt / d
        pose = A.hop(u, 0)
        pose = A.victory(ctx.r, pose) if 0.25 < u < 0.8 else pose
        out = {'pose': pose, 'face': face or {'eyes': 'wide', 'brows': 'raised'}}
        out.update(extra)
        return out
    return Step(1.1, fn, 0.25, move=('jump', x, y))


def at(dur, fn_lt, blend=0.35):
    return Step(dur, lambda lt, d: fn_lt(lt, d), blend)


# ====================================================================== shared bits
HAPPY = {'eyes': 'happy', 'mouth': 'smile'}
BIG_HAPPY = {'eyes': 'happy', 'mouth': 'smile', 'brows': 'raised'}
SAD = {'brows': 'worried', 'mouth': 'frown'}
WOW = {'eyes': 'wide', 'brows': 'raised', 'mouth': 'talk_o'}


def dance_step(ctx, move, beats, face=None, energy=1.0, blend=0.25):
    """A beat-synced dance move for `beats` beats."""
    r = ctx.r

    def fn(lt, d):
        ph, b = ctx.beat()
        return {'pose': A.DANCES[move](r, ph, b, energy * ctx.energy()), 'face': face or HAPPY}
    return Step(beats * ctx.beat_len(), fn, blend)


def spin(ctx, face=None):
    """A paper-doll spin: no back view exists, so she flips through edge-on."""
    r = ctx.r

    def fn(lt, d):
        u = lt / d
        return {'pose': A.victory(r, A.stand(lt)), 'face': face or BIG_HAPPY, 'flip': math.cos(u * 2 * math.pi)}
    return Step(0.9, fn, 0.2)


def sit_down(ctx, face):
    return hold(1.0, lambda lt: A.sit_edge(min(1.0, lt / 1.0)), face, blend=0.4)


def stand_up(ctx, face):
    return hold(0.9, lambda lt: A.sit_edge(1 - min(1.0, lt / 0.9)), face, blend=0.3)


# ====================================================================== scenes
def scene_idle(ctx):
    """No music, nothing happening: stand, breathe, look around, sometimes wander or stretch."""
    r = ctx.r
    while not ctx.stopping:
        yield hold(random.uniform(4, 8), lambda lt: A.stand(lt), {})
        if ctx.stopping:
            break
        roll = random.random()
        if roll < 0.25 and ctx.allow_wander:
            yield walk_to(ctx, ctx.spot('wander'), {})
        elif roll < 0.4:
            yield hold(2.2, lambda lt: dict(A.stand(lt), head=10 * math.sin(lt * 2.2)), {})  # looks around
        elif roll < 0.5:
            yield hold(2.0, lambda lt: A.stretch(r, A.stand(lt), lt / 2.0), {'eyes': 'closed'})


def happy_a(ctx):
    r, fx = ctx.r, ctx.fx
    fx.start('confetti'); fx.start('rays', cx=ctx.perf.x); fx.start('sparkles', cx=ctx.perf.x, cy=ctx.perf.floor - ctx.unit * 50, radius=ctx.unit * 70)
    yield hold(0.7, lambda lt: A.hands_over_mouth(r, A.stand(lt)), WOW)
    yield walk_to(ctx, ctx.spot('stage'), HAPPY)
    while not ctx.stopping:
        yield dance_step(ctx, 'groove', 8)
        yield dance_step(ctx, 'bounce_clap', 4, BIG_HAPPY)
        yield spin(ctx)
        yield dance_step(ctx, 'hop', 4, BIG_HAPPY)
        yield dance_step(ctx, random.choice(['step_point', 'groove']), 8)
    yield hold(1.2, lambda lt: A.victory(r, A.stand(lt), lt), BIG_HAPPY)
    fx.stop('confetti'); fx.stop('rays'); fx.stop('sparkles')


def happy_b(ctx):
    r, fx = ctx.r, ctx.fx
    fx.start('balloons'); fx.start('sparkles', cx=ctx.perf.x, cy=ctx.perf.floor - ctx.unit * 50, radius=ctx.unit * 70)
    yield hold(1.2, lambda lt: A.wave(r, A.stand(lt), lt), HAPPY)
    yield walk_to(ctx, ctx.spot('stage'), HAPPY)
    fx.start('confetti')
    while not ctx.stopping:
        yield dance_step(ctx, 'step_point', 8)
        yield dance_step(ctx, 'bounce_clap', 4, BIG_HAPPY)
        yield dance_step(ctx, 'groove', 8)
        yield spin(ctx)
    yield hold(1.0, lambda lt: A.clap(r, A.stand(lt), lt), BIG_HAPPY)
    fx.stop('confetti'); fx.stop('balloons'); fx.stop('sparkles')


def party_a(ctx):
    r, fx = ctx.r, ctx.fx
    x = ctx.spot('stage')
    yield walk_to(ctx, x, BIG_HAPPY, run=True)
    fx.start('disco', x=ctx.perf.x)
    yield hold(1.6, lambda lt: A.point(r, A.stand(lt), 1) if lt < 0.8 else A.hands_over_mouth(r, A.stand(lt)), WOW)
    fx.start('confetti')
    while not ctx.stopping:
        yield dance_step(ctx, 'pump', 8, BIG_HAPPY)
        yield dance_step(ctx, 'groove', 8)
        yield spin(ctx)
        yield dance_step(ctx, 'hop', 4, BIG_HAPPY)
        yield dance_step(ctx, 'step_point', 8)
        if random.random() < 0.6:
            fx.burst('fireworks', 4.0, rate=2.5)
    fx.stop('disco'); fx.stop('confetti')
    yield hold(1.0, lambda lt: A.victory(r, A.stand(lt), lt), BIG_HAPPY)


def party_b(ctx):
    r, fx = ctx.r, ctx.fx
    fx.start('disco', x=ctx.spot('stage'))
    yield walk_to(ctx, fx.emitters['disco']['x'], WOW)
    fx.burst('poppers', 0.5)
    while not ctx.stopping:
        yield dance_step(ctx, 'groove', 8)
        yield dance_step(ctx, 'pump', 8, BIG_HAPPY)
        fx.burst('fireworks', 3.0, rate=2.0)
        yield dance_step(ctx, 'bounce_clap', 4, BIG_HAPPY)
        yield spin(ctx)
        yield spin(ctx)
    fx.stop('disco')
    yield hold(1.0, lambda lt: A.wave(r, A.stand(lt), lt), HAPPY)


def sad_a(ctx):
    """Expression drops -> walks to a quiet spot -> sits on the edge -> cries, wipes tears."""
    r, fx = ctx.r, ctx.fx
    fx.start('rain'); fx.start('clouds'); fx.start('tint', color='#4a6eb4', alpha=0.10)
    yield hold(1.0, lambda lt: A.stand(lt, 0.5), SAD)
    yield walk_to(ctx, ctx.spot('quiet'), SAD)
    yield sit_down(ctx, SAD)
    tears = lambda lt: min(1.0, 0.3 + lt / 2.0)
    while not ctx.stopping:
        yield hold(3.0, lambda lt: A.hands_in_lap(r, dict(A.sit_edge(1, lt * 1.5), head=12 + 2 * math.sin(lt * 5))), SAD, tears=tears)
        side = random.choice([1, -1])
        yield Step(1.6, lambda lt, d, side=side: {'pose': A.wipe_tears(r, A.sit_edge(1), lt / d, side),
                                                    'face': dict(SAD, eyes='closed') if 0.4 < lt / d < 0.7 else SAD, 'tears': 0.8}, 0.4)
        yield hold(2.4, lambda lt: A.hands_in_lap(r, dict(A.sit_edge(1, lt), head=14)), SAD, tears=0.9)
        if random.random() < 0.5:
            yield hold(2.0, lambda lt: A.cover_face(r, dict(A.sit_edge(1), head=16)), SAD, tears=1.0)
    yield stand_up(ctx, SAD)
    fx.stop('rain'); fx.stop('clouds'); fx.stop('tint')


def sad_b(ctx):
    """Head down, wipes her eyes standing, then drifts away and sits on a ledge if there is one."""
    r, fx = ctx.r, ctx.fx
    fx.start('rain'); fx.start('clouds'); fx.start('tint', color='#4a6eb4', alpha=0.10)
    yield hold(1.4, lambda lt: dict(A.stand(lt, 0.4), head=14), SAD, tears=lambda lt: min(0.6, lt / 2))
    yield Step(1.6, lambda lt, d: {'pose': A.rub_eyes(r, dict(A.stand(lt), head=12), lt), 'face': dict(SAD, eyes='closed'), 'tears': 0.6}, 0.4)
    ledge = ctx.ledge()
    if ledge:
        yield walk_to(ctx, ledge[0], SAD, tears=0.6)
        yield jump_to(ctx, ledge[0], ledge[1], SAD)
    else:
        yield walk_to(ctx, ctx.spot('quiet'), SAD, tears=0.6)
    yield sit_down(ctx, SAD)
    while not ctx.stopping:
        yield hold(3.2, lambda lt: A.hands_in_lap(r, dict(A.sit_edge(1, lt), head=12 + 2 * math.sin(lt * 4))), SAD, tears=0.9)
        yield Step(1.6, lambda lt, d: {'pose': A.wipe_tears(r, A.sit_edge(1), lt / d, -1), 'face': SAD, 'tears': 0.8}, 0.4)
    yield stand_up(ctx, SAD)
    if ctx.perf.floor < ctx.floor_y - 5:
        yield jump_to(ctx, ctx.perf.x + ctx.unit * 20, ctx.floor_y, SAD)
    fx.stop('rain'); fx.stop('clouds'); fx.stop('tint')


def heartbreak_a(ctx):
    """Sits crying -> covers her face -> lies down dramatically, sobbing (heavier rain)."""
    r, fx = ctx.r, ctx.fx
    fx.start('rain', heavy=True); fx.start('clouds'); fx.start('tint', color='#3d5a9c', alpha=0.14)
    yield hold(0.9, lambda lt: A.hands_over_mouth(r, A.stand(lt)), dict(SAD, mouth='talk_o'), tears=0.6)
    yield walk_to(ctx, ctx.spot('quiet'), SAD, tears=0.8)
    yield sit_down(ctx, SAD)
    yield hold(2.4, lambda lt: A.hands_in_lap(r, dict(A.sit_edge(1), head=12 + 3 * math.sin(lt * 6))), SAD, tears=1.0)
    yield hold(2.4, lambda lt: A.cover_face(r, dict(A.sit_edge(1), head=16 + 2 * math.sin(lt * 6))), SAD, tears=1.0)
    yield stand_up(ctx, SAD)
    yield hold(1.2, lambda lt: A.lie(min(1.0, lt / 1.2)), dict(SAD, eyes='closed'), tears=1.0, blend=0.3)
    while not ctx.stopping:
        yield hold(3.0, lambda lt: A.lie(1, lt * 6), dict(SAD, eyes='closed'), tears=1.0)
        yield hold(2.0, lambda lt: dict(A.lie(1, lt * 3), head=-24), SAD, tears=0.9)
    yield hold(1.2, lambda lt: A.lie(1 - min(1.0, lt / 1.2)), SAD, tears=0.6)
    fx.stop('rain'); fx.stop('clouds'); fx.stop('tint')


def heartbreak_b(ctx):
    r, fx = ctx.r, ctx.fx
    fx.start('rain', heavy=True); fx.start('clouds'); fx.start('tint', color='#3d5a9c', alpha=0.14)
    yield hold(1.6, lambda lt: A.cover_face(r, dict(A.stand(lt), head=12)), SAD, tears=1.0)
    yield hold(1.2, lambda lt: A.lie(min(1.0, lt / 1.2)), dict(SAD, eyes='closed'), tears=1.0, blend=0.4)
    while not ctx.stopping:
        yield hold(3.5, lambda lt: A.lie(1, lt * 7), dict(SAD, eyes='closed'), tears=1.0)
        yield hold(1.5, lambda lt: dict(A.lie(1, lt * 2), head=-28), SAD, tears=1.0)
    yield hold(1.2, lambda lt: A.lie(1 - min(1.0, lt / 1.2)), SAD, tears=0.5)
    fx.stop('rain'); fx.stop('clouds'); fx.stop('tint')


def _teddy_hold(ctx, key, lift=0.0):
    """Draw a held prop in her arms: between her torso and her forearms."""
    def held(p, tfs, base):
        prop = ctx.fx.props.get(key)
        if not prop:
            return
        q = (tfs['torso'] * base).map(__import__('PySide6.QtCore', fromlist=['QPointF']).QPointF(565, 690 - lift))
        prop.x, prop.y = ctx.perf.to_screen(q)
        p.resetTransform()
        prop.draw(p, ctx.fx.u * 1.25, 0)
    held.prop_key = key
    held.lift = lift
    return held


def romantic_a(ctx):
    """Blushes -> a teddy appears -> walks over, picks it up, hugs and rocks it -> heart-hands -> blows a kiss."""
    r, fx = ctx.r, ctx.fx
    fx.start('hearts'); fx.start('glow')
    blush = 1.0
    yield hold(1.0, lambda lt: A.stand(lt), {'eyes': 'happy', 'mouth': 'smile'}, blush=lambda lt: min(1.0, lt))
    tx = ctx.spot('near', 45)
    teddy = fx.add_prop('teddy', 'teddy', tx, ctx.perf.floor)
    yield hold(0.8, lambda lt: A.hands_over_mouth(r, A.stand(lt)), WOW, blush=blush)
    yield walk_to(ctx, tx - ctx.unit * 4, HAPPY, blush=blush)
    yield hold(1.0, lambda lt: A.reach_down(r, A.crouch(min(1.0, lt / 0.6)), ctx.perf.screen_to_src(teddy.x, teddy.y - ctx.unit * 6), min(1.0, lt / 0.8)), HAPPY, blush=blush)
    teddy.held = True
    hold_fn = _teddy_hold(ctx, 'teddy')
    while not ctx.stopping:
        yield Step(3.2, lambda lt, d: {'pose': A.hold_chest(r, dict(A.stand(lt), root=(0, 0, 4 * math.sin(lt * 2.4)), head=8 + 4 * math.sin(lt * 2.4))),
                                         'face': HAPPY, 'blush': blush, 'held': hold_fn}, 0.5)
        if ctx.stopping:
            break
        yield hold(0.8, lambda lt: A.reach_down(r, A.crouch(min(1.0, lt / 0.6)), ctx.perf.screen_to_src(ctx.perf.x + ctx.unit * 4, ctx.perf.floor), 1.0), HAPPY, blush=blush, held=hold_fn)
        teddy.held = False
        teddy.x, teddy.y = ctx.perf.x + ctx.unit * 22, ctx.perf.floor
        yield hold(1.8, lambda lt: A.heart_hands(r, A.stand(lt), lt), HAPPY, blush=blush)
        mouth = ctx.perf.to_screen_src(r.landmark(A.stand(0), 'mouth'))
        yield Step(1.6, lambda lt, d: {'pose': A.blow_kiss(r, A.stand(lt), lt / d), 'face': {'eyes': 'happy', 'mouth': 'pursed' if lt / d < 0.5 else 'smile'}, 'blush': blush}, 0.4,
                   end=lambda: fx.burst('flying_heart', 2.4, x=mouth[0] + ctx.unit * 20, y=mouth[1]))
        yield hold(2.0, lambda lt: A.wave(r, A.stand(lt), lt) if lt < 1.0 else A.stand(lt), HAPPY, blush=blush)
        yield walk_to(ctx, teddy.x - ctx.unit * 4, HAPPY, blush=blush)
        yield hold(1.0, lambda lt: A.reach_down(r, A.crouch(min(1.0, lt / 0.6)), ctx.perf.screen_to_src(teddy.x, teddy.y - ctx.unit * 6), min(1.0, lt / 0.8)), HAPPY, blush=blush)
        teddy.held = True
    teddy.held = False
    fx.remove_prop('teddy')
    fx.stop('hearts'); fx.stop('glow')
    yield hold(0.8, lambda lt: A.stand(lt), HAPPY, blush=0.5)


def romantic_b(ctx):
    """Flowers appear; she picks them up, smells them, sways, heart-hands, blows a kiss."""
    r, fx = ctx.r, ctx.fx
    fx.start('hearts'); fx.start('glow')
    fx_x = ctx.spot('near', -40)
    fl = fx.add_prop('flowers', 'flowers', fx_x, ctx.perf.floor)
    yield hold(1.0, lambda lt: A.stand(lt), HAPPY, blush=lambda lt: min(1.0, lt))
    yield walk_to(ctx, fx_x + ctx.unit * 4, HAPPY, blush=1.0)
    yield hold(1.0, lambda lt: A.reach_down(r, A.crouch(min(1.0, lt / 0.6)), ctx.perf.screen_to_src(fl.x, fl.y - ctx.unit * 4), min(1.0, lt / 0.8)), HAPPY, blush=1.0)
    fl.held = True
    hold_fn = _teddy_hold(ctx, 'flowers', lift=120)
    while not ctx.stopping:
        yield Step(2.6, lambda lt, d: {'pose': A.hold_chest(r, dict(A.stand(lt), root=(0, 0, 3 * math.sin(lt * 2)), head=6 * math.sin(lt * 2))),
                                         'face': {'eyes': 'sleepy', 'mouth': 'smile'}, 'blush': 1.0, 'held': hold_fn}, 0.5)
        yield Step(2.0, lambda lt, d: {'pose': A.hold_chest(r, dict(A.stand(lt), head=12)), 'face': {'eyes': 'closed', 'mouth': 'smile'}, 'blush': 1.0, 'held': hold_fn}, 0.5)
        if ctx.stopping:
            break
        fl.held = False
        fl.x, fl.y = ctx.perf.x - ctx.unit * 22, ctx.perf.floor
        yield hold(1.6, lambda lt: A.heart_hands(r, A.stand(lt), lt), HAPPY, blush=1.0)
        mouth = ctx.perf.to_screen_src(r.landmark(A.stand(0), 'mouth'))
        yield Step(1.6, lambda lt, d: {'pose': A.blow_kiss(r, A.stand(lt), lt / d), 'face': {'eyes': 'happy', 'mouth': 'pursed' if lt / d < 0.5 else 'smile'}, 'blush': 1.0}, 0.4,
                   end=lambda: fx.burst('flying_heart', 2.4, x=mouth[0] + ctx.unit * 20, y=mouth[1]))
        yield hold(2.4, lambda lt: A.stand(lt), HAPPY, blush=1.0)
        yield walk_to(ctx, fl.x + ctx.unit * 4, HAPPY, blush=1.0)
        yield hold(0.9, lambda lt: A.reach_down(r, A.crouch(min(1.0, lt / 0.5)), ctx.perf.screen_to_src(fl.x, fl.y - ctx.unit * 4), min(1.0, lt / 0.7)), HAPPY, blush=1.0)
        fl.held = True
    fl.held = False
    fx.remove_prop('flowers')
    fx.stop('hearts'); fx.stop('glow')


def calm_a(ctx):
    r, fx = ctx.r, ctx.fx
    fx.start('motes', cx=ctx.perf.x, radius=ctx.unit * 120, color='#d9e8ff')
    while not ctx.stopping:
        yield hold(6.0, lambda lt: dict(A.stand(lt, 0.4), root=(0, 0, 2.2 * math.sin(lt * 0.9)), head=4 * math.sin(lt * 0.9)), {'eyes': 'sleepy'})
        yield hold(3.0, lambda lt: A.stand(lt, 0.4), {'eyes': 'closed', 'mouth': 'default'})
    fx.stop('motes')


def calm_b(ctx):
    r, fx = ctx.r, ctx.fx
    fx.start('motes', cx=ctx.perf.x, radius=ctx.unit * 120, color='#d9e8ff')
    yield walk_to(ctx, ctx.spot('quiet'), {'eyes': 'sleepy'})
    yield hold(1.4, lambda lt: A.lie(min(1.0, lt / 1.4)), {'eyes': 'sleepy'}, blend=0.4)
    while not ctx.stopping:
        yield hold(5.0, lambda lt: A.lie(1, lt * 1.2), {'eyes': 'closed', 'mouth': 'default'})
    yield hold(1.2, lambda lt: A.lie(1 - min(1.0, lt / 1.2)), {})
    fx.stop('motes')


def sleepy_a(ctx):
    """Yawn -> stretch -> rub eyes -> walk to a pillow -> lie down, adjust, sleep."""
    r, fx = ctx.r, ctx.fx
    fx.start('tint', color='#1c1838', alpha=0.16)
    yield Step(1.6, lambda lt, d: {'pose': A.yawn(r, A.stand(lt), lt / d), 'face': {'eyes': 'closed', 'mouth': 'talk_o'}}, 0.4)
    yield Step(1.8, lambda lt, d: {'pose': A.stretch(r, A.stand(lt), lt / d), 'face': {'eyes': 'closed'}}, 0.4)
    yield Step(1.4, lambda lt, d: {'pose': A.rub_eyes(r, A.stand(lt), lt), 'face': {'eyes': 'closed'}}, 0.4)
    px = ctx.spot('quiet')
    fx.add_prop('pillow', 'pillow', px - ctx.unit * 28, ctx.perf.floor)
    yield walk_to(ctx, px, {'eyes': 'sleepy'})
    yield hold(1.4, lambda lt: A.lie(min(1.0, lt / 1.4)), {'eyes': 'sleepy'}, blend=0.4)
    yield hold(1.0, lambda lt: dict(A.lie(1), head=-14 + 10 * math.sin(lt * 6)), {'eyes': 'sleepy'})  # adjusts on the pillow
    fx.start('zzz', x=ctx.perf.x - ctx.unit * 40, y=ctx.perf.floor - ctx.unit * 18)
    while not ctx.stopping:
        yield hold(6.0, lambda lt: A.lie(1, lt * 1.1), {'eyes': 'closed', 'mouth': 'default'})
    fx.stop('zzz')
    yield hold(1.2, lambda lt: A.lie(1 - min(1.0, lt / 1.2)), {'eyes': 'sleepy'})
    fx.remove_prop('pillow')
    fx.stop('tint')


def sleepy_b(ctx):
    r, fx = ctx.r, ctx.fx
    fx.start('tint', color='#1c1838', alpha=0.14)
    yield Step(1.8, lambda lt, d: {'pose': A.stretch(r, A.stand(lt), lt / d), 'face': {'eyes': 'closed', 'mouth': 'talk_o'}}, 0.4)
    yield sit_down(ctx, {'eyes': 'sleepy'})
    fx.start('zzz', x=ctx.perf.x + ctx.unit * 18, y=ctx.perf.floor - ctx.unit * 60)
    while not ctx.stopping:
        yield hold(5.0, lambda lt: dict(A.sit_edge(1), head=14 + 6 * math.sin(lt * 0.8)), {'eyes': 'closed', 'mouth': 'default'})
        yield Step(1.5, lambda lt, d: {'pose': A.yawn(r, A.sit_edge(1), lt / d), 'face': {'eyes': 'closed', 'mouth': 'talk_o'}}, 0.4)
    fx.stop('zzz')
    yield stand_up(ctx, {'eyes': 'sleepy'})
    fx.stop('tint')


def surprised_a(ctx):
    r, fx = ctx.r, ctx.fx
    fx.burst('flash', 0.4)
    back = ctx.perf.x - ctx.unit * 25 * (1 if random.random() < 0.5 else -1)
    yield Step(0.6, lambda lt, d: {'pose': A.hands_over_mouth(r, A.hop(lt / d, 60)), 'face': WOW}, 0.15, move=('walk', back, ctx.perf.floor))
    yield hold(1.4, lambda lt: dict(A.hands_over_mouth(r, A.stand(lt)), head=14 * math.sin(lt * 4)), WOW)
    yield hold(0.8, lambda lt: A.stand(lt), {'brows': 'raised'})


def surprised_b(ctx):
    r, fx = ctx.r, ctx.fx
    fx.burst('flash', 0.4)
    yield hold(0.5, lambda lt: A.victory(r, A.hop(lt / 0.5, 80)), WOW, blend=0.1)
    yield hold(1.8, lambda lt: dict(A.stand(lt), head=16 * math.sin(lt * 3.5)), {'eyes': 'wide', 'brows': 'raised'})


def annoyed_a(ctx):
    r = ctx.r
    while not ctx.stopping:
        yield hold(2.0, lambda lt: A.hands_on_hips(r, A.stand(lt)), {'brows': 'angry', 'mouth': 'flat'})
        yield Step(4 * ctx.beat_len(), lambda lt, d: {'pose': A.stomp(r, *ctx.beat()), 'face': {'brows': 'angry', 'mouth': 'frown'}}, 0.25)
        yield hold(2.2, lambda lt: dict(A.hands_on_hips(r, A.stand(lt)), head=-18), {'brows': 'angry', 'mouth': 'pursed'})  # pouts, looks away


def annoyed_b(ctx):
    r, fx = ctx.r, ctx.fx
    fx.start('smoke', cx=ctx.perf.x, radius=ctx.unit * 40)
    yield walk_to(ctx, ctx.spot('wander'), {'brows': 'angry', 'mouth': 'flat'})
    while not ctx.stopping:
        yield Step(8 * ctx.beat_len(), lambda lt, d: {'pose': A.stomp(r, *ctx.beat()), 'face': {'brows': 'angry', 'mouth': 'talk_b'}}, 0.25)
        yield hold(2.4, lambda lt: dict(A.hands_on_hips(r, A.stand(lt)), head=20 * math.sin(lt * 1.5)), {'brows': 'angry', 'mouth': 'pursed'})
    fx.stop('smoke')


def motivational_a(ctx):
    r, fx = ctx.r, ctx.fx
    yield hold(1.6, lambda lt: A.hands_on_hips(r, A.stand(lt)), {'brows': 'focused', 'mouth': 'default'})
    fx.start('fireworks', rate=1.8); fx.burst('poppers', 0.5); fx.start('confetti')
    while not ctx.stopping:
        yield hold(1.5, lambda lt: A.victory(r, A.stand(lt), lt), BIG_HAPPY)
        yield dance_step(ctx, 'hop', 4, BIG_HAPPY)
        yield spin(ctx)
        yield hold(1.4, lambda lt: A.point(r, A.stand(lt), 1), {'brows': 'focused', 'mouth': 'smile'})
    fx.stop('fireworks'); fx.stop('confetti')


def motivational_b(ctx):
    r, fx = ctx.r, ctx.fx
    yield walk_to(ctx, ctx.spot('stage'), {'brows': 'focused', 'mouth': 'smile'}, run=True)
    fx.start('fireworks', rate=1.4)
    while not ctx.stopping:
        yield dance_step(ctx, 'pump', 8, BIG_HAPPY)
        yield hold(1.6, lambda lt: A.hands_on_hips(r, A.stand(lt)), {'brows': 'focused', 'mouth': 'smile'})
        yield hold(1.2, lambda lt: A.victory(r, A.hop(min(1.0, lt / 1.2), 140), lt), BIG_HAPPY)
    fx.stop('fireworks')


def nostalgic_a(ctx):
    r, fx = ctx.r, ctx.fx
    fx.start('motes', cx=ctx.perf.x, radius=ctx.unit * 110, color='#ffd9a0')
    yield walk_to(ctx, ctx.spot('quiet'), {'brows': 'quizzical'})
    yield sit_down(ctx, {'eyes': 'sleepy'})
    while not ctx.stopping:
        yield hold(5.0, lambda lt: dict(A.hands_in_lap(r, A.sit_edge(1, lt * 0.8)), head=-10 + 3 * math.sin(lt * 0.6)), {'eyes': 'sleepy', 'mouth': 'default'})
        yield hold(3.0, lambda lt: dict(A.hand_to_chin(r, A.sit_edge(1)), head=-6), {'brows': 'quizzical', 'mouth': 'default'})
    yield stand_up(ctx, {})
    fx.stop('motes')


def nostalgic_b(ctx):
    r, fx = ctx.r, ctx.fx
    fx.start('motes', cx=ctx.perf.x, radius=ctx.unit * 110, color='#ffd9a0')
    while not ctx.stopping:
        yield hold(5.0, lambda lt: dict(A.stand(lt, 0.5), root=(0, 0, 2 * math.sin(lt * 0.8)), head=-12), {'eyes': 'sleepy'})
        yield walk_to(ctx, ctx.spot('wander'), {'eyes': 'sleepy'})
    fx.stop('motes')


def dark_a(ctx):
    r, fx = ctx.r, ctx.fx
    fx.start('smoke', cx=ctx.perf.x, radius=ctx.unit * 90); fx.start('tint', color='#2a1640', alpha=0.12)
    while not ctx.stopping:
        yield hold(4.0, lambda lt: dict(A.stand(lt, 0.4), root=(0, 0, 1.8 * math.sin(lt * 0.9))), {'eyes': 'focused', 'brows': 'focused', 'mouth': 'flat'})
        yield dance_step(ctx, 'groove', 8, {'eyes': 'focused', 'brows': 'focused', 'mouth': 'flat'}, energy=0.5)
    fx.stop('smoke'); fx.stop('tint')


def neutral_a(ctx):
    """Music she can't place: a relaxed head-bob, notes drifting up."""
    r, fx = ctx.r, ctx.fx
    fx.start('notes', x=ctx.perf.x + ctx.unit * 30, y=ctx.perf.floor - ctx.unit * 60)
    while not ctx.stopping:
        yield Step(8 * ctx.beat_len(), lambda lt, d: {'pose': dict(A.stand(lt, 0.3), root=(0, 6 * abs(math.sin(math.pi * ctx.beat()[0])), 0),
                                                               head=3 * math.sin(math.pi * (ctx.beat()[1] % 2 + ctx.beat()[0]))), 'face': {}}, 0.3)
        if random.random() < 0.4:
            yield dance_step(ctx, 'groove', 8, {}, energy=0.45)
    fx.stop('notes')


def gift_a(ctx):
    """A present appears: she walks over, opens it, and celebrates."""
    r, fx = ctx.r, ctx.fx
    gx = ctx.spot('near', 50)
    g = fx.add_prop('gift', 'gift', gx, ctx.perf.floor)
    yield hold(0.9, lambda lt: A.hands_over_mouth(r, A.stand(lt)), WOW)
    yield walk_to(ctx, gx - ctx.unit * 20, HAPPY, run=True)
    yield hold(1.0, lambda lt: A.reach_down(r, A.crouch(min(1.0, lt / 0.5)), ctx.perf.screen_to_src(g.x, g.y - ctx.unit * 8), min(1.0, lt / 0.7)), HAPPY)

    def open_it(lt, d):
        g.state['open'] = ease(min(1.0, lt / 0.6))
        return {'pose': A.reach_down(r, A.crouch(0.6), ctx.perf.screen_to_src(g.x, g.y - ctx.unit * 12), 1.0), 'face': WOW}
    yield Step(0.8, open_it, 0.2, end=lambda: (fx.burst('confetti', 2.0), fx.start('sparkles', cx=g.x, cy=g.y - ctx.unit * 20, radius=ctx.unit * 30)))
    yield hold(1.5, lambda lt: A.victory(r, A.hop(min(1.0, lt / 1.0), 120), lt), BIG_HAPPY)
    yield hold(1.4, lambda lt: A.heart_hands(r, A.stand(lt), lt), HAPPY, blush=0.8)
    fx.stop('sparkles')
    fx.remove_prop('gift')


# ---------------------------------------------------------------- quick reactions for chat states
def think(ctx):
    r = ctx.r
    while not ctx.stopping:
        yield hold(3.0, lambda lt: dict(A.hand_to_chin(r, A.stand(lt)), head=-6 + 3 * math.sin(lt)), {'brows': 'quizzical', 'mouth': 'pursed'})


def work(ctx):
    r = ctx.r
    while not ctx.stopping:
        yield hold(2.0, lambda lt: A.hold_out(r, dict(A.stand(lt), head=10)), {'eyes': 'focused', 'brows': 'focused', 'mouth': 'flat'})


def listen(ctx):
    r = ctx.r
    while not ctx.stopping:
        yield hold(3.0, lambda lt: dict(A.hand_to_ear(r, A.stand(lt)), head=-8), {'brows': 'raised'})


def concerned(ctx):
    r = ctx.r
    yield hold(2.5, lambda lt: A.hands_in_lap(r, dict(A.stand(lt), head=8)) if False else dict(A.stand(lt), head=8), SAD)


def excited(ctx):
    r = ctx.r
    yield hold(0.6, lambda lt: A.victory(r, A.hop(lt / 0.6, 100), lt), BIG_HAPPY, blend=0.2)
    yield hold(0.6, lambda lt: A.victory(r, A.hop(lt / 0.6, 100), lt), BIG_HAPPY, blend=0.1)
    yield hold(1.0, lambda lt: A.clap(r, A.stand(lt), lt), BIG_HAPPY)


def greet(ctx):
    r = ctx.r
    yield hold(2.0, lambda lt: A.wave(r, A.stand(lt), lt), HAPPY)


def confused(ctx):
    r = ctx.r
    yield hold(2.4, lambda lt: dict(A.hand_to_chin(r, A.stand(lt)), head=12), {'brows': 'quizzical', 'mouth': 'pursed'})


def held(ctx):
    r = ctx.r
    while True:
        yield hold(10.0, lambda lt: A.held_up(r, A.stand(0), lt), WOW, blend=0.15)


SCENES = {
    'idle': [scene_idle], 'happy': [happy_a, happy_b], 'party': [party_a, party_b], 'sad': [sad_a, sad_b],
    'heartbreak': [heartbreak_a, heartbreak_b], 'romantic': [romantic_a, romantic_b], 'calm': [calm_a, calm_b],
    'sleepy': [sleepy_a, sleepy_b], 'surprised': [surprised_a, surprised_b], 'annoyed': [annoyed_a, annoyed_b],
    'motivational': [motivational_a, motivational_b], 'nostalgic': [nostalgic_a, nostalgic_b], 'dreamy': [calm_a, romantic_b],
    'dark': [dark_a, annoyed_b], 'neutral': [neutral_a], 'gift': [gift_a],
    # short reactions used by chat
    'thinking': [think], 'working': [work], 'listening': [listen], 'concerned': [concerned], 'excited': [excited],
    'greet': [greet], 'confused': [confused], 'held': [held],
}
