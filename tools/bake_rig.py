"""Bake Quptan's face rig from the approved artwork.

Produces assets/character/quptan/: base.png (cut-out, cropped), one PNG patch per
feature variant (eyes / brows / mouth), and manifest.json that the app reads.
Coordinates below are in source-image pixels (assets/quptan_source.png).
Re-run after changing anything here:  .venv\\Scripts\\python tools\\bake_rig.py
"""
import json, math, os
from collections import deque
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'assets', 'character', 'quptan')
os.makedirs(OUT, exist_ok=True)
SRC_IMG = Image.open(os.path.join(ROOT, 'assets', 'quptan_source.png')).convert('RGB')
SRC = np.asarray(SRC_IMG).astype(float)
H, W, _ = SRC.shape
CUT = Image.open(os.path.join(ROOT, 'assets', 'quptan_cutout.png')) if os.path.exists(os.path.join(ROOT, 'assets', 'quptan_cutout.png')) else None
SS = 4  # supersampling for drawn features

LASH = (28, 16, 16, 255)
LIP = (196, 112, 106, 255)
LIP_DK = (150, 74, 72, 255)
LINE = (70, 30, 30, 255)
MOUTH_IN = (104, 38, 44, 255)
TEETH = (252, 247, 242, 255)
TONGUE = (214, 112, 116, 255)


# ---------- helpers ----------
def gauss1d(sigma):
    r = max(1, int(sigma * 3))
    x = np.arange(-r, r + 1)
    k = np.exp(-x ** 2 / (2 * sigma ** 2))
    return k / k.sum()


def blur(a, sigma):
    k = gauss1d(sigma)
    pad = len(k) // 2
    def conv(arr, axis):
        arr = np.moveaxis(arr, axis, -1)
        p = np.pad(arr, [(0, 0)] * (arr.ndim - 1) + [(pad, pad)], mode='edge')
        out = np.zeros_like(arr)
        for i, w in enumerate(k):
            out += w * p[..., i:i + arr.shape[-1]]
        return np.moveaxis(out, -1, axis)
    return conv(conv(a, 0), 1)


def is_skin(a):
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    lum = a.mean(-1)
    return (r > 150) & (lum > 120) & (r >= g) & (g >= b - 5) & (r - b > 22) & (r - b < 130)


def dilate(mask, n):
    m = Image.fromarray((mask * 255).astype(np.uint8))
    for _ in range(n):
        m = m.filter(ImageFilter.MaxFilter(3))
    return np.asarray(m) > 127


def ellipse_mask(cx, cy, rx, ry, angle=0.0):
    yy, xx = np.mgrid[0:H, 0:W]
    ca, sa = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    dx, dy = xx - cx, yy - cy
    u = dx * ca + dy * sa
    v = -dx * sa + dy * ca
    return (u / rx) ** 2 + (v / ry) ** 2 <= 1


def flood_dark(seed, box, thresh):
    x0, y0, x1, y1 = box
    lum = SRC.mean(-1)
    m = np.zeros((H, W), bool)
    q = deque([seed]); m[seed[1], seed[0]] = True
    while q:
        x, y = q.popleft()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1)):
            nx, ny = x + dx, y + dy
            if x0 <= nx < x1 and y0 <= ny < y1 and not m[ny, nx] and lum[ny, nx] < thresh:
                m[ny, nx] = True; q.append((nx, ny))
    return m


def inpaint(img, mask, pad=24, light_min=150):
    """Fill `mask` with skin interpolated from surrounding skin pixels (normalized convolution)."""
    ys, xs = np.where(mask)
    y0, y1 = max(0, ys.min() - pad), min(H, ys.max() + pad + 1)
    x0, x1 = max(0, xs.min() - pad), min(W, xs.max() + pad + 1)
    a = img[y0:y1, x0:x1].copy()
    m = mask[y0:y1, x0:x1]
    known = (~m) & is_skin(a) & (a.mean(-1) > light_min)
    filled = known.copy()
    for _ in range(80):
        todo = m & ~filled
        if not todo.any():
            break
        num = blur(a * filled[..., None], 3.0)
        den = blur(filled.astype(float), 3.0)
        new = todo & (den > 0.03)
        a[new] = num[new] / den[new][:, None]
        filled |= new
    # smooth the filled region using only skin-ish pixels so no banding remains
    w = (filled & (m | known)).astype(float)
    sm = blur(a * w[..., None], 4.0) / np.maximum(blur(w, 4.0), 1e-3)[..., None]
    a[m] = sm[m]
    out = img.copy()
    out[y0:y1, x0:x1] = a
    return out


