"""Voice: microphone recording with silence detection, speech-to-text engines, text-to-speech, wake words."""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import threading
import time
import wave
from pathlib import Path

import numpy as np
from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtMultimedia import QAudioFormat, QAudioSource, QMediaDevices
from PySide6.QtTextToSpeech import QTextToSpeech

HERE = Path(__file__).resolve().parent
ARABIC = re.compile(r'[؀-ۿ]')


# ------------------------------------------------------------------ recording
class Recorder(QObject):
    level = Signal(float)          # 0..1 for the listening animation
    finished = Signal(str)         # path to WAV
    nothing = Signal(str)          # reason: no speech / mic error

    def __init__(self, parent=None):
        super().__init__(parent)
        self.src = None
        self.io = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._poll)
        self.active = False

    def start(self, max_seconds=20, silence_end=1.3, wait_for_speech=7.0):
        if self.active:
            return
        dev = QMediaDevices.defaultAudioInput()
        if dev.isNull():
            self.nothing.emit('No microphone found.')
            return
        fmt = QAudioFormat()
        fmt.setSampleRate(16000)
        fmt.setChannelCount(1)
        fmt.setSampleFormat(QAudioFormat.Int16)
        if not dev.isFormatSupported(fmt):
            fmt = dev.preferredFormat()
        self.fmt = fmt
        self.src = QAudioSource(dev, fmt, self)
        self.io = self.src.start()
        if self.io is None:
            self.nothing.emit('Could not open the microphone.')
            return
        self.frames = []
        self.t0 = time.monotonic()
        self.last_voice = None
        self.heard = False
        self.max_s, self.sil_s, self.wait_s = max_seconds, silence_end, wait_for_speech
        self.noise = None
        self.active = True
        self.timer.start(40)

    def _to_mono_int16(self, raw: bytes) -> np.ndarray:
        sf = self.fmt.sampleFormat()
        if sf == QAudioFormat.Int16:
            a = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768
        elif sf == QAudioFormat.Float:
            a = np.frombuffer(raw, dtype=np.float32)
        elif sf == QAudioFormat.Int32:
            a = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2 ** 31
        else:
            a = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128) / 128
        ch = max(1, self.fmt.channelCount())
        if ch > 1:
            a = a[: len(a) - len(a) % ch].reshape(-1, ch).mean(axis=1)
        return a

    def _poll(self):
        if not self.active:
            return
        raw = bytes(self.io.readAll().data()) if self.io else b''
        now = time.monotonic()
        if raw:
            a = self._to_mono_int16(raw)
            self.frames.append(a)
            rms = float(np.sqrt(np.mean(a * a))) if len(a) else 0.0
            if self.noise is None:
                self.noise = rms
            self.noise = min(self.noise * 1.002 + 1e-5, rms) if rms < (self.noise or 0) * 3 else self.noise
            thresh = max(0.012, (self.noise or 0) * 3.2)
            self.level.emit(min(1.0, rms / 0.12))
            if rms > thresh:
                self.heard = True
                self.last_voice = now
        if not self.heard and now - self.t0 > self.wait_s:
            self.stop(discard=True)
            self.nothing.emit("I didn't hear anything.")
        elif self.heard and self.last_voice and now - self.last_voice > self.sil_s:
            self.stop()
        elif now - self.t0 > self.max_s:
            self.stop()

    def stop(self, discard=False):
        if not self.active:
            return
        self.active = False
        self.timer.stop()
        if self.src:
            self.src.stop()
        self.level.emit(0.0)
        if discard or not self.frames:
            return
        audio = np.concatenate(self.frames)
        pcm = (np.clip(audio, -1, 1) * 32767).astype(np.int16)
        path = os.path.join(tempfile.gettempdir(), f'quptan_rec_{int(time.time() * 1000)}.wav')
        with wave.open(path, 'wb') as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(self.fmt.sampleRate())
            w.writeframes(pcm.tobytes())
        self.finished.emit(path)


# ------------------------------------------------------------------ Windows speech helper (wake words + offline dictation)
class WindowsSpeech(QObject):
    """Talks to listener.ps1 over stdin/stdout. (Python pipes: QProcess pipes don't reach .NET's Console.In.)"""
    wake = Signal(str)
    text = Signal(str, float)
    error = Signal(str)

    def __init__(self, culture='en-US', parent=None):
        super().__init__(parent)
        self.culture = culture
        self.proc: subprocess.Popen | None = None
        self.wake_on = False
        self._wlock = threading.Lock()

    def start(self):
        if self.proc and self.proc.poll() is None:
            return
        self.proc = subprocess.Popen(
            ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(HERE / 'listener.ps1'), '-Culture', self.culture],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=0x08000000)
        threading.Thread(target=self._reader, args=(self.proc,), daemon=True).start()

    def send(self, cmd: str):
        self.start()
        try:
            with self._wlock:
                self.proc.stdin.write((cmd + '\n').encode('utf-8'))
                self.proc.stdin.flush()
        except OSError as e:
            self.error.emit(f'Speech helper stopped: {e}')
            self.proc = None

    def _reader(self, proc):
        for raw in proc.stdout:
            try:
                msg = json.loads(raw.decode('utf-8', 'ignore').strip().lstrip(chr(0xFEFF)))
            except json.JSONDecodeError:
                continue
            t = msg.get('type')
            if t == 'wake':
                self.wake.emit(msg['text'].lower())
            elif t == 'text':
                self.text.emit(msg['text'], float(msg.get('conf', 0)))
            elif t == 'error':
                self.error.emit(msg['text'])

    def set_wake(self, on: bool):
        self.wake_on = on
        if on or (self.proc and self.proc.poll() is None):
            self.send('WAKE ON' if on else 'WAKE OFF')

    def transcribe(self, path: str):
        self.send(f'FILE {path}')

    def shutdown(self):
        if self.proc and self.proc.poll() is None:
            try:
                self.send('QUIT')
                self.proc.wait(1.5)
            except Exception:
                self.proc.kill()


