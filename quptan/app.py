"""Quptan desktop companion: wires the character, chat, voice, brain and proactive behaviour together."""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os
import re
import sys
import threading
import time
import winreg
from datetime import datetime

from PySide6.QtCore import (QAbstractNativeEventFilter, QBuffer, QIODevice, QObject, QPoint, QPropertyAnimation, QRect, Qt,
                            QTimer, Signal)
from PySide6.QtGui import QAction, QCursor, QGuiApplication, QIcon, QPixmap
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import config
from .brain.agent import Agent, strip_emotion
from .character.rig import Rig
from .stage.character_gpu import GpuStageCharacter
from .config import Settings, api_key_for
from .music.controller import MusicController
from .proactive import Scheduler
from .storage import Store
from .tools import winapi
from .ui.panels import ChatPanel, ConfirmCard, SpeechBubble
from .ui.settings_dialog import SettingsDialog
from .ui.style import QSS
from .voice.voice import Recorder, Speaker, Transcriber, WindowsSpeech

INSTANCE_KEY = 'QuptanDesktopCompanion'
WM_HOTKEY = 0x0312
MOD = {'alt': 0x1, 'ctrl': 0x2, 'shift': 0x4, 'win': 0x8}


# ------------------------------------------------------------------ global hotkeys
class HotkeyFilter(QAbstractNativeEventFilter):
    def __init__(self, callbacks: dict[int, callable]):
        super().__init__()
        self.callbacks = callbacks

    def nativeEventFilter(self, eventType, message):
        if eventType == b'windows_generic_MSG' or eventType == 'windows_generic_MSG':
            msg = wt.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY and msg.wParam in self.callbacks:
                QTimer.singleShot(0, self.callbacks[msg.wParam])
                return True, 0
        return False, 0


def parse_hotkey(text: str) -> tuple[int, int] | None:
    parts = [p.strip().lower() for p in text.split('+') if p.strip()]
    mods, vk = 0x4000, None  # MOD_NOREPEAT
    for p in parts:
        if p in MOD:
            mods |= MOD[p]
        elif p == 'space':
            vk = 0x20
        elif len(p) == 1:
            vk = ord(p.upper())
        elif p.startswith('f') and p[1:].isdigit():
            vk = 0x6F + int(p[1:])
    return (mods, vk) if vk else None


# ------------------------------------------------------------------ thread bridges
class Bridge(QObject):
    """Lets tools running on the AI thread act on the GUI thread and wait for the result."""
    _call = Signal(object)
    dataChanged = Signal()

    def __init__(self, app):
        super().__init__()
        self.app = app
        self._call.connect(self._run, Qt.QueuedConnection)

    def _run(self, job):
        fn, box, ev = job
        try:
            box.append(fn())
        except Exception as e:
            box.append(e)
        ev.set()

    def invoke(self, fn, timeout=20):
        if threading.current_thread() is threading.main_thread():
            return fn()
        box, ev = [], threading.Event()
        self._call.emit((fn, box, ev))
        if not ev.wait(timeout):
            raise TimeoutError('The interface did not respond.')
        if isinstance(box[0], Exception):
            raise box[0]
        return box[0]

    # API used by tools
    def data_changed(self):
        self.dataChanged.emit()

    def capture_screen(self):
        return self.invoke(self.app.capture_screen)

    def character_action(self, action, where='cursor'):
        return self.invoke(lambda: self.app.character_action(action, where))

    def act(self, scene, seconds=20):
        ok = self.invoke(lambda: self.app.char.play_scene(scene, max(5, min(120, int(seconds or 20)))))
        return f'Acting out "{scene}".' if ok else f'No scene called {scene}.'

    def music_action(self, action, mood=None):
        return self.invoke(lambda: self.app.music.action(action, mood))


class AgentEvents(QObject):
    """Agent → GUI. Methods are called on the AI thread; signals deliver to the GUI thread."""
    sThinking = Signal()
    sNarrate = Signal(str, str)
    sToolStart = Signal(str, str, dict)
    sToolEnd = Signal(str, bool, str)
    sReply = Signal(str, str)
    sError = Signal(str)
    sConfirm = Signal(str)

    def __init__(self):
        super().__init__()
        self._answer = None
        self._ev = threading.Event()

    def thinking(self): self.sThinking.emit()
    def narrate(self, t, e): self.sNarrate.emit(t, e or '')
    def tool_started(self, n, label, args): self.sToolStart.emit(n, label, dict(args))
    def tool_finished(self, n, ok, text): self.sToolEnd.emit(n, ok, text)
    def reply(self, t, e): self.sReply.emit(t, e or 'happy')
    def error(self, t): self.sError.emit(t)

    def confirm(self, question) -> bool:
        self._ev.clear()
        self._answer = False
        self.sConfirm.emit(question)
        self._ev.wait(300)
        return bool(self._answer)

    def answer(self, ok: bool):
        self._answer = ok
        self._ev.set()


