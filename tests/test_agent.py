"""Agent loop against a scripted fake provider (no network, no key)."""
import sys, tempfile, time, threading
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from quptan.config import Settings
from quptan.storage import Store
from quptan.brain import agent as agent_mod
from quptan.brain.providers import Turn, ToolCall

class FakeProvider:
    name = 'fake'
    def __init__(self, script): self.script = list(script); self.seen = []
    def new_history(self): return []
    def add_user(self, h, text, images=None): h.append({'role': 'user', 'content': text})
    def complete(self, system, h, tools):
        self.seen.append([t.name for t in tools])
        t = self.script.pop(0); h.append({'role': 'assistant', 'content': t.text}); return t
    def add_tool_results(self, h, results):
        for c, r in results: h.append({'role': 'tool', 'content': r.text, 'ok': r.ok})
    def needs_continue(self, t): return False

class Events:
    def __init__(self, approve): self.log = []; self.approve = approve; self.done = threading.Event()
    def thinking(self): self.log.append(('thinking',))
    def narrate(self, t, e): self.log.append(('narrate', t, e))
    def tool_started(self, n, label, a): self.log.append(('start', n))
    def tool_finished(self, n, ok, t): self.log.append(('end', n, ok))
    def reply(self, t, e): self.log.append(('reply', t, e)); self.done.set()
    def error(self, t): self.log.append(('error', t)); self.done.set()
    def confirm(self, q): self.log.append(('confirm', q)); return self.approve

class Bridge:
    def data_changed(self): pass

def run(script, approve=False):
    tmp = tempfile.mkdtemp()
    s = Settings(Path(tmp) / 's.json'); st = Store(Path(tmp) / 'db')
    fp = FakeProvider(script)
    agent_mod.make_provider = lambda settings, key: fp
    ev = Events(approve)
    a = agent_mod.Agent(s, st, Bridge(), ev, lambda p: 'k')
    a.ask('please add a task and delete C:/nope/file.txt')
    assert ev.done.wait(10)
    return ev, st, fp, tmp

def test_tool_loop_and_confirmation_declined():
    ev, st, fp, tmp = run([
        Turn(text='[thinking] On it.', tool_calls=[ToolCall('1', 'add_task', {'title': 'Buy milk'}), ToolCall('2', 'move_to_recycle_bin', {'path': 'C:/nope/file.txt'})]),
        Turn(text='[excited] Added it. I left the file alone.')])
    kinds = [e[0] for e in ev.log]
    assert kinds[0] == 'thinking'
    assert ('start', 'add_task') in ev.log and ('end', 'add_task', True) in ev.log
    assert any(e[0] == 'confirm' and 'Recycle Bin' in e[1] for e in ev.log)
    assert ('start', 'move_to_recycle_bin') not in ev.log   # never ran
    assert ev.log[-1] == ('reply', 'Added it. I left the file alone.', 'excited')
    assert st.list_tasks()[0]['title'] == 'Buy milk'
    assert [r['role'] for r in st.recent()] == ['user', 'assistant']

def test_confirmation_approved_runs_tool():
    p = Path(tempfile.mkdtemp()) / 'trash_me.txt'; p.write_text('x')
    ev, st, fp, tmp = run([
        Turn(text='', tool_calls=[ToolCall('1', 'move_to_recycle_bin', {'path': str(p)})]),
        Turn(text='[happy] Deleted.')], approve=True)
    assert ('end', 'move_to_recycle_bin', True) in ev.log, ev.log
    assert not p.exists()

def test_disabled_permission_hides_tool():
    tmp = tempfile.mkdtemp()
    s = Settings(Path(tmp) / 's.json'); s.set('permissions.shell', False)
    fp = FakeProvider([Turn(text='', tool_calls=[ToolCall('1', 'run_powershell', {'command': 'dir', 'reason': 'x'})]), Turn(text='[sad] Shell is off.')])
    agent_mod.make_provider = lambda settings, key: fp
    ev = Events(True)
    a = agent_mod.Agent(s, Store(Path(tmp) / 'db'), Bridge(), ev, lambda p: 'k')
    a.ask('run dir'); assert ev.done.wait(10)
    assert 'run_powershell' not in fp.seen[0]
    assert not any(e[0] == 'confirm' for e in ev.log)
    assert ev.log[-1][2] == 'sad'

if __name__ == '__main__':
    for n, f in list(globals().items()):
        if n.startswith('test_'):
            f(); print('PASS', n)
