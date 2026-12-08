<div align="center">

<img src="docs/hero.png" alt="Quptan" width="240">

# Quptan · قبطان

**Your personal AI companion who lives on the Windows desktop.**
She floats above your windows, talks by voice or text, dances to your music, and does real things on your PC.

![Windows](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?logo=windows&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Qt](https://img.shields.io/badge/PySide6-6.12-41CD52?logo=qt&logoColor=white)
![GPU](https://img.shields.io/badge/render-Direct3D%2011-8A2BE2)
![AI](https://img.shields.io/badge/AI-Gemini%20%7C%20Groq%20%7C%20Ollama%20%7C%20Claude%20%7C%20OpenAI-orange)
![Languages](https://img.shields.io/badge/speaks-English%20%7C%20العربية-teal)

[Features](#-features) · [Quick start](#-quick-start) · [Talk to her](#-how-to-interact) · [AI providers](#-pick-an-ai-brain) · [What she can do](#-what-she-can-do-on-your-pc) · [How it works](#-how-it-works) · [Extend her](#-extend-her) · [Roadmap](#-roadmap)

<br>

<img src="docs/moods.png" alt="Quptan's moods: idle, happy, excited, sad, thinking, surprised, confused, sleepy" width="100%">

</div>

---

## ✨ Features

<table>
<tr>
<td width="50%" valign="top">

### 🎭 A living character
- A 15-part bone rig cut from her artwork, drawn by the GPU
- 30+ actions: walk, run, hop, sit on the taskbar, wave, clap, hug, blow a kiss…
- Scenes for every mood, each with intro, loop and outro, and at least two variants
- Walks to purposeful spots and hops onto window tops

</td>
<td width="50%" valign="top">

### 🎵 Music reactions
- Reads what's playing (Spotify, browser, any media app)
- The AI classifies the song's mood: happy, party, sad, heartbreak, romantic, calm…
- The beat drives her dance; a track change blends into the next scene
- Screen-wide effects: confetti, fireworks, rain, a disco ball with lasers, hearts

</td>
</tr>
<tr>
<td valign="top">

### 🧠 A real assistant
- Opens apps, finds files, reads PDFs and Word docs, searches the web
- Tasks, reminders and long-term memory
- Risky actions wait for your **Allow**
- Works with free AI (Gemini, Groq, Ollama) or paid (Claude, OpenAI)

</td>
<td valign="top">

### 🎙 Voice & languages
- Push-to-talk or the "Hey Quptan" wake word
- A female Windows voice, interruptible mid-sentence
- Replies in English or Egyptian Arabic
- Quick commands work with no AI key at all

</td>
</tr>
</table>

---

## 🚀 Quick start

> **Needs:** Windows 10 or 11, Python 3.12, and a GPU that supports Direct3D 11.

```powershell
git clone https://github.com/radwahamada1/quptan.git
cd quptan
.\setup.ps1          # one time: creates .venv and installs the requirements
.\Quptan.bat         # starts her, no console window
```

<details>
<summary><b>Other ways to run her</b></summary>

| Command | When to use it |
|---|---|
| `.\Quptan.bat` | Normal start, no console |
| `.\.venv\Scripts\pythonw.exe run_quptan.pyw` | Same, without the batch file |
| `.\.venv\Scripts\python.exe -m quptan` | Debugging: shows errors in a console |

Starting her a second time brings the running Quptan forward instead of opening another one.

</details>

---

## 🧠 Pick an AI brain

Right-click Quptan → **Settings → AI**. Pick a provider, paste a key if it needs one, press **Load models**, choose a model, then **Test connection** and **Save**.

> [!NOTE]
> Keys are stored in **Windows Credential Manager**, never in a file or in this folder. Settings refuses a key that belongs to a different provider.

| Provider | Cost | What you need |
|---|---|---|
| 🟦 Google Gemini | Free tier, no card | A key from [aistudio.google.com/apikey](https://aistudio.google.com/apikey) |
| ⚡ Groq | Free tier, no card | A key from [console.groq.com/keys](https://console.groq.com/keys) |
| 🔀 OpenRouter | Free `:free` models | A key from [openrouter.ai](https://openrouter.ai); low daily limits |
| 🦙 Ollama | Free, runs on your PC | Install [Ollama](https://ollama.com), then `ollama pull qwen2.5:7b` (~4.7 GB) |
| 🟠 Claude (Anthropic) | Paid credit | A key from [console.anthropic.com](https://console.anthropic.com) |
| ⚫ OpenAI | Paid credit | A key from [platform.openai.com](https://platform.openai.com) |
| 🔌 Other OpenAI-compatible | Varies | The server address |

Free tiers have rate limits; when one is hit, Quptan tells you.

---

## 🎮 How to interact

| Do this | And she… |
|---|---|
| Double-click her, or <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Q</kbd> | opens the chat panel (and comes back if hidden) |
| <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>K</kbd>, or click 🎙 | listens; just talk, she stops when you pause |
| Say **"Hey Quptan"** | starts listening (turn on in Settings → Voice) |
| Drag her | moves anywhere on the desktop; the spot is remembered |
| <kbd>Ctrl</kbd> + mouse wheel on her | resizes her |
| Right-click her | menu: chat, talk, to-do list, size, moods, hide, settings, quit |
| Click her while she speaks | interrupts her |
| Tray icon | show/hide, chat, talk, settings, quit |

<details>
<summary><b>💬 Quick commands that work without an AI key</b></summary>

Typed or spoken, whole phrases only (so "hide my desktop icons" still goes to the AI):

- `Quptan, hide`
- `Quptan, come back`
- `Quptan, move here`
- `Quptan, go to sleep`
- `Quptan, stop`

</details>

<details>
<summary><b>🗣 Example requests</b></summary>

- *"Search Google for cheap flights to Cairo and remind me tomorrow at 10 to book."*
- *"Find my CV and open it."*
- *"What's on my to-do list? Make the report task high priority."*
- *"Turn the volume down and play the next track."*
- *"ذكريني بكرة الساعة ٨ الصبح أكلم ماما"* (she replies in Egyptian Arabic)
- *"I love you"* → she plays the romantic scene 💕

</details>

---

## 🛠 What she can do on your PC

Every ability is a small registered tool. Each group can be turned off in **Settings → Permissions**; turned-off tools are hidden from the AI entirely.

<details>
<summary><b>🪟 Apps & windows</b></summary>

`open_app` · `list_windows` · `get_active_window` · `window_action` (focus, minimize, maximize, restore, close)

</details>

<details>
<summary><b>📁 Files</b></summary>

`find_files` · `open_path` · `read_file` (txt, PDF, Word, images) · `search_in_files` · `save_note` · `move_to_recycle_bin` 🔒

</details>

<details>
<summary><b>🌐 Web</b></summary>

`open_url` · `web_search` · `read_webpage` · `read_current_browser_page`

</details>

<details>
<summary><b>✅ Tasks, reminders & memory</b></summary>

`add_task` · `list_tasks` · `complete_task` · `update_task` · `delete_task` · `add_reminder` · `list_reminders` · `cancel_reminder` · `remember` · `forget`

A due reminder pops up above her head with **Snooze** and **Got it**.

</details>

<details>
<summary><b>⚙️ System & media</b></summary>

`media_control` (volume, play/pause, next/previous) · `system_info` (battery, time) · `read_clipboard` · `copy_to_clipboard` · `look_at_screen` · `run_powershell` 🔒

</details>

<details>
<summary><b>🎭 Character</b></summary>

`act` (start a scene from chat) · `character` (mood, position) · `music` (set a song's mood)

</details>

🔒 = always asks for your **Allow** first. Declining means the tool never runs.

---

## 🧩 How it works

```mermaid
flowchart LR
    U([🧑 You]) -->|voice / text| V[Voice<br/>recorder · STT · wake word]
    U -->|chat| UI[UI<br/>chat · bubble · settings]
    V --> A
    UI --> A[🧠 Agent loop]
    A <-->|messages + tools| P[(AI provider<br/>Gemini · Groq · Ollama<br/>Claude · OpenAI)]
    A -->|tool calls| T[🛠 Tools<br/>apps · files · web · system]
    T -->|🔒 risky?| C{Allow card}
    A --> D[🎭 Director]
    M[🎵 Music watcher<br/>+ mood classifier] --> D
    D --> S[Scenes & actions]
    S --> R[GPU character<br/>Qt Quick · D3D11]
    S --> FX[GPU effects<br/>back + front layers]
    A --> DB[(SQLite<br/>tasks · reminders · memory)]
```

<details>
<summary><b>🎨 Rendering details</b></summary>

- **One full-screen transparent window** holds three layers: back effects (z −1000), her body (z 0) and front effects (z 1000). The window never moves; she moves inside it.
- **Frame clock:** Qt Quick's own vsync with real delta time. When she's calm it drops to 30 fps; when she's hidden nothing runs.
- **Click-through:** clicks reach her only on her body. The window's click-through flag switches as the cursor enters or leaves her shape, and effects never catch clicks.
- **Smooth motion:** every action crossfades from the previous pose for at least 0.2 s; walks ease in and out, and the stride follows the distance covered.
- **Performance (2560×1440):** about 11% of one CPU core standing still at 30 fps, and about 41% at 58–59 fps in party scenes with full-screen effects.

</details>

<details>
<summary><b>🎵 Music pipeline</b></summary>

1. Windows media controls report the current track.
2. The AI classifies its mood once per song (happy, party, sad, heartbreak, romantic, calm, sleepy, nostalgic, motivational, dark…).
3. While classifying, she keeps the current scene, so there's no neutral blip.
4. Audio analysis finds the beat, and the director picks a scene variant that hasn't played recently.

</details>

---

## 📂 Project layout

```
quptan/
├── app.py                 app entry: window, tray, hotkeys
├── brain/                 AI providers + agent loop
├── tools/                 every PC action, one registered function each
├── stage/                 animation system: rig, actions, scenes, director, GPU character + effects
│   └── qml/               Qt Quick scenes for body parts and effect layers
├── music/                 now-playing watcher, beat analyzer, mood classifier
├── voice/                 recorder, speech-to-text, text-to-speech, wake word
├── ui/                    chat panel, speech bubble, confirm card, settings
├── proactive.py           reminders, nudges, morning brief, idle sleep
└── storage.py             SQLite: tasks, reminders, memory, chat history
assets/
├── quptan_source.webp     the approved artwork (her permanent identity)
└── character/             face patches, rig parts, manifest, Live2D layer brief
tools/                     art pipeline: cutout, rig cutting, face baking
tests/                     tool, agent and music tests (no key needed)
```

<details>
<summary><b>Where your data lives</b></summary>

| What | Where |
|---|---|
| Settings | `%APPDATA%\Quptan\settings.json` |
| Tasks, reminders, memory, chat | `%APPDATA%\Quptan\quptan.db` |
| Error log (no-console mode) | `%APPDATA%\Quptan\quptan.log` |
| API keys | Windows Credential Manager |

</details>

---

## 🧪 Run the tests

```powershell
.\.venv\Scripts\python tests\test_tools.py
.\.venv\Scripts\python tests\test_agent.py
.\.venv\Scripts\python tests\test_music.py
```

---

## 🧰 Extend her

<details>
<summary><b>➕ Add a new ability</b></summary>

Write a function in `quptan/tools/` and decorate it. The AI picks it up automatically.

```python
from quptan.tools.registry import tool

@tool('say_hello', 'Greets someone by name.',
      {'name': {'type': 'string', 'description': 'Who to greet'}},
      ['name'], permission='always', status='Saying hello')
def say_hello(ctx, name: str) -> str:
    return f'Hello, {name}!'
```

</details>

<details>
<summary><b>🎬 Add a scene or an action</b></summary>

- **Scene:** write a generator in `quptan/stage/scenes.py` that yields steps (poses from `actions.py`, effects via `ctx.fx`) and add it to `SCENES`. The director rotates variants so they don't repeat.
- **Action:** add a pose function in `quptan/stage/actions.py`; arms aim with IK at landmarks on her body.

</details>

<details>
<summary><b>😊 Add a face or an outfit</b></summary>

- **Face:** add face patches in `tools/bake_rig.py` and re-run it.
- **Outfit or look:** make a new character pack folder with the same `manifest.json` format and point `CHARACTER_DIR` at it.

</details>

---

## ⚠️ Known limits

<details>
<summary><b>Show the list</b></summary>

- **Joints can show breaks.** Her parts are cut from one flattened drawing, so nothing is painted under the joints. The fix is layered art; see [`assets/character/LAYERS_NEEDED.md`](assets/character/LAYERS_NEEDED.md).
- **One drawing, one pose.** Kneeling, crossed arms, turning her back and a true spin need extra drawings. The spin is a flat paper-doll flip.
- **Speech recognition.** The built-in Windows recognizer is offline but basic and English-only. For better accuracy and Arabic, choose OpenAI Whisper in Settings → Voice, or install local Whisper: `.\.venv\Scripts\python -m pip install faster-whisper`.
- **Arabic speech output** needs an Arabic Windows voice (Settings → Time & language → Speech → Add voices).
- **Browser automation** opens and reads pages but doesn't click inside them yet.
- **The active window's title** is sent to the AI with each message so "this document" works. Turn it off in Settings → Permissions.

</details>

---

## 🗺 Roadmap

- [x] Animated character on the desktop with moods and scenes
- [x] Free AI providers (Gemini, Groq, OpenRouter, Ollama)
- [x] Real PC actions with permission cards
- [x] Tasks, reminders and memory
- [x] Music mood reactions with screen-wide effects
- [x] One-window GPU rendering, smooth crossfades
- [ ] Layered art + skeletal mesh bending (no joint gaps)
- [ ] Clicking and typing inside web pages
- [ ] More poses and outfits
- [ ] Calendar sync

---

<div align="center">

Made with 💜 by **radwahamada**

</div>
