"""File and folder tools."""
from __future__ import annotations

import os
import re
import string
import time
import zipfile
from pathlib import Path

from . import winapi
from .registry import ToolResult, tool

SKIP_DIRS = {'node_modules', '.git', '__pycache__', '.venv', 'venv', 'appdata', '$recycle.bin', 'system volume information',
             'windows', 'program files', 'program files (x86)', 'programdata', '.cache', 'site-packages', 'dist', 'build', '.idea'}
TEXT_EXT = {'.txt', '.md', '.py', '.js', '.ts', '.tsx', '.jsx', '.json', '.csv', '.html', '.css', '.java', '.c', '.cpp', '.h', '.cs',
            '.go', '.rs', '.rb', '.php', '.sql', '.yaml', '.yml', '.xml', '.ini', '.cfg', '.toml', '.log', '.bat', '.ps1', '.sh',
            '.kt', '.swift', '.dart', '.r', '.m', '.ipynb', '.tex', '.env.example', '.gitignore', '.vue', '.svelte'}


def search_roots(ctx) -> list[Path]:
    home = Path.home()
    roots = [home / 'Desktop', home / 'Documents', home / 'Downloads', home / 'OneDrive', home]
    roots += [Path(p) for p in (ctx.settings.get('search_roots') or [])]
    sysdrive = os.environ.get('SystemDrive', 'C:').upper()
    for letter in string.ascii_uppercase[2:]:
        d = f'{letter}:'
        if d != sysdrive and os.path.exists(d + '\\'):
            roots.append(Path(d + '\\'))
    seen, out = set(), []
    for r in roots:
        if r.exists() and str(r).lower() not in seen:
            seen.add(str(r).lower())
            out.append(r)
    return out


def _walk(root: Path, max_depth: int, deadline: float):
    """Breadth-first, so shallow folders (where projects usually are) are seen first."""
    from collections import deque
    stack = deque([(root, 0)])
    while stack:
        if time.monotonic() > deadline:
            return
        d, depth = stack.popleft()
        try:
            with os.scandir(d) as it:
                for e in it:
                    yield e, depth
                    if e.is_dir(follow_symlinks=False) and depth < max_depth and e.name.lower() not in SKIP_DIRS and not e.name.startswith('.'):
                        stack.append((Path(e.path), depth + 1))
        except (PermissionError, OSError):
            continue


def find(ctx, query: str, kind: str = 'any', folder: str | None = None, limit: int = 20, max_depth: int = 5, seconds: float = 8.0):
    q = query.lower().strip()
    words = [w for w in re.split(r'\s+', q) if w]
    roots = [Path(folder)] if folder else search_roots(ctx)
    hits = []
    seen = set()
    per_root = max(1.5, seconds / max(1, len(roots)))  # every root gets its own time budget
    for root in roots:
        deadline = time.monotonic() + per_root
        for e, depth in _walk(root, max_depth if not folder else 8, deadline):
            name = e.name.lower()
            if not all(w in name for w in words):
                continue
            is_dir = e.is_dir(follow_symlinks=False)
            if (kind == 'folder' and not is_dir) or (kind == 'file' and is_dir):
                continue
            if e.path.lower() in seen:
                continue
            seen.add(e.path.lower())
            stem = name if is_dir else os.path.splitext(name)[0]
            score = (0 if stem == q else 1 if stem.startswith(q) else 2, depth, len(name))
            try:
                mtime = e.stat().st_mtime
            except OSError:
                mtime = 0
            hits.append((score, -mtime, e.path, is_dir))
        if len(hits) >= limit * 3:
            break
    hits.sort()
    return [(p, d) for _, _, p, d in hits[:limit]]


@tool('find_files', 'Find files or folders by name on this PC (Desktop, Documents, Downloads, home and other drives). Use for "open my X project", "find my CV".',
      {'query': {'type': 'string', 'description': 'Words in the file or folder name'},
       'kind': {'type': 'string', 'enum': ['any', 'file', 'folder']},
       'folder': {'type': 'string', 'description': 'Only search inside this folder (optional)'}},
      ['query'], permission='files_read', status='Searching files')