# ------------------------------------------------------------------ the app
class QuptanApp(QObject):
    def __init__(self, qapp: QApplication):
        super().__init__()
        self.qapp = qapp
        self.settings = Settings()
        self.store = Store(config.DB_FILE)
        self.rig = Rig(config.CHARACTER_DIR)

        # character
        self.char = GpuStageCharacter(int(self.settings.get('character.height', 380)), int(self.settings.get('character.fps', 60)))
        self.char.clicked.connect(self.on_char_clicked)
        self.char.doubleClicked.connect(self.toggle_chat)
        self.char.menuRequested.connect(self.show_menu)
        self.char.moved.connect(self._follow)
        self.char.resized.connect(self._on_resized)

        # panels
        self.chat = ChatPanel()
        self.chat.submitted.connect(self.on_user_text)
        self.chat.micToggled.connect(self.on_mic_toggled)
        self.chat.settingsRequested.connect(self.open_settings)
        self.chat.taskToggled.connect(self.on_task_toggled)
        self.chat.stopRequested.connect(self.stop_everything)
        self.chat.tasks_btn.toggled.connect(lambda on: on and self.refresh_tasks())
        self.bubble = SpeechBubble()
        self.bubble.action.connect(self.on_bubble_action)
        self.confirm_card = ConfirmCard()

        # brain
        self.bridge = Bridge(self)
        self.bridge.dataChanged.connect(self.refresh_tasks)
        self.events = AgentEvents()
        self.events.sThinking.connect(self.on_thinking)
        self.events.sNarrate.connect(self.on_narrate)
        self.events.sToolStart.connect(self.on_tool_start)
        self.events.sToolEnd.connect(self.on_tool_end)
        self.events.sReply.connect(self.on_reply)
        self.events.sError.connect(self.on_error)
        self.events.sConfirm.connect(self.on_confirm)
        self.confirm_card.answered.connect(self.events.answer)
        self.agent = Agent(self.settings, self.store, self.bridge, self.events, api_key_for)

        # voice
        self.speaker = Speaker(self.settings, self)
        self.speaker.started.connect(self._speech_started)
        self.speaker.stopped.connect(self._speech_stopped)
        self.recorder = Recorder(self)
        self.recorder.finished.connect(self.on_recorded)
        self.recorder.nothing.connect(self.on_record_nothing)
        self.winspeech = WindowsSpeech(self.settings.get('voice.stt_language', 'en-US'), self)
        self.winspeech.wake.connect(self.on_wake)
        self.transcriber = Transcriber(self.settings, api_key_for, self.winspeech, self)
        self.transcriber.done.connect(self.on_transcribed)
        self.transcriber.failed.connect(self.on_transcribe_failed)
        self.last_input_voice = False
        self._talk_stop = QTimer(self)
        self._talk_stop.setSingleShot(True)
        self._talk_stop.timeout.connect(lambda: self.char.anim.set_talking(False))

        # proactive
        self.scheduler = Scheduler(self.settings, self.store, self)
        self.scheduler.notify.connect(self.on_notify)
        self.scheduler.idleChanged.connect(self.on_idle_changed)
        self._bubble_ctx: dict = {}

        # track the user's own active window (for "this", "the document I'm working on")
        self.own_pid = os.getpid()
        self.win_timer = QTimer(self)
        self.win_timer.timeout.connect(self._track_window)
        self.win_timer.start(1000)

        # music: Quptan feels whatever is playing (Spotify by default)
        self.music = MusicController(self.settings, self.store, self.rig, api_key_for, self)
        self.char.director.music = self.music          # her scenes follow the song's mood
        self.char.ctx.analyzer = self.music.watcher.analyzer  # and its beat
        self.music.comment.connect(self.on_music_comment)
        self.agent.ctx.extra['music'] = self.music

        self._build_tray()
        self._register_hotkeys()
        self.apply_settings(initial=True)

    # ---------------- setup ----------------
    def _build_tray(self):
        face = self.rig.frame({}, 380).copy(QRect(18, 4, 92, 92))
        self.icon = QIcon(face)
        self.qapp.setWindowIcon(self.icon)
        self.tray = QSystemTrayIcon(self.icon, self)
        self.tray.setToolTip('Quptan')
        m = QMenu()
        for text, fn in (('Show / hide Quptan', self.toggle_visible), ('Chat', self.open_chat), ('Talk', self.start_listening),
                         ('Settings', self.open_settings)):
            a = QAction(text, m)
            a.triggered.connect(fn)
            m.addAction(a)
        m.addSeparator()
        q = QAction('Quit', m)
        q.triggered.connect(self.quit)
        m.addAction(q)
        self.tray.setContextMenu(m)
        self.tray.activated.connect(lambda r: self.toggle_visible() if r == QSystemTrayIcon.Trigger else None)
        self.tray.show()

    def _register_hotkeys(self):
        self.hotkey_ids = {}
        user32 = ctypes.windll.user32
        binds = {1: (self.settings.get('hotkeys.summon', 'Ctrl+Alt+Q'), self.summon),
                 2: (self.settings.get('voice.push_to_talk_hotkey', 'Ctrl+Alt+K'), self.toggle_listening)}
        cbs = {}
        for hid, (text, fn) in binds.items():
            hk = parse_hotkey(text)
            if hk and user32.RegisterHotKey(None, hid, hk[0], hk[1]):
                cbs[hid] = fn
            else:
                print(f'Hotkey {text} is unavailable (used by another app).')
        self.hotkey_filter = HotkeyFilter(cbs)
        self.qapp.installNativeEventFilter(self.hotkey_filter)

    def apply_settings(self, initial=False):
        s = self.settings
        self.char.set_char_height(int(s.get('character.height', 380)))
        self.char.set_fps(int(s.get('character.fps', 60)))
        self.char.anim.animations_enabled = bool(s.get('character.animations', True))
        self.char.effects_enabled = bool(s.get('character.effects', True))
        self.char.fx.quality = s.get('music.effects', 'full')   # full | reduced | off
        self.speaker.apply_settings()
        self.winspeech.set_wake(bool(s.get('voice.wake_word', False))) if (s.get('voice.wake_word') or not initial) else None
        self._set_launch_on_login(bool(s.get('startup.launch_on_login', False)))
        if hasattr(self, 'music'):
            self.music.apply_settings()

    def _speech_started(self):
        self.char.anim.set_talking(True)
        self.music.watcher.mute_until = time.monotonic() + 3600  # don't dance to her own voice

    def _speech_stopped(self):
        self.char.anim.set_talking(False)
        self.music.watcher.mute_until = time.monotonic() + 0.3

    def on_music_comment(self, text: str):
        if self.agent.busy or self.recorder.active or self.confirm_card.isVisible():
            return
        if self.chat.isVisible():
            self.chat.add_reply('🎵 ' + text)
        else:
            self.bubble.show_message(text, self.char.frameGeometry(), seconds=6)
        if self.settings.get('music.comments', 'text') == 'spoken':
            self.speak(text)

    def _set_launch_on_login(self, on: bool):
        key = r'Software\Microsoft\Windows\CurrentVersion\Run'
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE) as k:
                if on:
                    pyw = os.path.join(os.path.dirname(sys.executable), 'pythonw.exe')
                    winreg.SetValueEx(k, 'Quptan', 0, winreg.REG_SZ, f'"{pyw}" "{config.PROJECT_DIR / "run_quptan.pyw"}"')
                else:
                    try:
                        winreg.DeleteValue(k, 'Quptan')
                    except FileNotFoundError:
                        pass
        except OSError as e:
            print('Could not update startup setting:', e)

    def start(self):
        # The AI SDKs take several seconds to import; warm them up in the background.
        mod = 'anthropic' if self.settings.get('ai.provider', 'anthropic') == 'anthropic' else 'openai'

        def preload():
            time.sleep(2.5)  # after the fade-in, so the animation stays smooth
            __import__(mod)
        threading.Thread(target=preload, daemon=True).start()
        sys.setswitchinterval(0.002)
        self._placed = True
        pos = self.settings.get('character.position')
        if pos:
            self.char.move_feet_to(QPoint(*pos))
        else:
            self.char.dock_default()
        if not self.settings.get('startup.start_hidden', False):
            self.fade_in()
        self.scheduler.start()
        if self.settings.get('startup.greet_on_start', True) and not self.settings.get('startup.start_hidden', False):
            QTimer.singleShot(1200, self.greet)

    def greet(self):
        name = self.settings.get('user_name') or ''
        hour = datetime.now().hour
        part = 'Good morning' if 5 <= hour < 12 else 'Good afternoon' if hour < 18 else 'Good evening'
        hi = f'{part}{", " + name if name else ""}! I\'m here.'
        if not api_key_for(self.settings.get('ai.provider', 'anthropic')) and not self.settings.get('ai.base_url'):
            self.char.anim.set_emotion('happy', hold=4)
            self.say_bubble(hi + ' To give me a brain, add your AI key in Settings.', buttons=[('Open settings', 'settings'), ('Later', 'dismiss')], speak=False)
        else:
            self.char.anim.set_emotion('happy', hold=3)
            self.say_bubble(hi + ' Double-click me or press Ctrl+Alt+Q to chat.', speak=False)

    # ---------------- character helpers ----------------
    def fade_in(self):
        self.char.setWindowOpacity(0.0)
        self.char.show()
        self.char.raise_()
        a = QPropertyAnimation(self.char, b'windowOpacity', self)
        a.setDuration(380)
        a.setStartValue(0.0)
        a.setEndValue(1.0)
        a.start()
        self._fade = a

    def fade_out(self):
        self.chat.hide()
        self.bubble.hide()
        a = QPropertyAnimation(self.char, b'windowOpacity', self)
        a.setDuration(300)
        a.setStartValue(self.char.opacity())   # (windowOpacity is the animated Qt property, not a method here)
        a.setEndValue(0.0)
        a.finished.connect(self.char.hide)
        a.start()
        self._fade = a

    def toggle_visible(self):
        if self.char.isVisible():
            self.fade_out()
        else:
            self.fade_in()
            self.char.anim.set_emotion('happy', hold=2)

    def summon(self):
        if not self.char.isVisible():
            self.fade_in()
        self.char.anim.set_emotion('happy', hold=1.5)
        self.open_chat()

    def _follow(self, *_):
        if self.chat.isVisible():
            self.chat.place_near(self.char.frameGeometry())
        if self.bubble.isVisible():
            self.bubble.place_near(self.char.frameGeometry(), 'above')
        self._save_pos_later()

    def _save_pos_later(self):
        if not hasattr(self, '_pos_timer'):
            self._pos_timer = QTimer(self)
            self._pos_timer.setSingleShot(True)
            self._pos_timer.timeout.connect(self._save_pos)
        self._pos_timer.start(800)

    def _save_pos(self):
        if not getattr(self, '_placed', False):
            return  # never placed on screen (e.g. tests): keep the saved position
        f = self.char.feet_global()
        self.settings.set('character.position', [f.x(), f.y()])
        self.settings.save()

    def _on_resized(self, h):
        self.settings.set('character.height', h)
        self._save_pos_later()
        self._follow()

    def character_action(self, action: str, where: str = 'cursor') -> str:
        if action == 'hide':
            QTimer.singleShot(1500, self.fade_out)  # let her finish the sentence first
            return 'Hiding. The user can call you back with Ctrl+Alt+Q or the tray icon.'
        if action in ('show', 'wake'):
            if not self.char.isVisible():
                self.fade_in()
            self.char.anim.set_emotion('happy', hold=2)
            return 'Visible on the desktop.'
        if action == 'move':
            scr = (QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()).availableGeometry()
            m = self.char.char_h * 0.5
            spots = {'cursor': QCursor.pos().x(), 'bottom_right': scr.right() - m, 'bottom_left': scr.left() + m,
                     'top_right': scr.right() - m, 'top_left': scr.left() + m, 'center': scr.center().x()}
            if not self.char.isVisible():
                self.fade_in()
            self.char.walk_to(max(scr.left() + m, min(scr.right() - m, spots.get(where, spots['cursor']))))
            return f'Walking to {where.replace("_", " ")}.'
        if action in ('bigger', 'smaller'):
            self.char.set_char_height(self.char.char_h + (60 if action == 'bigger' else -60))
            return f'Size is now {self.char.char_h}px.'
        if action == 'sleep':
            self.char.anim.set_emotion('asleep')
            return 'Sleeping until spoken to.'
        return 'Unknown action.'

    def show_menu(self, gp: QPoint):
        m = QMenu()
        m.setStyleSheet(QSS)

        def add(menu, text, fn):
            a = QAction(text, menu)
            a.triggered.connect(fn)
            menu.addAction(a)
        add(m, 'Chat with me', self.open_chat)
        add(m, 'Talk to me', self.start_listening)
        add(m, 'My to-do list', lambda: (self.open_chat(), self.chat.tasks_btn.setChecked(True)))
        m.addSeparator()
        size = m.addMenu('Size')
        for label, h in (('Small', 260), ('Medium', 380), ('Large', 520)):
            add(size, label, lambda _=False, h=h: self.char.set_char_height(h))
        moods = m.addMenu('Moods')
        for scene in self.char.rig.states:
            add(moods, scene.capitalize(), lambda _=False, sc=scene: self.char.play_scene(sc, 30))
        add(m, 'Hide (Ctrl+Alt+Q to call me back)', self.fade_out)
        m.addSeparator()
        add(m, 'Settings', self.open_settings)
        add(m, 'Quit', self.quit)
        m.exec(gp)

    # ---------------- chat ----------------
    def on_char_clicked(self):
        if self.char.anim.state in ('asleep', 'sleepy'):
            self.char.anim.set_emotion('surprised', hold=1.2)
            return
        if self.speaker.speaking:
            self.speaker.stop()  # tap to interrupt
            return
        self.char.anim.set_emotion('happy', hold=1.2)

    def open_chat(self):
        self.bubble.hide()
        self.chat.place_near(self.char.frameGeometry())
        self.chat.open_focused()

    def toggle_chat(self):
        if self.chat.isVisible():
            self.chat.hide_panel()
        else:
            self.open_chat()

    # Whole-phrase matches only, so "hide my desktop icons" still goes to the AI.
    _NAME = r'^(?:(?:hey|ok|okay|ya|hi)\s+)?(?:quptan|captain|kaptan|qubtan)?[,\s]*(?:please\s+)?'
    QUICK = [
        (re.compile(_NAME + r'(?:hide|hide yourself|go away|disappear)(?:\s+please)?$', re.I), ('hide', None)),
        (re.compile(_NAME + r'(?:come back|come here|show yourself|appear)(?:\s+please)?$', re.I), ('show', None)),
        (re.compile(_NAME + r'move here(?:\s+please)?$', re.I), ('move', 'cursor')),
        (re.compile(_NAME + r'(?:go to sleep|take a nap)(?:\s+please)?$', re.I), ('sleep', None)),
        (re.compile(_NAME + r'(?:stop reacting|stop reacting to (?:the )?music|stop dancing)(?:\s+please)?$', re.I), ('music', 'react_off')),
        (re.compile(_NAME + r'(?:react to (?:the |this )?music|feel the music|start reacting)(?:\s+please)?$', re.I), ('music', 'react_on')),
        (re.compile(_NAME + r'(?:just listen with me|listen quietly)(?:\s+please)?$', re.I), ('music', 'quiet')),
        (re.compile(_NAME + r'(?:dance to this(?: one)?|dance)(?:\s+please)?$', re.I), ('music', 'dance')),
    ]

    def quick_command(self, text: str) -> bool:
        t = text.strip().rstrip('.!?')
        for rx, (action, where) in self.QUICK:
            if rx.match(t) and len(t) < 48:
                if action == 'music':
                    msg = self.music.action(where)
                    self.chat.add_reply(msg)
                    if not self.chat.isVisible():
                        self.say_bubble(msg, speak=False, seconds=4)
                    return True
                msg = {'hide': "Okay, I'll be out of sight. Press Ctrl+Alt+Q when you need me.", 'show': "I'm here!",
                       'move': 'On my way!', 'sleep': 'Nap time. Click me to wake me up.'}[action]
                if action == 'move':
                    self.character_action('move', 'cursor')
                elif action == 'hide':
                    self.chat.add_reply(msg)
                    self.speak(msg)
                    QTimer.singleShot(1600, self.fade_out)
                    return True
                else:
                    self.character_action(action)
                self.chat.add_reply(msg)
                if not self.chat.isVisible():
                    self.say_bubble(msg)
                else:
                    self.speak(msg)
                return True
        return False

    def on_user_text(self, text: str):
        self.last_input_voice = False
        self.chat.add_user(text)
        self.speaker.stop()
        if self.quick_command(text):
            return
        self.agent.ask(text)

    def stop_everything(self):
        self.agent.cancel()
        self.speaker.stop()
        self.chat.set_status('Stopping…')

    def on_thinking(self):
        self.chat.set_busy(True)
        self.chat.set_status('Thinking…')
        self.char.anim.set_emotion('thinking')

    def on_narrate(self, text, emo):
        self.chat.add_reply(text)

    def on_tool_start(self, name, label, args):
        self.chat.set_status(label + '…')
        self.char.anim.set_emotion('working')
        self.chat.add_activity(name, label)

    def on_tool_end(self, name, ok, text):
        self.chat.finish_activity(name, ok, text.splitlines()[0][:120] if text else name)
        self.chat.set_status('Thinking…')
        self.char.anim.set_emotion('thinking' if ok else 'concerned')

    def on_reply(self, text, emo):
        self.chat.set_busy(False)
        self.chat.set_status('Ready')
        self.chat.add_reply(text)
        self.char.anim.set_emotion(emo if emo != 'idle' else 'happy', hold=4 if emo not in ('sleepy',) else 6)
        if not self.chat.isVisible():
            self.say_bubble(text, speak=False)
        if self.settings.get('voice.speak_replies', True) or self.last_input_voice:
            self.speak(text)
        else:
            self.fake_talk(text)

    def on_error(self, text):
        self.chat.set_busy(False)
        self.chat.set_status('Ready')
        self.chat.add_reply('⚠ ' + text)
        self.char.anim.set_emotion('concerned', hold=4)
        if not self.chat.isVisible():
            btns = [('Open settings', 'settings'), ('Dismiss', 'dismiss')] if 'Settings' in text else None
            self.say_bubble(text, buttons=btns, speak=False)

    def on_confirm(self, question):
        self.char.anim.set_emotion('concerned')
        self.confirm_card.ask(question, self.char.frameGeometry())

    def speak(self, text: str):
        if not self.speaker.say(text):
            self.fake_talk(text)

    def fake_talk(self, text):
        self.char.anim.set_talking(True)
        self._talk_stop.start(int(min(4000, 600 + len(text) * 35)))

    def say_bubble(self, text, buttons=None, speak=True, title='', seconds=None):
        clean, emo = strip_emotion(text)
        self.bubble.show_message(clean, self.char.frameGeometry(), buttons, seconds, title)
        if speak and self.settings.get('notifications.speak_notifications', True):
            self.speak(clean)

    # ---------------- tasks ----------------
    def refresh_tasks(self):
        if self.chat.tasks_btn.isChecked():
            open_ = self.store.list_tasks('open')
            done = [t for t in self.store.list_tasks('done')][-5:]
            self.chat.show_tasks(open_ + done, self.store.list_reminders('pending'))

    def on_task_toggled(self, tid, on):
        self.store.update_task(tid, status='done' if on else 'open')
        if on:
            t = self.store.get_task(tid)
            self.char.anim.set_emotion('excited', hold=3)
            left = len(self.store.list_tasks('open'))
            msg = f'Nice! "{t["title"]}" is done.' + (' That was the last one!' if left == 0 else f' {left} to go.')
            self.chat.add_reply(msg)
            self.speak(msg)
        QTimer.singleShot(400, self.refresh_tasks)

    # ---------------- voice ----------------
    def on_mic_toggled(self, on):
        if on:
            self.start_listening()
        else:
            self.recorder.stop()

    def toggle_listening(self):
        if self.recorder.active:
            self.recorder.stop()
        else:
            if not self.char.isVisible():
                self.fade_in()
            self.start_listening()

    def start_listening(self):
        self.speaker.stop()  # interrupt her
        self._wake_was_on = self.winspeech.wake_on
        if self._wake_was_on:
            self.winspeech.set_wake(False)
        self.char.anim.set_emotion('listening')
        self.chat.mic.blockSignals(True)
        self.chat.mic.setChecked(True)
        self.chat.mic.blockSignals(False)
        self.chat.set_status('Listening…')
        if not self.chat.isVisible():
            self.bubble.show_message("I'm listening…", self.char.frameGeometry(), seconds=0)
        self.recorder.start()

    def _end_listening_ui(self):
        self.chat.mic.blockSignals(True)
        self.chat.mic.setChecked(False)
        self.chat.mic.blockSignals(False)
        if getattr(self, '_wake_was_on', False):
            self.winspeech.set_wake(True)

    def on_recorded(self, path):
        self._end_listening_ui()
        self.chat.set_status('Understanding…')
        self.char.anim.set_emotion('thinking')
        self.transcriber.transcribe(path)

    def on_record_nothing(self, reason):
        self._end_listening_ui()
        self.chat.set_status('Ready')
        self.char.anim.set_emotion('confused', hold=2)
        self.bubble.hide()
        if self.chat.isVisible():
            self.chat.add_reply(reason)
        else:
            self.say_bubble(reason, speak=False)

    def on_transcribed(self, text):
        self.bubble.hide()
        self.last_input_voice = True
        self.chat.add_user('🎙 ' + text)
        if self.quick_command(text):
            return
        self.agent.ask(text, source='voice')

    def on_transcribe_failed(self, reason):
        self.on_record_nothing(reason)

    def on_wake(self, phrase: str):
        if self.recorder.active:
            return
        for words, action in ((('hide', 'go away'), 'hide'), (('come back', 'come here', 'show yourself', 'wake up'), 'show'),
                              (('move here',), 'move'), (('go to sleep',), 'sleep'), (('stop',), 'stop')):
            if any(w in phrase for w in words):
                if action == 'stop':
                    self.speaker.stop()
                elif action == 'move':
                    self.character_action('move', 'cursor')
                elif action == 'hide':
                    self.fade_out()
                else:
                    self.character_action(action)
                return
        # just her name / "let's talk" / "listen"
        if not self.char.isVisible():
            self.fade_in()
        self.char.anim.set_emotion('surprised', hold=0.6)
        QTimer.singleShot(500, self.start_listening)

    # ---------------- proactive ----------------
    def on_notify(self, kind, data):
        speak = self.settings.get('notifications.speak_notifications', True)
        if not self.char.isVisible():
            self.fade_in()
        if kind == 'reminder':
            self.char.anim.set_emotion('surprised', hold=1.0)
            QTimer.singleShot(1000, lambda: self.char.anim.set_emotion('happy', hold=6))
            self._bubble_ctx = {'kind': 'reminder', 'data': data}
            self.say_bubble(data['text'], title='⏰ Reminder', buttons=[('Got it', 'dismiss'), ('Snooze 10 min', 'snooze')], speak=False)
            if speak:
                self.speak('Reminder: ' + data['text'])
            self.tray.showMessage('Quptan reminder', data['text'], self.icon, 8000)
        elif kind == 'overdue':
            self.char.anim.set_emotion('concerned', hold=6)
            self._bubble_ctx = {'kind': 'task', 'data': data}
            msg = f'"{data["title"]}" was due {data["due"]}. Want to finish it or move it?'
            self.say_bubble(msg, title='Overdue', buttons=[('Done', 'task_done'), ('Tomorrow', 'task_tomorrow'), ('Later', 'dismiss')], speak=speak)
        elif kind == 'due_soon':
            self.char.anim.set_emotion('surprised', hold=3)
            self._bubble_ctx = {'kind': 'task', 'data': data}
            self.say_bubble(f'Heads up: "{data["title"]}" is due at {data["due"][11:]}.', title='Coming up', buttons=[('Done', 'task_done'), ('OK', 'dismiss')], speak=speak)
        elif kind == 'brief':
            tasks, rem = data['tasks'], data['reminders']
            name = self.settings.get('user_name') or ''
            if not tasks and not rem:
                msg = f'Good morning{", " + name if name else ""}! Your list is clear today. Tell me what you want to get done.'
            else:
                parts = []
                if tasks:
                    parts.append(f'{len(tasks)} task{"s" if len(tasks) != 1 else ""} for today: ' + ', '.join(t['title'] for t in tasks[:3]) + ('…' if len(tasks) > 3 else ''))
                if rem:
                    parts.append(f'{len(rem)} reminder{"s" if len(rem) != 1 else ""} (first at {rem[0]["due"][11:]})')
                msg = f'Good morning{", " + name if name else ""}! You have ' + ' and '.join(parts) + '.'
            self.char.anim.set_emotion('happy', hold=5)
            self.say_bubble(msg, title='Your day', buttons=[('Show my list', 'open_tasks'), ('Thanks', 'dismiss')], speak=speak)

    def on_bubble_action(self, key):
        ctx, self._bubble_ctx = self._bubble_ctx, {}
        d = ctx.get('data') or {}
        if key == 'settings':
            self.open_settings()
        elif key == 'snooze' and ctx.get('kind') == 'reminder':
            due = datetime.now().replace(second=0, microsecond=0)
            from datetime import timedelta
            self.store.add_reminder(d['text'], (due + timedelta(minutes=10)).strftime('%Y-%m-%d %H:%M'))
            self.say_bubble("Okay, I'll remind you again in 10 minutes.", speak=False, seconds=3)
        elif key == 'task_done' and d:
            self.on_task_toggled(d['id'], True)
            if not self.chat.isVisible():
                self.say_bubble(f'"{d["title"]}" done. Great job!', speak=False, seconds=4)
        elif key == 'task_tomorrow' and d:
            from datetime import timedelta
            old = d.get('due') or ''
            tm = (datetime.now() + timedelta(days=1)).strftime('%Y-%m-%d')
            self.store.update_task(d['id'], due=tm + (old[10:] if len(old) > 10 else ''))
            self.say_bubble(f'Moved "{d["title"]}" to tomorrow.', speak=False, seconds=3)
        elif key == 'open_tasks':
            self.open_chat()
            self.chat.tasks_btn.setChecked(True)

    def on_idle_changed(self, state):
        if state != 'awake' and self.music.playing:
            return  # no dozing off in the middle of a song
        if state == 'awake':
            if self.char.anim.state in ('sleepy', 'asleep'):
                self.char.anim.set_emotion('surprised', hold=1.0)
        elif not self.agent.busy and not self.speaker.speaking and not self.recorder.active:
            self.char.anim.set_emotion(state)

    # ---------------- screen & windows ----------------
    def _track_window(self):
        w = winapi.active_window()
        if not w.get('title'):
            return
        pid = wt.DWORD()
        ctypes.windll.user32.GetWindowThreadProcessId(wt.HWND(w['hwnd']), ctypes.byref(pid))
        if pid.value != self.own_pid:
            self.agent.ctx.extra['last_user_window'] = w
            self.char.user_window = w   # she keeps clear of the window you're working in

    def capture_screen(self) -> bytes | None:
        visible = [wdg for wdg in (self.chat, self.bubble, self.confirm_card) if wdg.isVisible()]
        for wdg in visible:
            wdg.hide()
        self.char.setWindowOpacity(0.0)
        self.char.fx.hide()
        self.qapp.processEvents()
        time.sleep(0.18)
        scr = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        pm = scr.grabWindow(0)
        self.char.setWindowOpacity(1.0)
        for wdg in visible:
            wdg.show()
        if pm.isNull():
            return None
        img = pm.toImage()
        if img.width() > 1600:
            img = img.scaledToWidth(1600, Qt.SmoothTransformation)
        buf = QBuffer()
        buf.open(QIODevice.WriteOnly)
        img.save(buf, 'PNG')
        self.chat.add_activity('screen_note', '👀 I took one screenshot of your screen to look at it')
        self.chat.finish_activity('screen_note', True, '👀 I took one screenshot of your screen to look at it')
        return bytes(buf.data())

    # ---------------- settings & quit ----------------
    def open_settings(self):
        dlg = SettingsDialog(self.settings, self.store, self.speaker.voices())
        dlg.setStyleSheet(QSS)
        dlg.applied.connect(self.apply_settings)
        dlg.applied.connect(self.agent.reset)
        dlg.exec()

    def quit(self):
        self._save_pos()
        self.music.stop()
        self.winspeech.shutdown()
        for hid in getattr(self.hotkey_filter, 'callbacks', {}):
            ctypes.windll.user32.UnregisterHotKey(None, hid)
        self.tray.hide()
        self.qapp.quit()


