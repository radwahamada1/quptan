"""AI providers behind one small interface.

Each provider keeps the conversation in its own native message format (Claude's thinking blocks
must be sent back exactly as received), and exposes: add_user / complete / add_tool_results.
"""
from __future__ import annotations

import base64
import json
import re
from dataclasses import dataclass, field


@dataclass
class ToolCall:
    id: str
    name: str
    args: dict


@dataclass
class Turn:
    text: str = ''
    tool_calls: list[ToolCall] = field(default_factory=list)
    stop: str = ''
    refused: bool = False


# Ready-made connections. Everything except "anthropic" goes through the OpenAI-compatible client.
PRESETS = {
    'anthropic': dict(label='Claude (Anthropic)', base_url='', key_url='https://console.anthropic.com/settings/keys',
                      key_prefix='sk-ant-', free=False),
    'gemini': dict(label='Google Gemini (free tier)', base_url='https://generativelanguage.googleapis.com/v1beta/openai/',
                   key_url='https://aistudio.google.com/apikey', key_prefix='', free=True),  # Google key formats vary, so no prefix check
    'groq': dict(label='Groq (free tier)', base_url='https://api.groq.com/openai/v1', key_url='https://console.groq.com/keys',
                 key_prefix='gsk_', free=True),
    'openrouter': dict(label='OpenRouter (free models)', base_url='https://openrouter.ai/api/v1', key_url='https://openrouter.ai/settings/keys',
                       key_prefix='sk-or-', free=True, model_filter=':free'),
    'ollama': dict(label='Ollama (free, runs on this PC, no account)', base_url='http://localhost:11434/v1', key_url='https://ollama.com/download',
                   key_prefix='', free=True, needs_key=False),
    'openai': dict(label='OpenAI', base_url='', key_url='https://platform.openai.com/api-keys', key_prefix='sk-', free=False),
    'custom': dict(label='Other OpenAI-compatible server', base_url=None, key_url='', key_prefix='', free=False, needs_key=False),
}

_NOT_CHAT = ('embed', 'tts', 'audio', 'image', 'imagen', 'veo', 'whisper', 'transcrib', 'moderation', 'guard', 'realtime',
             'dall-e', 'aqa', 'learnlm', 'native-audio', 'computer-use', 'orpheus', 'playai')


def list_models(preset: str, api_key: str, base_url: str = '') -> list[str]:
    """Ask the service which chat models this key can use (so model names are never hard-coded)."""
    info = PRESETS.get(preset, PRESETS['custom'])
    if preset == 'anthropic':
        import anthropic
        c = anthropic.Anthropic(api_key=api_key, max_retries=0, timeout=25)
        return [m.id for m in c.models.list()]
    import openai
    url = base_url if info['base_url'] is None else info['base_url']
    c = openai.OpenAI(api_key=api_key or 'not-needed', base_url=url or None, max_retries=0, timeout=25)
    ids = [m.id.removeprefix('models/') for m in c.models.list()]
    ids = [i for i in ids if not any(x in i.lower() for x in _NOT_CHAT)]
    if info.get('model_filter'):
        ids = [i for i in ids if info['model_filter'] in i]
    return sorted(set(ids))


def _loose_schema(schema):
    """Some OpenAI-compatible servers (e.g. Gemini) reject 'additionalProperties' in tool schemas."""
    if isinstance(schema, dict):
        return {k: _loose_schema(v) for k, v in schema.items() if k != 'additionalProperties'}
    if isinstance(schema, list):
        return [_loose_schema(v) for v in schema]
    return schema


class ProviderError(Exception):
    """Error with a message that is safe and useful to show the user."""


def _b64(png: bytes) -> str:
    return base64.standard_b64encode(png).decode('ascii')