def find_files(ctx, query: str, kind: str = 'any', folder: str | None = None):
    res = find(ctx, query, kind, folder)
    if not res:
        return ToolResult(f'Nothing named like "{query}" was found.', ok=False)
    return '\n'.join(f"{'[folder]' if d else '[file]  '} {p}" for p, d in res)


@tool('open_path', 'Open a file with its default app, or open a folder in File Explorer. For code project folders, set with="vscode" to open in VS Code.',
      {'path': {'type': 'string'}, 'with': {'type': 'string', 'enum': ['default', 'vscode', 'explorer']}},
      ['path'], permission='files_read', status='Opening')
def open_path(ctx, path: str, **kw):
    how = kw.get('with', 'default')
    p = Path(os.path.expandvars(os.path.expanduser(path)))
    if not p.exists():
        return ToolResult(f'{p} does not exist.', ok=False)
    if how == 'vscode':
        import shutil, subprocess
        code = shutil.which('code') or shutil.which('code.cmd')
        if not code:
            return ToolResult('VS Code (the "code" command) is not installed or not on PATH.', ok=False)
        subprocess.Popen([code, str(p)], creationflags=0x08000000)
        return f'Opened {p} in VS Code.'
    if how == 'explorer' and p.is_file():
        import subprocess
        subprocess.Popen(['explorer', '/select,', str(p)])
        return f'Showed {p.name} in File Explorer.'
    os.startfile(str(p))
    return f'Opened {p}.'


def extract_text(p: Path) -> str:
    ext = p.suffix.lower()
    if ext == '.pdf':
        from pypdf import PdfReader
        reader = PdfReader(str(p))
        return '\n\n'.join(f'[Page {i + 1}]\n' + (pg.extract_text() or '') for i, pg in enumerate(reader.pages))
    if ext in ('.docx', '.pptx', '.xlsx'):
        with zipfile.ZipFile(p) as z:
            if ext == '.docx':
                names = ['word/document.xml']
            elif ext == '.pptx':
                names = sorted([n for n in z.namelist() if re.match(r'ppt/slides/slide\d+\.xml', n)], key=lambda n: int(re.findall(r'\d+', n)[0]))
            else:
                names = ['xl/sharedStrings.xml']
            parts = []
            for n in names:
                if n in z.namelist():
                    xml = z.read(n).decode('utf-8', 'ignore')
                    xml = re.sub(r'</w:p>|</a:p>|</si>', '\n', xml)
                    parts.append(re.sub(r'<[^>]+>', '', xml))
            return '\n'.join(parts)
    raw = p.read_bytes()
    for enc in ('utf-8-sig', 'utf-16', 'cp1256', 'latin-1'):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode('utf-8', 'ignore')


@tool('read_file', 'Read a document or code file and return its text (txt, md, code, csv, json, pdf, docx, pptx). Images are shown to you directly.',
      {'path': {'type': 'string'}, 'max_chars': {'type': 'integer', 'description': 'Default 20000'},
       'offset': {'type': 'integer', 'description': 'Character offset to start from'}},
      ['path'], permission='files_read', status='Reading file')
