"""Settings (JSON in %APPDATA%\\Quptan) and secrets (Windows Credential Manager)."""
from __future__ import annotations

import copy
import ctypes
import ctypes.wintypes as wt
import json
import os
from pathlib import Path

APP_DIR = Path(os.environ.get('APPDATA', Path.home())) / 'Quptan'
APP_DIR.mkdir(parents=True, exist_ok=True)
SETTINGS_FILE = APP_DIR / 'settings.json'
DB_FILE = APP_DIR / 'quptan.db'
LOG_FILE = APP_DIR / 'quptan.log'
NOTES_DIR = Path.home() / 'Documents' / 'Quptan'
PROJECT_DIR = Path(__file__).resolve().parent.parent
CHARACTER_DIR = PROJECT_DIR / 'assets' / 'character' / 'quptan'

DEFAULTS = {
    'user_name': '',
    'ai': {
        'provider': 'anthropic',            # anthropic | openai
        'model': 'claude-opus-5-5',
        'effort': 'low',                    # low | medium | high (Claude)
        'base_url': '',                     # for OpenAI-compatible endpoints (OpenAI, OpenRouter, Ollama...)
        'max_history_turns': 24,
    },
    'voice': {
        'speak_replies': True,
        'voice_name': '',                   # system voice, '' = default
        'rate': 0.0,                        # -1..1
        'volume': 0.9,
        'stt_engine': 'auto',               # auto | windows | openai
        'stt_language': 'en-US',
        'wake_word': False,                 # listen for "Hey Quptan" continuously
        'push_to_talk_hotkey': 'Ctrl+Alt+K',
    },
    'character': {
        'height': 380,
        'fps': 60,
        'animations': True,
        'effects': True,
        'position': None,                   # [x, y] feet position
        'idle_sleep_minutes': 20,
    },
    'notifications': {
        'proactive': True,
        'reminders': True,
        'overdue_checks': True,
        'morning_brief': True,
        'quiet_hours': [23, 7],
        'max_nudges_per_hour': 3,
        'speak_notifications': True,
    },
    'permissions': {
        'apps': True,          # open/focus applications and windows
        'browser': True,       # open URLs, search, read web pages
        'files_read': True,    # read and search files
        'files_write': True,   # save notes, move to recycle bin (always asks first)
        'shell': True,         # run PowerShell commands (always asks first)
        'screen': False,       # look at the screen when asked
        'system': True,        # media keys, volume, system info
        'window_context': True,  # tell the AI the title of the window I'm using
    },
    'music': {
        'enabled': True,          # react to music
        'spotify_only': True,     # only Spotify (otherwise any app that reports what's playing)
        'effects': 'full',        # full | reduced | off
        'comments': 'text',       # off | text | spoken
        'comment_gap_minutes': 4,
        'analyze_audio': True,    # listen to the speaker output locally for beat and energy
        'use_ai': True,           # send song title + artist to the AI to understand the mood
    },
    'memory': {
        'enabled': True,
        'auto_remember': True,
    },
    'startup': {
        'launch_on_login': False,
        'start_hidden': False,
        'greet_on_start': True,
    },
    'hotkeys': {
        'summon': 'Ctrl+Alt+Q',
    },
    'search_roots': [],        # extra folders to search for projects/files
}


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


class Settings:
    def __init__(self, path: Path = SETTINGS_FILE):
        self.path = path
        data = {}
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding='utf-8'))
            except Exception:
                data = {}
        self.data = _merge(DEFAULTS, data)

    def get(self, dotted: str, default=None):
        cur = self.data
        for part in dotted.split('.'):
            if not isinstance(cur, dict) or part not in cur:
                return default
            cur = cur[part]
        return cur

    def set(self, dotted: str, value):
        parts = dotted.split('.')
        cur = self.data
        for part in parts[:-1]:
            cur = cur.setdefault(part, {})
        cur[parts[-1]] = value

    def save(self):
        tmp = self.path.with_suffix('.tmp')
        tmp.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding='utf-8')
        tmp.replace(self.path)


# ---------------- Windows Credential Manager (keeps API keys out of files) ----------------
_advapi = ctypes.WinDLL('advapi32', use_last_error=True)


class _CREDENTIAL(ctypes.Structure):
    _fields_ = [('Flags', wt.DWORD), ('Type', wt.DWORD), ('TargetName', wt.LPWSTR), ('Comment', wt.LPWSTR),
                ('LastWritten', wt.FILETIME), ('CredentialBlobSize', wt.DWORD), ('CredentialBlob', ctypes.POINTER(ctypes.c_byte)),
                ('Persist', wt.DWORD), ('AttributeCount', wt.DWORD), ('Attributes', ctypes.c_void_p),
                ('TargetAlias', wt.LPWSTR), ('UserName', wt.LPWSTR)]


_CRED_TYPE_GENERIC, _CRED_PERSIST_LOCAL_MACHINE = 1, 2
_advapi.CredReadW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, ctypes.POINTER(ctypes.POINTER(_CREDENTIAL))]
_advapi.CredWriteW.argtypes = [ctypes.POINTER(_CREDENTIAL), wt.DWORD]
_advapi.CredDeleteW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD]
_advapi.CredFree.argtypes = [ctypes.c_void_p]


def _target(name: str) -> str:
    return f'Quptan/{name}'


def set_secret(name: str, value: str):
    if not value:
        _advapi.CredDeleteW(_target(name), _CRED_TYPE_GENERIC, 0)
        return
    blob = value.encode('utf-16-le')
    buf = (ctypes.c_byte * len(blob)).from_buffer_copy(blob)
    cred = _CREDENTIAL()
    cred.Type = _CRED_TYPE_GENERIC
    cred.TargetName = _target(name)
    cred.CredentialBlobSize = len(blob)
    cred.CredentialBlob = ctypes.cast(buf, ctypes.POINTER(ctypes.c_byte))
    cred.Persist = _CRED_PERSIST_LOCAL_MACHINE
    cred.UserName = 'quptan'
    if not _advapi.CredWriteW(ctypes.byref(cred), 0):
        raise OSError(ctypes.get_last_error(), 'Could not save the key to Windows Credential Manager')


def get_secret(name: str) -> str:
    p = ctypes.POINTER(_CREDENTIAL)()
    if not _advapi.CredReadW(_target(name), _CRED_TYPE_GENERIC, 0, ctypes.byref(p)):
        return ''
    try:
        c = p.contents
        raw = ctypes.string_at(c.CredentialBlob, c.CredentialBlobSize)
        return raw.decode('utf-16-le')
    finally:
        _advapi.CredFree(p)


def api_key_for(provider: str) -> str:
    """Key from Credential Manager, falling back to the usual environment variable."""
    key = get_secret(f'{provider}_api_key')
    if key:
        return key
    env = {'anthropic': 'ANTHROPIC_API_KEY', 'openai': 'OPENAI_API_KEY', 'gemini': 'GEMINI_API_KEY',
           'groq': 'GROQ_API_KEY', 'openrouter': 'OPENROUTER_API_KEY'}.get(provider)
    return os.environ.get(env, '') if env else ''
