<div align="center">

<img src="docs/banner.svg" alt="Quptan chatting: 'I finished my project today!' 'That's amazing! Time to celebrate.'" width="100%">

<br>

### Not a chatbot in a window. A character who lives on your desktop and actually helps.

![Windows](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?style=flat-square&logo=windows&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white)
![Qt](https://img.shields.io/badge/PySide6-Qt%20Quick-41CD52?style=flat-square&logo=qt&logoColor=white)
![Free AI](https://img.shields.io/badge/AI-free%20providers%20supported-7A4BD1?style=flat-square)

[What she does](#what-she-does) &nbsp;·&nbsp; [Meet her](#meet-her) &nbsp;·&nbsp; [Talk to her](#talk-to-her) &nbsp;·&nbsp; [Get started](#get-started) &nbsp;·&nbsp; [Abilities](#abilities) &nbsp;·&nbsp; [How it works](#how-it-works) &nbsp;·&nbsp; [FAQ](#faq)

</div>

<br>

## What she does

<table>
<tr>
<td width="33%" valign="top" align="center">

**Lives on your desktop**

<sub>Walks around your screen, sits on the taskbar, hops onto windows, and shows how she feels with 15 mood scenes.</sub>

</td>
<td width="33%" valign="top" align="center">

**Gets things done**

<sub>Opens apps, finds and reads files, searches the web, and keeps your tasks, reminders and memories.</sub>

</td>
<td width="33%" valign="top" align="center">

**Feels your music**

<sub>Hears what's playing, reads the song's mood, and dances to the beat with full-screen effects.</sub>

</td>
</tr>
</table>

<br>

## Meet her

<div align="center">
<img src="docs/moods.png" alt="Quptan's moods: idle, happy, excited, sad, thinking, surprised, confused, sleepy" width="100%">
<sub>Her expressions are built from face layers on her original artwork, so she can change mood instantly while she talks.</sub>
</div>

<br>

Quptan (Arabic *قبطان*, "captain") is a personal companion for Windows. She stands on top of your other windows as an animated character, and everywhere outside her body your clicks pass straight through to whatever is underneath, so she never gets in the way.

**Her body.** A 15-part jointed rig (head, torso, hips, arms, hands, legs and boots) cut from her artwork and drawn by the GPU. Every move eases out of the last one, walks speed up and slow down naturally, and her hands and feet aim with inverse kinematics.

**Her actions.** More than 30: walk, run, hop, crouch, sit on an edge, lie down, wave, point, clap, spin, victory pose, hands on hips, stomp, pick things up, hug a teddy, heart-hands, blow a kiss, yawn, stretch, rub her eyes, cover her face, wipe tears, think with a hand on her chin, and more.

**Her moods.** Each mood is a little scene with an intro, a loop with random variations, and an outro, so she rarely does the same thing twice:

| Mood | What you'll see |
|---|---|
| Happy, Party | Dancing to the beat, confetti, poppers, a disco ball with sweeping lights and lasers |
| Sad, Heartbreak | Sitting in the rain, wiping tears, lying down under grey clouds |
| Romantic, Dreamy | Floating hearts, pink sparkles, a blown kiss that flies toward you |
| Calm, Sleepy | Slow sway, dust motes, floating z's, a nap on the taskbar |
| Surprised, Annoyed | A jolt and a flash, or hands on hips with a stomp |
| Motivational, Nostalgic, Dark | Victory poses and light rays, a quiet look back, smoke and a dim tint |
| Gift | She walks to a present and opens it |

**Her props.** A teddy, a pillow, a gift, flowers and balloons are real objects on screen. She walks over, picks them up, holds or hugs them, and puts them down.

<br>

## Talk to her

Type in the chat panel or just speak. She answers in a female voice, and you can interrupt her mid-sentence.

| You say | Quptan |
|---|---|
| "Remind me tomorrow at 10 to call the bank." | Sets the reminder and confirms the time. When it's due, it pops up above her head with Snooze and Got it. |
| "Find my CV and open it." | Searches your drives by name and opens the file. |
| "Summarize this PDF." | Reads the PDF, Word file, text file or image and gives you the key points. |
| "Search for cheap flights to Cairo, then add a task to book one." | Opens the search in your browser and adds the task, in one go. |
| "Make the report task high priority and remember I prefer mornings." | Updates the task and saves the preference to her memory. |
| "ذكريني بكرة الساعة ٨ أكلم ماما" | Sets the reminder for the right date and answers in Egyptian Arabic. |
| "Turn the volume down and skip this song." | Adjusts the volume and changes the track. |
| "Play something happy." | Starts the music and breaks into a dance. |
| "I love you." | Plays the romantic scene. |
| "Quptan, hide." | Disappears until you call her back. Works even with no AI key. |

<br>

## Get started

**You need:** Windows 10 or 11, Python 3.12, and a graphics card with Direct3D 11 (almost any PC from the last ten years).

```powershell
git clone https://github.com/radwahamada1/quptan.git
cd quptan
.\setup.ps1
.\Quptan.bat
```

`setup.ps1` creates a private Python environment in the project folder and installs everything. You only run it once. After that, `Quptan.bat` starts her with no console window. Starting her a second time brings the running Quptan forward instead of opening another one.

### Give her a brain

Right-click her, open **Settings → AI**, choose a provider, paste a key if it needs one, press **Load models**, pick a model, then **Test connection** and **Save**.

| Provider | Cost | Where to get a key |
|---|---|---|
| Google Gemini | Free tier, no card | [aistudio.google.com/apikey](https://aistudio.google.com/apikey) |
| Groq | Free tier, no card | [console.groq.com/keys](https://console.groq.com/keys) |
| OpenRouter | Free models, low daily limits | [openrouter.ai](https://openrouter.ai) |
| Ollama | Free, runs offline on your PC | Install [Ollama](https://ollama.com), then `ollama pull qwen2.5:7b` (about 4.7 GB) |
| Claude | Paid credit | [console.anthropic.com](https://console.anthropic.com) |
| OpenAI | Paid credit | [platform.openai.com](https://platform.openai.com) |
| Any OpenAI-compatible server | Varies | The server address |

Your key is stored in Windows Credential Manager, never in a file. Settings refuses a key that belongs to a different provider, and if a free tier hits its limit, she tells you.

### Controls

| Do this | And she... |
|---|---|
| Double-click her, or <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Q</kbd> | Opens the chat panel, and comes back if she was hidden |
| <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>K</kbd>, or the microphone button | Listens. Just talk; she stops when you pause |
| Say "Hey Quptan" | Starts listening (turn it on in Settings → Voice) |
| Drag her | Moves anywhere on the desktop. The spot is remembered |
| <kbd>Ctrl</kbd> + mouse wheel on her | Resizes her |
| Right-click her | Menu: chat, talk, to-do list, size, moods, hide, settings, quit |
| Click her while she speaks | Stops talking |
| Tray icon | Show or hide, chat, talk, settings, quit |

These phrases work instantly, typed or spoken, even without an AI key: **"Quptan, hide"**, **"come back"**, **"move here"**, **"go to sleep"** and **"stop"**.

<br>

## Abilities

She has 35 abilities. Each group can be switched off in **Settings → Permissions**, and switched-off abilities are hidden from the AI completely. Anything that could cause harm waits for you to press **Allow**; if you decline, it never runs.

| Group | What she can do |
|---|---|
| **Apps and windows** | Open apps, list open windows, see which one you're using, focus, minimize, maximize, restore or close a window |
| **Files** | Find files by name, open files and folders, read text, PDF, Word and images, search inside files, save notes, move files to the Recycle Bin (asks first) |
| **Web** | Open links, search the web, read a web page, read the page you have open in your browser |
| **Tasks and reminders** | Add, list, complete, update and delete tasks; set, list and cancel reminders |
| **Memory** | Remember facts and preferences about you, and forget them on request |
| **System and media** | Volume, play and pause, next and previous track, battery and time, clipboard, take a look at your screen, run a PowerShell command (asks first) |
| **Character** | Start a scene from chat, change her mood or position, set a song's mood |

### She also looks out for you

- Reminds you of tasks that are overdue or due soon.
- Gives you a short summary in the morning.
- Falls asleep when you're away and wakes up when you come back.
- Can start with Windows.

<br>

## How it works

```mermaid
flowchart LR
    U([You]) -->|voice| V[Voice<br/>speech-to-text, wake word]
    U -->|text| UI[Chat panel]
    V --> A
    UI --> A[Agent]
    A <-->|messages and tools| P[(AI provider)]
    A -->|actions| T[Abilities<br/>apps, files, web, system]
    T -->|risky| C{Allow?}
    A --> DB[(Tasks, reminders,<br/>memory)]
    A --> D[Director]
    M[Music<br/>mood and beat] --> D
    D --> S[Scenes]
    S --> R[Her body on the GPU]
    S --> FX[Screen effects]
```

- **The agent** sends your message to the AI with the list of abilities it's allowed to use, runs the ones it picks, and sends the results back until the job is done. You see each step in the chat.
- **The music watcher** reads what's playing from Windows' media controls (Spotify, YouTube in the browser, any media app). The AI decides the song's mood once, the beat is detected from the audio, and the director picks a scene that hasn't played recently. When the track changes, she blends into the new scene.
- **Rendering.** She lives in one transparent full-screen window with three layers: effects behind her, her body, and effects in front. It runs at the screen's refresh rate while she's busy, drops to 30 fps when she's calm, and stops completely when she's hidden.

| On a 2560×1440 screen | CPU use (one core) |
|---|---|
| Standing still | about 11% |
| Party scene with full-screen effects, 58–59 fps | about 41% |
| Hidden | nothing |

<details>
<summary><b>Project layout</b></summary>

```
quptan/
├── app.py           window, tray, hotkeys
├── brain/           AI providers and the agent loop
├── tools/           her abilities, one small function each
├── stage/           body rig, actions, scenes, director, GPU drawing and effects
│   └── qml/         Qt Quick files for her body parts and effect layers
├── music/           now-playing watcher, beat detection, mood classifier
├── voice/           recorder, speech-to-text, text-to-speech, wake word
├── ui/              chat panel, speech bubble, Allow card, settings
├── proactive.py     reminders, nudges, morning summary, sleep when idle
└── storage.py       tasks, reminders, memory and chat history
assets/              her artwork, face layers and body parts
tools/               scripts that prepare the artwork
tests/               tests that run without an AI key
```

</details>

<details>
<summary><b>Where your data is kept</b></summary>

Everything stays on your PC.

| What | Where |
|---|---|
| Settings | `%APPDATA%\Quptan\settings.json` |
| Tasks, reminders, memory and chat history | `%APPDATA%\Quptan\quptan.db` |
| Error log | `%APPDATA%\Quptan\quptan.log` |
| AI keys | Windows Credential Manager |

The title of the window you're using is sent to the AI with each message, so "this document" makes sense to her. You can turn that off in Settings → Permissions.

</details>

<details>
<summary><b>Add your own ability</b></summary>

Write a small function in `quptan/tools/` and decorate it. The AI discovers it automatically.

```python
from quptan.tools.registry import tool

@tool('say_hello', 'Greets someone by name.',
      {'name': {'type': 'string', 'description': 'Who to greet'}},
      ['name'], permission='always', status='Saying hello')
def say_hello(ctx, name: str) -> str:
    return f'Hello, {name}!'
```

New scenes go in `quptan/stage/scenes.py` and new poses in `quptan/stage/actions.py`.

</details>

<details>
<summary><b>Run the tests</b></summary>

```powershell
.\.venv\Scripts\python tests\test_tools.py
.\.venv\Scripts\python tests\test_agent.py
.\.venv\Scripts\python tests\test_music.py
```

</details>

<br>

## FAQ

<details>
<summary><b>Does she cost anything?</b></summary>

No. Quptan itself is free, and Gemini, Groq, OpenRouter's free models and Ollama cost nothing. Claude and OpenAI need paid credit.

</details>

<details>
<summary><b>Can she work offline?</b></summary>

Yes, with Ollama for the AI and the built-in Windows speech recognizer. Quick commands like "Quptan, hide" work with no AI at all.

</details>

<details>
<summary><b>Does she understand Arabic?</b></summary>

She reads and writes Arabic and replies in Egyptian Arabic. To speak Arabic aloud, add an Arabic voice in Windows (Settings → Time & language → Speech → Add voices). For spoken Arabic input, choose Whisper in Settings → Voice, because the built-in Windows recognizer only understands English.

</details>

<details>
<summary><b>Will she get in the way of my work?</b></summary>

No. Clicks pass through everything except her body, she keeps clear of the middle of the window you're using, and you can hide her with one phrase or <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Q</kbd>.

</details>

<details>
<summary><b>Can she do something dangerous on my PC?</b></summary>

Deleting files and running commands always ask for your Allow first, and you can turn whole groups of abilities off so the AI never even knows they exist.

</details>

<details>
<summary><b>What are the current limits?</b></summary>

- Her body is cut from a single drawing, so bent elbows and knees can show a small gap. Layered artwork will fix this.
- Some poses, like kneeling, crossed arms or turning around, need extra drawings first.
- She can open and read web pages, but can't click buttons inside them yet.

</details>

<br>

## Roadmap

- [x] Animated character with moods, scenes and props
- [x] Free AI providers and real PC abilities with Allow cards
- [x] Tasks, reminders and long-term memory
- [x] Music reactions with full-screen effects
- [x] Smooth one-window GPU rendering
- [ ] Layered artwork so joints bend without gaps
- [ ] Clicking and typing inside web pages
- [ ] More poses and outfits
- [ ] Calendar sync

<br>

---

<div align="center">

<sub>Built with Python, Qt Quick and Direct3D 11 &nbsp;·&nbsp; Designed and built by [radwahamada](https://github.com/radwahamada1)</sub>

</div>