def read_file(ctx, path: str, max_chars: int = 20000, offset: int = 0):
    p = Path(os.path.expandvars(os.path.expanduser(path)))
    if not p.exists() or not p.is_file():
        return ToolResult(f'File not found: {p}', ok=False)
    if p.suffix.lower() in ('.png', '.jpg', '.jpeg', '.webp', '.gif'):
        from PySide6.QtGui import QImage
        from PySide6.QtCore import QBuffer, QIODevice
        img = QImage(str(p))
        if img.width() > 1600:
            img = img.scaledToWidth(1600)
        buf = QBuffer(); buf.open(QIODevice.WriteOnly); img.save(buf, 'PNG')
        return ToolResult(f'Image {p.name} ({img.width()}x{img.height()})', image_png=bytes(buf.data()))
    if p.stat().st_size > 60 * 1024 * 1024:
        return ToolResult('That file is larger than 60 MB; too big to read.', ok=False)
    text = extract_text(p)[offset:]
    max_chars = max(1000, min(max_chars, 80000))
    head = f'File: {p}  ({len(text):,} characters)\n\n'
    if len(text) > max_chars:
        return head + text[:max_chars] + f'\n\n[Truncated: showing {max_chars:,} of {len(text):,} characters. Read more with offset={offset + max_chars}.]'
    return head + text


@tool('search_in_files', 'Search for a word or phrase inside a document, or inside all text/code/PDF files in a folder. Returns matching lines.',
      {'query': {'type': 'string'}, 'path': {'type': 'string', 'description': 'A file or a folder'}},
      ['query', 'path'], permission='files_read', status='Searching inside files')
def search_in_files(ctx, query: str, path: str):
    p = Path(os.path.expandvars(os.path.expanduser(path)))
    if not p.exists():
        return ToolResult(f'{p} does not exist.', ok=False)
    files = [p] if p.is_file() else [Path(e.path) for e, _ in _walk(p, 6, time.monotonic() + 10) if e.is_file() and (Path(e.name).suffix.lower() in TEXT_EXT | {'.pdf', '.docx', '.pptx'})]
    q = query.lower()
    out, n = [], 0
    for f in files[:400]:
        try:
            if f.stat().st_size > 20 * 1024 * 1024:
                continue
            lines = extract_text(f).splitlines()
        except Exception:
            continue
        for i, line in enumerate(lines):
            if q in line.lower():
                out.append(f'{f}:{i + 1}: {line.strip()[:220]}')
                n += 1
                if n >= 60:
                    break
        if n >= 60:
            break
    return '\n'.join(out) if out else f'"{query}" was not found in {p}.'


@tool('save_note', "Save text (a plan, summary, list, draft) as a Markdown file in Documents\\Quptan and optionally open it.",
      {'title': {'type': 'string'}, 'content': {'type': 'string', 'description': 'Markdown content'},
       'open_after': {'type': 'boolean'}}, ['title', 'content'], permission='files_write', status='Saving note')
def save_note(ctx, title: str, content: str, open_after: bool = True):
    from ..config import NOTES_DIR
    NOTES_DIR.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r'[<>:"/\\|?*]+', '', title).strip()[:80] or 'note'
    path = NOTES_DIR / f'{safe}.md'
    i = 2
    while path.exists():
        path = NOTES_DIR / f'{safe} ({i}).md'
        i += 1
    path.write_text(f'# {title}\n\n{content}\n', encoding='utf-8')
    if open_after:
        os.startfile(str(path))
    return f'Saved to {path}' + (' and opened it.' if open_after else '.')


def _confirm_recycle(args):
    return f'Move "{args.get("path")}" to the Recycle Bin?'


@tool('move_to_recycle_bin', 'Delete a file or folder by moving it to the Recycle Bin (it can be restored). Always asks the user first.',
      {'path': {'type': 'string'}}, ['path'], permission='files_write', confirm=_confirm_recycle, status='Deleting')
def move_to_recycle_bin(ctx, path: str):
    p = Path(os.path.expandvars(os.path.expanduser(path)))
    if not p.exists():
        return ToolResult(f'{p} does not exist.', ok=False)
    home_drive = Path.home().anchor.lower()
    if str(p.resolve()).lower() in (home_drive, str(Path.home()).lower(), 'c:\\windows'):
        return ToolResult('Refusing to delete a drive root, the home folder or Windows.', ok=False)
    ok = winapi.send_to_recycle_bin(str(p))
    return f'Moved {p} to the Recycle Bin.' if ok else ToolResult(f'Could not delete {p}.', ok=False)
