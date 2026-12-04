"""Glue between what's playing, the mood classifier, the reactor and the rest of the app."""
from __future__ import annotations

import random
import threading
import time

from PySide6.QtCore import QObject, QTimer, Signal

from .mood import MOODS, classify, song_key
from .reactor import SUBTLE_CONF, MusicReactor
from .watcher import MusicWatcher


class MusicController(QObject):
    comment = Signal(str)            # a short line Quptan may say about the song
    _classified = Signal(str, dict)  # (song key, mood info) from the worker thread

    def __init__(self, settings, store, rig, key_getter, parent=None):
        super().__init__(parent)
        self.settings, self.store, self.key_getter = settings, store, key_getter
        self.watcher = MusicWatcher(settings, self)
        self.reactor = MusicReactor(rig)
        self.reactor.analyzer = self.watcher.analyzer
        self.info: dict | None = None
        self._last_comment = 0.0
        self._pending_key = None
        self.watcher.trackChanged.connect(self._on_track)
        self.watcher.playingChanged.connect(self._on_playing)
        self._classified.connect(self._on_classified)
        self.apply_settings()

    # ------------------------------------------------------------------ lifecycle
    def apply_settings(self):
        s = self.settings
        self.reactor.enabled = bool(s.get('music.enabled', True))
        self.reactor.effects_level = s.get('music.effects', 'full')
        if self.reactor.enabled:
            self.watcher.start()

    def stop(self):
        self.watcher.stop()

    @property
    def playing(self) -> bool:
        return self.watcher.playing and self.reactor.enabled

    # ------------------------------------------------------------------ events
    def _on_track(self, track: dict):
        self.info = None
        self.reactor.set_song(None)
        self._classify(track)

    def _on_playing(self, on: bool):
        self.reactor.playing = on
        if on and self.watcher.track and self.info is None and self._pending_key is None:
            self._classify(self.watcher.track)

    def _classify(self, track: dict):
        key = song_key(track)
        self._pending_key = key

        def run():
            info = classify(self.settings, self.store, track, self.key_getter)
            self._classified.emit(key, info)
        threading.Thread(target=run, daemon=True).start()

    def _on_classified(self, key: str, info: dict):
        self._pending_key = None
        cur = self.watcher.track
        if not cur or song_key(cur) != key:
            return  # the song changed while we were asking
        self.info = info
        print(f"[music] {key}: mood={info.get('mood')} conf={info.get('confidence')} sec={info.get('secondary_mood')} src={info.get('source')}", flush=True)
        self.reactor.set_song(info)
        if info.get('source') == 'error':  # e.g. a free-tier limit: try again a bit later
            QTimer.singleShot(25000, lambda: self.watcher.track and song_key(self.watcher.track) == key and self.info
                              and self.info.get('source') == 'error' and self._classify(self.watcher.track))
            return
        self._maybe_comment(info)

    def _maybe_comment(self, info: dict):
        mode = self.settings.get('music.comments', 'text')
        if mode == 'off' or self.reactor.quiet or not self.reactor.enabled or not info.get('comment'):
            return
        if info.get('confidence', 0) < SUBTLE_CONF or not info.get('is_music', True):
            return
        now = time.monotonic()
        gap = float(self.settings.get('music.comment_gap_minutes', 4)) * 60
        if now - self._last_comment < gap or random.random() > 0.55:
            return
        self._last_comment = now
        QTimer.singleShot(4000, lambda: self.watcher.playing and self.comment.emit(info['comment']))

    # ------------------------------------------------------------------ commands (music tool, quick phrases)
    def action(self, action: str, mood: str | None = None) -> str:
        r = self.reactor
        if action == 'status':
            return self.describe(detailed=True)
        if action == 'react_on':
            self.settings.set('music.enabled', True)
            self.settings.save()
            r.quiet = False
            self.apply_settings()
            return 'Music reactions are on.'
        if action == 'react_off':
            self.settings.set('music.enabled', False)
            self.settings.save()
            self.apply_settings()
            return 'Music reactions are off. Say "react to the music" to turn them back on.'
        if action == 'quiet':
            r.quiet = True
            return 'Listening quietly: gentle reactions, no comments.'
        if action == 'lively':
            r.quiet = False
            return 'Back to full reactions.'
        if action == 'dance':
            r.set_override('party')
            return 'Dancing to this one!'
        if action == 'set_mood':
            if mood not in MOODS:
                return f'Unknown mood. Pick one of: {", ".join(MOODS)}.'
            r.set_override(mood)
            return f'Switched to a {mood} reaction for this song.'
        if action == 'reset':
            r.set_override(None)
            return 'Back to reacting to the song itself.'
        return 'Unknown music action.'

    def describe(self, detailed=False) -> str:
        w = self.watcher
        if not w.track:
            return 'Nothing is playing right now.'
        line = w.describe()
        mood = self.reactor.mood()
        if self.info:
            i = self.info
            if not i.get('is_music', True):
                line += '. It is not music, so you are just listening.'
            else:
                line += f". Your music mood: {mood}"
                if self.reactor.override:
                    line += ' (the user asked for this)'
                elif i.get('confidence', 0) < SUBTLE_CONF:
                    line += f" (you don't know this song well; best guess {i.get('mood')} at {i.get('confidence', 0):.0%})"
                if detailed or i.get('reason'):
                    line += f". Why: {i.get('reason', '')}"
        elif self._pending_key:
            line += '. You are still figuring out its mood.'
        a = w.analyzer
        if detailed and a.locked:
            line += f' Tempo about {a.bpm:.0f} BPM.'
        if not self.reactor.enabled:
            line += ' Music reactions are turned off.'
        elif self.reactor.quiet:
            line += ' You are listening quietly.'
        return line