# ------------------------------------------------------------------ speech-to-text front
class Transcriber(QObject):
    done = Signal(str)
    failed = Signal(str)

    def __init__(self, settings, key_getter, win: WindowsSpeech, parent=None):
        super().__init__(parent)
        self.settings, self.key_getter, self.win = settings, key_getter, win
        self._waiting = False
        win.text.connect(self._win_text)

    def engine(self) -> str:
        e = self.settings.get('voice.stt_engine', 'auto')
        if e == 'auto':
            if self._local_available():
                return 'local'
            if self.key_getter('openai') and self.settings.get('ai.provider') == 'openai' and not self.settings.get('ai.base_url'):
                return 'openai'
            return 'windows'
        return e

    @staticmethod
    def _local_available() -> bool:
        try:
            import importlib.util
            return importlib.util.find_spec('faster_whisper') is not None
        except Exception:
            return False

    def transcribe(self, path: str):
        eng = self.engine()
        if eng == 'windows':
            self._waiting = True
            self.win.transcribe(path)
            return
        threading.Thread(target=self._thread, args=(eng, path), daemon=True).start()

    def _win_text(self, text, conf):
        if not self._waiting:
            return
        self._waiting = False
        if text.strip():
            self.done.emit(text.strip())
        else:
            self.failed.emit("Sorry, I couldn't make that out.")

    _local_model = None

    def _thread(self, eng, path):
        try:
            if eng == 'openai':
                import openai
                client = openai.OpenAI(api_key=self.key_getter('openai'))
                with open(path, 'rb') as f:
                    r = client.audio.transcriptions.create(model=self.settings.get('voice.openai_stt_model', 'whisper-1'), file=f)
                text = r.text
            else:
                from faster_whisper import WhisperModel
                if Transcriber._local_model is None:
                    Transcriber._local_model = WhisperModel(self.settings.get('voice.local_model', 'base'), device='cpu', compute_type='int8')
                segs, _info = Transcriber._local_model.transcribe(path, beam_size=1, vad_filter=True)
                text = ' '.join(s.text.strip() for s in segs)
            text = (text or '').strip()
            if text:
                self.done.emit(text)
            else:
                self.failed.emit("Sorry, I couldn't make that out.")
        except Exception as e:
            self.failed.emit(f'Speech recognition failed: {e}')
        finally:
            try:
                os.remove(path)
            except OSError:
                pass


# ------------------------------------------------------------------ text-to-speech
def speakable(text: str) -> str:
    t = re.sub(r'```.*?```', ' (code shown in the chat) ', text, flags=re.S)
    t = re.sub(r'https?://\S+', 'the link', t)
    t = re.sub(r'[*_`#>|]+', '', t)
    t = re.sub(r'^\s*[-•]\s+', '', t, flags=re.M)
    t = re.sub(r'[\U0001F300-\U0001FAFF☀-➿]', '', t)
    return re.sub(r'\s+', ' ', t).strip()


class Speaker(QObject):
    started = Signal()
    stopped = Signal()

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        engines = QTextToSpeech.availableEngines()
        self.tts = QTextToSpeech('winrt' if 'winrt' in engines else (engines[0] if engines else ''), self)
        self.tts.stateChanged.connect(self._state)
        self.speaking = False
        self.apply_settings()

    def voices(self) -> list[str]:
        return [v.name() for v in self.tts.availableVoices()]

    def _pick_voice(self, arabic: bool):
        vs = self.tts.availableVoices()
        if arabic:
            ar = [v for v in vs if v.locale().name().startswith('ar')]
            return ar[0] if ar else None
        want = self.settings.get('voice.voice_name', '')
        for v in vs:
            if want and v.name() == want:
                return v
        fem = [v for v in vs if v.gender() == v.Gender.Female and v.locale().name().startswith('en')]
        return fem[0] if fem else (vs[0] if vs else None)

    def apply_settings(self):
        self.tts.setRate(float(self.settings.get('voice.rate', 0.0)))
        self.tts.setVolume(float(self.settings.get('voice.volume', 0.9)))

    def can_speak(self, text: str) -> bool:
        return self._pick_voice(bool(ARABIC.search(text))) is not None

    def say(self, text: str) -> bool:
        t = speakable(text)
        if not t:
            return False
        v = self._pick_voice(bool(ARABIC.search(t)))
        if v is None:
            return False
        self.apply_settings()
        self.tts.setVoice(v)
        self.tts.say(t)
        return True

    def stop(self):
        if self.speaking:
            self.tts.stop()

    def _state(self, st):
        sp = st == QTextToSpeech.State.Speaking
        if sp and not self.speaking:
            self.speaking = True
            self.started.emit()
        elif not sp and self.speaking:
            self.speaking = False
            self.stopped.emit()
