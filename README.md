<div align="center">

<img src="docs/banner.svg" alt="Quptan says: Hi, I'm Quptan. I live on your desktop, chat with you by voice or text, dance to your music, and get real things done on your PC." width="100%">

<br><br>

![Windows](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?style=flat-square&logo=windows&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white)
![Qt](https://img.shields.io/badge/PySide6-Qt%20Quick-41CD52?style=flat-square&logo=qt&logoColor=white)
![Direct3D](https://img.shields.io/badge/Rendering-Direct3D%2011-5C2D91?style=flat-square)
![SQLite](https://img.shields.io/badge/Storage-SQLite-003B57?style=flat-square&logo=sqlite&logoColor=white)
![Status](https://img.shields.io/badge/Status-Active%20development-7A4BD1?style=flat-square)

**[Overview](#overview)** &nbsp;|&nbsp; **[Showcase](#showcase)** &nbsp;|&nbsp; **[Highlights](#highlights)** &nbsp;|&nbsp; **[Case study](#case-study)** &nbsp;|&nbsp; **[Tech stack](#tech-stack)** &nbsp;|&nbsp; **[Architecture](#architecture)** &nbsp;|&nbsp; **[Run it](#run-it)** &nbsp;|&nbsp; **[Roadmap](#roadmap)**

</div>

<br>

## Overview

**Quptan** (Arabic *قبطان*, "captain") is a personal AI companion for the Windows desktop. She is an animated character who stands on top of your windows, walks around the screen, and reacts to what is happening on your PC.

You talk to her by voice or text in English or Arabic. Behind the character is an AI agent that can open apps, find and read files, search the web, manage tasks and reminders, and remember what matters to you. When music plays, she reads the song's mood and dances to the beat with full-screen effects.

> *"Not a chatbot in a window. A character who lives on the desktop and actually helps."*

<br>

## Showcase

<div align="center">

<img src="docs/moods.png" alt="Quptan's moods: idle, happy, excited, sad, thinking, surprised, confused, sleepy" width="100%">

<sub>Eight of her expressions, composed at runtime from face layers on her original artwork.</sub>

</div>

<br>

## Highlights

<table>
<tr>
<td width="50%" valign="top">

#### Living character
A 15-part bone rig cut from her artwork and drawn on the GPU. More than 30 actions (walk, run, hop, sit on the taskbar, wave, clap, hug, blow a kiss) and a scene for every mood, each with an intro, a loop and an outro.

</td>
<td width="50%" valign="top">

#### Music reactions
She watches what is playing in Spotify, the browser or any media app. The AI classifies the song's mood, audio analysis finds the beat, and she performs a matching scene with confetti, fireworks, rain, hearts or a disco ball.

</td>
</tr>
<tr>
<td valign="top">

#### Real assistant
35 tools across apps, files, web, system and productivity. Risky actions show an Allow card first, and each permission group can be switched off so the AI never sees it.

</td>
<td valign="top">

#### Voice and two languages
Push-to-talk or a "Hey Quptan" wake word, spoken replies in a female voice that can be interrupted, and replies in English or Egyptian Arabic. Quick commands work even with no AI key.

</td>
</tr>
</table>

<br>

## Case study

Building a character that lives on the desktop raised problems a normal app never has. These are the main ones and how they were solved.

<details open>
<summary><b>1. Smooth motion in a transparent window</b></summary>
<br>

**Problem.** The first version moved and resized its window every frame to follow her. Motion was choppy and the frame time was uneven.

**Solution.** One full-screen transparent window that never moves, holding three GPU layers: back effects, her body, front effects. Frames follow Qt Quick's own vsync with real delta time, every action crossfades from the previous pose for at least 0.2 s, and walks ease in and out with the stride matched to the distance.

| Metric (2560×1440) | Result |
|---|---|
| Missed frames in a 7 s party scene | 29–75 before, 1–30 after |
| CPU while standing still | about 11% of one core (drops to 30 fps) |
| CPU in party scenes with full-screen effects | about 41% of one core at 58–59 fps |
| CPU while hidden | nothing runs |

</details>

<details>
<summary><b>2. Clicks that pass through, except on her</b></summary>
<br>

**Problem.** A full-screen window on top of everything would block the whole desktop.

**Solution.** The window is click-through by default. As the cursor moves, it is tested against the polygons of her body parts, and the Windows click-through flag is switched off only while the cursor is over her. Effects never catch clicks, so you can work under the confetti.

</details>

<details>
<summary><b>3. A song's mood, decided once</b></summary>
<br>

**Problem.** Early versions flickered between sad and heartbreak, and briefly dropped to neutral on every track change.

**Solution.** The mood is classified once per song and cached. While the new song is being classified, the current scene keeps playing, then blends out into the new scene's intro.

</details>

<details>
<summary><b>4. Safe by design</b></summary>
<br>

- API keys live only in Windows Credential Manager, never in files, and Settings refuses a key that belongs to another provider.
- Destructive tools (deleting to the Recycle Bin, running PowerShell) always wait for an explicit Allow. Declining means the tool never runs.
- Permission groups that are off are removed from the AI's tool list entirely.

</details>

<details>
<summary><b>5. Free AI first</b></summary>
<br>

Quptan works with free providers out of the box: Google Gemini and Groq (free tiers, no card), OpenRouter's free models, or Ollama running fully offline. Claude, OpenAI and any OpenAI-compatible server are also supported. The live tests used Gemini: a two-step request (open a search, then add a task) finished in about 5 seconds, and an Arabic request set the correct reminder and was answered in Egyptian Arabic.

</details>

<br>

## Tech stack

| Area | Technology |
|---|---|
| Language | Python 3.12 |
| UI and rendering | PySide6 (Qt 6), Qt Quick on Direct3D 11, QML particle systems |
| Animation | Custom bone rig with IK, scene sequencer, mood director |
| AI | Gemini, Groq, OpenRouter, Ollama, Claude, OpenAI through one agent loop with tool calling |
| Voice | Windows speech (offline), optional Whisper, silence-detecting recorder, wake word |
| Music | Windows media controls (WinRT), loopback audio capture, beat analysis with NumPy |
| Documents | pypdf, Word and image reading |
| Storage | SQLite for tasks, reminders, memory and chat history |
| Security | Windows Credential Manager for keys |

<br>

## Architecture

```mermaid
flowchart LR
    U([User]) -->|voice| V[Voice<br/>recorder, speech-to-text, wake word]
    U -->|text| UI[Interface<br/>chat, bubble, settings]
    V --> A
    UI --> A[Agent loop]
    A <-->|messages and tools| P[(AI provider)]
    A -->|tool calls| T[Tools<br/>apps, files, web, system]
    T -->|risky| C{Allow card}
    A --> DB[(SQLite)]
    A --> D[Director]
    M[Music watcher<br/>mood and beat] --> D
    D --> S[Scenes and actions]
    S --> R[GPU character]
    S --> FX[GPU effects]
```

<details>
<summary><b>Project layout</b></summary>

```
quptan/
├── app.py           window, tray, hotkeys
├── brain/           AI providers and the agent loop
├── tools/           every PC action, one registered function each
├── stage/           rig, actions, scenes, director, GPU character and effects
│   └── qml/         Qt Quick scenes for body parts and effect layers
├── music/           now-playing watcher, beat analyzer, mood classifier
├── voice/           recorder, speech-to-text, text-to-speech, wake word
├── ui/              chat panel, speech bubble, confirm card, settings
├── proactive.py     reminders, nudges, morning brief, idle sleep
└── storage.py       SQLite storage
assets/              her artwork, face layers and rig parts
tools/               art pipeline: cutout, rig cutting, face baking
tests/               tool, agent and music tests (no key needed)
```

</details>

<br>

## Run it

```powershell
git clone https://github.com/radwahamada1/quptan.git
cd quptan
.\setup.ps1
.\Quptan.bat
```

Requires Windows 10 or 11, Python 3.12 and a GPU with Direct3D 11. Then right-click her, open **Settings → AI**, pick a provider, paste a key if it needs one, and press **Test connection**.

<details>
<summary><b>Controls</b></summary>

| Action | Result |
|---|---|
| Double-click her, or <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Q</kbd> | Opens the chat panel |
| <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>K</kbd> | Push-to-talk |
| Say "Hey Quptan" | Starts listening (enable in Settings → Voice) |
| Drag her | Moves her; the spot is remembered |
| <kbd>Ctrl</kbd> + mouse wheel | Resizes her |
| Right-click her | Menu: chat, talk, to-do list, size, moods, hide, settings, quit |
| "Quptan, hide / come back / move here / go to sleep" | Works without an AI key |

</details>

<details>
<summary><b>AI providers</b></summary>

| Provider | Cost | Key |
|---|---|---|
| Google Gemini | Free tier | [aistudio.google.com/apikey](https://aistudio.google.com/apikey) |
| Groq | Free tier | [console.groq.com/keys](https://console.groq.com/keys) |
| OpenRouter | Free models | [openrouter.ai](https://openrouter.ai) |
| Ollama | Free, offline | [ollama.com](https://ollama.com), then `ollama pull qwen2.5:7b` |
| Claude | Paid | [console.anthropic.com](https://console.anthropic.com) |
| OpenAI | Paid | [platform.openai.com](https://platform.openai.com) |

</details>

<details>
<summary><b>All 35 tools</b></summary>

| Group | Tools |
|---|---|
| Apps and windows | `open_app`, `list_windows`, `get_active_window`, `window_action` |
| Files | `find_files`, `open_path`, `read_file`, `search_in_files`, `save_note`, `move_to_recycle_bin` (asks first) |
| Web | `open_url`, `web_search`, `read_webpage`, `read_current_browser_page` |
| Productivity | `add_task`, `list_tasks`, `complete_task`, `update_task`, `delete_task`, `add_reminder`, `list_reminders`, `cancel_reminder`, `remember`, `forget` |
| System and media | `media_control`, `system_info`, `read_clipboard`, `copy_to_clipboard`, `look_at_screen`, `run_powershell` (asks first) |
| Character | `act`, `character`, `music` |

</details>

<details>
<summary><b>Tests</b></summary>

```powershell
.\.venv\Scripts\python tests\test_tools.py
.\.venv\Scripts\python tests\test_agent.py
.\.venv\Scripts\python tests\test_music.py
```

</details>

<br>

## Roadmap

- [x] Animated desktop character with moods and scenes
- [x] Free AI providers and an agent with real PC tools
- [x] Tasks, reminders and long-term memory
- [x] Music mood reactions with full-screen effects
- [x] One-window GPU rendering with smooth crossfades
- [ ] Layered artwork with skeletal mesh bending, so joints never show gaps
- [ ] Clicking and typing inside web pages
- [ ] More poses and outfits
- [ ] Calendar sync

<br>

---

<div align="center">

**Designed and built by [radwahamada](https://github.com/radwahamada1)**

<sub>Quptan's character design and artwork belong to the author.</sub>

</div>
