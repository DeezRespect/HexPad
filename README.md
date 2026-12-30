<p align="center">
  <img src="hexpad/assets/icon.png" width="110" alt="HexPad">
</p>

<h1 align="center">HexPad</h1>
<p align="center"><b>Play Teamfight Tactics on PC with a controller.</b><br>
Xbox · PlayStation · Switch Pro · generic. No drivers, no scripts, no Python.</p>

<p align="center">
  <a href="https://github.com/DeezRespect/hexpad/releases/latest"><img src="https://img.shields.io/github/v/release/DeezRespect/hexpad?color=c8aa6e&label=download" alt="Download"></a>
  <a href="https://github.com/DeezRespect/hexpad/actions/workflows/ci.yml"><img src="https://github.com/DeezRespect/hexpad/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/github/downloads/DeezRespect/hexpad/total?color=0ac8b9" alt="Downloads">
  <img src="https://img.shields.io/badge/license-GPL--3.0-blue" alt="GPL-3.0">
  <a href="https://ko-fi.com/deezrespect"><img src="https://img.shields.io/badge/Ko--fi-support-ff5e5b?logo=ko-fi&logoColor=white" alt="Ko-fi"></a>
</p>

<p align="center"><a href="README.es.md">🇦🇷 Leer en español</a></p>

<p align="center">
  <img src="docs/hexpad-demo.gif" width="600" alt="HexPad in action: D-pad slot jumps, dragging units, augments and accepting a match">
</p>

<p align="center">
  <img src="docs/main-en.png" width="300" alt="Main window">
  <img src="docs/controls-en.png" width="300" alt="Controls">
</p>

## Download

