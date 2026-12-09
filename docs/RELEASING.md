# Publicar una versión

No hace falta Windows ni compilar a mano: lo hace GitHub Actions.

1. Anotá los cambios en `CHANGELOG.md`.
2. Poné la versión nueva en todos los archivos:
   ```bash
   python tools/set_version.py 1.1.0
   git commit -am "Release 1.1.0"
   ```
3. Creá el tag y subilo:
   ```bash
   git tag v1.1.0
   git push && git push --tags
   ```
4. En unos 5 minutos aparece en **Releases**:
   - `HexPad-Setup-1.1.0.exe`: el instalador
   - `HexPad-1.1.0-portable.zip`: la versión sin instalar
   - `SHA256SUMS.txt`: los checksums

Si algo falla, el detalle está en la pestaña **Actions**. Para probar un build sin publicar: **Actions → Release → Run workflow**. Los archivos quedan como *artifact* de esa ejecución.

## Firma digital (opcional, más adelante)

Sin firma, Windows SmartScreen muestra un aviso las primeras veces. Para sacarlo hay que firmar el `.exe`. Proyectos open source pueden pedir firma gratis en [SignPath Foundation](https://signpath.org/); se integra como un paso más del workflow.
