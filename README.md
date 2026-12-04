# Quptan (قبطان)

Your personal AI companion on the Windows desktop. Quptan is an animated character, drawn from your approved artwork. She floats on top of your other windows. You can talk to her by voice or text, and she does real things on your PC.

## Run her

First time only (already done on this PC):

```powershell
.\setup.ps1
```

Then start her with either of these:

```powershell
.\Quptan.bat
```

```powershell
.\.venv\Scripts\pythonw.exe run_quptan.pyw
```

To run with a console that shows errors, use `.\.venv\Scripts\python.exe -m quptan`.

**Give her a brain.** Right-click Quptan → Settings → AI and pick a provider. Paste the key if one is needed, press **Load models**, pick a model, then press **Test connection** and **Save**. Keys are stored in Windows Credential Manager, never in a file or in this folder.

| Provider | Cost | What you need |
|---|---|---|
| Google Gemini | Free tier, no card | A Google account; create a key at aistudio.google.com/apikey |
| Groq | Free tier, no card | A key from console.groq.com/keys |
| OpenRouter | Free models (`:free`) | A key from openrouter.ai; low daily limits |
| Ollama | Free, runs on this PC, no account | Install from ollama.com, then `ollama pull qwen2.5:7b` (about 4.7 GB) |
| Claude (Anthropic) | Paid credit | A key from console.anthropic.com |
| OpenAI | Paid credit | A key from platform.openai.com |
| Other OpenAI-compatible | Varies | The server address |

Settings refuses a key that belongs to a different provider. Free tiers have rate limits; when one is hit, Quptan says so.

## How to interact

| Do this | And she… |
|---|---|
| Double-click her, or press **Ctrl+Alt+Q** | opens the chat panel (and comes back if hidden) |
| Press **Ctrl+Alt+K**, or click 🎙 | listens; just talk, she stops when you pause |
| Say **"Hey Quptan"** (turn on in Settings → Voice) | starts listening; "Quptan, hide / come back / move here / stop" work instantly |
| Drag her | moves her anywhere on the desktop; the spot is remembered |
| **Ctrl+mouse wheel** on her | resizes her |
| Right-click her | menu: chat, talk, to-do list, size, moods preview, hide, settings, quit |
| Click her while she speaks | interrupts her |
| Tray icon | show/hide, chat, talk, settings, quit |

Typed or spoken phrases such as "Quptan, hide", "come back", "move here" and "go to sleep" work even without an AI key.

## Status

### Tested on this PC

