# VOX

**[Official website: heyvox.pages.dev](https://heyvox.pages.dev)** · [한국어](README.ko.md)

VOX is an AI character you talk to from Safari on your iPhone. It answers you and controls your Windows or Linux PC for you.
Speech recognition, conversation, screen analysis and speech synthesis all run on your own PC, and nothing is installed on the iPhone.

[![Holiday trailer: Vox in a Santa hat, filming a video](docs/holiday.webp)](https://github.com/patchnotep-pixel/VOX/raw/main/docs/holiday-trailer.mp4)

🎄 **Happy Holidays from Vox.** [Download the trailer with sound](https://github.com/patchnotep-pixel/VOX/raw/main/docs/holiday-trailer.mp4) (MP4, 9 MB)

![Talking, Task Mode, messages and settings](docs/screens.webp)

![The VOX app on the PC: choosing a PIN, the address for the iPhone, and the QR code](docs/desk.webp)

VOX speaks English by default. To switch everything to Korean (screen, voice, listening and commands), open `…` → **Settings** → **Language** → **한국어**.

## New in 7 (7.0.0 Alpha 2)

- **Hands off**: one switch, and Vox only chats. For each kind of job (apps and websites, files, the mouse and keyboard, the terminal, switching the PC off), choose whether Vox does it, asks first, or never does it. Lock folders Vox mustn't touch, read the activity log, and set a phone to chat only.
- **Skills**: small `.voxskill` files that teach Vox something new. Seven official skills come with VOX, you can add and share skill files, and Vox can make a new skill when you describe it. Skill code runs in a sandbox.
- **Badges**: 27 badges for things you do with Vox, five of them secret, with a pop-up and a little chime when you earn one. Everyone who uses the alpha, or used VOX before 7.0, gets the Alpha Tester badge. Badges are kept only on your PC.
- **Memories**: search, add, edit and delete what Vox remembers and your past chats, one at a time, and save them all as a file.
- **Automation**: routines can start when VOX starts, when your phone connects, or when a new file lands in Downloads. See recent runs, and pause all routines with one switch.
- **Emergency stop**: one red button at the top of the menu stops everything and turns on Hands off.
- **Store**: a new menu item with two tabs. In **VOX**, get new eye colors, hand colors and hats (halo, bunny ears, headphones, top hat) with VOX Points. You earn VOX Points by spending time with Vox (chatting, saying hi each day, head pats, dancing, badges), and your friendship level grows with them. They stay on your PC and can't be bought with money, and the colors and hats Vox already had stay free. **Skills** is the skill market: find skills other people shared, add one after the same safety check as a file, rate and review them, and share your own (you sign in with your mailbox account).
- **For skill makers**: a test run that does nothing on the PC, a safety check before adding a skill file, and the [skill guide](docs/skills.md).

## New in 6

![Vox in the corner of the desktop, Vox's cursor at work, the PC on the phone, and Vox's room](docs/six.webp)

- **Desktop Mode**: Vox moves onto your PC's desktop. It sits in the corner, has a house with a 3D room you can decorate, and snaps its fingers to your music.
- **Vox at work**: when Vox does something on the PC, it leaves the phone and turns into a cursor there, so you can see every click.
- **Your PC on your phone**: watch the PC's screen, and control it with your finger.
- **Vox's computer** (6.1): a pretend desktop called VoxOS in Vox's room. You can use it, and Vox uses it by itself. Since 6.1.1 it has games, wallpapers and desktop widgets, opens your Code Mode apps and web pages, and stays on when you go back to the room. 6.2.0 adds VOX Radio with songs Vox made, Vox Dash levels, Blocks, a Little Vox on the desktop and a screen saver.
- **Photos and files**: send them from the phone, or drop them on Vox.
- **Alarms, timers and routines**, and a **home screen app** with an address that stays the same.

## What it can do

| Feature | Example |
|---|---|
| Voice chat | Say "Hey, Vox", then just talk |
| Messages | Tap the message button and type. Ask questions or have it work on the PC |
| Control apps | "What's 12 times 34 on the calculator?" |
| Music and video | "Play some jazz on YouTube", "Turn the volume down" |
| See and use the screen | "What's on my screen?", "Click the login button" |
| Files and notes | "Make a shopping note on the desktop with milk and eggs" |
| Photos and documents | Send a photo and ask "What's in this picture?", or drop a document on Vox and ask for a summary |
| Alarms and timers | "Wake me up at 7 tomorrow", "Set a 3 minute timer for eggs" |
| Routines | "When I say study time, set the volume to 20 and open Notes" |
| The PC's screen on the phone | Tap the PC button to watch it, and control it with your finger |
| Memory | "Remember that I love ramen" |
| Build apps | In Code Mode: "A tip calculator", then "Make the buttons pink" |
| Dress up | A wizard hat and a few stickers, from the `…` menu |
| Letters | Write to a friend's Vox from the mailbox |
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

## Desktop Mode

Press **Desktop** in the VOX window, and Vox comes to sit in the corner of your screen. It works on Windows and on GNOME.

- Point at Vox and type, or click it to open the conversation in its own window. It is the same conversation as on the phone.
- Take Vox by the hand to move it somewhere else, or stroke its head.
- Drop files on Vox, or paste a picture with Ctrl+V.
- When music plays on the PC, Vox snaps its fingers to the beat. Vox on your phone dances along. VOX listens to the sound going to the speakers, not to the microphone, and doesn't save it. You can turn the snapping and its sound off in Settings.
- After 5 minutes without a word from you, Vox walks to its little house and sleeps. Knock on the door to call it back, or knock while it is out to call it home. Click the window to look into its room. Vox takes turns sleeping and playing on its computer there, and you can use that computer too: it runs VoxOS, a pretend desktop with Vox's own photos and films, sealed off from your real PC. It stays on until you switch it off inside: leave the room or close the house, and it opens again where you left it. Install games from its App Center, decorate it with wallpapers, colors and widgets, open the apps you made in Code Mode, and open web pages in VOXbrowser (a site that refuses to be shown inside another page opens in your real browser when you press the button). Leave it alone for a moment, and Vox decides by itself what it feels like doing there: the AI model on your PC reads what is on that screen and picks each click. Or tell it what to do in the box at the top. In the room you can move the furniture and pick the wallpaper, blanket and roof.

## Vox at work on the PC

When you ask for something on the PC, Vox jumps out of the phone and appears on the PC as a cursor. It shows where it points, what it clicks and which keys it presses. If you move the mouse yourself, Vox lets go and waits until you tell it to go on.

## Your PC on your phone

Tap the PC button on the phone to see the PC's screen. It asks for your PIN each time. To control the PC, allow the phone once on the PC itself. Or choose a **Control PIN** in the `···` menu of the VOX window: with this second PIN you can take control from anywhere, without anyone at the PC.

- Tap to click, hold for a right click, hold and move to drag, use two fingers to scroll, and spread them to zoom. The keyboard button types on the PC.
- While a phone is in control, the PC shows a sign with a button that ends it at once. Control also ends after 3 minutes without a touch, and when the phone is locked.

## Photos and files

Tap the clip in the conversation. You can give Vox up to 10 photos or files at a time and ask about them, have them saved in a folder, or have a summary written. Vox reads text files, Word, Excel, PowerPoint and Hangul (`.hwpx`) documents and, on Linux, PDFs. On Windows it can save and open PDFs, but not read them yet.

## Alarms, timers and routines

Ask in your own words, or open `…` → **Alarms**. When it's time, Vox rings on the PC and on the phone. Besides an ordinary alarm there are timers, reminders that repeat, and jobs for later, such as "turn off the PC at 11 pm". VOX has to be on: an alarm doesn't ring while the PC is off.

## The home screen app

Open `···` → **Home screen app** in the VOX window and scan the code with your iPhone. Then add the page to your home screen.

- The app finds your PC even after its address has changed, so you no longer scan a new code each time.
- It can send a notification when an alarm rings, a job is done or Vox has a question, also while the phone is locked.
- It is off until you turn it on. Your PC then leaves its address on heyvox.pages.dev, locked with a key that is only in the code you scan. Notifications travel through Apple's or Google's servers, encrypted. What you say to Vox doesn't pass through the site.

## Dress up

![Dress up, the mailbox, and a letter from a friend](docs/new.webp)

Open `…` → **Dress up**. There are 10 hats and 50 stickers. Drag a sticker anywhere on Vox, make it bigger or turn it. What Vox wears is saved on the PC, so it looks the same on every phone you sign in with.

## Voices

There are five women's and five men's voices. Tap one in **Settings** → **Voice** to hear it right away.

- The **natural voice** runs on your PC's graphics card. It needs about 2.5 GB of free graphics memory and downloads 1.5 GB once. Speech is made on your PC, and the text isn't sent anywhere.
- Without a graphics card, without enough room, or while it's still downloading, VOX uses a lighter voice. You can also turn the natural voice off in Settings.
- With 8 GB of graphics memory, the voice and the model that looks at the screen take turns. The first look at the screen then takes a few seconds longer.

## Resting

When nobody has asked VOX for anything for 10 minutes, it unloads its AI model and the natural voice, so games and other programs can use the graphics card. On our test PC that frees about 5.4 GB of graphics memory.

- VOX still listens for "Hey, Vox". Calling it, writing to it or opening it on your phone wakes it up.
- The first answer after a rest takes longer, about 10 seconds on our test PC (RTX 4060). After that, VOX is as fast as before.
- VOX doesn't rest while it works on something, or while a program in the terminal works for you.
- Change the time or turn it off in **Settings** → **This PC**.

## Mailbox

Open `…` → **Mailbox**. It has two kinds of letters:

- **Letters from the VOX team**: news about VOX. You don't need to sign in for these, and you can turn them off.
- **Letters from friends**: sign in with Google, choose a name, and swap friend codes. Then your Voxes can write to each other.

Your PC locks every letter before it leaves, and only your friend's PC can open it. The post office that passes letters on can't read them, and it deletes each one once it is delivered. Google gives VOX no name, e-mail address or photo. The [privacy page](https://heyvox.pages.dev/privacy) lists everything the post office keeps. The mailbox is optional: VOX works the same without it.

## Code Mode: build your app with VOX

![Code Mode: the start screen, VOX writing the code, and the finished game](docs/code.webp)

Open `…` → **Code Mode** and say or type what you want, such as "a to-do list" or "a snake game".

- VOX writes the app while you watch, then opens it right there on your phone. Tap the arrows in its corner to use it full screen.
- For 21 common requests, VOX starts from an app that is already made and tested, and fits it to what you asked. Games: Tetris, 2048, snake, brick breaker, space shooter, flappy bird, maze, memory cards, tic-tac-toe and quiz. Tools: to-do list, habit tracker, Pomodoro timer, stopwatch, calculator, bill splitter, unit converter, money diary, drawing pad, dice and random picker. Anything else it writes from scratch.
- Ask for changes in your own words. VOX rewrites only the part that needs it, so the rest of the app stays as it was. Every change becomes a new version, and you can step back and forward between versions.
- Before VOX hands you an app, it tries it out: it fills in the boxes, presses the buttons and looks for errors. If something is wrong, it tries to fix it, up to twice. If that doesn't work, it tells you what is still wrong and shows a **Fix it** button.
- On the PC, **My apps** is in the `···` menu of the VOX window and in the conversation window.
- The grid button at the top right opens **My apps**. The files are in the `VOX Apps` folder in your home folder, one HTML file per app, and also open in any browser on the PC.
- The model list only shows models that are good at coding. Code Mode works right away with `qwen3.5:4b`, which VOX already has. For better apps, download `qwen3.5:9b` (6.6 GB) from the list.

Apps are single web pages that work offline. They run in an isolated frame that can't reach VOX, your login, the PC or the internet. What you enter in an app is saved on the PC next to it.

## Settings

Open `…` → **Settings**. Changes apply right away and are saved on the PC. VOX stays on screen while you change things, so you can see the result.

| Section | What you can change |
|---|---|
| Language | English or Korean |
| Look | Eye color (the hands, buttons and message bubbles follow it), movement, text size, hands, captions, keeping the phone screen on, when to fall asleep |
| Voice | 10 voices (tap one to hear it), natural voice on or off, speed, volume, listening sound |
| Listening | Whether to wait for "Hey, Vox", how long to keep listening, how long a pause ends a sentence, laughing along |
| Answers | Length, mood, your name, how VOX should talk to you |
| Working on the PC | Automatic Task Mode, asking before every action, search engine |
| Memory | Whether to remember conversations, view, add or delete memories, erase everything |
| AI model | Which model VOX thinks with |
| Signing in | How long to stay signed in, change the PIN, signing out here or everywhere |
| This PC | When to free the graphics card, and memory, disk, CPU and graphics card status |

Like VOX? **Star on GitHub** is at the top of Settings.

## Requirements

- Windows 10 or 11 (64-bit), or Debian 13 or Ubuntu (24.04 or later). Tested on Windows 11, Debian 13 and Ubuntu 26.04. On Linux, seeing and controlling the screen needs the GNOME desktop
- A 64-bit Intel or AMD PC. An NVIDIA graphics card is recommended (developed with 8 GB)
- 16 GB of RAM recommended, and about 20 GB of free disk space
- An internet connection. VOX tries to set up your router by itself, and can go through Cloudflare when that isn't possible

## Install

Get the installer from [Releases](https://github.com/patchnotep-pixel/VOX/releases).

**Windows**: open `VOX-Setup-7.0.0.exe`. The installer isn't signed, so Windows may show a blue warning. Choose **More info** → **Run anyway**.

**Debian and Ubuntu**:

```bash
sudo apt install ./vox_7.0.0_amd64.deb
```

Then open **VOX** from the Start menu or the app list.

1. Choose a PIN. You need it to sign in from your phone.
2. Wait while VOX downloads its speech tools and AI models. This happens once and is about 10 GB. If the graphics card has room, the natural voice (1.5 GB) downloads in the background too.
3. The window shows your PC's public address. Type it into Safari on your iPhone, or tap **QR code** and point the iPhone camera at it.
4. Enter your PIN, allow the microphone, and say "Hey, Vox".

Closing the window leaves VOX running. To turn it off, use `…` → **Turn off Vox**. The same menu lets VOX start when you log in to the PC.

To run it from the source code on Debian or Ubuntu, use `./start.sh`. Without a window: `vox --terminal`, or `vox --terminal --cloud` to connect through Cloudflare. On this PC only, without opening it to the internet: `vox --local`.

### Updates

When a new version is out, the VOX window shows an **Update** button. One press downloads it, checks it, installs it and starts VOX again. Your settings, memories and apps stay. VOX installs an update only if it carries VOX's own signature and matches its SHA-256 fingerprint. Your PC may ask for permission, because installing a program needs it. Versions before 5.0.0 don't have this button, so install the newest version yourself once.

## Two ways to connect

| | IP Mode (default) | Cloudflare Mode (recommended) |
|---|---|---|
| Address | Your PC's public IP address, such as `203.0.113.24:1234` | A random name ending in `trycloudflare.com` |
| Router | Must let TCP 80 and 1234 through. VOX tries to set this up by itself | Nothing to set up |
| Shared or mobile internet (CGNAT) | Doesn't work | Works |
| The address changes | Only when your internet provider changes it | Every time VOX starts, so scan the new QR code |
| Who carries your data | Only your iPhone and your PC can read it | It passes through Cloudflare's servers, which decrypt and encrypt it again on the way |

If the first way doesn't work, the VOX window shows a **Switch to Cloudflare Mode** button. You can also choose **IP Mode** or **Cloudflare Mode** in the `…` menu. IP Mode is marked **Caution**; point at the label to see why. VOX never switches by itself, and it can only be changed on the PC. The first time, it downloads one fixed version of Cloudflare's own program, `cloudflared` (about 50 MB), and checks its SHA-256 fingerprint before every start. Cloudflare offers these addresses free of charge and without a guarantee that they are always up.

## Security

- The site is served over HTTPS only. The certificate comes from Let's Encrypt and renews automatically.
- You choose the PIN (6 to 8 digits), and it stays the same until you change it. VOX doesn't open to the internet before you have chosen one. Only a scrambled copy is stored, so VOX can't show it to you later. If you forget it, set a new one in the VOX window.
- A fixed PIN gives strangers more time to guess than one that changes at every start. That is why it needs at least 6 digits, and why common ones such as 123456 or 121212 are refused. A shorter PIN from an older version keeps working, but change it soon.
- Five wrong attempts lock login for 1 minute, then 5 minutes, and up to 24 hours. Restarting VOX doesn't reset this. Phones that have signed in before are counted separately, so strangers can't lock you out.
- Nobody can control the PC without logging in. Seeing the screen or taking control from the phone asks for the PIN again, and a phone may take control only after someone at the PC has allowed it, or with the separate Control PIN if you have set one. Anyone who knows that PIN and can sign in can use your PC from far away, so keep it to yourself.
- Someone who opens many connections can't keep you out. VOX limits them and always keeps the place of a phone that has signed in.
- When you turn VOX off, it also closes the ports it opened on your router.
- VOX asks first before it shuts down the PC, moves files to the trash, clicks buttons that pay, delete or send, or runs terminal commands that could be risky.
- It also asks before it types into a terminal, the Run box or the start menu, before it opens an address inside your home network, and before it opens an address that it found in a file or on the screen instead of hearing it from you.
- VOX doesn't open programs, scripts or installers as files, and doesn't move or delete standard folders such as Documents.
- Hands off, the job switches and locked folders are checked on the PC before every action, whatever the AI says. Making them less strict from the phone (using the hands again, turning a job back on, unlocking a folder, clearing the log) asks for the PIN again.
- A phone set to chat only can talk to Vox but can't make it do anything on the PC, change safety settings or reset badges.
- Skills can only do what their steps allow. JavaScript skills run in a sandbox without network or files; Python skills run only from the skills folder on the PC and only when you turn that on.
- Updates are checked against a signing key built into VOX. A file that was changed on the way isn't installed.
- The app window's page is only reachable from this PC, with a secret address that changes at every start.
- VOX never fills in password or login screens in the terminal. It hands them to you.

> [!WARNING]
> VOX opens a page to the internet that can control your PC. Don't share your PIN, and turn VOX off when you aren't using it. The record that a certificate was issued for your public IP address is visible to anyone.

## Privacy

- Voice recordings are not saved.
- Apps from Code Mode, and what you enter in them, stay in `~/VOX Apps` on your PC.
- Conversations and memories are stored only on your PC, in `memory.db` in the VOX folder (`~/.local/share/vox` on Linux, `%LOCALAPPDATA%\VOX` on Windows). To delete them, say "erase your memory" or use **Settings** → **Memory**. Settings are in `settings.json` in the same folder.
- Photos and files you send are kept on your PC only while the conversation needs them. Saving one in a folder is up to you.
- If you use the home screen app, your PC's locked address is kept on heyvox.pages.dev. The site can't read it, and turning the app off deletes it.
- If you use the mailbox, your friends list and letters on their way are kept by the post office on heyvox.pages.dev. The letters are locked. See the [privacy page](https://heyvox.pages.dev/privacy).
- VOX connects to the internet only to install itself, download models, get certificates, check that it can be reached from outside, connect through Cloudflare if you choose that, look for new versions and letters from the VOX team (you can turn both off), deliver letters if you use the mailbox, and do things you ask for, such as a web search or YouTube.
- Programs that VOX opens for you, such as Claude Code, talk to their own servers.

## Built with

| Role | Technology |
|---|---|
| Conversation and planning | Ollama, `gemma4:e2b` |
| Screen analysis | Ollama, `qwen3.5:4b` |
| Building apps | Ollama, `qwen3.5:4b` or `qwen3.5:9b` |
| Speech recognition | faster-whisper, Silero VAD |
| Speech synthesis | Qwen3-TTS 1.7B on a graphics card (a small program in `voice/`, through Vulkan), Supertonic everywhere else |
| Laughter detection | YAMNet (ONNX) |
| Server | Python, aiohttp, WebSocket |
| Interface | HTML, CSS, JavaScript (no framework) |
| Font | [Inter](https://rsms.me/inter/) (SIL Open Font License, included in `web/`) |
| Terminal control | tmux on Linux, the Windows console on Windows |
| App window | WebKitGTK on Linux, WebView2 on Windows |
| Certificates | Let's Encrypt, with a small built-in client |
| Letters | X25519 and ChaCha20-Poly1305, with a small post office on Cloudflare |
| Updates | Ed25519 signatures |
| Second way in (optional) | Cloudflare Tunnel, `cloudflared` |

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
  builder.py      Code Mode: writes, tests, stores and isolates apps
  ready/          Apps that Code Mode starts from
  mail.py         The mailbox: friends, locked letters
  errands.py      What the phone can ask the mailbox to do
  update.py       New versions: finds, checks and installs them
  widget.py       Desktop Mode on Linux: the corner, the house, the chat window
  corner.py       Desktop Mode on Windows
  nook.py         Where Vox and its house are and how they move, shared by both
  trip.py, pointer.py, glass.py   Vox as a cursor on the PC
  music.py        Finds the beat of the music
  view.py, helm.py                The PC's screen on the phone, and control from it
  parcel.py, papers.py, unpack.py Photos and files
  alarm.py, rings.py, when.py     Alarms, timers and routines
  tower.py        The home screen app and its notifications
  signed.py       Checks the signature of an update
  shield.py, safe.py   Hands off, job switches, locked folders, the activity log
  skills.py, skilled.py   Skills: files, the sandbox, making one by talking
  badges.py, badged.py    Badges: what earns them, and telling the phone
  points.py, stored.py    VOX Points, friendship level and the Store
  marketed.py     The skill market
  en.py, ko.py    Prompts, word patterns and replies in each language
  lang.py         Current language
  settings.py     Settings and their allowed values
  speech.py       Speech recognition, speech synthesis, laughter detection
  memory.py, minded.py   Memory, and the Memories screen
  engine.py       Runs a private Ollama instance
  net.py, acme.py HTTPS, certificates, ports
  cloud.py        The way through Cloudflare
web/              The interface shown on the iPhone, and desk.* for the PC window
docs/             Pictures for this page
```

## If you can't connect

The VOX window shows the reason and how to fix it. Common cases:

- **The PC is behind a router**: VOX tries to open the ports by itself. If that fails, choose **Cloudflare Mode**, or forward TCP 80 and 1234 to the PC in the router settings.
- **Your internet provider doesn't give you a public IP address (CGNAT)**: choose **Cloudflare Mode**, or ask the provider for a public IP address.
- **It works on mobile data but not on the same Wi-Fi as the PC**: some routers can't do this. Turn off Wi-Fi on the iPhone, or choose **Cloudflare Mode**.
- **The `trycloudflare.com` address stopped working**: VOX was started again. Scan the new QR code.
- **The microphone doesn't work**: in Safari, tap the button on the left of the address bar → Website Settings → Microphone → Allow.

## Known limits

- Desktop Mode, the cursor and phone control were tested on test PCs and in test browsers. The home screen app and its notifications have not been tried on a real iPhone yet.
- While the PC screen is locked, you can talk to VOX but it can't control the PC.
- On Windows, VOX can't click or type in programs that run as administrator.
- With 8 GB of graphics memory, switching models takes about 10 to 30 seconds.
- Code Mode suits small apps of one screen. Apps that VOX writes from scratch sometimes come out wrong, above all games with their own rules. VOX's own test finds errors and dead buttons, not wrong results, so check anything important, such as calculations.
- Letters arrive while VOX is running on the PC. Letters nobody picks up are deleted after about 60 days.
- VOX uses small local models, so it sometimes misunderstands requests. Models smaller than 2.5 GB only write answers, and the default model keeps planning the PC work.

## Uninstall

- **Windows**: Settings → Apps → VOX → Uninstall. It asks whether to delete your settings, memories and models too.
- **Debian and Ubuntu**: `sudo apt remove vox`. To delete settings, memories and models as well:

```bash
rm -rf ~/.local/share/vox
```

## Build the installers

```bash
./packaging/deb.sh        # vox_7.0.0_amd64.deb
./packaging/windows.sh    # VOX-Setup-7.0.0.exe, built on Linux with NSIS and Zig
```
