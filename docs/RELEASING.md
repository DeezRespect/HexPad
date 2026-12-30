# Publicar una versión

No hace falta compilar a mano: lo hace GitHub Actions.

1. Anotá los cambios en `CHANGELOG.md`.
2. Poné la versión nueva en todos los archivos:
   ```bash
   python tools/set_version.py 1.3.0
   ```
3. Commit y push (GitHub Desktop: *Commit to main* → *Push origin*). Esperá la tilde verde del CI: además de los tests, arma el instalador, lo instala en un Windows de GitHub, abre HexPad, comprueba que ande y lo desinstala. Tarda unos 15 minutos. Si está en rojo, no publiques: el detalle está en **Actions**, en el paso *Instalar, abrir y desinstalar*. El instalador de prueba queda ahí 7 días como *artifact*, por si querés probarlo vos antes.
4. En GitHub: **Releases → Draft a new release** → tag `v1.3.0` (*Create new tag*) → título `HexPad 1.3.0` → notas (la sección del CHANGELOG y abajo `**Full Changelog**: https://github.com/DeezRespect/hexpad/compare/v1.2.0...v1.3.0`) → **Publish release**.
5. Publicar crea el tag y eso dispara **Actions → Release**. En unos 15 minutos se suben al release:
   - `HexPad-Setup-1.3.0.exe`: el instalador
   - `HexPad-1.3.0-portable.zip`: la versión sin instalar
   - `SHA256SUMS.txt`: los checksums
6. Cuando aparece el `.exe`, la app de la gente con la versión anterior muestra el cartel de versión nueva (el chequeo espera al instalador a propósito). Si está configurado winget (abajo), también se manda solo.

La landing se actualiza sola: sus botones bajan el instalador de la última versión que ya lo tenga subido. El link que trae escrito es el de la versión anterior (lo pone `set_version.py`), para que funcione aunque la API de GitHub no conteste.

**Si cambiaste las casillas de fábrica** (`hexpad/defaults/layout.toml`), un test te pide agregar un código al final de `FACTORY_LAYOUTS` en `hexpad/paths.py`. Con eso, las casillas nuevas le llegan también a quien ya tenía HexPad y nunca calibró.

**Si cambiaste la landing**, editá solo `docs/index.html` y corré `python tools/build_pages.py`: arma las páginas de cada idioma (`docs/es`, `en`, `zh`, `ko`) y el `sitemap.xml`. `set_version.py` ya lo corre solo, y un test avisa si faltó.

Si algo falla, el detalle está en la pestaña **Actions**. Para probar un build sin publicar: **Actions → Release → Run workflow**. Los archivos quedan como *artifact* de esa ejecución.

## winget

Con winget se instala con `winget install DeezRespect.HexPad` y se actualiza con `winget upgrade`.

### La primera vez (a mano, una sola vez)

En Windows, con el release ya publicado y el `.exe` subido:

```powershell
winget install wingetcreate
wingetcreate new https://github.com/DeezRespect/hexpad/releases/download/v1.2.0/HexPad-Setup-1.2.0.exe
```

Descarga el instalador, calcula el hash, detecta que es Inno Setup y va preguntando. Respuestas:

| Campo | Valor |
|---|---|
| PackageIdentifier | `DeezRespect.HexPad` |
| PackageVersion | `1.2.0` |
| Publisher | `DeezRespect` |
| PackageName | `HexPad` |
| License | `GPL-3.0-or-later` |
| ShortDescription | `Play Teamfight Tactics with a controller on Windows.` |
| Scope (si lo pregunta) | `machine` (instala en Archivos de programa) |
| PublisherUrl | `https://github.com/DeezRespect` |
| PackageUrl | `https://github.com/DeezRespect/hexpad` |
| LicenseUrl | `https://github.com/DeezRespect/hexpad/blob/main/LICENSE` |
| Tags | `teamfight-tactics`, `tft`, `controller`, `gamepad` |

Lo demás se puede dejar vacío. Al final ofrece mandarlo: decí que sí, iniciá sesión con GitHub y abre solo un pull request en `microsoft/winget-pkgs`. Los bots lo validan y después lo revisa una persona; puede tardar unos días. Si un bot comenta algo, se contesta en ese mismo PR.

### Las siguientes (automático)

El job `winget` de `release.yml` manda cada versión nueva solo, pero queda apagado hasta que exista el secreto. Activalo **recién cuando el PR de la primera vez esté aprobado** (si no, falla porque el paquete todavía no existe):

1. Hacé un fork de https://github.com/microsoft/winget-pkgs en tu cuenta (botón *Fork*).
2. Creá un token *classic* (no fine-grained) en GitHub → Settings → Developer settings → Personal access tokens → **Tokens (classic)**, con el permiso `public_repo`. Ese permiso deja escribir en **todos** los repos públicos de la cuenta, así que lo más seguro es hacer el fork y el token con una cuenta de GitHub aparte, que solo tenga el fork de winget-pkgs. La acción de winget del workflow está fijada a un commit exacto por la misma razón.
3. En el repo de HexPad: Settings → Secrets and variables → Actions → **New repository secret**, nombre `WINGET_TOKEN`, valor el token.

Desde ahí, cada release publica en winget solo, después de subir el instalador.

## Google

Para que la página aparezca en las búsquedas (una sola vez):

1. Entrá a https://search.google.com/search-console → **Agregar propiedad** → **Prefijo de la URL** → `https://deezrespect.github.io/HexPad/`.
2. Elegí el método **Etiqueta HTML** y copiá la etiqueta `google-site-verification`. Pegala en `docs/index.html`, donde está el comentario "Google:", corré `python tools/build_pages.py` y subilo. A los pocos minutos tocá **Verificar**. No la borres después.
3. En **Sitemaps**, mandá `sitemap.xml`.
4. En **Inspección de URLs**, pegá la dirección de la página y tocá **Solicitar indexación**. Repetilo con `/en/` y `/es/`.

Puede tardar de unos días a unas semanas. Si algún día la página pasa a un dominio propio: cargalo en Settings → Pages, cambiá `BASE` en `tools/build_pages.py`, corrélo, y agregá la propiedad nueva en Search Console.

## Firma digital

Sin firma, Windows SmartScreen muestra un aviso las primeras veces y Smart App Control puede bloquearlo. SignPath Foundation da firma gratis a proyectos open source, pero pide que el proyecto tenga más difusión: volver a postularse cuando tenga tracción. Ver `CODE_SIGNING_POLICY.md`.
