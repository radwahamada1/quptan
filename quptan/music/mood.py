"""Song mood classification: one AI call per song, cached by artist + title.

The model judges from what it actually knows about the specific song (its theme, genre and how
people perceive it). Lyrics are never downloaded. Unknown songs come back low-confidence and get a
subtle, neutral reaction.
"""
from __future__ import annotations

import json
import re

MOODS = ['sad', 'heartbreak', 'romantic', 'happy', 'party', 'calm', 'motivational', 'angry', 'nostalgic', 'dreamy', 'dark']
NEUTRAL = {'is_music': True, 'known_song': False, 'mood': 'neutral', 'confidence': 0.0, 'secondary_mood': None,
           'reason': "I don't know this song well enough to tell its mood.", 'comment': '', 'source': 'none'}

SYSTEM = ("You label the emotional mood of songs for an animated desktop companion that reacts to music. "
          "Answer with one JSON object only, no prose.")

PROMPT = """Song: "{title}"
Artist: {artist}
Album: {album}
Playing in: {app}

Return JSON with exactly these keys:
{{"is_music": true/false, "known_song": true/false, "mood": one of {moods}, "confidence": 0.0-1.0,
  "secondary_mood": one of the same moods or null, "reason": "one short sentence on why (theme, genre, how it feels; never quote lyrics)",
  "comment": "a short playful line the companion might say about it, max 12 words, at most one emoji, in the song's language if it's Arabic, otherwise English"}}

Rules:
- Judge this specific song from what you actually know about it: the meaning of its lyrics, its genre and how listeners perceive it.
- Energy is not mood: a fast song can be heartbreaking, a slow song can be romantic or peaceful.
- "heartbreak" is for songs about a breakup, betrayal or lost love that hit hard; "sad" for other sadness.
- "party" is for dance/club tracks made for dancing; "happy" for cheerful feel-good songs; "dark" for mysterious or ominous ones.
- If you don't recognise the song, set known_song false and confidence at most 0.35, guessing only from the title, artist and genre.
- If it isn't music (podcast, audiobook, talk, ad, video with speech), set is_music false."""


FALLBACK_MODELS = {'gemini': ['gemini-flash-lite-latest', 'gemini-3.1-flash-lite']}


def song_key(track: dict) -> str:
    return f"{track.get('artist', '').strip().lower()}|{track.get('title', '').strip().lower()}"


def parse(text: str) -> dict | None:
    m = re.search(r'\{.*\}', text or '', re.S)
    if not m:
        return None
    try:
        d = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
    mood = str(d.get('mood', '')).lower().strip()
    if mood not in MOODS:
        mood = 'neutral'
    sec = d.get('secondary_mood')
    sec = sec.lower() if isinstance(sec, str) and sec.lower() in MOODS and sec.lower() != mood else None
    try:
        conf = float(d.get('confidence', 0))
    except (TypeError, ValueError):
        conf = 0.0
    known = bool(d.get('known_song', False))
    if not known:
        conf = min(conf, 0.35)
    return {'is_music': bool(d.get('is_music', True)), 'known_song': known, 'mood': mood,
            'confidence': max(0.0, min(1.0, conf)), 'secondary_mood': sec,
            'reason': str(d.get('reason', ''))[:240], 'comment': str(d.get('comment', ''))[:120], 'source': 'ai'}


def classify(settings, store, track: dict, key_getter) -> dict:
    """Blocking: call from a worker thread. Returns a mood dict (see NEUTRAL for the shape)."""
    key = song_key(track)
    cached = store.song_mood(key)
    if cached:
        try:
            return json.loads(cached)
        except json.JSONDecodeError:
            pass
    if not settings.get('music.use_ai', True):
        return dict(NEUTRAL, reason='Song titles are not sent to the AI (Settings → Music).')
    from ..brain.providers import quick_text
    prompt = PROMPT.format(title=track.get('title', ''), artist=track.get('artist', '') or 'unknown',
                           album=track.get('album', '') or 'unknown', app='Spotify' if track.get('is_spotify') else track.get('app', ''),
                           moods=MOODS)
    provider = settings.get('ai.provider', 'anthropic')
    key = key_getter(provider)
    # Free tiers limit requests per model, so a busy chat model shouldn't stop her feeling the music:
    # fall back to lighter models that have their own quota.
    models = [None] + list(settings.get('music.fallback_models') or FALLBACK_MODELS.get(provider, []))
    text, err = None, None
    for m in models:
        try:
            text = quick_text(settings, key, SYSTEM, prompt, model=m)
            break
        except Exception as e:
            err = e
            if 'RateLimit' not in type(e).__name__ and 'NotFound' not in type(e).__name__:
                break
    if text is None:
        return dict(NEUTRAL, reason=f"I couldn't ask the AI about this song ({type(err).__name__}).", source='error')
    d = parse(text)
    if d is None:
        return dict(NEUTRAL, source='error')
    store.save_song_mood(key, json.dumps(d, ensure_ascii=False))
    return d
