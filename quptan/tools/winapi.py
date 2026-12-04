"""Thin ctypes wrappers for the Windows APIs the tools need."""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os
import time

user32 = ctypes.WinDLL('user32', use_last_error=True)
kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
psapi = ctypes.WinDLL('psapi', use_last_error=True)

WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
user32.EnumWindows.argtypes = [WNDENUMPROC, wt.LPARAM]
user32.GetWindowTextLengthW.argtypes = [wt.HWND]
user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetForegroundWindow.restype = wt.HWND
user32.SetForegroundWindow.argtypes = [wt.HWND]
user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.IsIconic.argtypes = [wt.HWND]
user32.GetWindow.argtypes = [wt.HWND, wt.UINT]
user32.GetWindow.restype = wt.HWND
user32.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
kernel32.OpenProcess.restype = wt.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]

SW_RESTORE, SW_MINIMIZE, SW_MAXIMIZE = 9, 6, 3
WM_CLOSE = 0x0010
GW_OWNER = 4
WS_EX_TOOLWINDOW = 0x00000080


def window_title(hwnd) -> str:
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def process_name(hwnd) -> str:
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    h = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ''
    try:
        size = wt.DWORD(1024)
        buf = ctypes.create_unicode_buffer(1024)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value)
        return ''
    finally:
        kernel32.CloseHandle(h)


def list_windows() -> list[dict]:
    """Visible top-level application windows (like the Alt+Tab list)."""
    out = []
    own_pid = os.getpid()

    def cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        if user32.GetWindow(hwnd, GW_OWNER):
            return True
        if user32.GetWindowLongW(hwnd, -20) & WS_EX_TOOLWINDOW:
            return True
        title = window_title(hwnd)
        if not title.strip() or title in ('Program Manager', 'Windows Input Experience', 'Settings') and not title:
            return True
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == own_pid:
            return True
        out.append({'hwnd': int(hwnd), 'title': title, 'process': process_name(hwnd), 'minimized': bool(user32.IsIconic(hwnd))})
        return True

    user32.EnumWindows(WNDENUMPROC(cb), 0)
    return [w for w in out if w['title'] not in ('Program Manager',)]


def active_window() -> dict:
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return {'title': '', 'process': ''}
    return {'hwnd': int(hwnd), 'title': window_title(hwnd), 'process': process_name(hwnd)}


def find_window(query: str) -> dict | None:
    q = query.lower().strip()
    wins = list_windows()
    for w in wins:  # exact-ish title or process first
        if q == w['title'].lower() or q == w['process'].lower().removesuffix('.exe'):
            return w
    for w in wins:
        if q in w['title'].lower() or q in w['process'].lower():
            return w
    return None


def focus_window(hwnd: int) -> bool:
    hwnd = wt.HWND(hwnd)
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    # Windows only lets the foreground process change focus; a synthetic Alt press unlocks it.
    user32.keybd_event(0x12, 0, 0, 0)
    ok = bool(user32.SetForegroundWindow(hwnd))
    user32.keybd_event(0x12, 0, 2, 0)
    return ok


def show_window(hwnd: int, how: str) -> bool:
    cmd = {'minimize': SW_MINIMIZE, 'maximize': SW_MAXIMIZE, 'restore': SW_RESTORE}[how]
    return bool(user32.ShowWindow(wt.HWND(hwnd), cmd)) or True


def close_window(hwnd: int) -> bool:
    return bool(user32.PostMessageW(wt.HWND(hwnd), WM_CLOSE, 0, 0))


# ---- keyboard ----
VK = {'ctrl': 0x11, 'shift': 0x10, 'alt': 0x12, 'win': 0x5B, 'enter': 0x0D, 'esc': 0x1B, 'tab': 0x09,
      'l': 0x4C, 'c': 0x43, 't': 0x54, 'w': 0x57, 'v': 0x56,
      'volume_up': 0xAF, 'volume_down': 0xAE, 'volume_mute': 0xAD,
      'play_pause': 0xB3, 'next_track': 0xB0, 'prev_track': 0xB1, 'stop': 0xB2}


def press(*keys: str, delay=0.03):
    codes = [VK[k] for k in keys]
    for c in codes:
        user32.keybd_event(c, 0, 0, 0)
        time.sleep(delay)
    for c in reversed(codes):
        user32.keybd_event(c, 0, 2, 0)
        time.sleep(delay)


