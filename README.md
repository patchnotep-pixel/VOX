# VOX

[한국어](README.ko.md)

VOX is an AI character you talk to from Safari on your iPhone. It answers you and controls your Ubuntu PC for you.
Speech recognition, conversation, screen analysis and speech synthesis all run on your own PC, and nothing is installed on the iPhone.

![Talking, Task Mode, messages and settings](docs/screens.webp)

VOX speaks English by default. To switch everything to Korean (screen, voice, listening and commands), open `…` → **Settings** → **Language** → **한국어**.

## What it can do

| Feature | Example |
|---|---|
| Voice chat | Say "Hey, Vox", then just talk |
| Messages | Tap the message button and type. Ask questions or have it work on the PC |
| Control apps | "What's 12 times 34 on the calculator?" |
| Music and video | "Play some jazz on YouTube", "Turn the volume down" |
| See and use the screen | "What's on my screen?", "Click the login button" |
| Files and notes | "Make a shopping note on the desktop with milk and eggs" |
| Memory | "Remember that I love ramen" |
| Build apps | In Code Mode: "A tip calculator", then "Make the buttons pink" |
| Terminal and Claude Code | "Open Claude in the terminal, finish the setup and ask it to build a to-do app" |

VOX also laughs along when it hears you laugh. It uses the microphone for this, not the camera.

## Three modes

Switch between them with the `…` button.

- **Normal Mode**: the default screen for talking and controlling the PC.
- **Task Mode**: splits a complex request into a task list and works through it one by one. VOX switches to it automatically when a request is complex. You can add more tasks while it works. If it gets stuck, it pauses, and you can say "continue" to resume.
- **Code Mode**: build your own apps by describing them. See below.

## Messages

The message button in the bottom bar opens the conversation in any mode.

- Everything you say or type ends up in the same thread, together with task lists and yes/no questions.
- Typed messages are answered in text only. If you speak, VOX also answers out loud.
- Ask a question and you get a full written answer. Ask for something on the PC and VOX does it.
- Answers are laid out with headings, lists, tables and links, and code has a copy button.
- Tap the model name at the top to switch models or download a new one.

## Code Mode: build your app with VOX

![Code Mode: the start screen, VOX writing the code, and the finished game](docs/code.webp)

Open `…` → **Code Mode** and say or type what you want, such as "a to-do list" or "a snake game".

- VOX writes the app while you watch, then opens it right there on your phone. Tap the arrows in its corner to use it full screen.
- Ask for changes in your own words. Every change becomes a new version, and you can step back and forward between versions.
- If the app hits an error, VOX tries to fix it once by itself. After that a **Fix it** button appears.
- The grid button at the top right opens **My apps**. The files are in the `VOX Apps` folder in your home folder, one HTML file per app, and also open in any browser on the PC.
- The model list only shows models that are good at coding. Code Mode works right away with `qwen3.5:4b`, which VOX already has. For better apps, download `qwen3.5:9b` (6.6 GB) from the list.

Apps are single web pages that work offline. They run in an isolated frame that can't reach VOX, your login, the PC or the internet. What you enter in an app is saved on the PC next to it.

## Settings

Open `…` → **Settings**. Changes apply right away and are saved on the PC. VOX stays on screen while you change things, so you can see the result.

| Section | What you can change |
|---|---|
| Language | English or Korean |
| Look | Eye color (the hands, buttons and message bubbles follow it), movement, text size, hands, captions, keeping the phone screen on, when to fall asleep |
| Voice | 10 voices, speed, volume, listening sound |
| Listening | Whether to wait for "Hey, Vox", how long to keep listening, how long a pause ends a sentence, laughing along |
| Answers | Length, mood, your name, how VOX should talk to you |
| Working on the PC | Automatic Task Mode, asking before every action, search engine |
| Memory | Whether to remember conversations, view, add or delete memories, erase everything |
| AI model | Which model VOX thinks with |
| Signing in | How long to stay signed in, new PIN, signing out here or everywhere |
| This PC | Memory, disk, CPU and graphics card status |

Like VOX? **Star on GitHub** is at the top of Settings.

## Requirements

- Ubuntu desktop (GNOME) on a 64-bit Intel or AMD PC
- An NVIDIA graphics card is recommended (developed and tested with 8 GB)
- 16 GB of RAM recommended, and about 10 GB of disk space for the models
- To connect from outside your network: a public IP address, or port forwarding for TCP 80 and 1234

## Install and run

```bash
git clone https://github.com/patchnotep-pixel/VOX.git
cd VOX
./start.sh
```