- **Character (rebuilt animation system).** She's a bone rig cut from her approved artwork, drawn by the GPU, living on the whole desktop.
  - 15 jointed parts (head, torso, hips, upper arms, forearms, simple hands, thighs, shins, boots) with IK for hands and feet, plus her face patches, tears and blush on the head bone.
  - Action library: walk, run, hop, crouch, sit on an edge (taskbar or a window top), lie down, stand up, wave, point, clap, a paper-doll spin, victory, hands on hips, stomp, reach and pick up, hold or hug a prop, heart-hands, blow a kiss, yawn, stretch, rub eyes, cover face, wipe tears, hand to chin, hand to ear, and being held while dragged. Every change eases from the previous pose.
  - Scenes: each mood plays a script (intro, loop with random variations, outro) with at least two variants: happy, party, sad, heartbreak, romantic, calm, sleepy, surprised, annoyed, motivational, nostalgic, plus gift, dreamy, dark and an "unknown song" head-bob.
  - She walks to purposeful spots (a stage spot, a quiet spot, a prop), stays on screen, keeps clear of the middle of the window you're using, and can hop up onto window tops and fall if that window moves.
  - Props are separate objects: teddy, pillow, gift (opens), flowers, balloons. She walks to them, picks them up, holds them and puts them down.
  - Screen-wide GPU effects in a layer behind her and a layer in front: rain, clouds, tint, light rays, confetti, poppers, fireworks, a disco ball with sweeping spotlights and lasers, hearts, pink sparkles, dust motes, z's, music notes, smoke, a flash, and a kiss heart that flies toward you.
  - One full-screen transparent window holds the back effects, her body and the front effects. The window never moves; she moves inside it. Frames follow Qt Quick's own frame clock (vsync) with real delta time; when she's calm it drops to 30 fps, and when hidden nothing runs.
  - Clicks reach her only on her body; everything else passes through (the window's click-through is switched on and off as the cursor enters or leaves her shape). Effects never catch clicks.
  - Every action crossfades from the previous pose for at least 0.2 s; walks speed up and slow down, and the stride follows the distance covered.
  - Song mood drives the scene, the beat drives the dance, and a track change blends out the current scene and plays the new intro.
  - Captured on the real desktop: happy dance, party with disco ball, sit-and-cry in rain, heartbreak lie-down, teddy hug, blown kiss with flying heart, romantic hearts, full-screen fireworks, and a sad-to-party track change.
- **Interface.** Chat panel, to-do and reminders view, speech bubble with action buttons, the Allow / Don't allow card, settings window and tray icon.
- **Launch.** `Quptan.bat` starts her with no console. A second launch summons the running Quptan instead of starting another. **Ctrl+Alt+Q** opens the chat.
- **Quick commands** work without an AI key: "Quptan, hide", "come back", "move here", "go to sleep". Only whole phrases count, so "hide my desktop icons" still goes to the AI.
- **Real actions, run for real.** The groups below can be turned off in Settings → Permissions.
  - Apps and windows: launched Notepad, found its window, focused it and closed it.
  - Browser: opened a link in Chrome and refused a `file://` link. Read a web page's text.
  - Files: found `F:\RADAR` by name in about 2 seconds. Read txt, PDF, Word and images. Searched inside files. Moved a file to the Recycle Bin.
  - System: volume up and down, battery and time.
  - Screen: took a screenshot from the AI thread.
- **Tasks, reminders and memory.**
  - Add, complete, update and delete tasks.
  - Reminders, which reject past times.
  - Remember and forget facts.
  - A due reminder popped up above her head with Snooze and Got it buttons.
- **Agent loop** (tested with a scripted stand-in for the AI):
  - Tools run in sequence and the results come back to the AI.
  - Risky tools wait for your Allow. Declining means the tool never runs.
  - Turned-off permissions are hidden from the AI entirely.
  - Errors appear in the chat.
- **Voice.**
  - Speech out uses a female Windows voice, and she can be interrupted mid-sentence.
  - The microphone records with silence detection.
  - Offline Windows dictation turns a WAV into text (basic accuracy).
- **AI brain, live with Google Gemini (free tier, `gemini-3-flash-preview`):**
  - A two-step request opened a Google search in Chrome and added a task for tomorrow at 10:00. She replied in about 5 seconds.
  - A follow-up made the task high priority and saved a preference to memory.
  - An Arabic request set a reminder for the right date and time, and she replied in Egyptian Arabic.
  - The same flow works inside the app window, with tool steps shown in the chat.
- **Claude and OpenAI connections.** The keys were accepted, but both accounts had no credit, so no conversation ran. Quptan says so clearly.

### Built, but not yet run live

- A full conversation on Claude, OpenAI, Groq, OpenRouter or Ollama (Gemini is tested). Whisper speech recognition, both the OpenAI service and local.
- "Hey Quptan" wake word on a live microphone.
- **Ctrl+Alt+K** push-to-talk with real speech.
- Reading the browser tab you're on.
- Overdue and due-soon nudges, the morning summary, waking up when you return, and starting with Windows.
- Minimize, maximize and restore windows; play/pause and track keys.
- The new animation system with real Spotify playback (tested with simulated songs and the live Gemini classifier).
- Her hopping onto window tops and falling when that window moves; dragging her and dropping her.
- The `act` tool that lets the AI start a scene from chat ("I love you" → romantic, a gift → opens a present).

## Known limits

- **Speech recognition quality.** The built-in Windows recognizer is offline but basic and English-only. For good accuracy (and Arabic), choose *OpenAI Whisper* in Settings → Voice and add an OpenAI key. Or install local Whisper (offline): `.\.venv\Scripts\python -m pip install faster-whisper`. Its model (~150 MB) downloads on first use.
- **Arabic speech output** needs an Arabic Windows voice: Settings → Time & language → Speech → Add voices. Until then, Arabic replies appear as text only.
- **Browser automation** opens pages and reads them, but does not click buttons inside web pages yet.
- **"Read current browser page"** briefly focuses your browser and copies the address bar. Your clipboard is restored afterwards. If the browser can't be brought to the front, she stops without pressing any keys.
- **Joints can show breaks.** Her body parts are cut from one flattened drawing, so nothing is painted under the joints: a bent elbow or knee exposes a cut edge, and cut parts keep a faint light fringe. Fixing this needs layered art (see the layer list in the animation notes), then a skeletal runtime with mesh bending.
- **What her single drawing can't do.** Her art is one front-facing pose with hands in pockets. Floor-sitting while hugging her knees, kneeling, curling up, crossed arms, hugging herself, turning her back and a true spin aren't possible without extra drawings. The spin is a flat paper-doll flip. Elbows look blocky, the hands are simple added drawings, and covering her face shows two black sleeves.
- **Performance on this PC (2560×1440).** Character alone: about 11% of one CPU core while she stands still (30 fps), about 41% at 58–59 fps in the party and happy scenes with full-screen effects. Frames still miss now and then (roughly 1–30 in 7 s, against 29–75 before the one-window change), from occasional pauses in the app's main thread.
- **Face at large sizes.** At large sizes (the Large menu size on a 150% scaled screen, or bigger), faint seams can show around the outer eye corners in the blink, sleepy and happy-eyes frames. At the default size they aren't noticeable.
- **The window title** of the app you're using is sent to the AI with each message, so "this document" works. Turn this off in Settings → Permissions.

## Planned next

- Clicking and typing inside web pages (browser element control).
- More poses and outfits, once extra drawings of her exist (arms out of pockets, hands, a bent-knee sit, back and side views).
- Calendar sync.

## Project layout

```
assets/quptan_source.webp        your approved artwork (the permanent identity)
assets/character/quptan/         character pack: base.png, face patches, manifest.json (moods)
tools/bake_rig.py                rebuilds the face patches from the artwork
quptan/stage/                    the animation system: bone rig, actions, scenes, director, GPU character, GPU effects
quptan/stage/qml/                Qt Quick scenes for her body parts and the effect layers
assets/character/quptan_rig/     her body parts cut from the artwork (tools/cut_rig_parts.py)
quptan/character/                earlier single-picture renderer (kept for its face/tears drawing helpers)
quptan/brain/                    AI providers (Claude, OpenAI-compatible) and the agent loop
quptan/tools/                    every PC action, each one a small registered function
quptan/voice/                    recorder, speech-to-text, text-to-speech, wake words
quptan/ui/                       chat panel, speech bubble, confirm card, settings
quptan/proactive.py              reminders, nudges, morning brief, idle sleep
tests/                           tool tests and agent-loop tests (no key needed)
```

### Extending her

- **A new scene:** write a generator in `quptan/stage/scenes.py` that yields steps (poses from `actions.py`, effects via `ctx.fx`) and add it to `SCENES`. The director picks variants so they don't repeat.
- **A new action:** add a pose function in `quptan/stage/actions.py`; arms aim with IK at landmarks on her body.
- **A new face:** add face patches in `tools/bake_rig.py` and re-run it.
- **A new outfit or look:** make a new character pack folder with the same manifest format and point `CHARACTER_DIR` at it.
- **A new ability:** write a function in `quptan/tools/` and decorate it with `@tool(name, description, params, permission=..., confirm=...)`. The AI picks it up automatically.

Settings live in `%APPDATA%\Quptan\settings.json`; tasks, reminders, memories and chat history live in `%APPDATA%\Quptan\quptan.db`. When she runs without a console, errors go to `%APPDATA%\Quptan\quptan.log`.

Run the tests:

```powershell
.\.venv\Scripts\python tests\test_tools.py; .\.venv\Scripts\python tests\test_agent.py
```
