"""Proactive companion behaviour: reminders, overdue/due-soon nudges, morning brief, idle sleep."""
from __future__ import annotations

import time
from datetime import datetime, timedelta

from PySide6.QtCore import QObject, QTimer, Signal

from .tools import winapi


class Scheduler(QObject):
    # (kind, payload dict)
    notify = Signal(str, dict)
    idleChanged = Signal(str)   # 'sleepy' | 'asleep' | 'awake'

    def __init__(self, settings, store, parent=None):
        super().__init__(parent)
        self.s, self.store = settings, store
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.nudge_times: list[float] = []
        self.idle_state = 'awake'
        self.started = time.monotonic()

    def start(self):
        self.timer.start(15000)
        QTimer.singleShot(4000, self.tick)

    # ---- helpers ----
    def quiet_now(self) -> bool:
        a, b = self.s.get('notifications.quiet_hours', [23, 7])
        h = datetime.now().hour
        return (a <= h or h < b) if a > b else (a <= h < b)

    def _can_nudge(self) -> bool:
        if not self.s.get('notifications.proactive', True) or self.quiet_now():
            return False
        now = time.monotonic()
        self.nudge_times = [t for t in self.nudge_times if now - t < 3600]
        return len(self.nudge_times) < int(self.s.get('notifications.max_nudges_per_hour', 3))

    def _nudged(self):
        self.nudge_times.append(time.monotonic())

    @staticmethod
    def next_due(due: str, repeat: str) -> str | None:
        d = datetime.strptime(due, '%Y-%m-%d %H:%M')
        now = datetime.now()
        step = {'daily': timedelta(days=1), 'weekly': timedelta(days=7), 'weekdays': timedelta(days=1)}.get(repeat)
        if not step:
            return None
        while d <= now or (repeat == 'weekdays' and d.weekday() >= 5):
            d += step
        return d.strftime('%Y-%m-%d %H:%M')

    # ---- main loop ----
    def tick(self):
        now = datetime.now()
        stamp = now.strftime('%Y-%m-%d %H:%M')
        # 1. reminders (always delivered, even in quiet hours: the user asked for them)
        if self.s.get('notifications.reminders', True):
            for r in self.store.due_reminders(stamp):
                nd = self.next_due(r['due'], r['repeat']) if r['repeat'] else None
                self.store.set_reminder_status(r['id'], 'fired', new_due=nd)
                self.notify.emit('reminder', r)
        # 2. overdue and due-soon tasks
        if self.s.get('notifications.overdue_checks', True):
            for t in self.store.overdue_tasks(stamp):
                due = t['due'] if len(t['due']) > 10 else t['due'] + ' 23:59'
                if due >= stamp:
                    continue  # a date-only task isn't overdue until the day ends
                if self._can_nudge():
                    self.store.mark_overdue_notified(t['id'])
                    self._nudged()
                    self.notify.emit('overdue', t)
            soon = (now + timedelta(minutes=60)).strftime('%Y-%m-%d %H:%M')
            for t in self.store.list_tasks('open'):
                due = t.get('due') or ''
                if len(due) > 10 and stamp <= due <= soon and not self.store.kv_get(f'soon_{t["id"]}_{due}'):
                    if self._can_nudge():
                        self.store.kv_set(f'soon_{t["id"]}_{due}', 1)
                        self._nudged()
                        self.notify.emit('due_soon', t)
        # 3. morning brief: first activity after 6:00 each day
        today = now.strftime('%Y-%m-%d')
        idle = winapi.idle_seconds()
        if (self.s.get('notifications.morning_brief', True) and now.hour >= 6 and not self.quiet_now()
                and self.store.kv_get('brief_day') != today and idle < 60 and time.monotonic() - self.started > 20):
            self.store.kv_set('brief_day', today)
            tasks = [t for t in self.store.list_tasks('open') if not t['due'] or t['due'][:10] <= today]
            rem = [r for r in self.store.list_reminders('pending') if r['due'][:10] == today]
            self.notify.emit('brief', {'tasks': tasks, 'reminders': rem})
        # 4. idle -> sleepy -> asleep, activity -> awake
        mins = int(self.s.get('character.idle_sleep_minutes', 20))
        if mins > 0:
            if idle > mins * 60 * 2 and self.idle_state != 'asleep':
                self.idle_state = 'asleep'
                self.idleChanged.emit('asleep')
            elif mins * 60 < idle <= mins * 60 * 2 and self.idle_state == 'awake':
                self.idle_state = 'sleepy'
                self.idleChanged.emit('sleepy')
            elif idle < 20 and self.idle_state != 'awake':
                self.idle_state = 'awake'
                self.idleChanged.emit('awake')
