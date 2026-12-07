# Holo Island: notes for Claude

A Windows "Dynamic Island" written in Python + PySide6 (Qt 6). The person you're helping probably isn't a programmer: they describe what they want, you make it work, test it, and show them. Keep the look modern and iOS-like: rounded, black, smooth motion, no clutter.

## Files

| File | What it is |
|---|---|
| `holo_island.pyw` | The whole island (~5,800 lines, one file on purpose). `main()` at the bottom wires everything up. |
| `nova_commands.py` | Island actions (open apps and sites, free up RAM, close games…) and, when Nova is on, the Gemini "brain". |
| `nova_agent.py` | Reads other apps' windows through UI Automation: Discord calls and replies, browser tabs. |
| `nova.py` | Optional "Hey Nova" voice assistant (wake word, speech to text, voice). Off unless `nova_enabled`. |
| `etw_fps.py` | Game FPS from Windows' own graphics-driver events (ETW). Nothing is injected into games. |
| `device_battery.py` | Battery levels of wireless mice, headsets and controllers. |
| `scolect.py` | Reads today's screen time from the Scolect app, if installed. |
| `claude_hook.py` | Claude Code hook: writes `claude_status.json`, which the island shows as "Claude is working". |
| `setup_claude_hook.py`, `add_to_startup.py`, `install.bat` | Setup helpers. |

Settings: `%APPDATA%\HoloIsland\config.json` (`CFG` in code; defaults in `DEFAULT_CFG`, upgrades in `migrate_cfg()`). Logs: `%APPDATA%\HoloIsland\*.txt` and `crash.log`.

## How `holo_island.pyw` is laid out

- **Top:** config, themes (`THEMES`), Windows helpers (battery, volume, `foreground_fullscreen`, `running_game`, `GAMES` dict of game exes), and `Worker`, which runs background threads: notifications, media, location and OCR, and talks to Qt through signals.
- **Widgets:**
  - `HomeStatusCard`, `MiniCard`: the Home widgets. `HOME_W` lists them.
  - `TileEditor`, `HomeEditor`, `AppsEdit`, `TabsEdit`: Edit mode.
  - `AppsPicker`, `HomePicker`: the "+" pickers.
  - `PromptBox`: a simple text-input popup. `isl.prompt.ask(title, text, callback, placeholder)`.
- **Game and second-screen widgets:**
  - `GameBar`: the slim in-game strip with FPS and pings.
  - `StatCard`: the recap and summary cards.
  - `PillMirror`: the pill copy on a second screen.
- **`Island`:** the main window. Important methods:
  - **Pill:** `render_pill()` decides what the pill shows. `pill_width()` and `pill_height()` size it. `morph()` animates resizes.
  - **Panel:** `set_expanded(True/False)` opens and closes it. `go(i)` switches tabs; the tab indices are in `TAB_NAMES`. `_tab_h0(i)` gives each tab's height.
  - **Pop-ups:** `notify(icon, text, level, color, ms)` shows a quick toast. `on_message(d)` handles a message pop-up, with `d = {app, title, body}`.
  - **Timers:** `_tick()` runs every second, `_fast()` every 0.25 s, and `_keep_on_top()` every second (fullscreen and game detection).
  - **Screens:** `_scr()` is the screen the island lives on. `_place()` re-positions it.
  - **Setup:** `first_run_setup()` finds the user's apps and asks for their city on a brand-new install.

## Testing changes (do this every time)

1. `python -m py_compile holo_island.pyw` must pass.
2. Restart the island:
   - Stop only the python process whose command line contains `holo_island.pyw`. Never kill every python or pythonw: other tools may be running.
   - Start it again with `pythonw holo_island.pyw`.
   - Only one copy can run, because a mutex named `HoloIslandByClaude` blocks a second one.
3. **Test hook:** write JSON to `%APPDATA%\HoloIsland\test_msg.json` and the island acts on it within a second.
   - `{"app": "Discord", "title": "Sam", "body": "hi"}` shows a fake message. Nothing is sent anywhere.
   - `{"call_test": "Sam"}` shows a fake incoming call.
   - Others: `tab_edit`, `home_edit`, `power_test` (see `_test_msg()` near the end of the file).
4. Look at it: take a screenshot and check nothing is cut off, overlapping or misaligned. Check every tab you touched. Fix layout problems yourself before saying it's done.

## Gotchas

- **Edit config only while the island is closed.** It keeps `CFG` in memory and saves over the file.
- **High-DPI screens** (125%, 150%, 175% scaling) are common. Use Qt's logical pixels. Qt keeps each screen's top-left corner in real pixels (see `window_screen()`).
- **Qt rounded corners:** in a stylesheet, `border-radius` is ignored if it's more than half the widget's height, and buttons also need `border: none;`.
- **Performance matters** (it runs next to games):
  - While a game is focused the island "sleeps": `hidden_for_fs` is True, so skip work.
  - Don't add fast timers. Repaint only when something changed.
- **Notifications:** messages come from Windows notifications (`UserNotificationListener`, needs notification access). Discord calls are found by reading Discord's window. **Never use anyone's Discord token or log in as them.**
- **Safety:** never handle passwords, never post, send or buy anything without the user confirming in the island, and never store API keys anywhere except the user's own config.
