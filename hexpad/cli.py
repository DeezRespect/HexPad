"""Punto de entrada.

Sin argumentos abre la app. Para usuarios avanzados también hay modo consola:
  hexpad play | calibrate | pad-test   [--data CARPETA] [-v]
"""
from __future__ import annotations

import argparse
import logging
import time
from pathlib import Path

from . import __version__
from .i18n import set_language, t
from .paths import UserFiles


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="hexpad", description=f"HexPad {__version__}")
    ap.add_argument("command", nargs="?", default="gui", choices=("gui", "play", "calibrate", "pad-test", "self-test"))
    ap.add_argument("--data", type=Path, help="carpeta de config.toml y layout.toml")
    ap.add_argument("--out", type=Path, help="self-test: dónde escribir el resultado")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)
    files = UserFiles(args.data).ensure()

    if args.command in ("gui", "self-test"):
        from .app import run_app
        return run_app(files, self_test=(args.out or files.root / "self-test.json") if args.command == "self-test" else None)

    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s  %(message)s", datefmt="%H:%M:%S")
    from .config import ConfigError, load
    from .layout import Layout, LayoutError, aspect_key, read_toml
    try:
        cfg = load(files.config)
        layout = Layout.load(files.layout)
    except (ConfigError, LayoutError, ValueError) as e:      # ValueError: TOML inválido o no es UTF-8
        print(f"Error: {e}")
        return 2
    set_language(cfg.language)
    print(f"HexPad {__version__} · {files.root}")

    from .gamepad import Gamepad
    from .winapi import make_backend
    backend = make_backend()
    pad = Gamepad(cfg.trigger_press, cfg.trigger_release)
    pad.prefer(cfg.controller)
    area = backend.game_rect(cfg.window) or backend.screen_rect()
    aspect = aspect_key(area.width, area.height)
    own = files.layout_for(aspect)               # la calibración de esta proporción de pantalla, si hay
    if own.exists():
        layout = Layout.load(own)
    try:
        if args.command == "pad-test":
            while True:
                st = pad.poll()
                line = t("pad.none") if st is None else (
                    f"{pad.name} | {' '.join(sorted(st.buttons)) or '-':<30} "
                    f"L({st.left[0]:+.2f},{st.left[1]:+.2f}) R({st.right[0]:+.2f},{st.right[1]:+.2f})")
                print("\r" + line.ljust(100), end="", flush=True)
                time.sleep(0.03)

        if args.command == "calibrate":
            from .calibrate import Calibration
            from .onehand import calibration_buttons
            cal = Calibration(cfg, backend, read_toml(own if own.exists() else files.layout))
            ok, skip, cancel = calibration_buttons(cfg.one_hand)
            print(t("cal.intro"), "\n" + t("cal.help", a=ok, b=skip, start=cancel) + "\n")
            shown, last = -1, time.perf_counter()
            while True:
                if cal.index != shown and cal.step:
                    n, total = cal.progress
                    opt = f"  ({t('cal.optional', b=skip)})" if cal.step.optional else ""
                    print(f"[{n}/{total}] {cal.step.prompt}{opt}")
                    shown = cal.index
                now = time.perf_counter()
                dt, last = min(now - last, 0.05), now
                st = pad.poll()
                ev = cal.feed(st, now, dt) if st else None
                if ev == "outside":
                    print(t("cal.outside"))
                if ev == "done":
                    cal.save(own)
                    print(t("cal.done", aspect=aspect.replace("x", ":")))
                    return 0
                if ev == "cancelled":
                    print(t("cal.cancelled"))
                    return 1
                time.sleep(1 / cfg.tick_rate)

        from .engine import Engine
        print("Ctrl+C para salir.")
        Engine(cfg, layout, pad, backend).run()
    except KeyboardInterrupt:
        print()
    finally:
        pad.close()
        backend.close()
    return 0