# ------------------------------------------------------------------ Claude
class AnthropicProvider:
    name = 'anthropic'

    # Models that support the request features we send by default
    _ADAPTIVE_NEW = ('claude-opus-5', 'claude-sonnet-5', 'claude-fable-5', 'claude-mythos-5', 'claude-haiku-5', 'claude-opus-4-7', 'claude-opus-4-8')
    _FALLBACKS = ('claude-opus-5-5', 'claude-opus-5', 'claude-sonnet-5-5', 'claude-fable-5-1', 'claude-fable-5-2')
    _BINDING = ('claude-opus-5-5', 'claude-sonnet-5-5', 'claude-fable-5-1', 'claude-fable-5-2', 'claude-haiku-5-5', 'claude-mythos-5')

    def __init__(self, api_key: str, model: str, effort: str = 'low'):
        import anthropic
        if not api_key:
            raise ProviderError('No Anthropic API key yet. Open Settings → AI and paste your key.')
        if not api_key.startswith('sk-ant-'):
            raise ProviderError('The saved key is not a Claude key (those start with "sk-ant-"); it looks like an OpenAI key. '
                                'In Settings → AI, pick "OpenAI or OpenAI-compatible" and paste it there, or paste a Claude key.')
        self.anthropic = anthropic
        self.client = anthropic.Anthropic(api_key=api_key, max_retries=2, timeout=180)
        self.model = model
        self.effort = effort
        self._extras_ok = True

    def new_history(self) -> list:
        return []

    def add_user(self, history: list, text: str, images: list[bytes] | None = None):
        content = [{'type': 'image', 'source': {'type': 'base64', 'media_type': 'image/png', 'data': _b64(p)}} for p in images or []]
        content.append({'type': 'text', 'text': text})
        history.append({'role': 'user', 'content': content})

    def _request(self, system: str, history: list, tools: list) -> dict:
        m = self.model
        kw = dict(model=m, max_tokens=16000, system=[{'type': 'text', 'text': system, 'cache_control': {'type': 'ephemeral'}}],
                  messages=history,
                  tools=[{'name': t.name, 'description': t.description, 'input_schema': t.schema()} for t in tools])
        betas = []
        if m.startswith(self._ADAPTIVE_NEW) or m.startswith('claude-opus-4-6') or m.startswith('claude-sonnet-4-6'):
            thinking = {'type': 'adaptive'}
            if self._extras_ok and m.startswith(self._BINDING):
                thinking['block_binding'] = {'prefix_mismatch_behavior': 'drop_block'}
                betas.append('thinking-binding-controls-2026-08-01')
            kw['thinking'] = thinking
            kw['output_config'] = {'effort': self.effort}
        if self._extras_ok and m.startswith(self._FALLBACKS):
            betas.append('server-side-fallback-2026-07-01')
            kw['fallbacks'] = 'default'
        if betas:
            kw['betas'] = betas
        return kw

    def complete(self, system: str, history: list, tools: list) -> Turn:
        a = self.anthropic
        kw = self._request(system, history, tools)
        try:
            resp = self.client.beta.messages.create(**kw)
        except a.BadRequestError as e:
            msg = str(e)
            if 'credit balance' in msg.lower():
                raise ProviderError('Your Anthropic account has no credit left. Add credit at console.anthropic.com → Plans & Billing, then ask me again.')
            if self._extras_ok and any(s in msg for s in ('fallback', 'block_binding', 'beta', 'betas')):
                self._extras_ok = False   # account/endpoint without these betas: retry plain
                return self.complete(system, history, tools)
            raise ProviderError(f'The AI request was rejected: {getattr(e, "message", msg)}')
        except a.AuthenticationError:
            raise ProviderError('Your Anthropic API key was rejected. Check it in Settings → AI.')
        except a.PermissionDeniedError as e:
            raise ProviderError(f'This API key cannot use {self.model}: {getattr(e, "message", e)}')
        except a.NotFoundError:
            raise ProviderError(f'The model "{self.model}" was not found. Pick another in Settings → AI.')
        except a.RateLimitError:
            raise ProviderError('The AI service is rate-limiting us right now. Try again in a minute.')
        except a.APIStatusError as e:
            raise ProviderError(f'The AI service returned an error ({e.status_code}). Try again shortly.')
        except a.APIConnectionError:
            raise ProviderError("I can't reach the AI service. Check your internet connection.")
        # Keep every block exactly as returned (thinking blocks must round-trip unchanged).
        history.append({'role': 'assistant', 'content': resp.content})
        turn = Turn(stop=resp.stop_reason or '')
        for b in resp.content:
            if b.type == 'text':
                turn.text += b.text
            elif b.type == 'tool_use':
                turn.tool_calls.append(ToolCall(b.id, b.name, dict(b.input or {})))
        if resp.stop_reason == 'refusal':
            turn.refused = True
        return turn

    def add_tool_results(self, history: list, results: list):
        blocks = []
        for call, res in results:
            content = [{'type': 'text', 'text': res.text or '(done)'}]
            if res.image_png:
                content.append({'type': 'image', 'source': {'type': 'base64', 'media_type': 'image/png', 'data': _b64(res.image_png)}})
            blocks.append({'type': 'tool_result', 'tool_use_id': call.id, 'content': content, 'is_error': not res.ok})
        history.append({'role': 'user', 'content': blocks})

    def needs_continue(self, turn: Turn) -> bool:
        return turn.stop == 'pause_turn'