def main():
    if sys.stdout is None or sys.executable.lower().endswith('pythonw.exe'):
        log = open(config.LOG_FILE, 'a', encoding='utf-8', buffering=1)
        sys.stdout = sys.stderr = log
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('Quptan.DesktopCompanion')
    except Exception:
        pass
    # Quptan and her effects are drawn by the GPU (Direct3D 11 composition keeps CPU use low)
    from PySide6.QtQuick import QQuickWindow, QSGRendererInterface
    QQuickWindow.setGraphicsApi(QSGRendererInterface.GraphicsApi.Direct3D11)
    qapp = QApplication(sys.argv)
    qapp.setApplicationName('Quptan')
    qapp.setQuitOnLastWindowClosed(False)
    qapp.setStyleSheet(QSS)

    # single instance: a second launch just summons the running Quptan
    sock = QLocalSocket()
    sock.connectToServer(INSTANCE_KEY)
    if sock.waitForConnected(300):
        sock.write(b'summon')
        sock.flush()
        sock.waitForBytesWritten(300)
        return 0
    QLocalServer.removeServer(INSTANCE_KEY)
    server = QLocalServer()
    server.listen(INSTANCE_KEY)

    app = QuptanApp(qapp)
    server.newConnection.connect(lambda: (server.nextPendingConnection(), app.summon()))
    app.start()
    return qapp.exec()
