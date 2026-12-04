"""Remove the off-white background and ground shadow from the source art."""
import numpy as np
from PIL import Image, ImageFilter
from collections import deque
import sys
src = Image.open('assets/quptan_source.png').convert('RGB')
a = np.asarray(src).astype(np.int32)
H, W, _ = a.shape
bg = np.array([254, 248, 243])
dist = np.sqrt(((a - bg) ** 2).sum(-1))
r, g, b = a[..., 0], a[..., 1], a[..., 2]
mx, mn = a.max(-1), a.min(-1)
light = mx > 165
lowsat = (mx - mn) < 40
passable = (dist < 34) | (light & lowsat & (np.arange(H)[:, None] > 1150))  # shadow only near the floor
seen = np.zeros((H, W), bool)
q = deque()
for x in range(W):
    for y in (0, H - 1):
        if passable[y, x]: seen[y, x] = True; q.append((y, x))
for y in range(H):
    for x in (0, W - 1):
        if passable[y, x] and not seen[y, x]: seen[y, x] = True; q.append((y, x))
while q:
    y, x = q.popleft()
    for dy, dx in ((1,0),(-1,0),(0,1),(0,-1)):
        ny, nx = y+dy, x+dx
        if 0 <= ny < H and 0 <= nx < W and not seen[ny, nx] and passable[ny, nx]:
            seen[ny, nx] = True; q.append((ny, nx))
alpha = np.where(seen, 0, 255).astype(np.uint8)
# soften: edge pixels next to background get partial alpha from colour distance
am = Image.fromarray(alpha)
inner = np.asarray(am.filter(ImageFilter.MinFilter(3)))
edge = (alpha == 255) & (inner == 0)
soft = np.clip((dist - 8) / 60.0, 0, 1) * 255
alpha = np.where(edge, np.minimum(alpha, soft.astype(np.uint8)), alpha)
# un-premultiply the light fringe on edge pixels
af = alpha[..., None] / 255.0
col = a.astype(float)
fix = edge[..., None] & (af > 0.05)
col = np.where(fix, np.clip((col - bg * (1 - af)) / np.maximum(af, 0.05), 0, 255), col)
rgba = np.dstack([col.astype(np.uint8), alpha])
img = Image.fromarray(rgba, 'RGBA')
bbox = img.getbbox()
print('bbox', bbox)
img.save('assets/quptan_cutout.png')
