"""Phase-2 spike: cut the approved artwork into rig parts (no redraw of her body).

Everything is cut from assets/quptan_cutout.png. The only added pixels are:
  - jacket fill underneath where the sleeves are lifted away (inpainted from nearby jacket)
  - sleeve-end cuffs and simple hands (she has none visible: both hands are in pockets)
Output: rig2/parts/*.png + rig2/parts/rig.json (joints in source-image pixels).
"""
import json
import math
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'assets', 'character', 'quptan_rig')
os.makedirs(OUT, exist_ok=True)
SRC = Image.open(os.path.join(ROOT, 'assets', 'quptan_cutout.png')).convert('RGBA')
A = np.asarray(SRC).astype(np.float32)
H, W = A.shape[:2]
ALPHA = A[..., 3] > 8


def poly_mask(pts, feather=0):
    m = Image.new('L', (W, H), 0)
    ImageDraw.Draw(m).polygon(pts, fill=255)
    if feather:
        m = m.filter(ImageFilter.GaussianBlur(feather))
    return np.asarray(m).astype(np.float32) / 255.0


def halfplane(fn):
    yy, xx = np.mgrid[0:H, 0:W]
    return fn(xx, yy).astype(np.float32)


def save_part(name, mask, img=None):
    img = A if img is None else img
    m = np.clip(mask, 0, 1) * (img[..., 3] / 255.0)
    ys, xs = np.where(m > 0.02)
    x0, y0, x1, y1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
    rgba = img[y0:y1, x0:x1].copy()
    rgba[..., 3] = m[y0:y1, x0:x1] * 255
    Image.fromarray(rgba.clip(0, 255).astype(np.uint8), 'RGBA').save(os.path.join(OUT, f'{name}.png'))
    return [int(x0), int(y0)]


def fill_from_neighbours(img, hole, sample, iters=60, sigma=4.0):
    """Normalized-convolution fill of `hole` using pixels where `sample` is true."""
    from scipy_free import blur  # local helper below
    out = img.copy()
    known = sample & ~hole
    filled = known.copy()
    for _ in range(iters):
        todo = hole & ~filled
        if not todo.any():
            break
        num = blur(out[..., :3] * filled[..., None], sigma)
        den = blur(filled.astype(np.float32), sigma)
        new = todo & (den > 0.02)
        out[new, :3] = num[new] / den[new][:, None]
        filled |= new
    out[hole, 3] = 255
    return out


# ---------------------------------------------------------------- joints (source pixels)
J = {
    'neck': (556, 338), 'shoulder_l': (428, 345), 'elbow_l': (392, 482), 'wrist_l': (402, 630),
    'shoulder_r': (680, 345), 'elbow_r': (752, 512), 'wrist_r': (668, 598),
    'hip_l': (522, 712), 'knee_l': (548, 905), 'ankle_l': (535, 1150),
    'hip_r': (628, 712), 'knee_r': (672, 905), 'ankle_r': (742, 1150),
}

# ---------------------------------------------------------------- regions
HEAD = poly_mask([(415, 0), (710, 0), (712, 300), (668, 332), (640, 352), (560, 356), (470, 348), (438, 332), (418, 300)], 1)
ARM_L_UP = poly_mask([(405, 318), (452, 326), (458, 395), (440, 482), (390, 500), (350, 505), (360, 420), (385, 350)], 1.5)
ARM_L_LO = poly_mask([(348, 480), (392, 470), (445, 472), (462, 560), (455, 645), (410, 662), (365, 650), (346, 590)], 1.5)
ARM_R_UP = poly_mask([(655, 326), (703, 326), (742, 395), (792, 512), (762, 545), (712, 520), (668, 455)], 1.5)
ARM_R_LO = poly_mask([(700, 490), (796, 508), (776, 568), (728, 608), (676, 622), (642, 600), (652, 548), (676, 520)], 1.5)
# legs below the jacket hem, split by the inner leg edges
yy, xx = np.mgrid[0:H, 0:W]
gap_l = 570 + (yy - 720) * 0.09
gap_r = 575 + (yy - 720) * 0.24
LEGS = (yy >= 640).astype(np.float32)
# below the crotch the two legs are separate blobs: label them by connected component
from collections import deque
lab = np.zeros((H, W), np.int8)
legzone = ALPHA & (yy >= 770)
for seed, lv in (((520, 1000), 1), ((700, 1000), 2)):
    q = deque([seed[::-1]]); lab[seed[1], seed[0]] = lv
    while q:
        y, x = q.popleft()
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            ny, nx = y + dy, x + dx
            if 0 <= ny < H and 0 <= nx < W and legzone[ny, nx] and lab[ny, nx] == 0:
                lab[ny, nx] = lv; q.append((ny, nx))