def qbez(p0, p1, p2, n=48):
    t = np.linspace(0, 1, n)[:, None]
    p0, p1, p2 = map(np.array, (p0, p1, p2))
    return (1 - t) ** 2 * p0 + 2 * (1 - t) * t * p1 + t ** 2 * p2


class Layer:
    """Supersampled RGBA drawing layer covering the full image (drawn sparsely)."""
    def __init__(self):
        self.im = Image.new('RGBA', (W * SS, H * SS), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)

    def stroke(self, pts, w0, w1, color, taper_end=True):
        n = len(pts)
        for i, (x, y) in enumerate(pts):
            t = i / (n - 1)
            prof = math.sin(math.pi * t) if taper_end else 1
            w = (w0 + (w1 - w0) * prof) * SS / 2
            self.d.ellipse([x * SS - w, y * SS - w, x * SS + w, y * SS + w], fill=color)

    def poly(self, pts, color):
        self.d.polygon([(x * SS, y * SS) for x, y in pts], fill=color)

    def ellipse(self, cx, cy, rx, ry, color):
        self.d.ellipse([(cx - rx) * SS, (cy - ry) * SS, (cx + rx) * SS, (cy + ry) * SS], fill=color)

    def down(self):
        return self.im.resize((W, H), Image.LANCZOS)


def composite(img_arr, layer_img):
    base = Image.fromarray(np.clip(img_arr, 0, 255).astype(np.uint8)).convert('RGBA')
    base.alpha_composite(layer_img)
    return np.asarray(base.convert('RGB')).astype(float)


# ---------- feature geometry (source pixels) ----------
EYES = {
    'L': dict(c=(501, 166), r=(32, 22), xmin=466, xmax=540, brow_ell=((502, 129), (30, 9.5), 15),
              closed=((476, 171), (501, 192), (528, 177)), wing=((476, 171), (467, 164)),
              happy=((477, 181), (501, 156), (527, 183)),
              lid=((475, 165), (502, 170), (529, 173)), focus=((475, 161), (502, 164), (529, 168))),
    'R': dict(c=(600, 178), r=(38, 23), xmin=556, xmax=634, brow_ell=((597, 142), (40, 8), -6),
              closed=((567, 181), (600, 204), (632, 180)), wing=((632, 180), (642, 172)),
              happy=((569, 192), (600, 165), (631, 191)),
              lid=((565, 174), (600, 178), (634, 176)), focus=((565, 169), (600, 172), (634, 171))),
}
MOUTH = dict(c=(537, 233), angle=8.0, box_mask=((537, 233), 36, 16))


FACE_POLY = [(485, 95), (467, 130), (465, 185), (475, 225), (505, 255), (540, 269), (580, 257),
             (612, 230), (632, 200), (637, 175), (635, 140), (620, 110), (590, 80), (540, 72), (505, 80)]


def hijab_mask():
    """Everything outside the face oval (hijab, hair) - never painted over."""
    im = Image.new('L', (W, H), 0)
    ImageDraw.Draw(im).polygon(FACE_POLY, fill=255)
    return np.asarray(im) < 128


HIJAB = hijab_mask()


def brow_mask(e):
    (cx, cy), (rx, ry), ang = e['brow_ell']
    m = ellipse_mask(cx, cy, rx, ry, ang) & (SRC.mean(-1) < 120) & ~HIJAB
    return dilate(m, 1) & ~HIJAB


BROWS = {k: brow_mask(e) for k, e in EYES.items()}


def eye_mask(k):
    e = EYES[k]
    cx, cy = e['c']; rx, ry = e['r']
    core = ellipse_mask(cx, cy, rx, ry)
    wide = ellipse_mask(cx, cy, rx * 1.3, ry * 1.4)
    dark = SRC.mean(-1) < 100
    xs = np.arange(W)[None, :]
    m = core | (wide & dark & (xs >= e['xmin']) & (xs <= e['xmax']))
    m &= ~dilate(BROWS[k], 1) & ~HIJAB
    return dilate(m, 2) & ~BROWS[k] & ~HIJAB


EYE_MASK = {k: eye_mask(k) for k in EYES}


def mouth_mask():
    (cx, cy), rx, ry = MOUTH['box_mask']
    return ellipse_mask(cx, cy, rx, ry, MOUTH['angle'])


