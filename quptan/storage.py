"""SQLite store: tasks, reminders, memory facts and conversation transcript."""
from __future__ import annotations

import sqlite3
import threading
from datetime import datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks(
  id INTEGER PRIMARY KEY, title TEXT NOT NULL, notes TEXT DEFAULT '', due TEXT, priority TEXT DEFAULT 'normal',
  status TEXT DEFAULT 'open', project TEXT DEFAULT '', created TEXT, completed TEXT, overdue_notified INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS reminders(
  id INTEGER PRIMARY KEY, text TEXT NOT NULL, due TEXT NOT NULL, repeat TEXT DEFAULT '', status TEXT DEFAULT 'pending',
  created TEXT, fired TEXT);
CREATE TABLE IF NOT EXISTS memory(
  id INTEGER PRIMARY KEY, fact TEXT NOT NULL, category TEXT DEFAULT 'general', created TEXT);
CREATE TABLE IF NOT EXISTS transcript(
  id INTEGER PRIMARY KEY, role TEXT, text TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS music_moods(key TEXT PRIMARY KEY, data TEXT, created TEXT);
"""


def now_iso() -> str:
    return datetime.now().replace(microsecond=0).isoformat(sep=' ')


class Store:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.RLock()
        self.db = sqlite3.connect(str(self.path), check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        with self._lock:
            self.db.executescript(SCHEMA)
            self.db.commit()

    def _q(self, sql, args=()):
        with self._lock:
            cur = self.db.execute(sql, args)
            self.db.commit()
            return cur

    def rows(self, sql, args=()):
        with self._lock:
            return [dict(r) for r in self.db.execute(sql, args).fetchall()]

    # ---- tasks ----
    def add_task(self, title, due=None, priority='normal', notes='', project=''):
        cur = self._q('INSERT INTO tasks(title,due,priority,notes,project,created) VALUES(?,?,?,?,?,?)',
                      (title, due, priority, notes, project, now_iso()))
        return cur.lastrowid

    def list_tasks(self, status='open'):
        if status == 'all':
            return self.rows("SELECT * FROM tasks ORDER BY status, COALESCE(due,'9999'), id")
        return self.rows("SELECT * FROM tasks WHERE status=? ORDER BY COALESCE(due,'9999'), id", (status,))

    def get_task(self, task_id):
        r = self.rows('SELECT * FROM tasks WHERE id=?', (task_id,))
        return r[0] if r else None

    def update_task(self, task_id, **fields):
        allowed = {k: v for k, v in fields.items() if k in ('title', 'due', 'priority', 'notes', 'project', 'status') and v is not None}
        if not allowed:
            return False
        if allowed.get('status') == 'done':
            allowed['completed'] = now_iso()
        if 'due' in allowed:
            allowed['overdue_notified'] = 0
        sets = ', '.join(f'{k}=?' for k in allowed)
        return self._q(f'UPDATE tasks SET {sets} WHERE id=?', (*allowed.values(), task_id)).rowcount > 0

    def delete_task(self, task_id):
        return self._q('DELETE FROM tasks WHERE id=?', (task_id,)).rowcount > 0

    def overdue_tasks(self, now: str):
        return self.rows("SELECT * FROM tasks WHERE status='open' AND due IS NOT NULL AND due<>'' AND due < ? AND overdue_notified=0", (now,))

    def mark_overdue_notified(self, task_id):
        self._q('UPDATE tasks SET overdue_notified=1 WHERE id=?', (task_id,))

    # ---- reminders ----
    def add_reminder(self, text, due, repeat=''):
        return self._q('INSERT INTO reminders(text,due,repeat,created) VALUES(?,?,?,?)', (text, due, repeat, now_iso())).lastrowid

    def list_reminders(self, status='pending'):
        if status == 'all':
            return self.rows('SELECT * FROM reminders ORDER BY due')
        return self.rows('SELECT * FROM reminders WHERE status=? ORDER BY due', (status,))

    def due_reminders(self, now: str):
        return self.rows("SELECT * FROM reminders WHERE status='pending' AND due <= ?", (now,))

    def set_reminder_status(self, rid, status, new_due=None):
        if new_due:
            self._q('UPDATE reminders SET due=?, fired=? WHERE id=?', (new_due, now_iso(), rid))
        else:
            self._q('UPDATE reminders SET status=?, fired=? WHERE id=?', (status, now_iso(), rid))

    def cancel_reminder(self, rid):
        return self._q("UPDATE reminders SET status='cancelled' WHERE id=? AND status='pending'", (rid,)).rowcount > 0

    # ---- memory ----
    def remember(self, fact, category='general'):
        existing = self.rows('SELECT id FROM memory WHERE lower(fact)=lower(?)', (fact,))
        if existing:
            return existing[0]['id']
        return self._q('INSERT INTO memory(fact,category,created) VALUES(?,?,?)', (fact, category, now_iso())).lastrowid

    def memories(self):
        return self.rows('SELECT * FROM memory ORDER BY id')

    def forget(self, mem_id):
        return self._q('DELETE FROM memory WHERE id=?', (mem_id,)).rowcount > 0

    def clear_memory(self):
        self._q('DELETE FROM memory')

    # ---- transcript ----
    def log(self, role, text):
        self._q('INSERT INTO transcript(role,text,created) VALUES(?,?,?)', (role, text, now_iso()))

    def recent(self, n=20):
        rows = self.rows('SELECT role,text,created FROM transcript ORDER BY id DESC LIMIT ?', (n,))
        return list(reversed(rows))

    def clear_transcript(self):
        self._q('DELETE FROM transcript')

    # ---- song mood cache ----
    def song_mood(self, key):
        r = self.rows('SELECT data FROM music_moods WHERE key=?', (key,))
        return r[0]['data'] if r else None

    def save_song_mood(self, key, data):
        self._q('INSERT INTO music_moods(key,data,created) VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET data=excluded.data', (key, data, now_iso()))

    # ---- kv ----
    def kv_get(self, k, default=None):
        r = self.rows('SELECT v FROM kv WHERE k=?', (k,))
        return r[0]['v'] if r else default

    def kv_set(self, k, v):
        self._q('INSERT INTO kv(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v', (k, str(v)))