# ---- clipboard (text) ----
CF_UNICODETEXT = 13
user32.OpenClipboard.argtypes = [wt.HWND]
user32.GetClipboardData.restype = wt.HANDLE
user32.SetClipboardData.argtypes = [wt.UINT, wt.HANDLE]
kernel32.GlobalLock.argtypes = [wt.HGLOBAL]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [wt.HGLOBAL]
kernel32.GlobalAlloc.restype = wt.HGLOBAL


def _open_clipboard():
    for _ in range(20):
        if user32.OpenClipboard(None):
            return True
        time.sleep(0.03)
    return False


def get_clipboard_text() -> str:
    if not _open_clipboard():
        return ''
    try:
        h = user32.GetClipboardData(CF_UNICODETEXT)
        if not h:
            return ''
        p = kernel32.GlobalLock(h)
        try:
            return ctypes.wstring_at(p) if p else ''
        finally:
            kernel32.GlobalUnlock(h)
    finally:
        user32.CloseClipboard()


def set_clipboard_text(text: str) -> bool:
    if not _open_clipboard():
        return False
    try:
        user32.EmptyClipboard()
        data = (text + '\0').encode('utf-16-le')
        h = kernel32.GlobalAlloc(0x0002, len(data))
        p = kernel32.GlobalLock(h)
        ctypes.memmove(p, data, len(data))
        kernel32.GlobalUnlock(h)
        user32.SetClipboardData(CF_UNICODETEXT, h)
        return True
    finally:
        user32.CloseClipboard()


# ---- recycle bin ----
class _SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [('hwnd', wt.HWND), ('wFunc', wt.UINT), ('pFrom', wt.LPCWSTR), ('pTo', wt.LPCWSTR),
                ('fFlags', ctypes.c_ushort), ('fAnyOperationsAborted', wt.BOOL), ('hNameMappings', ctypes.c_void_p),
                ('lpszProgressTitle', wt.LPCWSTR)]


def send_to_recycle_bin(path: str) -> bool:
    op = _SHFILEOPSTRUCTW()
    op.wFunc = 3  # FO_DELETE
    op.pFrom = os.path.abspath(path) + '\0'
    op.fFlags = 0x0040 | 0x0010 | 0x0004 | 0x0400  # ALLOWUNDO | NOCONFIRMATION | SILENT | NOERRORUI
    res = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    return res == 0 and not op.fAnyOperationsAborted


# ---- battery ----
class _SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = [('ACLineStatus', ctypes.c_byte), ('BatteryFlag', ctypes.c_byte), ('BatteryLifePercent', ctypes.c_byte),
                ('SystemStatusFlag', ctypes.c_byte), ('BatteryLifeTime', wt.DWORD), ('BatteryFullLifeTime', wt.DWORD)]


def power_status() -> dict:
    s = _SYSTEM_POWER_STATUS()
    kernel32.GetSystemPowerStatus(ctypes.byref(s))
    pct = s.BatteryLifePercent & 0xFF
    return {'plugged_in': s.ACLineStatus == 1, 'battery_percent': None if pct == 255 else pct}


def idle_seconds() -> float:
    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [('cbSize', wt.UINT), ('dwTime', wt.DWORD)]
    li = LASTINPUTINFO()
    li.cbSize = ctypes.sizeof(li)
    user32.GetLastInputInfo(ctypes.byref(li))
    return (kernel32.GetTickCount() - li.dwTime) / 1000.0


class _RECT(ctypes.Structure):
    _fields_ = [('left', ctypes.c_long), ('top', ctypes.c_long), ('right', ctypes.c_long), ('bottom', ctypes.c_long)]


user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(_RECT)]
user32.IsZoomed.argtypes = [wt.HWND]


def window_rect(hwnd) -> tuple[int, int, int, int] | None:
    """(left, top, right, bottom) in physical pixels."""
    r = _RECT()
    if not user32.GetWindowRect(wt.HWND(hwnd), ctypes.byref(r)):
        return None
    return r.left, r.top, r.right, r.bottom


def is_maximized(hwnd) -> bool:
    return bool(user32.IsZoomed(wt.HWND(hwnd)))
