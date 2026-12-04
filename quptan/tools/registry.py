"""Tool registry: every action Quptan can take on the computer is a Tool.

To add a capability, write a function `fn(ctx, **args) -> str | ToolResult` and register it with
@tool(...) in any module imported by quptan.tools. The AI sees name/description/schema; the
permission category is enforced here, in code, not in the prompt.
"""
from __future__ import annotations

import traceback
from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class ToolResult:
    text: str
    image_png: bytes | None = None
    ok: bool = True
    emotion: str | None = None   # optional hint for the character (e.g. 'excited' when a task is done)


@dataclass
class Tool:
    name: str
    description: str
    params: dict                 # JSON-schema "properties"
    required: list[str]
    fn: Callable
    permission: str              # category in settings.permissions, or 'always'
    confirm: Callable[[dict], str | None] | None = None   # returns a question to ask the user, or None
    status: str = ''             # short label shown while running, e.g. "Opening app"

    def schema(self) -> dict:
        return {'type': 'object', 'properties': self.params, 'required': self.required, 'additionalProperties': False}


@dataclass
class ToolContext:
    settings: Any
    store: Any
    bridge: Any                  # UI bridge: character actions, screen capture (thread-safe)
    extra: dict = field(default_factory=dict)


REGISTRY: dict[str, Tool] = {}


def tool(name, description, params=None, required=None, permission='always', confirm=None, status=''):
    def deco(fn):
        REGISTRY[name] = Tool(name, description, params or {}, required or [], fn, permission, confirm, status)
        return fn
    return deco


def available_tools(settings) -> list[Tool]:
    perms = settings.get('permissions', {})
    out = []
    for t in REGISTRY.values():
        if t.permission == 'always' or perms.get(t.permission, False):
            out.append(t)
    return out


def run_tool(ctx: ToolContext, name: str, args: dict) -> ToolResult:
    t = REGISTRY.get(name)
    if not t:
        return ToolResult(f'Unknown tool: {name}', ok=False)
    perms = ctx.settings.get('permissions', {})
    if t.permission != 'always' and not perms.get(t.permission, False):
        return ToolResult(f'Permission "{t.permission}" is turned off in Quptan settings. Ask the user to enable it.', ok=False)
    try:
        res = t.fn(ctx, **(args or {}))
    except TypeError as e:
        return ToolResult(f'Bad arguments for {name}: {e}', ok=False)
    except ValueError as e:  # validation errors the model can fix
        return ToolResult(f'{name}: {e}', ok=False)
    except Exception as e:  # report, don't crash the companion
        traceback.print_exc()
        return ToolResult(f'{name} failed: {type(e).__name__}: {e}', ok=False)
    if isinstance(res, ToolResult):
        return res
    return ToolResult(str(res))
