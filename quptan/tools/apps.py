"""Applications and windows."""
from __future__ import annotations

import difflib
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

from . import winapi
from .registry import ToolResult, tool

CREATE_NO_WINDOW = 0x08000000

ALIASES = {
    'notepad': 'notepad.exe', 'calculator': 'calc.exe', 'calc': 'calc.exe', 'paint': 'mspaint.exe',
    'file explorer': 'explorer.exe', 'explorer': 'explorer.exe', 'files': 'explorer.exe',
    'command prompt': 'cmd.exe', 'cmd': 'cmd.exe', 'powershell': 'powershell.exe',
    'task manager': 'taskmgr.exe', 'settings': 'ms-settings:', 'windows settings': 'ms-settings:',
    'control panel': 'control.exe', 'snipping tool': 'ms-screenclip:', 'word': 'winword', 'excel': 'excel',
    'powerpoint': 'powerpnt', 'outlook': 'outlook', 'edge': 'msedge', 'microsoft edge': 'msedge',
    'vs code': 'code', 'vscode': 'code', 'visual studio code': 'code', 'terminal': 'wt.exe', 'windows terminal': 'wt.exe',
}


def chrome_path() -> str | None:
    for base in (os.environ.get('PROGRAMFILES', r'C:\Program Files'), os.environ.get('PROGRAMFILES(X86)', r'C:\Program Files (x86)'),
                 os.environ.get('LOCALAPPDATA', '')):
        p = Path(base) / 'Google' / 'Chrome' / 'Application' / 'chrome.exe'
        if p.exists():
            return str(p)
    return shutil.which('chrome')


_start_menu_cache: dict | None = None


def _start_menu() -> dict[str, str]:
    """name -> launch target, from Start Menu shortcuts and installed Store apps."""
    global _start_menu_cache
    if _start_menu_cache is not None:
        return _start_menu_cache
    items: dict[str, str] = {}
    for root in (Path(os.environ.get('PROGRAMDATA', r'C:\ProgramData')) / 'Microsoft/Windows/Start Menu/Programs',
                 Path(os.environ.get('APPDATA', '')) / 'Microsoft/Windows/Start Menu/Programs'):
        if root.exists():
            for lnk in root.rglob('*.lnk'):
                name = lnk.stem
                if 'uninstall' in name.lower():
                    continue
                items.setdefault(name.lower(), str(lnk))
    try:
        out = subprocess.run(['powershell', '-NoProfile', '-Command', 'Get-StartApps | ConvertTo-Json -Compress'],
                             capture_output=True, text=True, timeout=15, creationflags=CREATE_NO_WINDOW).stdout
        data = json.loads(out) if out.strip() else []
        if isinstance(data, dict):
            data = [data]
        for a in data:
            items.setdefault(a['Name'].lower(), 'shell:AppsFolder\\' + a['AppID'])
    except Exception:
        pass
    _start_menu_cache = items
    return items


def resolve_app(name: str) -> tuple[str, str] | None:
    """Return (display name, target) for an app name the user said."""
    q = name.lower().strip().removesuffix('.exe')
    if q in ('chrome', 'google chrome'):
        p = chrome_path()
        if p:
            return 'Google Chrome', p
    apps = _start_menu()
    if q in apps:
        return name, apps[q]
    if q in ALIASES:
        return name, ALIASES[q]
    # partial / fuzzy match against Start Menu names
    starts = [k for k in apps if k.startswith(q)]
    contains = [k for k in apps if q in k]
    cand = starts or contains or difflib.get_close_matches(q, list(apps), n=1, cutoff=0.72)
    if cand:
        best = sorted(cand, key=len)[0]
        return best.title(), apps[best]
    exe = shutil.which(q)
    if exe:
        return name, exe
    return None


def launch(target: str, args: list[str] | None = None):
    if target.startswith('shell:AppsFolder'):
        subprocess.Popen(['explorer.exe', target], creationflags=CREATE_NO_WINDOW)
    elif args:
        subprocess.Popen([target, *args], creationflags=CREATE_NO_WINDOW)
    else:
        os.startfile(target)


@tool('open_app', 'Open (launch) an application on this Windows PC by name, e.g. "Chrome", "Spotify", "VS Code", "Notepad", "Settings".',
      {'name': {'type': 'string', 'description': 'Application name as the user would say it'}}, ['name'], permission='apps', status='Opening app')
def open_app(ctx, name: str):
    r = resolve_app(name)
    if not r:
        return ToolResult(f'Could not find an app called "{name}" in the Start Menu.', ok=False)
    display, target = r
    launch(target)
    return f'Launched {display}.'


@tool('list_windows', 'List the open application windows (title and program).', permission='apps')
def list_windows_tool(ctx):
    wins = winapi.list_windows()
    if not wins:
        return 'No open windows found.'
    return '\n'.join(f"- {w['title']}  [{w['process']}]{' (minimized)' if w['minimized'] else ''}" for w in wins[:40])


@tool('get_active_window', 'Get the title and program of the window the user is currently using.', permission='window_context')
def get_active_window(ctx):
    w = ctx.extra.get('last_user_window') or winapi.active_window()
    return f"Active window: {w.get('title', '')} [{w.get('process', '')}]"


def _confirm_close(args):
    return f'Close the window "{args.get("window")}"? Unsaved work in it could be lost.' if args.get('action') == 'close' else None


@tool('window_action', 'Bring a window to the front, minimize, maximize, restore or close it. Match by part of its title or program name.',
      {'window': {'type': 'string', 'description': 'Part of the window title or program name, e.g. "chrome", "Word", "RADAR"'},
       'action': {'type': 'string', 'enum': ['focus', 'minimize', 'maximize', 'restore', 'close']}},
      ['window', 'action'], permission='apps', confirm=_confirm_close, status='Switching windows')
def window_action(ctx, window: str, action: str):
    w = winapi.find_window(window)
    if not w:
        return ToolResult(f'No open window matches "{window}".', ok=False)
    if action == 'focus':
        winapi.focus_window(w['hwnd'])
    elif action == 'close':
        winapi.close_window(w['hwnd'])
    else:
        winapi.show_window(w['hwnd'], action)
    time.sleep(0.1)
    return f"{action.capitalize()}d window: {w['title']}" if action != 'focus' else f"Brought to front: {w['title']}"
