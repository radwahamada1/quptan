"""Browser and web tools."""
from __future__ import annotations

import os
import re
import subprocess
import time
import urllib.parse
from html.parser import HTMLParser

import httpx

from . import winapi
from .apps import chrome_path
from .registry import ToolResult, tool

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36 Quptan'
SEARCH = {
    'google': 'https://www.google.com/search?q={}',
    'youtube': 'https://www.youtube.com/results?search_query={}',
    'bing': 'https://www.bing.com/search?q={}',
    'duckduckgo': 'https://duckduckgo.com/?q={}',
    'github': 'https://github.com/search?q={}',
    'scholar': 'https://scholar.google.com/scholar?q={}',
    'maps': 'https://www.google.com/maps/search/{}',
}


def _norm_url(url: str) -> str:
    url = url.strip()
    if not re.match(r'^[a-zA-Z][a-zA-Z0-9+.-]*://', url):
        url = 'https://' + url
    if urllib.parse.urlparse(url).scheme not in ('http', 'https'):
        raise ValueError('Only http and https links can be opened.')
    return url


def open_in_browser(url: str, new_window=False):
    chrome = chrome_path()
    if chrome:
        args = [chrome] + (['--new-window'] if new_window else []) + [url]
        subprocess.Popen(args, creationflags=0x08000000)
        return 'Chrome'
    os.startfile(url)
    return 'your default browser'


@tool('open_url', 'Open a website or link in a new browser tab (Chrome if installed).',
      {'url': {'type': 'string'}, 'new_window': {'type': 'boolean', 'description': 'Open in a new window instead of a tab'}},
      ['url'], permission='browser', status='Opening link')
def open_url(ctx, url: str, new_window: bool = False):
    u = _norm_url(url)
    where = open_in_browser(u, new_window)
    return f'Opened {u} in {where}.'


@tool('web_search', 'Search the web in a new browser tab so the user sees the results. Use engine "youtube" for videos, "maps" for places.',
      {'query': {'type': 'string'}, 'engine': {'type': 'string', 'enum': list(SEARCH)}}, ['query'], permission='browser', status='Searching')
def web_search(ctx, query: str, engine: str = 'google'):
    url = SEARCH.get(engine, SEARCH['google']).format(urllib.parse.quote_plus(query))
    where = open_in_browser(url)
    return f'Opened a {engine} search for "{query}" in {where}.'


class _TextExtractor(HTMLParser):
    SKIP = {'script', 'style', 'noscript', 'svg', 'head', 'template', 'iframe'}
    BLOCK = {'p', 'div', 'br', 'li', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'tr', 'section', 'article', 'header', 'footer', 'pre', 'blockquote'}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.skip, self.title, self._in_title = [], 0, '', False

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        if tag == 'title':
            self._in_title = True
        if tag in self.BLOCK:
            self.out.append('\n')
        if tag in ('h1', 'h2', 'h3'):
            self.out.append('## ')
        if tag == 'li':
            self.out.append('- ')

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        if tag == 'title':
            self._in_title = False
        if tag in self.BLOCK:
            self.out.append('\n')

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self.skip:
            self.out.append(data)


def page_text(url: str) -> tuple[str, str]:
    with httpx.Client(follow_redirects=True, timeout=20, headers={'User-Agent': UA}) as c:
        r = c.get(url)
        r.raise_for_status()
        ctype = r.headers.get('content-type', '')
        if 'pdf' in ctype:
            import io
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(r.content))
            return url, '\n'.join((p.extract_text() or '') for p in reader.pages)
        if 'html' not in ctype and 'xml' not in ctype:
            return url, r.text
        p = _TextExtractor()
        p.feed(r.text)
        text = re.sub(r'[ \t\r\f\v]+', ' ', ''.join(p.out))
        text = re.sub(r'\n\s*\n+', '\n\n', text).strip()
        return p.title.strip(), text


def _clip(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    return text[:max_chars] + f'\n\n[Truncated: showing {max_chars:,} of {len(text):,} characters. Ask for more with a larger max_chars or a later offset.]'


@tool('read_webpage', 'Download a web page (or online PDF) and return its readable text, to summarize or answer questions about it.',
      {'url': {'type': 'string'}, 'max_chars': {'type': 'integer', 'description': 'Default 15000'},
       'offset': {'type': 'integer', 'description': 'Start reading at this character (for long pages)'}},
      ['url'], permission='browser', status='Reading page')
def read_webpage(ctx, url: str, max_chars: int = 15000, offset: int = 0):
    title, text = page_text(_norm_url(url))
    return f'Title: {title}\nURL: {url}\n\n' + _clip(text[offset:], max(1000, min(max_chars, 60000)))


@tool('read_current_browser_page', "Read the page open in the user's browser right now (Chrome/Edge): grabs the address from the active tab and returns the page text.",
      {'max_chars': {'type': 'integer'}}, [], permission='browser', status='Reading your browser tab')
def read_current_browser_page(ctx, max_chars: int = 15000):
    wins = [w for w in winapi.list_windows() if w['process'].lower() in ('chrome.exe', 'msedge.exe', 'brave.exe', 'firefox.exe')]
    last = ctx.extra.get('last_user_window') or {}
    target = next((w for w in wins if w['hwnd'] == last.get('hwnd')), wins[0] if wins else None)
    if not target:
        return ToolResult('No browser window is open.', ok=False)
    old_clip = winapi.get_clipboard_text()
    winapi.focus_window(target['hwnd'])
    time.sleep(0.25)
    if winapi.active_window().get('hwnd') != target['hwnd']:
        return ToolResult("Couldn't bring the browser to the front, so I didn't touch the keyboard. Ask the user for the link instead.", ok=False)
    winapi.set_clipboard_text('')
    winapi.press('ctrl', 'l')
    time.sleep(0.12)
    winapi.press('ctrl', 'c')
    time.sleep(0.15)
    winapi.press('esc')
    url = winapi.get_clipboard_text().strip()
    winapi.set_clipboard_text(old_clip)
    if not url.startswith('http'):
        return ToolResult(f"Couldn't read the address of the tab \"{target['title']}\".", ok=False)
    title, text = page_text(url)
    return f'Tab: {target["title"]}\nURL: {url}\n\n' + _clip(text, max(1000, min(max_chars, 60000)))
