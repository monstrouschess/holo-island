# Holo Island

A Dynamic Island for Windows. A small pill sits at the top of your screen and shows what's going on: messages, calls, music, timers, Claude working, your game's FPS. Hover or click it and it opens into a panel with tabs.

Built for gaming PCs, and made by vibe coding with Claude.

## What it does

- **The pill:** clock, weather, music with a live beat, timers, downloads, and calls (Discord, Teams and more), all in one small bar.
- **Messages:** Discord and WhatsApp messages pop up with the sender's profile picture, and you can reply from the island.
- **Discord calls:** shows who's calling, with green pick-up and red decline buttons.
- **Game mode:** when a game is in focus, the island shrinks into a slim strip with **FPS, CPU, GPU and session time**, plus messages as `Name · message`. It shows a recap card when you finish.
- **Two screens:** a copy of the pill sits on your second screen. When a game fills one screen, the pill moves to the other.
- **Claude status:** "Claude is working 0:40" and "Claude needs you" for Claude Code. This is optional; see below.
- **Tabs:**
  - **Home:** customisable widgets.
  - **Apps:** a quick launcher.
  - **YouTube:** your channel's stats.
  - **Walls:** Wallpaper Engine wallpapers.
  - **Notes, Clipboard history, Text grab:** OCR that copies any text on screen.
  - **Timer**
  - **Devices:** battery levels for wireless gear.
  - **Settings:** 10 themes, including one that follows your album art.
- **Edit everything:** every tab has an **Edit** button. You can add, remove and reorder apps, widgets and tabs.
- **Power button:** shuts down after 5 seconds. Tap the island to cancel.

## Install (Windows 10/11)

1. Download this repo: the green **Code** button, then **Download ZIP**. Unzip it somewhere it can stay, for example `Documents\holo-island`.
2. Double-click **`install.bat`**. It installs what's needed and asks whether to start with Windows and whether to show Claude's status.
   - Holo Island needs **Python 3.12**: one of the Windows packages it uses doesn't work on 3.13 or newer yet. If you don't have 3.12, `install.bat` installs it for you. Any other Python versions you have stay as they are.
   - Already tried with a newer Python and got `Failed building wheel for winsdk`? Just run `install.bat` again.

On first start, the island **finds your apps** (Discord, Steam, Spotify, your games…) and **asks for your city** for the weather. You can change everything after that with the **Edit** buttons.

To start it by hand, double-click `start.bat`. To quit, right-click the island's icon in the system tray and choose **Quit**.

## Settings file

Everything lives in `%APPDATA%\HoloIsland\config.json`. Most of it can be changed in the island. A few things are file-only:

| Key | What it does |
|---|---|
| `city` | Your city for the weather (set on first start) |
| `units` | `"c"` or `"f"` |
| `yt_channel` | Your YouTube channel: `"@yourhandle"` or a channel link (the YouTube tab also asks) |
| `fav_friends` | Discord names whose messages always get a big pop-up, e.g. `["Sam", "Alex"]` |
| `extra_games` | More games for game mode: `{"mygame.exe": "My Game"}` |
| `mirror` | `false` turns off the pill copy on your second screen |
| `dock` | `"top"` or `"bottom"` |
| `nova_enabled` | `true` turns on the Nova voice assistant (see below) |

Quit the island before editing the file, because it saves its own copy when it closes.

## Customise it with Claude

This whole thing was built by asking Claude for changes, and you can keep doing that. Open this folder in **Claude Code** (or the Claude desktop app's Code tab) and ask for what you want:

> "make the pill show my Spotify song in green", "add a tab for my to-do list", "make the game strip show my ping"

[`CLAUDE.md`](CLAUDE.md) explains to Claude how the island is put together, so it can find its way around the code.

## Optional extras

- **Claude status on the island:** run `python setup_claude_hook.py` (or say yes in `install.bat`). It adds small hooks to Claude Code's settings and keeps your existing ones.
- **Nova voice assistant ("Hey Nova"):**
  1. `python -m pip install -r requirements-nova.txt`
  2. Download the [Vosk small English model](https://alphacephei.com/vosk/models) into `%APPDATA%\HoloIsland\nova\vosk-model-small-en-us-0.15`.
  3. Add a free [Gemini API key](https://aistudio.google.com/apikey) as `gemini_key` in the config, then set `"nova_enabled": true`.

  The first start downloads about 2 GB of speech models.
- **Screen time:** if you use [Scolect](https://apps.microsoft.com/), its numbers appear in the Screen time widget.

## Good to know

- **FPS readings** use Windows' own graphics events, so nothing is injected into the game. Some games only report FPS while the island runs as administrator.
- **Reading messages** uses Windows notifications. Allow notification access if Windows asks.
- **Discord replies and calls** work by reading the Discord app window. The island never uses your Discord token.
- **It's Windows-only,** and made for Windows 11. Some features expect Windows 11 fonts.

## License

MIT. Do whatever you like with it.