# ---------- variants ----------
def eyes_closed(img, kind):
    out = img
    for k in EYES:
        out = inpaint(out, EYE_MASK[k])
    L = Layer()
    for k, e in EYES.items():
        if kind == 'closed':
            p0, p1, p2 = e['closed']
            L.stroke(qbez((p0[0], p0[1] - 3), (p1[0], p1[1] - 4), (p2[0], p2[1] - 3)), 3, 7, (200, 130, 115, 70))
            L.stroke(qbez(*e['closed']), 1.6, 4.2, LASH)
            L.stroke(np.linspace(e['wing'][0], e['wing'][1], 12), 3.0, 1.2, LASH, taper_end=False)
        else:  # happy
            L.stroke(qbez(*e['happy']), 1.8, 4.6, LASH)
    return composite(out, L.down())


def eyes_lidded(img, which):
    """Upper lid lowered over the original eye (sleepy / focused)."""
    out = img.copy()
    L = Layer()
    for k, e in EYES.items():
        p0, p1, p2 = e[which]
        curve = qbez(p0, p1, p2, 64)
        yy, xx = np.mgrid[0:H, 0:W]
        lidy = np.interp(xx, curve[:, 0], curve[:, 1], left=1e9, right=1e9)
        above = EYE_MASK[k] & (yy < lidy)
        filled = inpaint(img, EYE_MASK[k])
        soft = blur(above.astype(float), 0.8)[..., None]
        out = out * (1 - soft) + filled * soft
        L.stroke(curve, 2.4, 4.0, LASH)
        L.stroke(np.linspace(e['wing'][0], e['wing'][1], 12), 2.6, 1.0, LASH, taper_end=False)
    return composite(out, L.down())


def eyes_wide(img, scale=1.12):
    out = img.copy()
    for k, e in EYES.items():
        cx, cy = e['c']
        m = EYE_MASK[k]
        src = Image.fromarray(img.astype(np.uint8))
        big = src.resize((int(W * scale), int(H * scale)), Image.LANCZOS)
        ox, oy = int(cx * scale - cx), int(cy * scale - cy)
        big_arr = np.asarray(big).astype(float)[oy:oy + H, ox:ox + W]
        bm = np.asarray(Image.fromarray((m * 255).astype(np.uint8)).resize((int(W * scale), int(H * scale))))[oy:oy + H, ox:ox + W] > 127
        filled = inpaint(out, m)
        soft = blur(bm.astype(float), 1.0)[..., None]
        out = filled * (1 - soft) + big_arr * soft
    return out


def brows_moved(img, spec):
    """spec: {'L': (dx, dy, deg), 'R': (...)} — move/rotate the original brow strokes."""
    allm = BROWS['L'] | BROWS['R']
    out = inpaint(img, dilate(allm, 1))
    for k, (dx, dy, deg) in spec.items():
        m = BROWS[k]
        ys, xs = np.where(m)
        cxp, cyp = xs.mean(), ys.mean()
        rgba = np.dstack([img, blur(m.astype(float), 0.7) * 255]).clip(0, 255).astype(np.uint8)
        spr = Image.fromarray(rgba, 'RGBA')
        spr = spr.rotate(deg, resample=Image.BICUBIC, center=(cxp, cyp), translate=(dx, dy))
        out = composite(out, spr)
    return out


