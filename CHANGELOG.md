# Changelog

## 1.3.0

- **One-handed mode**, left or right (Settings → *One hand*): the whole game with one side of the controller. The stick moves the cursor, the trigger clicks, pressing the stick picks a unit up and drops it, and the second layer opens with a tap instead of holding. The other side does nothing, so bumping it is harmless.
- **Built-in guide:** six short pages with animated drawings show how to move, buy, carry units and use the layers. It opens the first time and stays in the **?** button at the top. It shows your own controller and buttons, including one-handed mode and any button you changed.
- **Change buttons from the app:** open *Show controls* and click any button in the drawing. Works on both layers, and each one-handed mode keeps its own buttons.
- **Profiles:** save your buttons, sensitivity and slots to a `.hexpad` file and load it on another PC, or load a friend's (Settings → *Profile*). Before applying, HexPad shows what would change and lets you choose, and it keeps your previous setup so you can go back.
- **Second layer with a tap:** optional for two-handed play too. Tap LB/L1 once and the next button uses the second layer.
- **One calibration per screen shape** (16:9, 16:10, 21:9...). HexPad switches by itself, so moving from a handheld to a monitor doesn't need a new calibration. Your current calibration keeps working for every screen that doesn't have its own.
- **Calibrate the menu and augments layers** and the Buy XP / Reroll slots, not just the board. Points you skip stay as they were.
- **Choose the controller** when more than one is connected.
- **Nintendo controllers:** their own drawing, and the labels now match the buttons. A/B and X/Y were shown swapped.
- A one-time notice explains that HexPad isn't made or approved by Riot and that you use it at your own risk.
- The [website](https://deezrespect.github.io/HexPad/) downloads the installer directly, and on a phone it explains that HexPad is for Windows PCs. Each language now has its own page, so search engines can show the right one.
- The README has a compatibility table with what's been tested so far.
- Every change is now tested on a real Windows machine before it's published: install, open, check and uninstall.
- New actions for `config.toml`: `grab` (one tap picks up, another drops) and `none`.

### Fixes

- Fixed: when a new version improved the default slots, people who already had HexPad kept the old ones even if they had never calibrated. Now they get the new ones. Your own calibration is never touched.
- Fixed: decimal values saved from the app were rounded to 4 digits.
- Fixed: binding a key of your own (like `key:1`) in `config.toml` left the window empty.
- Fixed: calibrating with the cursor outside the game (for example on another monitor) saved an impossible point and HexPad stopped. Now that point is rejected with a warning, and the whole layout is checked before the file is replaced.
- Fixed: if the stick or the mouse interrupted the trip to Accept or Cancel queue, the click still happened wherever the cursor was. Now it's dropped.
- Fixed: if the background service stopped because of an unexpected error, the window kept saying "Waiting for TFT". Now it restarts by itself (up to 3 times a minute) and otherwise shows "Stopped by an error" with a Restart button.
- Fixed: a window with "Teamfight Tactics" in its title (a guide in a browser, for example) could be taken for the game even when the real game was already found. More browsers and apps are ignored too.
- Security: the installer no longer runs the old version's uninstaller as administrator, and the release workflow pins every external action to an exact commit.
- Fixed: tapping RT while holding ✕ / A to drag dropped the unit.
- Fixed: hiding the window to the tray during Test controller or calibration left the controller without effect in the game.
- Fixed: a failed calibration save showed "Windows blocked the input" and got stuck. Now the previous slots are kept and you get a clear message.
- Fixed: cancelling calibration with START sent Esc to the game, and confirming the last point with A clicked.
- Fixed: after the cursor got fully blocked, HexPad could stay in a different mouse mode than the one in Settings.
- Fixed: changing a setting could leave `config.toml` invalid if a list was written over several lines. Now invalid changes are refused and the setting goes back, with a message.
- Fixed: a section written as a single value, or a file saved with BOM by Notepad, stopped the app from opening. Quoted `"false"` is no longer read as true.
- Fixed: calibrating while HexPad was paused resumed it, and with `start_paused` it paused it again.
- Fixed: a quick double click on the last calibration point, with no controller connected, left the calibration stuck on screen.
- Fixed: with *Drag without holding*, RT pressed inside a layer stayed pressed if the layer closed before you let go.
- Fixed: if the controller disconnected during an Accept or Cancel queue shortcut, the click happened by itself when it reconnected.
- Fixed: when two settings were changed in quick succession, a control could jump back to its old value even though the new one was saved.
- Fixed: a `layout.toml` saved with BOM by Notepad stopped the app from opening.
- "Detect window" now refuses browsers, Discord and similar apps instead of saying "Done".
- Links open without administrator permissions.
- Smaller fixes: holding the D-pad with a slow glide keeps advancing; the layer banner hides when the controller disconnects; a layer no longer closes if you pressed ✕ / A with the game in the background; the console mode keeps running if Windows blocks input.

### Known issues

- With an Xbox controller, the cursor can flicker while dragging. It seems to come from the TFT client; see the README for what to try.

## 1.2.0

- **New version banner:** when HexPad opens it asks GitHub for the latest release (one request, nothing about you is sent). If there's a newer one with its installer ready, a banner links to the download page. HexPad never downloads or installs anything by itself. Turn it off with *Tell me when there's a new version* in Settings.
- Fixed: when a future update adds a new point to the menu or augments layer, it now reaches people who already have that layer in their `layout.toml`. Before, only completely missing layers were filled in. Your own points still win, and the file isn't modified.
- Fixed: opening another layer while a shortcut (Accept, Cancel queue) was still on its way could fire that click in the new layer.
- Fixed: the internal pause command could stop the background service if Windows rejected releasing a key.
- Fixed: if Windows can't create the single-instance lock, HexPad says so in the log and keeps working.
- Closing the slot overlay uses the same typed Windows calls as the rest of the overlay.
- The release workflow can publish each new version to winget automatically (see docs/RELEASING.md).
- README: Y/△ and X/□ keep buying XP and rerolling inside the augments layer; updated project structure. Lighter demo GIF.

## 1.1.0

- **Menu layer** (LB/L1 + Menu/Options): slots for Play/Start/Play again, the four game modes, Accept, Cancel queue and Back. Queue up and accept a match without touching the mouse. Picking a mode sends the cursor back to Start. Inside the layer, Y/△ accepts the match in one press and X/□ cancels the queue.
- **Augments layer** (LB/L1 + A/✕): the three augment cards, their rerolls and the hide button. Picking a card closes the layer and returns the cursor to where it was; rerolling keeps it open.
- Layers only exist while open, so their slots never mix with the board. B or the same combo closes them; they also close when jumping to a zone and when calibrating. They stay open if you switch windows (keys are released anyway), so you can wait in queue elsewhere. They don't open while you're holding something. A small label on top of the game shows the open layer and its buttons, and hides while the game isn't focused.
- **Buy XP and Reroll buttons** are now slots too, left of the shop.
- Older `config.toml` and `layout.toml` files get the new combos and slots automatically, without overwriting your own bindings or calibration.
- **Drag without holding:** a new setting makes RT/R2 pick a unit up with one tap and drop it with another. Off by default; everything else keeps working as before, and anything held is released when you alt-tab.
- **Copy diagnostics** button: copies your HexPad and Windows versions, controller, game window, settings and slot layout, ready to paste in a GitHub issue. It doesn't include the log or other windows' titles.
- Fixed: after Windows blocked input once (locked screen, UAC prompt), the app kept showing "blocked" even after input worked again. It now recovers as soon as Windows accepts an input.
- Fixed: the calibration overlay rebuilt a full-screen image 20 times per second even when nothing changed. It now redraws only on changes (less CPU, especially at 4K and on handhelds), and picks up the new button labels if you switch controllers mid-calibration.
- Player slots now default to the center of each portrait in the right column, so they work with short names too. Existing calibrations aren't changed: run "Calibrate slots" again to update yours.
- **The installer now puts HexPad in Program Files** and asks for admin once. HexPad runs as administrator, so it shouldn't live in a folder any program of yours can write to (AppData): malware could replace it and get admin rights the next time you open it. A previous per-user install is removed automatically; your settings stay where they were. The portable zip works as before.
- Fixed: if Windows rejected releasing a key while you started calibration, the controller test or a settings reload, the background service could stop. It now keeps running and shows the blocked state, and shutting down closes everything even if releasing fails.
- Fixed: if Windows rejected releasing a key, that button could stop responding. The release is now retried every cycle (and before pressing that button again) until Windows accepts it, also across settings reloads.
- Fixed: Windows calls that pass handles or pointers now declare their types, so they work correctly on 64-bit Windows. The overlay uses its own copies of the Windows libraries instead of changing the shared ones that pywebview and the tray icon use.
- A damaged or hand-edited `layout.toml` (missing values, wrong types, a count of 0 or 500) now shows a clear error with the option to restore defaults, instead of failing to start.
- D-pad navigation measures distances with the game window's real aspect ratio (16:10 handhelds, ultrawide) instead of assuming 16:9.
- The main window fits small screens: its size follows the usable desktop height (for example a 1080p handheld at 150 % scaling), and the header gets more compact on short windows.
- Fixed: when every cursor mode was blocked, the app still showed "Active" in green. It now shows the blocked state and recovers when the cursor moves again.
- Fixed: very old `layout.toml` files with the previous item format failed to load.
- Fixed: settings written at the same time from the app and the background service could overwrite each other. Writes are now serialized and atomic (temp file + replace).
- Fixed: comments after values with escaped quotes or single-quoted strings in `config.toml` could be cut.
- Fixed: opening the overlay or calibration without the game detected left a 1 ms system timer request behind.
- The background loop now really runs at 200 Hz (it didn't subtract the time each cycle took) and asks Windows for the focused window once per cycle instead of twice.
- The overlay frees every Windows drawing resource even if something fails halfway. Process names are cached for 5 seconds only, since Windows reuses process IDs. Fonts are loaded once.
- App: the "Detect window" countdown can't be started twice, the controls diagram redraws on any change, and the window checks status less often while hidden in the tray.
- README: the Vanguard FAQ comes first and lists every Windows function HexPad uses. New issue templates for bugs, slots after a patch and controller reports.
- Fixed: changing a setting could fail on Windows if the settings file was being read at that same moment. It now retries for a moment.

## 1.0.0 — 2026-12-08

First public release.

- Desktop app with a modern HTML/CSS interface (WebView2): live status, calibration, slot overlay, controller test, controls sheet and settings. Everything is anti-aliased and sharp at any Windows scaling.
- Three TFT-inspired themes (Hextech, Gold, Arcane) with hex board texture, beveled buttons, accented card corners and a Cinzel title.
- Closing the window keeps HexPad running in the system tray (can be turned off in Settings).
- Visual calibration on top of the game: a gold ring shows which slot to mark; works with the mouse (left-click mark, right-click skip/back, Esc cancel) or the controller. Shows progress and every point already marked.
- Player list follows the portraits in the right column.
- Item slots follow the new left sidebar (10 slots in a column); calibration asks only for the top and bottom slot.
- Installer (no admin rights) and portable zip, built automatically by GitHub Actions.
- SDL2 controller support (Xbox, PlayStation, Switch Pro, generic) with hot-plug.
- Analog cursor with radial deadzone, response curve and fine-aim stick.
- Spatial D-pad navigation across board, bench, shop, items and player list.
- Drag & drop, LB layer, key repeat, vibration feedback.
- Guided calibration with the controller; layout interpolated from 12 points.
- Finds the game by process name or title (works with the standalone Unreal client from patch 18.6), plus a "Detect window" button.
- Direct cursor mode (SetCursorPos) by default: Vanguard blocks simulated mouse movement in the TFT client. If a mode is blocked, HexPad switches to the next one and remembers the one that works. Relative and absolute modes are still available.
- Controls screen shows your controller (PlayStation or Xbox artwork, anti-aliased) with a callout for every action; hold L1/LB to see the second layer live. The test screen uses the same artwork.
- Asks for administrator rights (TFT runs elevated) and offers a one-click restart as admin.
- Only acts while TFT is focused; releases all inputs on focus loss.
- English and Spanish.
