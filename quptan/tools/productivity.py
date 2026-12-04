"""Tasks, reminders, memory."""
from __future__ import annotations

from datetime import datetime

from .registry import ToolResult, tool


def _dt(value: str | None, field='due') -> str | None:
    if not value:
        return None
    v = value.strip().replace('T', ' ')
    try:
        d = datetime.fromisoformat(v)
    except ValueError:
        raise ValueError(f'{field} must look like "2026-12-01 14:30" or "2026-12-01", got "{value}"')
    if len(v) <= 10:
        return d.strftime('%Y-%m-%d')
    return d.strftime('%Y-%m-%d %H:%M')


def _fmt_task(t):
    due = f" — due {t['due']}" if t.get('due') else ''
    pr = f" [{t['priority']}]" if t.get('priority') and t['priority'] != 'normal' else ''
    proj = f" ({t['project']})" if t.get('project') else ''
    done = ' ✓' if t['status'] == 'done' else ''
    return f"#{t['id']} {t['title']}{proj}{pr}{due}{done}"


@tool('add_task', 'Add a task to the to-do list. For a plan, call this once per step with its own due date.',
      {'title': {'type': 'string'}, 'due': {'type': 'string', 'description': 'Local date or date-time "YYYY-MM-DD" / "YYYY-MM-DD HH:MM"'},
       'priority': {'type': 'string', 'enum': ['low', 'normal', 'high']}, 'notes': {'type': 'string'},
       'project': {'type': 'string', 'description': 'Group name, e.g. "AI Agents study plan"'}},
      ['title'], status='Adding task')
def add_task(ctx, title: str, due: str | None = None, priority: str = 'normal', notes: str = '', project: str = ''):
    tid = ctx.store.add_task(title.strip(), _dt(due), priority, notes, project)
    ctx.bridge.data_changed()
    return f'Added task #{tid}: {title}' + (f' (due {_dt(due)})' if due else '')


@tool('list_tasks', 'List tasks on the to-do list.', {'status': {'type': 'string', 'enum': ['open', 'done', 'all']}}, [])
def list_tasks(ctx, status: str = 'open'):
    rows = ctx.store.list_tasks(status)
    if not rows:
        return 'The to-do list is empty.' if status != 'done' else 'No completed tasks yet.'
    return '\n'.join(_fmt_task(t) for t in rows)


@tool('complete_task', 'Mark a task as done (by its #id).', {'task_id': {'type': 'integer'}}, ['task_id'], status='Updating tasks')
def complete_task(ctx, task_id: int):
    t = ctx.store.get_task(task_id)
    if not t:
        return ToolResult(f'There is no task #{task_id}.', ok=False)
    ctx.store.update_task(task_id, status='done')
    ctx.bridge.data_changed()
    left = len(ctx.store.list_tasks('open'))
    return ToolResult(f'Completed #{task_id} "{t["title"]}". {left} open task(s) left.', emotion='excited')


@tool('update_task', 'Change a task: title, due date, priority, notes, project, or reopen it (status "open").',
      {'task_id': {'type': 'integer'}, 'title': {'type': 'string'}, 'due': {'type': 'string'}, 'priority': {'type': 'string', 'enum': ['low', 'normal', 'high']},
       'notes': {'type': 'string'}, 'project': {'type': 'string'}, 'status': {'type': 'string', 'enum': ['open', 'done']}},
      ['task_id'], status='Updating tasks')
def update_task(ctx, task_id: int, **fields):
    if 'due' in fields:
        fields['due'] = _dt(fields['due'])
    if not ctx.store.update_task(task_id, **fields):
        return ToolResult(f'Could not update task #{task_id}.', ok=False)
    ctx.bridge.data_changed()
    return 'Updated ' + _fmt_task(ctx.store.get_task(task_id))


@tool('delete_task', 'Remove a task from the list entirely (use complete_task for finished ones).',
      {'task_id': {'type': 'integer'}}, ['task_id'], confirm=lambda a: f'Delete task #{a.get("task_id")} permanently?', status='Updating tasks')
def delete_task(ctx, task_id: int):
    ok = ctx.store.delete_task(task_id)
    ctx.bridge.data_changed()
    return f'Deleted task #{task_id}.' if ok else ToolResult(f'There is no task #{task_id}.', ok=False)


@tool('add_reminder', 'Set a reminder. Quptan will pop up and tell the user at that time. Use local time.',
      {'text': {'type': 'string', 'description': 'What to remind about'},
       'when': {'type': 'string', 'description': 'Local date-time "YYYY-MM-DD HH:MM"'},
       'repeat': {'type': 'string', 'enum': ['', 'daily', 'weekdays', 'weekly']}},
      ['text', 'when'], status='Setting reminder')
def add_reminder(ctx, text: str, when: str, repeat: str = ''):
    due = _dt(when, 'when')
    if len(due) == 10:
        due += ' 09:00'
    if due < datetime.now().strftime('%Y-%m-%d %H:%M'):
        return ToolResult(f'{due} is in the past. Pick a future time.', ok=False)
    rid = ctx.store.add_reminder(text.strip(), due, repeat)
    ctx.bridge.data_changed()
    return f'Reminder #{rid} set for {due}: {text}' + (f' (repeats {repeat})' if repeat else '')


@tool('list_reminders', 'List upcoming reminders.', {}, [])
def list_reminders(ctx):
    rows = ctx.store.list_reminders('pending')
    if not rows:
        return 'No upcoming reminders.'
    return '\n'.join(f"#{r['id']} {r['due']} — {r['text']}" + (f" (repeats {r['repeat']})" if r['repeat'] else '') for r in rows)


@tool('cancel_reminder', 'Cancel a pending reminder by #id.', {'reminder_id': {'type': 'integer'}}, ['reminder_id'])
def cancel_reminder(ctx, reminder_id: int):
    ok = ctx.store.cancel_reminder(reminder_id)
    ctx.bridge.data_changed()
    return f'Cancelled reminder #{reminder_id}.' if ok else ToolResult(f'No pending reminder #{reminder_id}.', ok=False)


@tool('remember', 'Save a lasting fact or preference about the user (e.g. "Prefers short answers", "RADAR project is in F:\\\\RADAR").',
      {'fact': {'type': 'string'}, 'category': {'type': 'string', 'enum': ['preference', 'person', 'project', 'schedule', 'general']}},
      ['fact'])
def remember(ctx, fact: str, category: str = 'general'):
    if not ctx.settings.get('memory.enabled', True):
        return ToolResult('Memory is turned off in settings.', ok=False)
    mid = ctx.store.remember(fact.strip(), category)
    return f'Remembered (#{mid}): {fact}'


@tool('forget', 'Delete a remembered fact by its #id.', {'memory_id': {'type': 'integer'}}, ['memory_id'])
def forget(ctx, memory_id: int):
    return f'Forgot memory #{memory_id}.' if ctx.store.forget(memory_id) else ToolResult(f'No memory #{memory_id}.', ok=False)