# ------------------------------------------------------------------ OpenAI-compatible
class OpenAIProvider:
    """OpenAI, or any OpenAI-compatible server (OpenRouter, Groq, LM Studio, Ollama...) via base_url."""
    name = 'openai'

    def __init__(self, api_key: str, model: str, base_url: str = '', service: str = 'openai'):
        import openai
        label = PRESETS.get(service, {}).get('label', 'this service')
        if not model:
            raise ProviderError(f'Choose a model for {label} in Settings → AI (press "Load models").')
        if not api_key and PRESETS.get(service, {}).get('needs_key', True):
            raise ProviderError(f'No API key for {label} yet. Open Settings → AI and paste your key.')
        self.openai = openai
        self.service = service
        free = PRESETS.get(service, {}).get('free') and service != 'ollama'
        # Free tiers are sometimes overloaded: fail fast with a clear message instead of a long silent wait.
        self.client = openai.OpenAI(api_key=api_key or 'not-needed', base_url=base_url or None,
                                    timeout=60 if free else 180, max_retries=1 if free else 2)
        self.model = model
        self.loose = bool(base_url)

    def new_history(self) -> list:
        return []

    def add_user(self, history: list, text: str, images: list[bytes] | None = None):
        if images:
            content = [{'type': 'text', 'text': text}] + [{'type': 'image_url', 'image_url': {'url': 'data:image/png;base64,' + _b64(p)}} for p in images]
            history.append({'role': 'user', 'content': content})
        else:
            history.append({'role': 'user', 'content': text})

    def complete(self, system: str, history: list, tools: list, _retry: bool = True) -> Turn:
        o = self.openai
        try:
            resp = self.client.chat.completions.create(
                model=self.model,
                messages=[{'role': 'system', 'content': system}] + history,
                tools=[{'type': 'function', 'function': {'name': t.name, 'description': t.description,
                                                          'parameters': _loose_schema(t.schema()) if self.loose else t.schema()}} for t in tools] or None,
            )
        except o.AuthenticationError:
            raise ProviderError('Your API key was rejected. Check it in Settings → AI.')
        except o.NotFoundError as e:
            detail = str(e.body)[:220] if e.body else ''
            m = re.search(r"'message': '([^']+)'", detail)
            hint = f' The service says: {m.group(1)}' if m else ''
            raise ProviderError(f'The model "{self.model}" is not available.{hint} Pick another in Settings → AI (press "Load models").')
        except o.RateLimitError as e:
            body = e.body if isinstance(e.body, dict) else {}
            code = body.get('code') or ''
            if code in ('credit_balance_exhausted', 'insufficient_quota', 'billing_hard_limit_reached'):
                raise ProviderError('Your OpenAI account has no credit left. Add credit at platform.openai.com → Settings → Billing, then ask me again.')
            if self.service in ('gemini', 'groq', 'openrouter') and _retry:
                import time as _t
                _t.sleep(12)  # free tiers limit requests per minute; one patient retry usually gets through
                return self.complete(system, history, tools, _retry=False)
            if self.service in ('gemini', 'groq', 'openrouter'):
                raise ProviderError("I've hit the free tier's limit for now. Wait a minute (or until tomorrow for a daily limit), or pick another free model in Settings → AI.")
            raise ProviderError('The AI service is rate-limiting us right now. Try again in a minute.')
        except o.APIStatusError as e:
            if e.status_code in (500, 502, 503, 504):
                raise ProviderError(f'{self.model} is overloaded right now. Try again in a moment, or pick another model in Settings → AI.')
            detail = str(e.body)[:300] if e.body else ''
            m = re.search(r"'message': '([^']+)'", detail)
            raise ProviderError(f'The AI service returned an error ({e.status_code}): {(m.group(1) if m else getattr(e, "message", ""))[:200]}')
        except o.APITimeoutError:
            raise ProviderError(f'{self.model} took too long to answer. Try again, or pick a faster model in Settings → AI.')
        except o.APIConnectionError:
            if self.service == 'ollama':
                raise ProviderError("Ollama isn't running. Install it from ollama.com, start it, and download a model (see Settings → AI).")
            raise ProviderError("I can't reach the AI service. Check the address and your connection.")
        msg = resp.choices[0].message
        # Send the assistant message back exactly as received: Gemini attaches a required
        # thought signature (extra_content) to each tool call, and dropping it causes a 400.
        entry = msg.model_dump(exclude_none=True)
        entry['role'] = 'assistant'
        entry.setdefault('content', '')
        if entry['content'] is None:
            entry['content'] = ''
        for k in ('refusal', 'annotations', 'audio', 'function_call'):
            entry.pop(k, None)
        turn = Turn(text=msg.content or '', stop=resp.choices[0].finish_reason or '')
        if msg.tool_calls:
            for c in msg.tool_calls:
                try:
                    args = json.loads(c.function.arguments or '{}')
                except json.JSONDecodeError:
                    args = {}
                turn.tool_calls.append(ToolCall(c.id, c.function.name, args))
        history.append(entry)
        return turn

    def add_tool_results(self, history: list, results: list):
        images = []
        for call, res in results:
            history.append({'role': 'tool', 'tool_call_id': call.id, 'content': ('ERROR: ' if not res.ok else '') + (res.text or '(done)')})
            if res.image_png:
                images.append(res.image_png)
        if images:  # tool messages can't carry images here; attach them in a user turn
            self.add_user(history, 'Here is the image from the tool above.', images)

    def needs_continue(self, turn: Turn) -> bool:
        return False


