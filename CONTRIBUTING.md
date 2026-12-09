# Contributing

Thanks for helping! English or Spanish are both fine.

By contributing you agree that your code is released under the project's license (GPL-3.0).

## Setup

```bash
git clone https://github.com/DeezRespect/hexpad
cd hexpad
pip install -r requirements.txt pytest ruff
python -m hexpad        # run the app
pytest && ruff check .  # must pass before a PR
```

## Guidelines

- **One button = one input.** HexPad never automates gameplay (no macros, no sequences, no reading the game's memory or screen). PRs that add automation won't be merged: that keeps users safe.
- Keep the core (`engine`, `bindings`, `layout`, `cursor`, `calibrate`) free of Windows and SDL imports so it stays testable on any OS.
- Add a test for every behavior change. `FakePad` and `FakeBackend` let you simulate the full loop.
- New UI text goes in `hexpad/i18n.py` in **both** languages.

## Layout updates after a TFT patch

If a patch moves the board, bench or shop, calibrate on a 16:9 screen and open a PR with your new `layout.toml` values in `hexpad/defaults/layout.toml`. Include a screenshot from **Show slots**.
