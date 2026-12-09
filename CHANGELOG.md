# Changelog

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