def make_provider(settings, api_key: str):
    p = settings.get('ai.provider', 'anthropic')
    model = settings.get('ai.model', '')
    if p == 'anthropic':
        return AnthropicProvider(api_key, model or 'claude-opus-5-5', settings.get('ai.effort', 'low'))
    info = PRESETS.get(p, PRESETS['custom'])
    base = settings.get('ai.base_url', '') if info['base_url'] is None or p == 'openai' else info['base_url']
    return OpenAIProvider(api_key, model, base, service=p)


def quick_text(settings, api_key: str, system: str, prompt: str, max_tokens: int = 1200, model: str | None = None) -> str:
    """One-shot question to the configured model, outside any conversation (no tools)."""
    p = settings.get('ai.provider', 'anthropic')
    model = model or settings.get('ai.model', '')
    if p == 'anthropic':
        import anthropic
        if not api_key:
            raise ProviderError('No Anthropic API key.')
        c = anthropic.Anthropic(api_key=api_key, max_retries=1, timeout=60)
        r = c.messages.create(model=model or 'claude-opus-5-5', max_tokens=max_tokens, system=system,
                              messages=[{'role': 'user', 'content': prompt}], output_config={'effort': 'low'})
        if r.stop_reason == 'refusal':
            return ''
        return ''.join(b.text for b in r.content if b.type == 'text')
    import openai
    info = PRESETS.get(p, PRESETS['custom'])
    base = settings.get('ai.base_url', '') if info['base_url'] is None or p == 'openai' else info['base_url']
    if not api_key and info.get('needs_key', True):
        raise ProviderError('No API key.')
    c = openai.OpenAI(api_key=api_key or 'not-needed', base_url=base or None, max_retries=1, timeout=60)
    r = c.chat.completions.create(model=model, messages=[{'role': 'system', 'content': system}, {'role': 'user', 'content': prompt}])
    return r.choices[0].message.content or ''
