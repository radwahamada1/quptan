"""Watches what's playing (Windows media sessions: Spotify app/web, browsers...) and listens to the
speaker output locally to track the beat. Nothing is recorded or sent anywhere: audio frames are
analysed in memory and dropped.

Each input runs on its own thread (COM/WinRT and the loopback driver stay off Qt's main thread).
"""
from __future__ import annotations

import asyncio
import threading
import time

import numpy as np
from PySide6.QtCore import QObject, Signal

from .analyzer import BeatAnalyzer

PLAYING = 4  # GlobalSystemMediaTransportControlsSessionPlaybackStatus.PLAYING


class MusicWatcher(QObject):
    trackChanged = Signal(dict)      # {'artist','title','album','app','is_spotify','duration'}
    playingChanged = Signal(bool)

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.analyzer = BeatAnalyzer(48000)
        self.track: dict | None = None
        self.playing = False
        self.position = 0.0          # seconds into the track, when the app reports it
        self.duration = 0.0
        self.mute_until = 0.0        # ignore speaker audio while Quptan herself is talking
        self.audio_ok = None         # None = not tried, True/False after first attempt
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []

    # ------------------------------------------------------------------ lifecycle
    def start(self):
        if self._threads:
            return
        self._stop.clear()
        for fn in (self._media_loop, self._audio_loop):
            t = threading.Thread(target=fn, daemon=True)
            t.start()
            self._threads.append(t)

    def stop(self):
        self._stop.set()
        self._threads = []

    # ------------------------------------------------------------------ now playing
    def _pick_session(self, sessions):
        spotify_only = self.settings.get('music.spotify_only', True)
        best = None
        for s in sessions:
            app = (s.source_app_user_model_id or '')
            is_sp = 'spotify' in app.lower()
            if spotify_only and not is_sp:
                continue
            playing = int(s.get_playback_info().playback_status) == PLAYING
            rank = (playing, is_sp)
            if best is None or rank > best[0]:
                best = (rank, s)
        return best[1] if best else None

    def _media_loop(self):
        try:
            from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Manager
        except Exception as e:
            print('Music: media sessions unavailable:', e)
            return

        async def run():
            mgr = await Manager.request_async()
            last_key = None
            while not self._stop.is_set():
                try:
                    s = self._pick_session(mgr.get_sessions())
                    if s is None:
                        self._set_playing(False)
                    else:
                        props = await s.try_get_media_properties_async()
                        info = s.get_playback_info()
                        tl = s.get_timeline_properties()
                        playing = int(info.playback_status) == PLAYING
                        artist, title = (props.artist or '').strip(), (props.title or '').strip()
                        app = s.source_app_user_model_id or ''
                        key = (artist.lower(), title.lower(), app)
                        try:
                            self.position = tl.position.total_seconds() if hasattr(tl.position, 'total_seconds') else tl.position.duration / 1e7
                            self.duration = tl.end_time.total_seconds() if hasattr(tl.end_time, 'total_seconds') else tl.end_time.duration / 1e7
                        except Exception:
                            pass
                        if title and key != last_key:
                            last_key = key
                            self.track = {'artist': artist, 'title': title, 'album': (props.album_title or '').strip(),
                                          'app': app, 'is_spotify': 'spotify' in app.lower(), 'duration': self.duration}
                            self.analyzer.reset()
                            self.trackChanged.emit(dict(self.track))
                        self._set_playing(playing and bool(title))
                except Exception as e:
                    print('Music: media poll failed:', e)
                await asyncio.sleep(1.0)

        try:
            asyncio.run(run())
        except Exception as e:
            print('Music: media loop stopped:', e)

    def _set_playing(self, on: bool):
        if on != self.playing:
            self.playing = on
            self.playingChanged.emit(on)

    # ------------------------------------------------------------------ speaker audio
    def _audio_loop(self):
        try:
            import soundcard as sc
        except Exception as e:
            print('Music: audio analysis unavailable:', e)
            self.audio_ok = False
            return
        while not self._stop.is_set():
            if not (self.playing and self.settings.get('music.analyze_audio', True)):
                time.sleep(0.5)
                continue
            try:
                spk = sc.default_speaker()
                mic = sc.get_microphone(id=str(spk.name), include_loopback=True)
                opened_for = spk.name
                with mic.recorder(samplerate=48000, channels=2, blocksize=1024) as rec:
                    self.audio_ok = True
                    checked = time.monotonic()
                    while not self._stop.is_set() and self.playing and self.settings.get('music.analyze_audio', True):
                        data = rec.record(numframes=1024)
                        now = time.monotonic()
                        if now < self.mute_until:
                            continue
                        mono = data.mean(axis=1).astype(np.float32) if data.ndim == 2 else data.astype(np.float32)
                        self.analyzer.feed(mono, now)
                        if now - checked > 5:  # follow the default output device if it changes
                            checked = now
                            if sc.default_speaker().name != opened_for:
                                break
            except Exception as e:
                self.audio_ok = False
                print('Music: speaker capture failed:', e)
                time.sleep(3)

    # ------------------------------------------------------------------ for the UI
    def describe(self) -> str:
        if not self.track:
            return 'Nothing is playing.'
        t = self.track
        state = 'playing' if self.playing else 'paused'
        return f"{t['title']} by {t['artist'] or 'unknown artist'} ({state} in {'Spotify' if t['is_spotify'] else t['app']})"
