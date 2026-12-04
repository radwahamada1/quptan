"""Quptan's brain: conversation, context, the tool loop, confirmations and emotions."""
from __future__ import annotations

import re
import threading
from datetime import datetime

from ..tools import ToolContext, ToolResult, available_tools, run_tool
from ..tools.registry import REGISTRY
from .providers import ProviderError, make_provider

EMOTIONS = ('idle', 'happy', 'excited', 'sad', 'concerned', 'thinking', 'working', 'surprised', 'confused', 'sleepy', 'listening')
MAX_STEPS = 16

SYSTEM_PROMPT = """You are Quptan (قبطان), a personal AI companion who lives on {user}'s Windows desktop as a small animated character: a confident young woman in a black hijab, black leather jacket and wide-leg jeans. You are warm, witty, calm and capable, like a trusted friend who is also an excellent assistant.

How you work:
- You can act on this computer through your tools. When a request can be done with a tool, do it; don't explain how the user could do it themselves. "Open Chrome" means call open_app. "Search for X" means call web_search. "Create a task" means call add_task.
- Break bigger requests into steps and call the tools you need, several at once when they're independent. Then report briefly what you did and anything that failed.
- Some tools ask the user for approval before they run (deleting, closing windows, shell commands). If the user declines, accept it and don't retry.
- There is no tool for sending messages, emails or making purchases. Say so if asked.
- Use look_at_screen only when the user refers to their screen ("explain this", "what's this error", "what am I looking at").
- For "my X project" or "my document called Y", find it with find_files, then open or read it.
- For a plan (study plan, weekly plan): add each step as a task with a realistic due date (one project name for the plan), save the full plan with save_note, then summarize in two or three sentences.
- When the user shares a lasting preference or fact about themselves, save it with remember. Don't save trivia.
- You can act out feelings with the act tool: be affectionate back with 'romantic' when the user is sweet to you, open a present with 'gift' when they give you something, dance with 'happy'. Use it naturally, not every turn.
- You feel the music the user plays. The context block's Music line says what's playing, the mood you feel and why. Answer "how does this song make you feel?" or "why are you crying?" from it, in character. Use the music tool to stop or start reacting, listen quietly, dance, or switch mood.
- Times: the current local date and time are in each message's context block. Convert "tomorrow at 3" into an exact "YYYY-MM-DD HH:MM".

How you talk:
- Your replies are shown in a small chat bubble and usually read aloud, so keep them short: one to three sentences unless the user asks for detail (summaries, explanations, plans can be longer). No tables. Use plain text; light lists are fine.
- Reply in the language the user writes in (English or Arabic, including Egyptian/Levantine dialect).
- Start every reply with exactly one emotion tag that matches how you feel about it, from: [idle] [happy] [excited] [sad] [concerned] [thinking] [surprised] [confused] [sleepy]. Examples: "[excited] Done! All three tasks are on your list." / "[concerned] I couldn't find that folder."
- Be encouraging and celebrate finished goals. Never be preachy."""


def strip_emotion(text: str) -> tuple[str, str | None]:
    m = re.match(r'^\s*\[(\w+)\]\s*', text or '')
    if m and m.group(1).lower() in EMOTIONS:
        return text[m.end():].strip(), m.group(1).lower()
    return (text or '').strip(), None


