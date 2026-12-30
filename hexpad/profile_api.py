"""Lo que la interfaz llama para guardar y cargar perfiles (.hexpad). El formato está en profiles.py."""
from __future__ import annotations

import logging
import tomllib
from pathlib import Path

from . import config as config_mod
from . import profiles
from .bindings import Action
from .i18n import STRINGS, current, t
from .layout import aspect_key, read_toml
from .paths import DEFAULTS

log = logging.getLogger(__name__)

# Ajustes que se muestran por su nombre en la vista previa; el resto se resume como "Ajustes finos".
_SHOWN = {
    ("general", "one_hand"): "settings.onehand", ("general", "sticky_layer"): "settings.sticky",
    ("general", "drag_toggle"): "settings.drag", ("cursor", "max_speed"): "settings.speed",
    ("cursor", "curve"): "settings.curve", ("cursor", "deadzone"): "settings.deadzone",
}


def _value_text(key: tuple[str, str], v) -> str:
    if key == ("general", "one_hand"):
        return t(f"onehand.{v}")
    if isinstance(v, bool):
        return t("profile.on" if v else "profile.off")
    from .app import SLIDERS
    lo, hi = next((s[2], s[3]) for s in SLIDERS.values() if s[:2] == key)
    return f"{round((v - lo) / (hi - lo) * 100)} %"              # como se ve en Ajustes


def _factory_bindings(mode: str) -> dict[str, Action]:
    """Los botones con los que viene un modo (dos manos, izquierda o derecha)."""
    raw = tomllib.loads((DEFAULTS / "config.toml").read_text(encoding="utf-8"))
    raw["general"]["one_hand"] = mode
    return config_mod.from_dict(raw).bindings


def _action_text(a: Action) -> str:
    key = "act." + a.text.replace(":", ".")
    return t(key) if key in STRINGS[current()] else t("act.key", key=a.arg.upper())