def mouth_shape(img, kind):
    out = inpaint(img, mouth_mask())
    (cx, cy), ang = MOUTH['c'], math.radians(MOUTH['angle'])
    ca, sa = math.cos(ang), math.sin(ang)
    T = lambda pts: [(cx + x * ca - y * sa, cy + x * sa + y * ca) for x, y in pts]
    def shape(top, bottom):
        return T(list(qbez(*top)) + list(qbez(bottom[0], bottom[1], bottom[2])))
    L = Layer()
    def open_mouth(w, h_top, h_bot, teeth=True, tongue=True, lip_th=2.6):
        outer = shape(((-w - 2, -1), (0, -h_top - 3), (w + 2, -1)), ((w + 2, -1), (0, h_bot + lip_th * 2.2), (-w - 2, -1)))
        inner = shape(((-w, 0), (0, -h_top), (w, 0)), ((w, 0), (0, h_bot), (-w, 0)))
        L.poly(outer, LIP)
        L.poly(inner, MOUTH_IN)
        if teeth or tongue:
            sub = Layer()
            if teeth:
                sub.poly(T(list(qbez((-w, -1), (0, -h_top - 1), (w, -1))) + list(qbez((w, 2.5), (0, -h_top + 3.5), (-w, 2.5)))), TEETH)
            if tongue:
                tx, ty = T([(0, h_bot * 0.42)])[0]
                sub.ellipse(tx, ty, w * 0.45, max(2.5, h_bot * 0.22), TONGUE)
            mask = Image.new('L', (W * SS, H * SS), 0)
            ImageDraw.Draw(mask).polygon([(x * SS, y * SS) for x, y in inner], fill=255)
            L.im.paste(sub.im, (0, 0), Image.composite(sub.im, Image.new('RGBA', sub.im.size), mask).split()[3])
    if kind == 'talk_a':
        open_mouth(21, 6, 18, tongue=False, lip_th=3.0)
    elif kind == 'talk_b':
        open_mouth(21, 8, 30, lip_th=3.0)
    elif kind == 'talk_o':
        L.ellipse(*T([(1, 2)])[0], 12, 11.5, LIP)
        L.ellipse(*T([(1, 2)])[0], 7.5, 7.5, MOUTH_IN)
    elif kind == 'smile':
        open_mouth(25, -3, 32, lip_th=2.6)
    elif kind in ('frown', 'flat'):
        bend = -3.5 if kind == 'frown' else 0.6
        w = 22
        upper = shape(((-w, 1 - bend * .3), (-w * .5, -8), (0, -5)), ((0, -5), (w * .5, -8), (w, 1 - bend * .3)))
        L.poly(upper + T(list(qbez((w, 1 - bend * .3), (0, bend * 1.4), (-w, 1 - bend * .3)))), LIP)
        L.poly(shape(((-w, 1 - bend * .3), (0, bend * 1.4), (w, 1 - bend * .3)), ((w, 1 - bend * .3), (0, 15 + bend * .5), (-w, 1 - bend * .3))), LIP)
        L.stroke(T(list(qbez((-w - 1, 1 - bend * .3), (0, bend * 1.4), (w + 1, 1 - bend * .3)))), 1.2, 2.0, LINE)
    elif kind == 'pursed':
        L.ellipse(*T([(5, 1)])[0], 12, 8, LIP)
        L.stroke(T(list(qbez((-5, 1.5), (5, 3), (16, -1.5)))), 1.0, 2.0, LINE)
    return composite(out, L.down())


# ---------- patch export ----------
def export_patch(name, modified):
    diff = np.abs(modified - SRC).max(-1) > 2.0
    if not diff.any():
        raise RuntimeError(f'{name}: no change')
    m = dilate(diff, 2)
    alpha = np.clip(blur(m.astype(float), 1.6) * 1.3, 0, 1)
    ys, xs = np.where(alpha > 0.01)
    x0, y0, x1, y1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
    rgba = np.dstack([modified[y0:y1, x0:x1], alpha[y0:y1, x0:x1] * 255]).clip(0, 255).astype(np.uint8)
    Image.fromarray(rgba, 'RGBA').save(os.path.join(OUT, f'{name}.png'))
    return [int(x0 - CROP[0]), int(y0 - CROP[1])]


CROP = (349, 10, 869, 1300)  # bbox of the cut-out

if __name__ == '__main__':
    base = Image.open(os.path.join(ROOT, 'assets', 'quptan_cutout.png')).crop(CROP)
    base.save(os.path.join(OUT, 'base.png'))
    variants = {
        'eyes': {
            'closed': eyes_closed(SRC, 'closed'),
            'happy': eyes_closed(SRC, 'happy'),
            'sleepy': eyes_lidded(SRC, 'lid'),
            'focused': eyes_lidded(SRC, 'focus'),
            'wide': eyes_wide(SRC),
        },
        'brows': {
            'raised': brows_moved(SRC, {'L': (0, -6, 0), 'R': (0, -6, 0)}),
            'worried': brows_moved(SRC, {'L': (1, -3, 11), 'R': (-1, -3, -10)}),
            'focused': brows_moved(SRC, {'L': (1, 3, 5), 'R': (-1, 3, -5)}),
            'quizzical': brows_moved(SRC, {'L': (0, -7, -3), 'R': (0, 2, -4)}),
            'angry': brows_moved(SRC, {'L': (2, 4, -19), 'R': (-2, 4, 17)}),
        },
        'mouth': {k: mouth_shape(SRC, k) for k in ('talk_a', 'talk_b', 'talk_o', 'smile', 'frown', 'flat', 'pursed')},
    }
    parts = {}
    for group, vs in variants.items():
        parts[group] = {'default': None}
        for name, img in vs.items():
            off = export_patch(f'{group}_{name}', img)
            parts[group][name] = {'file': f'{group}_{name}.png', 'offset': off}
            print(group, name, off)
    manifest_path = os.path.join(OUT, 'manifest.json')
    manifest = json.load(open(manifest_path, encoding='utf-8')) if os.path.exists(manifest_path) else {}
    manifest.update({'name': 'Quptan', 'base': 'base.png', 'size': list(base.size), 'parts': parts})
    json.dump(manifest, open(manifest_path, 'w', encoding='utf-8'), indent=2)
    print('wrote', manifest_path)
