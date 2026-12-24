# VOX

**[Official website: heyvox.pages.dev](https://heyvox.pages.dev)** · [한국어](README.ko.md)

VOX is an AI character you talk to from Safari on your iPhone. It answers you and controls your Windows or Linux PC for you.
Speech recognition, conversation, screen analysis and speech synthesis all run on your own PC, and nothing is installed on the iPhone.

![Talking, Task Mode, messages and settings](docs/screens.webp)

![The VOX app on the PC: choosing a PIN, the address for the iPhone, and the QR code](docs/desk.webp)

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
| Signing in | How long to stay signed in, change the PIN, signing out here or everywhere |
| This PC | Memory, disk, CPU and graphics card status |

Like VOX? **Star on GitHub** is at the top of Settings.

## Requirements

- Windows 10 or 11 (64-bit), or Debian 13 or Ubuntu (24.04 or later). Tested on Windows 11, Debian 13 and Ubuntu 26.04. On Linux, seeing and controlling the screen needs the GNOME desktop
- A 64-bit Intel or AMD PC. An NVIDIA graphics card is recommended (developed with 8 GB)
- 16 GB of RAM recommended, and about 15 GB of disk space
- To connect from outside your network: a public IP address, or port forwarding for TCP 80 and 1234

## Install

Get the installer from [Releases](https://github.com/patchnotep-pixel/VOX/releases).

**Windows**: open `VOX-Setup-4.0.0.exe`. The installer isn't signed, so Windows may show a blue warning. Choose **More info** → **Run anyway**.

**Debian and Ubuntu**:

```bash
sudo apt install ./vox_4.0.0_amd64.deb
```

Then open **VOX** from the Start menu or the app list.

1. Choose a PIN. You need it to sign in from your phone.
2. Wait while VOX downloads its speech tools and AI models. This happens once and is about 10 GB.
3. The window shows your PC's public address. Type it into Safari on your iPhone, or tap **QR code** and point the iPhone camera at it.
4. Enter your PIN, allow the microphone, and say "Hey, Vox".

Closing the window leaves VOX running. To turn it off, use `…` → **Turn off Vox**. The same menu lets VOX start when you log in to the PC.

To run it from the source code on Debian or Ubuntu, use `./start.sh`. Without a window: `vox --terminal`. On this PC only, without opening it to the internet: `vox --local`.

## Security

- The site is served over HTTPS only. The certificate comes from Let's Encrypt and renews automatically.
- You choose the PIN (4 to 8 digits), and it stays the same until you change it. VOX doesn't open to the internet before you have chosen one. Only a scrambled copy is stored, so VOX can't show it to you later. If you forget it, set a new one in the VOX window.
- A fixed PIN gives strangers more time to guess than one that changes at every start. Use 6 digits or more. PINs such as 1234 or 0000 are refused.
- Five wrong attempts lock login for 1 minute, then 5 minutes, and up to 24 hours. Restarting VOX doesn't reset this. Phones that have signed in before are counted separately, so strangers can't lock you out.
- Nobody can control the PC without logging in.
- VOX asks first before it shuts down the PC, moves files to the trash, clicks buttons that pay, delete or send, or runs terminal commands that could be risky.
- The app window's page is only reachable from this PC, with a secret address that changes at every start.
- VOX never fills in password or login screens in the terminal. It hands them to you.

> [!WARNING]
> VOX opens a page to the internet that can control your PC. Don't share your PIN, and turn VOX off when you aren't using it. The record that a certificate was issued for your public IP address is visible to anyone.

## Privacy

- Voice recordings are not saved.
- Apps from Code Mode, and what you enter in them, stay in `~/VOX Apps` on your PC.
- Conversations and memories are stored only on your PC, in `memory.db` in the VOX folder (`~/.local/share/vox` on Linux, `%LOCALAPPDATA%\VOX` on Windows). To delete them, say "erase your memory" or use **Settings** → **Memory**. Settings are in `settings.json` in the same folder.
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
| Terminal control | tmux on Linux, the Windows console on Windows |
| App window | WebKitGTK on Linux, WebView2 on Windows |
| Certificates | Let's Encrypt, with a small built-in client |

## Environment variables

| Name | Default | Description |
|---|---|---|
| `VOX_MODEL` | `gemma4:e2b` | Model for conversation and planning |
| `VOX_EYES` | `qwen3.5:4b` | Model that looks at the screen |
| `VOX_HOME` | `~/.local/share/vox`, `%LOCALAPPDATA%\VOX` | Folder for models and memories |

## Project structure

```
start.sh          Run from the source code
packaging/        Builds the .deb and the Windows installer
vox/
  host.py         The app: window, first setup, starts and watches the server
  window.py       The window on Linux and Windows
  prepare.py      Installs what VOX needs on the first start
  link.py         Messages between the app and the server
  __main__.py     Entry point of the server
  app.py          Conversation flow, web server
  gate.py         PIN, login, lockout
  brain.py        Understands requests, splits tasks, runs them
  desktop.py      Apps, files and the screen, shared by both systems
  linux.py        GNOME: windows, mouse, keyboard, sound
  windows.py      Windows: the same
  terminal.py     Terminal and Claude Code control
  console.py      Terminal control on Windows
  models.py       Written answers, switching and installing models
  builder.py      Code Mode: writes, stores and isolates apps
  en.py, ko.py    Prompts, word patterns and replies in each language
  lang.py         Current language
  settings.py     Settings and their allowed values
  speech.py       Speech recognition, speech synthesis, laughter detection
  memory.py       Memory
  engine.py       Runs a private Ollama instance
  net.py, acme.py HTTPS, certificates, ports
web/              The interface shown on the iPhone, and desk.* for the PC window
docs/             Pictures for this page
```

## If you can't connect

The VOX window shows the reason and how to fix it. Common cases:

- **The PC is behind a router**: VOX tries to open the ports by itself. If that fails, forward TCP 80 and 1234 to the PC in the router settings.
- **Your internet provider doesn't give you a public IP address (CGNAT)**: there is no way in from outside. Ask the provider for a public IP address.
- **The microphone doesn't work**: in Safari, tap the button on the left of the address bar → Website Settings → Microphone → Allow.

## Known limits

- While the PC screen is locked, you can talk to VOX but it can't control the PC.
- On Windows, VOX can't click or type in programs that run as administrator.
- With 8 GB of graphics memory, switching models takes about 10 to 30 seconds.
- Code Mode suits small apps of one screen, such as lists, calculators and a snake game. Bigger games such as Tetris or 2048 often come out broken. A small local model can make mistakes, so check anything important, such as calculations.
- VOX uses small local models, so it sometimes misunderstands requests. Models smaller than 2.5 GB only write answers, and the default model keeps planning the PC work.

## Uninstall

- **Windows**: Settings → Apps → VOX → Uninstall. It asks whether to delete your settings, memories and models too.
- **Debian and Ubuntu**: `sudo apt remove vox`. To delete settings, memories and models as well:

```bash
rm -rf ~/.local/share/vox
```

## Build the installers

```bash
./packaging/deb.sh        # vox_4.0.0_amd64.deb
./packaging/windows.sh    # VOX-Setup-4.0.0.exe, built on Linux with NSIS and Zig
```