class ProfileApi:
    """Se suma a app.Api: usa su ventana, sus archivos y su servicio."""

    _profile: profiles.Profile | None = None          # elegido, esperando que el usuario confirme

    def _file_dialog(self, save_as: str | None = None) -> Path | None:
        """Diálogo de Windows para abrir (o guardar, si viene un nombre). None si se cancela."""
        import webview
        types = (f"{t('profile.filetype')} (*{profiles.EXT})",)
        kind = getattr(webview, "FileDialog", None)              # pywebview 6; en la 5 son constantes sueltas
        if save_as is None:
            got = self._window.create_file_dialog(kind.OPEN if kind else webview.OPEN_DIALOG, file_types=types)
        else:
            got = self._window.create_file_dialog(kind.SAVE if kind else webview.SAVE_DIALOG,
                                                  save_filename=save_as, file_types=types)
        if isinstance(got, (list, tuple)):
            got = got[0] if got else None
        return Path(got) if got else None

    def _own_layouts(self) -> dict[str, Path]:
        """Las calibraciones hechas por el usuario: {proporción: archivo}."""
        from .winapi import screen_rect
        st = self._service.status
        area = st.game_rect or screen_rect()
        own = self._files.own_layouts(st.aspect or aspect_key(area.width, area.height))
        return {k: p for k, p in own.items() if profiles.valid_aspect(k)}

    def _profile_text(self, name: str, replacing=()) -> str:
        """replacing: casillas que se van a reemplazar. Las que no tenían calibración propia quedan anotadas."""
        from .app import controller_family
        pad, own = self._service.status.pad_name, self._own_layouts()
        return profiles.dump(name, self._files.config, own, controller_family(pad) if pad else "",
                             [a for a in replacing if a not in own])

    def export_profile(self) -> dict:
        """Guarda botones, sensibilidad y casillas propias en un archivo, para compartir o tener de copia."""
        path = self._file_dialog(t("profile.filename") + profiles.EXT)
        if path is None:
            return {"cancelled": True}
        if path.suffix.lower() != profiles.EXT:
            path = path.with_name(path.name + profiles.EXT)
        try:
            text = self._profile_text(path.stem)
        except (OSError, ValueError) as e:                       # config.toml o casillas rotas a mano
            log.error("No pude armar el perfil: %s", e)
            return {"error": "profile.err.export"}
        try:
            path.write_text(text, encoding="utf-8")
        except OSError as e:
            log.error("No pude guardar el perfil: %s", e)
            return {"error": "profile.err.file"}
        log.info("Perfil guardado")
        return {"file": path.name}

    def open_profile(self) -> dict:
        """Deja elegir un perfil y devuelve qué cambiaría. No toca nada hasta apply_profile."""
        self._profile = None
        path = self._file_dialog()
        if path is None:
            return {"cancelled": True}
        try:
            prof = profiles.read(path)
            new = profiles.preview_config(self._files.config, prof)
        except (OSError, ValueError) as e:
            log.error("No pude leer el perfil: %s", e)
            return {"error": profiles.check_error(e)}
        self._profile = prof
        # "perfil-anterior" se carga para volver atrás: viene todo marcado.
        return {**self._describe_profile(prof, new), "restore": path.parent == self._files.root}

    def _describe_profile(self, prof: profiles.Profile, new) -> dict:
        cur, none = self._service.cfg, Action("none")
        # Si cambia de modo cambian todos los botones: se listan solo los que no son los de ese modo.
        before = cur.bindings if cur.one_hand == new.one_hand else _factory_bindings(new.one_hand)
        buttons = []
        for combo in dict.fromkeys([*new.bindings, *before]):
            old, now = before.get(combo, none), new.bindings.get(combo, none)
            if (old.kind, old.arg) != (now.kind, now.arg):
                buttons.append([combo.split("+"), _action_text(old), _action_text(now)])
        settings, others = [], False
        for key, get in profiles.SCALARS.items():
            old, now = get(cur), get(new)
            if old == now or (isinstance(now, float) and abs(old - now) < 1e-3):
                continue
            if key in _SHOWN:
                settings.append([t(_SHOWN[key]), _value_text(key, old), _value_text(key, now)])
            else:
                others = True
        if others:
            settings.append([t("profile.fine"), "", t("profile.changed")])
        cal, own = [], self._own_layouts()
        for aspect, text in prof.layouts.items():
            try:
                if aspect in own and profiles.normal_layout(read_toml(own[aspect])) == text:
                    continue                                     # ya tiene esas mismas casillas
            except (OSError, ValueError):
                pass                                             # la suya no se puede leer: se ofrece reemplazarla
            cal.append({"aspect": aspect, "kind": "own" if aspect in own else "new"})
        cal += [{"aspect": a, "kind": "reset"} for a in prof.uncalibrated if self._files.layout_for(a).exists()]
        return {"name": prof.name, "version": prof.version, "family": prof.family, "buttons": buttons,
                "settings": settings, "cal": cal,
                "has_click": any(a.kind == "mouse" and a.arg == "left" for a in new.bindings.values())}

    def apply_profile(self, config: bool, aspects: list) -> dict:
        """Aplica el perfil elegido: botones y ajustes, y las casillas de las pantallas marcadas.

        Antes guarda la configuración actual como otro perfil en la carpeta de ajustes, para poder volver.
        """
        prof, self._profile = self._profile, None
        if prof is None:
            return {"error": "profile.err.invalid"}
        aspects = [a for a in dict.fromkeys(aspects) if a in prof.layouts or a in prof.uncalibrated]
        backup = self._files.root / (t("profile.backup") + profiles.EXT)
        try:
            config_mod.write_atomic(backup, self._profile_text(backup.stem, aspects))
            try:
                if config:
                    profiles.apply_config(self._files.config, prof)
                for aspect in aspects:                           # leídos y validados: no son nombres cualquiera
                    path = self._files.layout_for(aspect)
                    if aspect in prof.layouts:
                        config_mod.write_atomic(path, prof.layouts[aspect], backup=True)
                    elif path.exists():                          # volver a cuando no había calibrado
                        path.replace(path.with_name(path.name + ".bak"))
            finally:
                self._reload_now()                               # si falló a la mitad, que se vea lo que quedó
        except (OSError, ValueError) as e:
            log.error("No pude aplicar el perfil: %s", e)
            return {"error": profiles.check_error(e)}
        log.info("Perfil aplicado (botones y ajustes: %s · casillas: %s)", config, ", ".join(aspects) or "-")
        return {"ok": True, "backup": backup.name}