**[Download it straight from the HexPad page](https://deezrespect.github.io/HexPad/en/)**, or go to [Releases](https://github.com/DeezRespect/hexpad/releases/latest) and pick one:

| File | For |
|---|---|
| `HexPad-Setup-x.y.z.exe` | **Most people.** Installs in seconds into Program Files (asks for admin once) and adds a Start menu shortcut. |
| `HexPad-x.y.z-portable.zip` | Unzip and run. Nothing gets installed; settings stay in that folder. |

> HexPad asks for **administrator** permission when it opens: TFT runs as admin, and Windows won't let a regular program send it input.
>
> **Windows 11 "Smart App Control" blocked it?** HexPad isn't code-signed yet: free signing for open-source projects requires more adoption, and paid certificates cost hundreds of dollars a year (see the [code signing policy](CODE_SIGNING_POLICY.md)). Meanwhile, Smart App Control has no "run anyway" option: you'd need to turn it off in *Windows Security → App & browser control*.
>
> **"Windows protected your PC"?** The app isn't code-signed yet (certificates cost money). Click **More info → Run anyway**. The source code is right here, and every release is built by GitHub Actions from this repo, with SHA-256 checksums attached.

## Quick start

1. Plug in or pair your controller and open **HexPad**.
2. In TFT: **Settings → Video → Window mode: Borderless**.
3. Play. The window shows a green dot when the controller and the game are both detected.

The first time, a short illustrated guide opens and shows the buttons of your own controller. Later you'll find it in the **?** button at the top.

<p align="center"><img src="docs/guide-en.png" width="380" alt="HexPad guide: buying and moving units"></p>

**No calibration needed:** the slots come already set. Only if the cursor lands off-center, which can happen on screens that aren't 16:9, click **Calibrate slots** once (about 2 minutes).

## Controls

Button names follow your controller: HexPad detects whether it's Xbox, PlayStation or Nintendo and labels everything accordingly.

| Xbox | PlayStation | Action |
|---|---|---|
| Left stick | Left stick | Move the cursor |
| Right stick | Right stick | Fine cursor (slow) |
| D-pad | D-pad | Jump between slots: board ↔ bench ↔ shop, items on the left, players on the right |
| A | ✕ | Left click · **hold to drag** units and items |
| B | ○ | Right click (move tactician) |
| X | □ | Reroll |
| Y | △ | Buy XP |
| RB | R1 | Sell |
| LT | L2 | Place on board / return to bench |
| RT | R2 | Left click (alternate) |
| L3 | L3 | Go to bench |
| R3 | R3 | Center camera |
| Menu | Options | Menu (Esc) |
| **LB +** D-pad | **L1 +** D-pad | Go to board ↑ · shop ↓ · items ← · players → |
| **LB +** X / Y | **L1 +** □ / △ | Previous / next board |
| **LB +** Menu | **L1 +** Options | Open / close the **menu layer** |
| **LB +** A | **L1 +** ✕ | Open / close the **augments layer** |

**Menu and augments layers.** Some screens sit on top of the board, so they get their own slots that only exist while the layer is open. Inside a layer the D-pad only moves between its slots, A clicks and B closes it without clicking.
- **Menu layer:** the main button in the bottom-right corner (Play, Start, Play again), the four game modes, Accept, Cancel queue and the back arrow. From Play, ← goes to the modes. Picking a mode sends the cursor back to Start. Shortcuts: **Y / △ accepts the match** (and closes the layer) and **X / □ cancels the queue**. The layer stays open if you switch to another window while you wait.
- **Augments layer:** the three cards, their reroll buttons and the button that hides them to look at the board. Rerolling keeps the layer open; picking a card closes it and puts the cursor back where it was. Inside this layer △ / Y and □ / X keep their normal actions (Buy XP and Reroll the shop), so they spend gold.
- HexPad doesn't read the screen, so it never opens a layer by itself. If the augment timer runs out, close the layer with B or the same combo.

**Common moves**
- **Buy:** LB + ↓ → ← / → → A
- **Field a unit:** L3 → pick it with ← / → → hold A → ↑ ↑ → release A
- **Equip an item:** LB + ← → hold A → move to the unit → release A
- **Queue up:** LB + Menu → A (Play) → ← → A (mode) → A (Start) → when the match pops: Y / △ (Accept)
- **Pick an augment:** LB + A → ← / → → A

**Changing buttons.** Open **Show controls** and click any button in the drawing to choose what it does, on the base layer or the second one. **Default buttons** puts them back. You can also edit `config.toml` (**Open settings folder**).

## Playing with one hand

In Settings, **One hand** moves everything to one side of the controller. The other side does nothing, so bumping it by accident is harmless.

<p align="center"><img src="docs/onehand-en.png" width="380" alt="One-handed controls, left side"></p>

| Left hand | Right hand | Action |
|---|---|---|
| Left stick | Right stick | Move the cursor (slow while holding LB / RB) |
| D-pad | Y A X B / △ ✕ □ ○ | Jump between slots |
| LT / L2 | RT / R2 | Click · hold to drag |
| L3 | R3 | **One tap picks up, another drops** · in the menu, accept the match |
| View / Create | Menu / Options | Augments layer · inside a layer, exit |
| **LB / L1**, then a direction | **RB / R1**, then a direction | Board ↑ · shop ↓ · items ← · players → |
| **LB**, then LT | **RB**, then RT | Reroll the shop |
| **LB**, then L3 | **RB**, then R3 | Buy XP |
| **LB**, then View | **RB**, then Menu | Menu layer |

You don't need to hold LB / RB: tap it once, it vibrates, and the next button uses the second layer (tap again to cancel). **To sell:** L3 to pick up, LB and ↓ to go to the shop, L3 to drop. Each hand's buttons can be changed like any other and are saved separately.

If you play with both hands but holding buttons is hard, **Second layer with a tap** and **Drag without holding the right trigger** can be turned on separately.

## Saving and sharing your setup

In Settings, **Profile → Save to file** creates a `.hexpad` file with your buttons, sensitivity and calibrated slots. Use it as a backup, take it to another PC or send it to a friend.

**Load file** first shows what would change and lets you choose what to apply: buttons and settings, slots, or both. Your previous setup is saved in the settings folder as `previous-profile.hexpad`, so you can always go back.

A profile can't run anything. HexPad checks every value before using it, and settings that belong to each PC (game window, language, chosen controller) aren't included.

## Features

- **Made for most controllers**, read through SDL2: Xbox, PlayStation, Switch Pro and generic ones ([what's been tested](#compatibility)). Hot-plug supported.
- **Smart D-pad navigation** between every slot on the screen, including the staggered hex rows of the board.
- **Analog cursor** with radial deadzone, response curve, sub-pixel precision and a fine-aim stick.
- **Drag & drop** with the controller.
- **Guided calibration** using the controller itself. You mark 12 points (6 more are optional) and it works out the rest. The menu and augments are calibrated separately.
- **One-handed mode**, left or right, and every button can be changed from the app.
- **Slot overlay** that draws every slot on top of the game so you can check the calibration.
- **Safe by design:** it only acts while TFT is the focused window and releases every key when you alt-tab.
- **Any resolution, DPI scaling and multi-monitor** setup. It reads the game window, so there's nothing to configure. The default slots are made for 16:9; on 16:10 or ultrawide screens, run **Calibrate slots** once. Each screen shape keeps its own calibration and HexPad picks the right one, so you can go from a 16:10 handheld to a monitor without calibrating again.
- Vibration feedback, English and Spanish, settings that survive updates.

## Compatibility

This only lists what someone has actually tried. If your controller says "not confirmed", it doesn't mean it fails: nobody has reported it yet.

| Controller | Status | Notes |
|---|---|---|
| DualSense (PS5) | ✅ Works | Tested in real matches on Windows 11. |
| DualShock 4 (PS4) | ✅ Works | Reported by a user, December 2026. |
| Switch Pro (original) | ✅ Works | Reported by a user, December 2026. |
| Xbox One | ⚠️ Works, with an issue | The cursor can flicker, for example while dragging a unit. [What to try](#xbox-flicker). |
| Xbox Series / 360 | ❔ Not confirmed | They may have the same issue as the Xbox One controller. |
| ROG Ally, Legion Go and other Windows handhelds | ❔ Not confirmed | On 16:10 screens, calibrate the slots once. |
| Generic controllers | ❔ Not confirmed | It depends on the model: **Test controller** shows if each button is recognized. |
| Switch 2 Pro | ❌ Doesn't work | The library HexPad uses to read controllers (SDL2) doesn't recognize it. |

| System | Status |
|---|---|
| Windows 11 | ✅ Works |
| Windows 10 | ❔ Not confirmed |
| Mac and Linux | ❌ Not supported |

**Is yours missing or not confirmed?** [Tell us how it went](https://github.com/DeezRespect/hexpad/issues/new/choose) (it takes a minute) and it'll be added here.

## FAQ

### Vanguard and bans

**Can I get banned?** Nobody can promise that, including me. Riot hasn't approved HexPad; I've asked them directly and will post their answer here. Use it at your own risk. This is exactly what HexPad does, so you can judge for yourself:

- **Sends input through standard Windows functions:** `SendInput` for keys and clicks, `SetCursorPos` to place the cursor. Steam Input and DS4Windows work the same way.
- **Looks for the game window** by process name and title, and reads its position and size. It only acts while TFT is the focused window and releases every key when you alt-tab.
- **Runs as administrator** because the TFT client does. Without it, Windows blocks HexPad's input.
- **One button press is one input.** No macros, no automated decisions. The only shortcuts are Accept and Cancel queue in the menu layer: one press moves the cursor to that button and clicks it, the same thing you'd do with the mouse.
- **It does not** read or write the game's memory, inject code or DLLs, install drivers, hook into the game or read the screen.

Last tested with the live client: December 2026.

### Everything else

**Can I drag without holding the trigger?** Yes. Turn on **Drag without holding the right trigger** in Settings: one tap on RT/R2 picks the unit up, another tap drops it.

**Does HexPad connect to the internet?** Only to check for updates: when it opens, it asks GitHub for the latest release number, once. If there's a newer version, a banner links to the download page; HexPad never downloads or installs anything by itself. Nothing about you or your games is sent. Turn it off with **Tell me when there's a new version** in Settings.

**How do I report a bug?** Click **Copy diagnostics** at the bottom of the app and paste the text in a [GitHub issue](https://github.com/DeezRespect/hexpad/issues/new/choose). It includes your HexPad version, Windows version, controller, game window size, settings and slot layout. It doesn't include your log or other windows' titles.

**The slots are off after a TFT patch.** Run **Calibrate slots** again. If the defaults are off for everyone, open a ["slots are off after a patch" issue](https://github.com/DeezRespect/hexpad/issues/new/choose) with a screenshot and your diagnostics.

**TFT isn't detected.** Open the game, click **Detect window** in HexPad and click the TFT window within 5 seconds. HexPad remembers it (this also future-proofs it if Riot changes the client again).

<a id="xbox-flicker"></a>**The cursor flickers with my Xbox controller.** The TFT client seems to react to Xbox controllers on its own: a user reported that it happens even with HexPad closed, and that it doesn't with a DualShock or a Switch Pro. In Settings, try **Mouse mode → Relative** or **Absolute** and [tell us if it helps](https://github.com/DeezRespect/hexpad/issues/new/choose). If it doesn't, use a different controller for now.

**I have more than one controller connected.** A list shows up in the **Controller** row so you can choose. If you don't, HexPad uses the first one. If one shows up twice, it may be Steam Input's virtual controller.

**The controller isn't detected.** Use **Test controller**. If Steam is open, Steam Input may be holding the controller: close Steam or disable Steam Input for that controller.

**Why does it ask for administrator?** The TFT client runs with administrator rights, and Windows blocks input from normal programs into it. HexPad needs the same level to send clicks, so Windows asks once each time you open it.

**Does it work on Mac?** Not yet. The input layer is Windows-only.

## Build from source

```bash
pip install -r requirements.txt
python -m hexpad                 # app
python -m hexpad play            # console mode
pip install pytest && pytest     # tests
pip install pyinstaller && pyinstaller hexpad.spec   # Windows build
```

Releases are fully automated: push a tag like `v1.0.0` and GitHub Actions runs the tests, builds the `.exe`, packages the installer and the portable zip, and publishes the release. See [docs/RELEASING.md](docs/RELEASING.md).

```
hexpad/
  app.py           main window (WebView2 via pywebview) + bridge to Python
  cli.py           command line: play, calibrate, pad-test without the window
  ui/              interface: HTML, CSS, SVG controller diagram
  overlay.py       anti-aliased slot overlay (per-pixel alpha layered window)
  service.py       background thread: controller → game
  engine.py        input loop, focus, pause, layers, navigation
  bindings.py      buttons → actions, modifier layer, hold & repeat
  onehand.py       one-handed mode: which button does what on each side
  config.py        config.toml: load, validate, save without losing comments
  profiles.py      .hexpad files: export, validate and apply a setup
  layout.py        slots, layers (game / menu / augments) + spatial navigation
  cursor.py        analog cursor, glide between slots
  calibrate.py     guided calibration (state machine)
  gamepad.py       SDL2 via pygame-ce
  winapi.py        SendInput, game window, DPI
  window_match.py  finds the TFT window by process and title
  updates.py       "new version" banner: asks GitHub for the latest release
  i18n.py          English / Spanish texts
  paths.py         where settings and logs live
  defaults/        factory config.toml and layout.toml
```

## Support the project

HexPad is free and always will be. If it made your games more comfortable, you can [buy me a coffee on Ko-fi](https://ko-fi.com/deezrespect) ☕ It helps me keep it updated after every TFT patch.

## Contributing

Issues and PRs are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md). If TFT changes its layout after a patch, a PR with new default coordinates in `hexpad/defaults/layout.toml` helps everyone.

## License

[GPL-3.0](LICENSE) © 2026 DeezRespect

You're free to use, study, modify and share HexPad. If you distribute a modified version, or include HexPad in another program you distribute, that program must also be released as open source under the GPL-3.0, with credit to the original project.

---

<sub>HexPad is an independent fan tool and uses no Riot Games assets. HexPad isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or anyone officially involved in producing or managing Riot Games properties. Riot Games, Teamfight Tactics and all associated properties are trademarks or registered trademarks of Riot Games, Inc.</sub>
