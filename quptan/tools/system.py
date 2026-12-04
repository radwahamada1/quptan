"""System, screen, clipboard, shell and the character itself."""
from __future__ import annotations

import platform
import subprocess
from datetime import datetime

from . import winapi
from .registry import ToolResult, tool


@tool('media_control', 'Control media playback and volume (works with Spotify, YouTube, etc.).',
      {'action': {'type': 'string', 'enum': ['play_pause', 'next_track', 'prev_track', 'stop', 'volume_up', 'volume_down', 'volume_mute']},
       'times': {'type': 'integer', 'description': 'Repeat count for volume steps (each step is 2%)'}},
      ['action'], permission='system', status='Adjusting media')
def media_control(ctx, action: str, times: int = 1):
    n = max(1, min(int(times or 1), 50)) if action.startswith('volume_') and action != 'volume_mute' else 1
    for _ in range(n):
        winapi.press(action, delay=0.01)
    return f'Done: {action.replace("_", " ")}' + (f' x{n}' if n > 1 else '')


@tool('system_info', 'Current date/time, battery level, OS, and how long the user has been idle.', {}, [], permission='always')
def system_info(ctx):
    ps = winapi.power_status()
    batt = 'no battery' if ps['battery_percent'] is None else f"battery {ps['battery_percent']}% ({'charging' if ps['plugged_in'] else 'on battery'})"
    return (f"Now: {datetime.now():%A %Y-%m-%d %H:%M}\n{platform.system()} {platform.release()}, {batt}\n"
            f"User idle for {int(winapi.idle_seconds())} s")


@tool('read_clipboard', 'Read the text the user has copied to the clipboard.', {}, [], permission='files_read')
def read_clipboard(ctx):
    t = winapi.get_clipboard_text()
    return t if t else 'The clipboard has no text.'


@tool('copy_to_clipboard', 'Put text on the clipboard so the user can paste it.', {'text': {'type': 'string'}}, ['text'], permission='always')
def copy_to_clipboard(ctx, text: str):
    return 'Copied to the clipboard.' if winapi.set_clipboard_text(text) else ToolResult('Clipboard is busy.', ok=False)


@tool('look_at_screen', "Take ONE screenshot of the user's screen and look at it. Use when the user says 'this', 'explain this', 'what's on my screen', or asks about an error they see. Only when asked.",
      {'reason': {'type': 'string', 'description': 'Why, shown to the user'}}, ['reason'], permission='screen', status='Looking at your screen')
def look_at_screen(ctx, reason: str):
    png = ctx.bridge.capture_screen()
    if not png:
        return ToolResult('Screen capture failed.', ok=False)
    w = ctx.extra.get('last_user_window') or winapi.active_window()
    return ToolResult(f"Screenshot of the user's screen (active window: {w.get('title', '')} [{w.get('process', '')}]).", image_png=png)


def _confirm_shell(args):
    return f"Run this PowerShell command?\n\n{args.get('command', '')}\n\nReason: {args.get('reason', '')}"


@tool('run_powershell', 'Run a PowerShell command on this PC and return its output. Use only when no other tool fits. The user must approve every command.',
      {'command': {'type': 'string'}, 'reason': {'type': 'string', 'description': 'Plain-language explanation shown to the user'}},
      ['command', 'reason'], permission='shell', confirm=_confirm_shell, status='Running command')
def run_powershell(ctx, command: str, reason: str):
    p = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', command], capture_output=True, text=True,
                       timeout=120, creationflags=0x08000000, encoding='utf-8', errors='replace')
    out = (p.stdout or '') + (('\n[stderr]\n' + p.stderr) if p.stderr.strip() else '')
    out = out.strip() or '(no output)'
    if len(out) > 12000:
        out = out[:12000] + f'\n[Truncated: {len(out):,} characters total]'
    return ToolResult(f'Exit code {p.returncode}\n{out}', ok=p.returncode == 0)


@tool('music', "Control how you react to the music playing (Spotify). status = what's playing, its mood and why you feel that way; "
      "react_on/react_off; quiet = gentle reactions with no comments ('just listen with me'); lively = full reactions again; "
      "dance = dance to this song; set_mood = feel a different mood for this song; reset = go back to the song's own mood.",
      {'action': {'type': 'string', 'enum': ['status', 'react_on', 'react_off', 'quiet', 'lively', 'dance', 'set_mood', 'reset']},
       'mood': {'type': 'string', 'enum': ['sad', 'heartbreak', 'romantic', 'happy', 'party', 'calm', 'motivational', 'angry', 'nostalgic', 'dreamy', 'dark']}},
      ['action'], permission='always')
def music(ctx, action: str, mood: str | None = None):
    ctl = ctx.extra.get('music')
    if ctl is None:
        return ToolResult('Music reactions are not available.', ok=False)
    return ctx.bridge.music_action(action, mood)


@tool('act', "Act out a little scene on the desktop to show a feeling: e.g. 'romantic' when the user is affectionate "
      "(hugs a teddy, blows a kiss), 'gift' when they give you something (opens a present), 'happy' or 'party' to dance, "
      "'sad', 'heartbreak', 'sleepy', 'surprised', 'annoyed', 'motivational', 'nostalgic', 'calm'.",
      {'scene': {'type': 'string', 'enum': ['happy', 'party', 'sad', 'heartbreak', 'romantic', 'calm', 'sleepy', 'surprised',
                                            'annoyed', 'motivational', 'nostalgic', 'gift']},
       'seconds': {'type': 'integer', 'description': 'How long, default 20'}},
      ['scene'], permission='always')
def act(ctx, scene: str, seconds: int = 20):
    return ctx.bridge.act(scene, seconds)


@tool('character', "Control Quptan's own body on the desktop: hide, show, move (to the mouse cursor = 'here', a screen corner or center), or change size.",
      {'action': {'type': 'string', 'enum': ['hide', 'show', 'move', 'bigger', 'smaller', 'sleep', 'wake']},
       'where': {'type': 'string', 'enum': ['cursor', 'bottom_right', 'bottom_left', 'top_right', 'top_left', 'center']}},
      ['action'], permission='always')
def character(ctx, action: str, where: str = 'cursor'):
    return ctx.bridge.character_action(action, where)
