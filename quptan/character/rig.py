"""Loads a character pack (base image + face patches + manifest) and composes frames.

A character pack is a folder with manifest.json. Adding expressions/outfits means adding
patches and states to the manifest; nothing in the AI or UI code changes.
"""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QImage, QPainter, QPixmap


class Rig:
    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self.manifest = json.loads((self.folder / 'manifest.json').read_text(encoding='utf-8'))
        self.base = QImage(str(self.folder / self.manifest['base']))
        if self.base.isNull():
            raise FileNotFoundError(f'Character base image missing in {self.folder}')
        self.size = (self.base.width(), self.base.height())
        self.parts: dict[str, dict[str, tuple[QImage, QPoint] | None]] = {}
        for group, variants in self.manifest['parts'].items():
            self.parts[group] = {}
            for name, spec in variants.items():
                if not spec:
                    self.parts[group][name] = None
                    continue
                img = QImage(str(self.folder / spec['file']))
                self.parts[group][name] = (img, QPoint(*spec['offset']))
        self.states: dict = self.manifest.get('states', {})
        self.talk_cycle: list[str] = self.manifest.get('talk_cycle', ['default'])
        self.anchor = tuple(self.manifest.get('anchor', [self.size[0] // 2, self.size[1]]))
        self.head = tuple(self.manifest.get('head', [self.size[0] // 2, self.size[1] // 8]))
        self._cache: dict[tuple, QPixmap] = {}

    def has(self, group: str, variant: str) -> bool:
        return variant in self.parts.get(group, {})

    def frame(self, face: dict, height: int, dpr: float = 1.0) -> QPixmap:
        """Return the character with the given face variants, scaled to `height` logical px."""
        key = (face.get('eyes', 'default'), face.get('brows', 'default'), face.get('mouth', 'default'), height, dpr)
        pm = self._cache.get(key)
        if pm is not None:
            return pm
        img = self.base.copy()
        p = QPainter(img)
        for group in ('brows', 'eyes', 'mouth'):
            variant = face.get(group, 'default')
            part = self.parts.get(group, {}).get(variant)
            if part:
                p.drawImage(part[1], part[0])
        p.end()
        h = max(40, int(height * dpr))
        scaled = img.scaledToHeight(h, Qt.SmoothTransformation)
        pm = QPixmap.fromImage(scaled)
        pm.setDevicePixelRatio(dpr)
        if len(self._cache) > 160:
            self._cache.clear()
        self._cache[key] = pm
        return pm

    def clear_cache(self):
        self._cache.clear()
