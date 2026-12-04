r"""Direct tests of the tool layer (no AI). Run: .venv\Scripts\python -m pytest tests -q  (or python tests/test_tools.py)"""
import sys, tempfile, os, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from quptan.config import Settings
from quptan.storage import Store
from quptan.tools import ToolContext, run_tool, REGISTRY, available_tools

class Bridge:
    def __init__(self): self.calls=[]
    def data_changed(self): pass
    def capture_screen(self): return b'\x89PNG fake'
    def character_action(self, a, w): self.calls.append((a,w)); return f'ok {a} {w}'

def make_ctx(tmp):
    s = Settings(Path(tmp)/'s.json')
    return ToolContext(s, Store(Path(tmp)/'db.sqlite'), Bridge())

def test_productivity():
    with tempfile.TemporaryDirectory() as tmp:
        ctx = make_ctx(tmp)
        r = run_tool(ctx, 'add_task', {'title': 'Study agents', 'due': '2030-01-02 10:00', 'priority': 'high', 'project': 'AI'})
        assert r.ok and '#1' in r.text, r.text
        assert 'Study agents' in run_tool(ctx, 'list_tasks', {}).text
        r = run_tool(ctx, 'complete_task', {'task_id': 1}); assert r.ok and r.emotion == 'excited'
        assert run_tool(ctx, 'list_tasks', {'status': 'open'}).text.startswith('The to-do list is empty')
        assert not run_tool(ctx, 'add_task', {'title': 'x', 'due': 'tomorrow'}).ok
        assert run_tool(ctx, 'add_reminder', {'text': 'Interview', 'when': '2030-05-01 09:30'}).ok
        assert not run_tool(ctx, 'add_reminder', {'text': 'past', 'when': '2001-01-01 09:30'}).ok
        assert 'Interview' in run_tool(ctx, 'list_reminders', {}).text
        assert run_tool(ctx, 'remember', {'fact': 'Prefers tea'}).ok
        assert ctx.store.memories()[0]['fact'] == 'Prefers tea'
        ctx.store.db.close()

def test_files_and_system():
    with tempfile.TemporaryDirectory() as tmp:
        ctx = make_ctx(tmp)
        p = Path(tmp)/'QuptanProbe_notes.txt'; p.write_text('alpha\nthe secret word is banana\n', encoding='utf-8')
        r = run_tool(ctx, 'find_files', {'query': 'QuptanProbe', 'folder': tmp}); assert r.ok and 'QuptanProbe_notes.txt' in r.text, r.text
        r = run_tool(ctx, 'read_file', {'path': str(p)}); assert 'banana' in r.text
        r = run_tool(ctx, 'search_in_files', {'query': 'banana', 'path': tmp}); assert ':2:' in r.text, r.text
        r = run_tool(ctx, 'read_file', {'path': str(Path(__file__).resolve().parent.parent / 'assets' / 'quptan_source.png')}); assert r.image_png
        assert 'Now:' in run_tool(ctx, 'system_info', {}).text
        assert run_tool(ctx, 'list_windows', {}).ok
        assert run_tool(ctx, 'character', {'action': 'move', 'where': 'cursor'}).text == 'ok move cursor'
        # permissions enforced in code
        ctx.settings.set('permissions.screen', False)
        assert not run_tool(ctx, 'look_at_screen', {'reason': 't'}).ok
        assert 'look_at_screen' not in [t.name for t in available_tools(ctx.settings)]
        ctx.store.db.close()

def test_pdf_and_docx():
    with tempfile.TemporaryDirectory() as tmp:
        ctx = make_ctx(tmp)
        from pypdf import PdfWriter
        # docx minimal
        import zipfile
        d = Path(tmp)/'t.docx'
        with zipfile.ZipFile(d, 'w') as z:
            z.writestr('word/document.xml', '<w:document><w:body><w:p><w:r><w:t>Hello docx world</w:t></w:r></w:p></w:body></w:document>')
        assert 'Hello docx world' in run_tool(ctx, 'read_file', {'path': str(d)}).text
        ctx.store.db.close()

def test_web():
    with tempfile.TemporaryDirectory() as tmp:
        ctx = make_ctx(tmp)
        r = run_tool(ctx, 'read_webpage', {'url': 'https://example.com'})
        assert r.ok and 'Example Domain' in r.text, r.text[:300]
        ctx.store.db.close()

def test_app_resolution():
    from quptan.tools.apps import resolve_app
    assert resolve_app('notepad')
    assert resolve_app('calculator')
    assert resolve_app('definitely-not-an-app-xyz') is None

if __name__ == '__main__':
    for n, f in list(globals().items()):
        if n.startswith('test_'):
            t = time.time(); f(); print('PASS', n, f'{time.time()-t:.1f}s')
