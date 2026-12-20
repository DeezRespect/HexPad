# Publicar una versión

No hace falta compilar a mano: lo hace GitHub Actions.

1. Anotá los cambios en `CHANGELOG.md`.
2. Poné la versión nueva en todos los archivos:
   ```bash
   python tools/set_version.py 1.3.0
   ```
3. Commit y push (GitHub Desktop: *Commit to main* → *Push origin*). Esperá la tilde verde del CI.
4. En GitHub: **Releases → Draft a new release** → tag `v1.3.0` (*Create new tag*) → título `HexPad 1.3.0` → notas (la sección del CHANGELOG y abajo `**Full Changelog**: https://github.com/DeezRespect/hexpad/compare/v1.2.0...v1.3.0`) → **Publish release**.
5. Publicar crea el tag y eso dispara **Actions → Release**. En unos 15 minutos se suben al release:
   - `HexPad-Setup-1.3.0.exe`: el instalador
   - `HexPad-1.3.0-portable.zip`: la versión sin instalar
   - `SHA256SUMS.txt`: los checksums
6. Cuando aparece el `.exe`, la app de la gente con la versión anterior muestra el cartel de versión nueva (el chequeo espera al instalador a propósito). Si está configurado winget (abajo), también se manda solo.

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
2. Creá un token *classic* (no fine-grained) en GitHub → Settings → Developer settings → Personal access tokens → **Tokens (classic)**, con el permiso `public_repo`.
3. En el repo de HexPad: Settings → Secrets and variables → Actions → **New repository secret**, nombre `WINGET_TOKEN`, valor el token.

Desde ahí, cada release publica en winget solo, después de subir el instalador.

## Firma digital

Sin firma, Windows SmartScreen muestra un aviso las primeras veces y Smart App Control puede bloquearlo. SignPath Foundation da firma gratis a proyectos open source, pero pide que el proyecto tenga más difusión: volver a postularse cuando tenga tracción. Ver `CODE_SIGNING_POLICY.md`.