upper = (yy < 770)
LEG_L = LEGS * np.where(upper, (xx < np.maximum(gap_l, 560)) & (xx < 640), lab == 1)
LEG_R = LEGS * np.where(upper, (xx >= np.minimum(gap_r, 585)) & (xx > 540), lab == 2)
# the jacket hem overlaps the tops of the legs: legs get only the denim there
NOT_JACKET = ~((A[..., :3].mean(-1) < 75) & (yy < 760))
LEG_L, LEG_R = LEG_L * NOT_JACKET, LEG_R * NOT_JACKET
THIGH_L, SHIN_L = LEG_L * (yy < 915), LEG_L * (yy >= 895) * (yy < 1155)
THIGH_R, SHIN_R = LEG_R * (yy < 915), LEG_R * (yy >= 895) * (yy < 1155)
BOOT_L, BOOT_R = LEG_L * (yy >= 1135), LEG_R * (yy >= 1135)
TORSO = ALPHA.astype(np.float32) * (yy >= 280) * (yy < 712 + 8) * (1 - np.clip(HEAD * (yy < 345), 0, 1))
# hips piece: jeans between the hem and the thigh cut, keeps the waist when legs bend
HIPS = ALPHA.astype(np.float32) * (yy >= 560) * (yy < 760) * (xx > 480) * (xx < 690)

# ---------------------------------------------------------------- torso with sleeves lifted out
from_arms = (ARM_L_UP + ARM_L_LO + ARM_R_UP + ARM_R_LO) > 0.5
jacket_px = (A[..., :3].mean(-1) < 70) & ALPHA
# the hole is the part of the sleeves that lies over the jacket body (inside the torso silhouette)
body_hull = poly_mask([(440, 330), (668, 330), (700, 420), (712, 560), (735, 700), (420, 705), (432, 560), (430, 420)])
hole = from_arms & (body_hull > 0.5)

parts = {}
if __name__ == '__main__':
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    torso_img = fill_from_neighbours(A, hole, jacket_px & (body_hull > 0.5))
    # her right hand rests in the jeans pocket: cover it with denim so it can't stay behind when the arm lifts
    hand_hole = poly_mask([(618, 582), (664, 576), (672, 640), (626, 646)]) > 0.5
    denim = (A[..., 2] > A[..., 0] + 15) & ALPHA
    torso_img = fill_from_neighbours(torso_img, hand_hole, denim & ~hand_hole, sigma=3.0)
    # denim continues up behind the jacket hem, so bent legs have no gap at the top
    for nm, legm in (('l', LEG_L), ('r', LEG_R)):
        pass
    torso_mask = np.clip(TORSO * (1 - (from_arms & ~(body_hull > 0.5))) + hole * 1.0, 0, 1)
    parts['torso'] = save_part('torso', torso_mask * (yy >= 300), torso_img)
    parts['head'] = save_part('head', HEAD)
    for n, m in (('arm_l_up', ARM_L_UP), ('arm_l_lo', ARM_L_LO), ('arm_r_up', ARM_R_UP), ('arm_r_lo', ARM_R_LO),
                 ('thigh_l', THIGH_L), ('shin_l', SHIN_L), ('boot_l', BOOT_L), ('thigh_r', THIGH_R), ('shin_r', SHIN_R), ('boot_r', BOOT_R),
                 ('hips', HIPS)):
        parts[n] = save_part(n, m)
    json.dump({'source': 'assets/quptan_cutout.png', 'origins': parts, 'joints': J}, open(os.path.join(OUT, 'rig.json'), 'w'), indent=1)
    print('parts:', {k: v for k, v in parts.items()})