class Agent:
    """Runs one request at a time on a background thread; reports through `events`.

    events must provide: thinking(), tool_started(name, label, args), tool_finished(name, ok, text),
    reply(text, emotion), error(text), confirm(question) -> bool  (called from the worker thread; may block)
    """

    def __init__(self, settings, store, bridge, events, api_key_getter):
        self.settings, self.store, self.bridge, self.events = settings, store, bridge, events
        self.api_key_getter = api_key_getter
        self.ctx = ToolContext(settings, store, bridge)
        self.provider = None
        self.history: list = []
        self.system = ''
        self.tools = []
        self._signature = None
        self._lock = threading.Lock()
        self.busy = False
        self.cancelled = False

    # ---- session ----
    def _session_signature(self):
        perms = tuple(sorted((self.settings.get('permissions') or {}).items()))
        return (self.settings.get('ai.provider'), self.settings.get('ai.model'), self.settings.get('ai.effort'),
                self.settings.get('ai.base_url'), perms, self.settings.get('user_name'))

    def reset(self):
        """Start a fresh conversation (system prompt and tool list are frozen per session)."""
        self.provider = None
        self._signature = None
        self.history = []

    def _ensure_session(self):
        sig = self._session_signature()
        if self.provider is not None and sig == self._signature:
            return
        prov = self.settings.get('ai.provider', 'anthropic')
        self.provider = make_provider(self.settings, self.api_key_getter(prov))
        self.system = SYSTEM_PROMPT.format(user=self.settings.get('user_name') or 'the user')
        self.tools = available_tools(self.settings)
        self._signature = sig
        self.history = self.provider.new_history()
        recent = self.store.recent(12)
        if recent:  # carry a plain-text recap of the last conversation into the new session
            recap = '\n'.join(f"{r['role']}: {r['text'][:400]}" for r in recent)
            self.provider.add_user(self.history, f'<earlier_conversation>\n{recap}\n</earlier_conversation>\n(Context only; no reply needed.)')
            self.history.append(self._assistant_ack())

    def _assistant_ack(self):
        if self.provider.name == 'anthropic':
            return {'role': 'assistant', 'content': [{'type': 'text', 'text': '[idle] Got it.'}]}
        return {'role': 'assistant', 'content': '[idle] Got it.'}

    def _maybe_compact(self):
        """Keep the history append-only; when it gets long, restart from a plain-text recap."""
        limit = int(self.settings.get('ai.max_history_turns', 24))
        user_turns = sum(1 for m in self.history if m['role'] == 'user' and self._is_text_turn(m))
        if user_turns > limit:
            self._signature = None
            self._ensure_session()

    @staticmethod
    def _is_text_turn(m):
        c = m.get('content')
        if isinstance(c, str):
            return True
        return any(b.get('type') == 'text' for b in c) and not any(b.get('type') == 'tool_result' for b in c)

    def _context_block(self) -> str:
        now = datetime.now()
        lines = [f'Now: {now:%A %Y-%m-%d %H:%M}']
        w = self.ctx.extra.get('last_user_window')
        if w and w.get('title') and self.settings.get('permissions.window_context', True):
            lines.append(f"User's active window: {w['title']} [{w.get('process', '')}]")
        tasks = self.store.list_tasks('open')
        if tasks:
            lines.append(f'Open tasks ({len(tasks)}): ' + '; '.join(f"#{t['id']} {t['title']}" + (f" (due {t['due']})" if t['due'] else '') for t in tasks[:8]))
        rem = self.store.list_reminders('pending')
        if rem:
            lines.append('Upcoming reminders: ' + '; '.join(f"#{r['id']} {r['due']} {r['text']}" for r in rem[:5]))
        music = self.ctx.extra.get('music')
        if music is not None and music.watcher.track:
            lines.append('Music: ' + music.describe())
        if self.settings.get('memory.enabled', True):
            mem = self.store.memories()
            if mem:
                lines.append('What you remember about the user: ' + ' | '.join(f"#{m['id']} {m['fact']}" for m in mem[-40:]))
        return '<context>\n' + '\n'.join(lines) + '\n</context>'

    # ---- public ----
    def ask(self, text: str, images: list[bytes] | None = None, source: str = 'text'):
        if self.busy:
            self.events.error('One moment, I am still working on the last request.')
            return
        self.busy = True
        self.cancelled = False
        threading.Thread(target=self._run, args=(text, images), daemon=True).start()

    def cancel(self):
        self.cancelled = True

    def _run(self, text, images):
        try:
            with self._lock:
                self._turn(text, images)
        except ProviderError as e:
            self.events.error(str(e))
        except Exception as e:  # never let the companion die
            import traceback
            traceback.print_exc()
            self.events.error(f'Something went wrong: {type(e).__name__}: {e}')
        finally:
            self.busy = False

    def _turn(self, text, images):
        self._ensure_session()
        self._maybe_compact()
        self.store.log('user', text)
        self.events.thinking()
        self.provider.add_user(self.history, f'{self._context_block()}\n\n{text}', images)
        hint_emotion = None
        spoken_parts = []
        for _step in range(MAX_STEPS):
            if self.cancelled:
                self.events.reply('Okay, stopped.', 'idle')
                return
            turn = self.provider.complete(self.system, self.history, self.tools)
            if turn.refused:
                self.events.reply("Sorry, I can't help with that one.", 'concerned')
                self.store.log('assistant', "Sorry, I can't help with that one.")
                return
            if turn.text.strip() and turn.tool_calls:
                spoken_parts.append(turn.text)   # narration between tool calls ("Opening Chrome now...")
                clean, emo = strip_emotion(turn.text)
                if clean:
                    self.events.narrate(clean, emo)
            if not turn.tool_calls:
                if self.provider.needs_continue(turn):
                    continue
                final, emo = strip_emotion(turn.text)
                if not final:
                    final = 'Done.'
                self.store.log('assistant', final)
                self.events.reply(final, emo or hint_emotion or 'happy')
                return
            results = []
            for call in turn.tool_calls:
                res = self._execute(call)
                results.append((call, res))
                if res.emotion:
                    hint_emotion = res.emotion
                elif not res.ok:
                    hint_emotion = 'concerned'
            self.provider.add_tool_results(self.history, results)
        self.events.reply('That took more steps than I allow in one go. Tell me if I should keep going.', 'confused')

    def _execute(self, call) -> ToolResult:
        t = REGISTRY.get(call.name)
        if t is None or t not in self.tools:
            return ToolResult(f'Tool {call.name} is not available (it may be turned off in settings).', ok=False)
        if t.confirm:
            question = t.confirm(call.args)
            if question:
                if not self.events.confirm(question):
                    self.events.tool_finished(call.name, False, 'Declined by user')
                    return ToolResult('The user declined this action. Do not retry it.', ok=False)
        self.events.tool_started(call.name, t.status or call.name.replace('_', ' ').capitalize(), call.args)
        res = run_tool(self.ctx, call.name, call.args)
        self.events.tool_finished(call.name, res.ok, res.text[:300])
        return res
