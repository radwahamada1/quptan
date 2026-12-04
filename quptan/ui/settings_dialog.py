"""Settings window."""
from __future__ import annotations

import threading

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QPushButton, QSlider, QSpinBox, QTabWidget, QVBoxLayout, QWidget)

from ..brain.providers import PRESETS, list_models
from ..config import api_key_for, get_secret, set_secret

PERMS = [
    ('apps', 'Open apps and switch windows'),
    ('browser', 'Open websites, search, read web pages'),
    ('files_read', 'Read and search my files and clipboard'),
    ('files_write', 'Save notes; move files to the Recycle Bin (asks first)'),
    ('shell', 'Run PowerShell commands (asks every time)'),
    ('screen', 'Look at my screen when I ask ("explain this")'),
    ('system', 'Media keys, volume, system info'),
    ('window_context', 'Tell the AI the title of the window I am using'),
]

CLAUDE_MODELS = ['claude-opus-5-5', 'claude-sonnet-5-5', 'claude-haiku-5-5', 'claude-fable-5-2']


class SettingsDialog(QDialog):
    applied = Signal()
    testResult = Signal(bool, str)
    modelsLoaded = Signal(list, str)

    def __init__(self, settings, store, speaker_voices: list[str], parent=None):
        super().__init__(parent, Qt.WindowStaysOnTopHint)
        self.setWindowTitle('Quptan settings')
        self.setMinimumWidth(520)
        self.s, self.store = settings, store
        lay = QVBoxLayout(self)
        tabs = QTabWidget()
        lay.addWidget(tabs)
        tabs.addTab(self._general(), 'General')
        tabs.addTab(self._ai(), 'AI')
        tabs.addTab(self._voice(speaker_voices), 'Voice')
        tabs.addTab(self._character(), 'Character')
        tabs.addTab(self._notifications(), 'Notifications')
        tabs.addTab(self._music(), 'Music')
        tabs.addTab(self._permissions(), 'Permissions')
        tabs.addTab(self._memory(), 'Memory')
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton('Cancel')
        save = QPushButton('Save')
        save.setObjectName('primary')
        cancel.clicked.connect(self.reject)
        save.clicked.connect(self._save)
        row.addWidget(cancel)
        row.addWidget(save)
        lay.addLayout(row)
        self.testResult.connect(self._show_test)

    @staticmethod
    def _page():
        w = QWidget()
        f = QFormLayout(w)
        f.setLabelAlignment(Qt.AlignRight)
        f.setVerticalSpacing(10)
        return w, f

    def _check(self, key, text):
        c = QCheckBox(text)
        c.setChecked(bool(self.s.get(key)))
        c._key = key
        return c

    # ---- tabs ----
    def _general(self):
        w, f = self._page()
        self.name = QLineEdit(self.s.get('user_name', ''))
        self.name.setPlaceholderText('What should Quptan call you?')
        f.addRow('Your name', self.name)
        self.gen_checks = [self._check('startup.launch_on_login', 'Start Quptan when I sign in to Windows'),
                           self._check('startup.start_hidden', 'Start hidden (call her with Ctrl+Alt+Q)'),
                           self._check('startup.greet_on_start', 'Say hello when she starts')]
        for c in self.gen_checks:
            f.addRow('', c)
        f.addRow('Shortcuts', QLabel('Ctrl+Alt+Q: show Quptan and open chat\nCtrl+Alt+K: talk to her\nDouble-click her: open chat · Right-click: menu · Ctrl+wheel: resize'))
        return w

    def _ai(self):
        w, f = self._page()
        self.provider = QComboBox()
        for key, info in PRESETS.items():
            self.provider.addItem(info['label'], key)
        cur = self.s.get('ai.provider', 'anthropic')
        self.provider.setCurrentIndex(max(0, self.provider.findData(cur)))
        self.model = QComboBox()
        self.model.setEditable(True)
        self.model.setMinimumWidth(260)
        self.load_btn = QPushButton('Load models')
        self.load_btn.setToolTip('Ask the service which models your key can use')
        self.load_btn.clicked.connect(self._load_models)
        mrow = QHBoxLayout()
        mrow.addWidget(self.model, 1)
        mrow.addWidget(self.load_btn)
        self.base_url = QLineEdit(self.s.get('ai.base_url', ''))
        self.base_url.setPlaceholderText('e.g. http://localhost:1234/v1')
        self.effort = QComboBox()
        for e in ('low', 'medium', 'high'):
            self.effort.addItem(e)
        self.effort.setCurrentText(self.s.get('ai.effort', 'low'))
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.Password)
        self.key.textChanged.connect(self._key_typed)
        self._keep_key = False
        self.key_state = QLabel()
        self.key_state.setObjectName('muted')
        self.help = QLabel()
        self.help.setWordWrap(True)
        self.help.setOpenExternalLinks(True)
        self.help.setTextFormat(Qt.RichText)
        self.test_btn = QPushButton('Test connection')
        self.test_btn.clicked.connect(self._test)
        self.test_lbl = QLabel()
        self.test_lbl.setWordWrap(True)
        f.addRow('Provider', self.provider)
        f.addRow('', self.help)
        f.addRow('API key', self.key)
        f.addRow('', self.key_state)
        f.addRow('Model', mrow)
        f.addRow('Thinking effort', self.effort)
        f.addRow('Server address', self.base_url)
        f.addRow('', self.test_btn)
        f.addRow('', self.test_lbl)
        note = QLabel('Keys are stored in Windows Credential Manager, never in files.')
        note.setObjectName('muted')
        f.addRow('', note)
        self.modelsLoaded.connect(self._models_loaded)
        self.provider.currentIndexChanged.connect(self._provider_changed)
        self._provider_changed(initial=True)
        return w

    HELP = {
        'anthropic': 'Paid. Get a key at <a href="{url}">console.anthropic.com</a>.',
        'gemini': 'Free tier, no card needed. Sign in with a Google account and create a key at <a href="{url}">Google AI Studio</a>. Good with Arabic and can see screenshots. Then press <b>Load models</b> and pick a "flash" model.',
        'groq': 'Free tier, no card needed. Create a key at <a href="{url}">console.groq.com</a>. Very fast replies. Press <b>Load models</b> and pick a large Llama or similar model.',
        'openrouter': 'Free models (names ending in ":free"). Create a key at <a href="{url}">openrouter.ai</a>. Daily limits are low on free models.',
        'ollama': 'Completely free and private: the AI runs on this PC with no account. Install it from <a href="{url}">ollama.com</a>, then run <code>ollama pull qwen2.5:7b</code> (about 4.7 GB) and press <b>Load models</b>. Slower on this PC than online services.',
        'openai': 'Paid. Get a key at <a href="{url}">platform.openai.com</a>.',
        'custom': 'Any server that speaks the OpenAI chat API (LM Studio, vLLM, and others). Enter its address below.',
    }

    def _provider_changed(self, *_a, initial=False):
        p = self.provider.currentData()
        info = PRESETS[p]
        self.help.setText(self.HELP.get(p, '').format(url=info.get('key_url', '')))
        self.model.clear()
        if p == 'anthropic':
            self.model.addItems(CLAUDE_MODELS)
        cur = self.s.get('ai.model', '') if (initial or p == self.s.get('ai.provider')) else ''
        if cur:
            self.model.setCurrentText(cur)
        elif p == 'anthropic':
            self.model.setCurrentText('claude-opus-5-5')
        else:
            self.model.setCurrentText('')
            self.model.lineEdit().setPlaceholderText('Press "Load models", then pick one')
        self.effort.setEnabled(p == 'anthropic')
        self.base_url.setEnabled(info['base_url'] is None or p == 'openai')
        needs_key = info.get('needs_key', True)
        self.key.setEnabled(needs_key or p == 'custom')
        has = bool(get_secret(f'{p}_api_key'))
        env = bool(api_key_for(p)) and not has
        if not self._keep_key:
            self.key.clear()
        self.key.setPlaceholderText('Paste a new key to replace the saved one' if has else ('Paste your API key' if needs_key else 'Not needed'))
        if not needs_key and p != 'custom':
            self.key_state.setText('No key needed.')
        else:
            self.key_state.setText('A key is saved.' if has else ('Using the key from your environment variables.' if env else 'No key saved yet.'))
        self.test_lbl.clear()

    # Recognisable key formats, used to pick the provider automatically.
    KEY_OWNERS = [('sk-ant-', 'anthropic'), ('sk-or-', 'openrouter'), ('gsk_', 'groq'), ('AIza', 'gemini'), ('sk-', 'openai')]

    @classmethod
    def detect_provider(cls, key: str) -> str | None:
        return next((p for prefix, p in cls.KEY_OWNERS if key.startswith(prefix)), None)

    def _key_typed(self, text):
        key = text.strip()
        if not key:
            return
        cur = self.provider.currentData()
        found = self.detect_provider(key)
        if found and found != cur and cur not in ('custom', 'ollama'):
            self._keep_key = True
            self.provider.setCurrentIndex(self.provider.findData(found))
            self._keep_key = False
            self._show_test(True, f'Switched the provider to {PRESETS[found]["label"]} to match your key. Now press "Load models".')
        elif not found and cur == 'anthropic':
            self._keep_key = True
            self.provider.setCurrentIndex(self.provider.findData('gemini'))
            self._keep_key = False
            self._show_test(True, 'This isn\'t a Claude key, so I switched to Google Gemini. If it\'s from another service, pick it in Provider. Now press "Load models".')

    def _current_key(self):
        p = self.provider.currentData()
        return self.key.text().strip() or api_key_for(p)

    def _load_models(self):
        p = self.provider.currentData()
        key, base = self._current_key(), self.base_url.text().strip()
        problem = self.key_problem(p, key)
        if problem:
            self._show_test(False, problem)
            return
        if PRESETS[p].get('needs_key', True) and not key:
            self._show_test(False, 'Paste your API key first.')
            return
        self.load_btn.setEnabled(False)
        self.test_lbl.setText('Loading models…')

        def run():
            try:
                self.modelsLoaded.emit(list_models(p, key, base), '')
            except Exception as e:
                self.modelsLoaded.emit([], f'{type(e).__name__}: {str(e)[:200]}')
        threading.Thread(target=run, daemon=True).start()

    @staticmethod
    def pick_model(models: list[str]) -> list[str]:
        """Prefer an always-current alias, else the newest general 'flash'-class model."""
        import re

        def ver(m):
            nums = re.findall(r'\d+(?:\.\d+)?', m)
            return float(nums[0]) if nums else 0.0
        skip = ('lite', 'live', 'preview', 'image', 'robotics', 'omni', 'nano', 'tts')
        latest = [m for m in models if m.endswith('flash-latest')]
        flash = sorted((m for m in models if 'flash' in m and not any(s in m for s in skip)), key=ver, reverse=True)
        big = [m for m in models if '70b' in m or 'versatile' in m]
        return latest or flash or big or models

    def _models_loaded(self, models, err):
        self.load_btn.setEnabled(True)
        if err:
            self._show_test(False, err)
            return
        if not models:
            self._show_test(False, 'This key has no chat models available.')
            return
        cur = self.model.currentText()
        self.model.clear()
        self.model.addItems(models)
        if cur in models:
            self.model.setCurrentText(cur)
        else:
            pref = self.pick_model(models)
            self.model.setCurrentText(pref[0])
        self._show_test(True, f'{len(models)} models available. I picked {self.model.currentText()}; change it if you like.')

    def _voice(self, voices):
        w, f = self._page()
        self.voice_checks = [self._check('voice.speak_replies', 'Speak replies out loud'),
                             self._check('voice.wake_word', 'Listen for "Hey Quptan" (uses the microphone continuously, offline)')]
        for c in self.voice_checks:
            f.addRow('', c)
        self.voice_name = QComboBox()
        self.voice_name.addItem('Default female voice', '')
        for v in voices:
            self.voice_name.addItem(v, v)
        i = self.voice_name.findData(self.s.get('voice.voice_name', ''))
        self.voice_name.setCurrentIndex(max(0, i))
        f.addRow('Voice', self.voice_name)
        self.rate = QSlider(Qt.Horizontal)
        self.rate.setRange(-50, 50)
        self.rate.setValue(int(float(self.s.get('voice.rate', 0)) * 100))
        f.addRow('Speed', self.rate)
        self.volume = QSlider(Qt.Horizontal)
        self.volume.setRange(0, 100)
        self.volume.setValue(int(float(self.s.get('voice.volume', 0.9)) * 100))
        f.addRow('Volume', self.volume)
        self.stt = QComboBox()
        for label, val in (('Automatic', 'auto'), ('Windows (offline, English, basic)', 'windows'),
                           ('OpenAI Whisper (online, needs OpenAI key)', 'openai'), ('Local Whisper (offline, needs install)', 'local')):
            self.stt.addItem(label, val)
        self.stt.setCurrentIndex(max(0, self.stt.findData(self.s.get('voice.stt_engine', 'auto'))))
        f.addRow('Speech recognition', self.stt)
        self.openai_key = QLineEdit()
        self.openai_key.setEchoMode(QLineEdit.Password)
        self.openai_key.setPlaceholderText('Saved' if get_secret('openai_api_key') else 'Optional: OpenAI key for Whisper')
        f.addRow('OpenAI key (speech)', self.openai_key)
        n = QLabel('Arabic speech needs an Arabic voice: Windows Settings → Time & language → Speech → Add voices.')
        n.setObjectName('muted')
        n.setWordWrap(True)
        f.addRow('', n)
        return w

    def _character(self):
        w, f = self._page()
        self.height = QSpinBox()
        self.height.setRange(160, 900)
        self.height.setSingleStep(20)
        self.height.setValue(int(self.s.get('character.height', 380)))
        self.height.setSuffix(' px')
        f.addRow('Size', self.height)
        self.fps = QComboBox()
        for v in (15, 24, 30, 60):
            self.fps.addItem(f'{v} fps', v)
        self.fps.setCurrentIndex(max(0, self.fps.findData(int(self.s.get('character.fps', 30)))))
        f.addRow('Animation smoothness', self.fps)
        self.char_checks = [self._check('character.animations', 'Animate (breathing, blinking, moods)'),
                            self._check('character.effects', 'Show mood effects (sparkles, zzz, thought bubbles)')]
        for c in self.char_checks:
            f.addRow('', c)
        self.sleep_min = QSpinBox()
        self.sleep_min.setRange(0, 240)
        self.sleep_min.setSuffix(' min')
        self.sleep_min.setValue(int(self.s.get('character.idle_sleep_minutes', 20)))
        f.addRow('Get sleepy after idle', self.sleep_min)
        return w

    def _notifications(self):
        w, f = self._page()
        self.notif_checks = [self._check('notifications.proactive', 'Let Quptan start conversations when something is useful'),
                             self._check('notifications.reminders', 'Reminders'),
                             self._check('notifications.overdue_checks', 'Tell me when a task is overdue or due soon'),
                             self._check('notifications.morning_brief', 'Morning summary of my day'),
                             self._check('notifications.speak_notifications', 'Speak notifications')]
        for c in self.notif_checks:
            f.addRow('', c)
        q = self.s.get('notifications.quiet_hours', [23, 7])
        self.q_from, self.q_to = QSpinBox(), QSpinBox()
        for sp, v in ((self.q_from, q[0]), (self.q_to, q[1])):
            sp.setRange(0, 23)
            sp.setValue(int(v))
            sp.setSuffix(':00')
        r = QHBoxLayout()
        r.addWidget(self.q_from)
        r.addWidget(QLabel('to'))
        r.addWidget(self.q_to)
        r.addStretch(1)
        f.addRow('Quiet hours', r)
        self.nudges = QSpinBox()
        self.nudges.setRange(0, 20)
        self.nudges.setValue(int(self.s.get('notifications.max_nudges_per_hour', 3)))
        f.addRow('Max nudges per hour', self.nudges)
        return w

    def _music(self):
        w, f = self._page()
        intro = QLabel('Quptan feels the music you play: tears for sad songs, hearts for love songs, a disco ball for party tracks.')
        intro.setWordWrap(True)
        f.addRow(intro)
        self.music_checks = [self._check('music.enabled', 'React to music'),
                             self._check('music.spotify_only', 'Only Spotify (otherwise any app that reports what is playing, like YouTube in a browser)')]
        for c in self.music_checks:
            f.addRow('', c)
        self.music_fx = QComboBox()
        for label, val in (('Full (effects and lighting)', 'full'), ('Reduced (one effect, no lighting)', 'reduced'), ('Off (face and dancing only)', 'off')):
            self.music_fx.addItem(label, val)
        self.music_fx.setCurrentIndex(max(0, self.music_fx.findData(self.s.get('music.effects', 'full'))))
        f.addRow('Visual effects', self.music_fx)
        self.music_comments = QComboBox()
        for label, val in (('Show in a bubble', 'text'), ('Say out loud', 'spoken'), ('Stay silent', 'off')):
            self.music_comments.addItem(label, val)
        self.music_comments.setCurrentIndex(max(0, self.music_comments.findData(self.s.get('music.comments', 'text'))))
        f.addRow('Comments on songs', self.music_comments)
        priv = [self._check('music.analyze_audio', 'Listen to my speaker output to follow the beat (analysed on this PC, never recorded or sent)'),
                self._check('music.use_ai', 'Send the song title and artist to the AI to understand its mood')]
        for c in priv:
            self.music_checks.append(c)
            f.addRow('', c)
        n = QLabel('Lyrics are never downloaded. If the AI doesn\'t know a song, she reacts gently to the beat instead of guessing an emotion.')
        n.setWordWrap(True)
        n.setObjectName('muted')
        f.addRow('', n)
        return w

    def _permissions(self):
        w, f = self._page()
        f.addRow(QLabel('What Quptan may do on this computer. Turned-off abilities are hidden from the AI entirely.'))
        self.perm_checks = []
        for key, text in PERMS:
            c = self._check(f'permissions.{key}', text)
            self.perm_checks.append(c)
            f.addRow('', c)
        n = QLabel('Deleting, closing windows and shell commands always ask you first. Screen capture happens only when you ask, one screenshot at a time, and Quptan tells you when she looks.')
        n.setWordWrap(True)
        n.setObjectName('muted')
        f.addRow('', n)
        return w

    def _memory(self):
        w = QWidget()
        v = QVBoxLayout(w)
        self.mem_checks = [self._check('memory.enabled', 'Remember facts and preferences I share')]
        for c in self.mem_checks:
            v.addWidget(c)
        self.mem_list = QListWidget()
        for m in self.store.memories():
            it = QListWidgetItem(m['fact'])
            it.setData(Qt.UserRole, m['id'])
            self.mem_list.addItem(it)
        v.addWidget(self.mem_list)
        row = QHBoxLayout()
        rm = QPushButton('Forget selected')
        rm.clicked.connect(self._forget)
        clr = QPushButton('Forget everything')
        clr.setObjectName('danger')
        clr.clicked.connect(self._forget_all)
        hist = QPushButton('Clear chat history')
        hist.clicked.connect(lambda: (self.store.clear_transcript(), hist.setText('Chat history cleared')))
        row.addWidget(rm)
        row.addWidget(clr)
        row.addStretch(1)
        row.addWidget(hist)
        v.addLayout(row)
        return w

    def _forget(self):
        for it in self.mem_list.selectedItems():
            self.store.forget(it.data(Qt.UserRole))
            self.mem_list.takeItem(self.mem_list.row(it))

    def _forget_all(self):
        if self.mem_list.count() and self.sender().text() != 'Click again to confirm':
            self.sender().setText('Click again to confirm')
            return
        self.store.clear_memory()
        self.mem_list.clear()
        self.sender().setText('Forgot everything')

    # ---- test / save ----
    def _test(self):
        p = self.provider.currentData()
        key = self.key.text().strip() or api_key_for(p)
        model = self.model.currentText().strip()
        base = self.base_url.text().strip()
        problem = self.key_problem(p, key)
        if problem:
            self._show_test(False, problem)
            return
        self.test_lbl.setText('Testing…')
        self.test_btn.setEnabled(False)

        def run():
            try:
                if p == 'anthropic':
                    import anthropic
                    c = anthropic.Anthropic(api_key=key, max_retries=0, timeout=30)
                    c.messages.create(model=model, max_tokens=256, messages=[{'role': 'user', 'content': 'Reply with OK'}])
                    self.testResult.emit(True, f'Connected. {model} replied.')
                else:
                    import openai
                    info = PRESETS[p]
                    url = base if (info['base_url'] is None or p == 'openai') else info['base_url']
                    c = openai.OpenAI(api_key=key or 'not-needed', base_url=url or None, max_retries=0, timeout=60)
                    r = c.chat.completions.create(model=model, messages=[{'role': 'user', 'content': 'Reply with OK'}])
                    self.testResult.emit(True, f'Connected. {model} replied: {r.choices[0].message.content!r}')
            except Exception as e:
                self.testResult.emit(False, f'{type(e).__name__}: {str(e)[:220]}')
        threading.Thread(target=run, daemon=True).start()

    def _show_test(self, ok, text):
        self.test_btn.setEnabled(True)
        self.test_lbl.setText(('✓ ' if ok else '✕ ') + text)
        self.test_lbl.setStyleSheet(f'color:{"#4C8C5A" if ok else "#C2453D"};')

    @staticmethod
    def key_problem(provider: str, key: str) -> str | None:
        """Catch a key pasted under the wrong service (e.g. an OpenAI key under Claude)."""
        if not key:
            return None
        owner = next((k for k, v in sorted(PRESETS.items(), key=lambda kv: -len(kv[1]['key_prefix']))
                      if v['key_prefix'] and key.startswith(v['key_prefix'])), None)
        want = PRESETS.get(provider, {}).get('key_prefix', '')
        if want and not key.startswith(want):
            hint = f' It looks like a key for {PRESETS[owner]["label"]}.' if owner else ''
            return f'That key doesn\'t look like a {PRESETS[provider]["label"]} key.{hint} Pick the matching provider or paste the right key.'
        if owner and owner != provider and provider not in ('custom', 'ollama') and not (owner == 'openai' and not want):
            return f'That looks like a key for {PRESETS[owner]["label"]}. Pick that provider instead.'
        return None

    def _save(self):
        s = self.s
        p = self.provider.currentData()
        problem = self.key_problem(p, self.key.text().strip())
        if problem:
            self.test_lbl.setText('✕ ' + problem)
            self.test_lbl.setStyleSheet('color:#C2453D;')
            self.findChild(QTabWidget).setCurrentIndex(1)
            return
        s.set('user_name', self.name.text().strip())
        s.set('ai.provider', p)
        s.set('ai.model', self.model.currentText().strip())
        s.set('ai.effort', self.effort.currentText())
        s.set('ai.base_url', self.base_url.text().strip())
        if self.key.text().strip():
            set_secret(f'{p}_api_key', self.key.text().strip())
        if self.openai_key.text().strip():
            set_secret('openai_api_key', self.openai_key.text().strip())
        for c in self.gen_checks + self.voice_checks + self.char_checks + self.notif_checks + self.perm_checks + self.mem_checks + self.music_checks:
            s.set(c._key, c.isChecked())
        s.set('voice.voice_name', self.voice_name.currentData())
        s.set('voice.rate', self.rate.value() / 100)
        s.set('voice.volume', self.volume.value() / 100)
        s.set('voice.stt_engine', self.stt.currentData())
        s.set('character.height', self.height.value())
        s.set('character.fps', self.fps.currentData())
        s.set('character.idle_sleep_minutes', self.sleep_min.value())
        s.set('notifications.quiet_hours', [self.q_from.value(), self.q_to.value()])
        s.set('notifications.max_nudges_per_hour', self.nudges.value())
        s.set('music.effects', self.music_fx.currentData())
        s.set('music.comments', self.music_comments.currentData())
        s.save()
        self.applied.emit()
        self.accept()