`start.sh` installs the packages and models it needs. It asks for your PC password on the first run.

1. Type the address shown in the terminal into Safari on your iPhone.
2. Enter the four-digit PIN shown in the terminal and allow the microphone.
3. Say "Hey, Vox".

To try it on the PC only, run `./start.sh --local`. Press Ctrl+C in the terminal to stop VOX.

## Security

- The site is served over HTTPS only. The certificate comes from Let's Encrypt and renews automatically.
- The PIN changes every time VOX starts. Five wrong attempts lock login for 1 minute, and the lock grows to as long as 12 hours if the attempts continue.
- Nobody can control the PC without logging in.
- VOX asks first before it shuts down the PC, moves files to the trash, clicks buttons that pay, delete or send, or runs terminal commands that could be risky.
- VOX never fills in password or login screens in the terminal. It hands them to you.

> [!WARNING]
> VOX opens a page to the internet that can control your PC. Don't share your PIN, and turn VOX off when you aren't using it. The record that a certificate was issued for your public IP address is visible to anyone.

## Privacy

- Voice recordings are not saved.
- Apps from Code Mode, and what you enter in them, stay in `~/VOX Apps` on your PC.
- Conversations and memories are stored only on your PC, in `~/.local/share/vox/memory.db`. To delete them, say "erase your memory" or use **Settings** → **Memory**. Settings are in `settings.json` in the same folder.
- VOX connects to the internet only to install itself, download models, get certificates, check that it can be reached from outside, and do things you ask for, such as a web search or YouTube.
- Programs that VOX opens for you, such as Claude Code, talk to their own servers.

## Built with

| Role | Technology |
|---|---|
| Conversation and planning | Ollama, `gemma4:e2b` |
| Screen analysis | Ollama, `qwen3.5:4b` |
| Building apps | Ollama, `qwen3.5:4b` or `qwen3.5:9b` |
| Speech recognition | faster-whisper, Silero VAD |
| Speech synthesis | Supertonic |
| Laughter detection | YAMNet (ONNX) |
| Server | Python, aiohttp, WebSocket |
| Interface | HTML, CSS, JavaScript (no framework) |
| Font | [Inter](https://rsms.me/inter/) (SIL Open Font License, included in `web/`) |
| Terminal control | tmux |

## Environment variables

| Name | Default | Description |
|---|---|---|
| `VOX_MODEL` | `gemma4:e2b` | Model for conversation and planning |
| `VOX_EYES` | `qwen3.5:4b` | Model that looks at the screen |
| `VOX_HOME` | `~/.local/share/vox` | Folder for models and memories |

## Project structure

```
start.sh          Install and run
vox/
  __main__.py     Entry point
  app.py          Login, conversation flow, web server
  brain.py        Understands requests, splits tasks, runs them
  desktop.py      Apps, windows, mouse, keyboard, files
  terminal.py     Terminal and Claude Code control
  models.py       Written answers, switching and installing models
  builder.py      Code Mode: writes, stores and isolates apps
  en.py, ko.py    Prompts, word patterns and replies in each language
  lang.py         Current language
  settings.py     Settings and their allowed values
  speech.py       Speech recognition, speech synthesis, laughter detection
  memory.py       Memory
  engine.py       Runs a private Ollama instance
  net.py          HTTPS, certificates, ports
web/              The interface shown on the iPhone
docs/             Pictures for this page
```

## If you can't connect

The terminal shows the reason and how to fix it. Common cases:

- **The PC is behind a router**: VOX tries to open the ports by itself. If that fails, forward TCP 80 and 1234 to the PC in the router settings.
- **Your internet provider doesn't give you a public IP address (CGNAT)**: there is no way in from outside. Ask the provider for a public IP address.
- **The microphone doesn't work**: in Safari, tap the button on the left of the address bar → Website Settings → Microphone → Allow.

## Known limits

- While the PC screen is locked, you can talk to VOX but it can't control the PC.
- With 8 GB of graphics memory, switching models takes about 10 to 30 seconds.
- Code Mode suits small apps of one screen, such as lists, calculators and a snake game. Bigger games such as Tetris or 2048 often come out broken. A small local model can make mistakes, so check anything important, such as calculations.
- VOX uses small local models, so it sometimes misunderstands requests. Models smaller than 2.5 GB only write answers, and the default model keeps planning the PC work.

## Uninstall

```bash
rm -rf ~/.local/share/vox
sudo rm -f /etc/sysctl.d/60-vox.conf
sudo sysctl net.ipv4.ip_unprivileged_port_start=1024
```
