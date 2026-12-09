<p align="center">
  <img src="hexpad/assets/icon.png" width="110" alt="HexPad">
</p>

<h1 align="center">HexPad</h1>
<p align="center"><b>Jugá Teamfight Tactics en PC con joystick.</b><br>
Xbox · PlayStation · Switch Pro · genéricos. Sin configurar nada, sin scripts, sin instalar Python.</p>

<p align="center"><a href="README.md">🇺🇸 Read in English</a></p>

<p align="center">
  <img src="docs/main-es.png" width="300" alt="Ventana principal">
  <img src="docs/padtest-es.png" width="300" alt="Probar joystick">
</p>

## Descarga

Entrá a **[Releases](https://github.com/DeezRespect/hexpad/releases/latest)** y bajá uno:

| Archivo | Para quién |
|---|---|
| `HexPad-Setup-x.y.z.exe` | **La mayoría.** Se instala en segundos, no pide administrador y crea el acceso en el menú Inicio. |
| `HexPad-x.y.z-portable.zip` | Descomprimís y usás. No instala nada y los ajustes quedan en esa carpeta. |

> HexPad pide permiso de **administrador** al abrirse: TFT corre como admin y Windows no deja que un programa común le mande clics.
>
> **¿Lo bloqueó el "Control inteligente de aplicaciones" de Windows 11?** Pronto van a salir versiones firmadas (ver la [política de firma](CODE_SIGNING_POLICY.md)). Hasta entonces, el Control inteligente no tiene opción de "ejecutar de todas formas": habría que desactivarlo en *Seguridad de Windows → Control de aplicaciones y explorador*.
>
> **¿"Windows protegió tu PC"?** La app todavía no tiene firma digital (los certificados son pagos). Tocá **Más información → Ejecutar de todas formas**. El código está acá mismo, y cada versión la compila GitHub Actions desde este repo, con los SHA-256 publicados.

## Cómo se usa

1. Conectá el joystick y abrí **HexPad**.
2. En TFT: **Opciones → Video → Modo de ventana: Sin bordes**.
3. Jugá. La ventana muestra un punto verde cuando detecta el joystick y el juego.

Si el cursor no cae justo en las casillas, tocá **Calibrar casillas** una vez (tarda unos 2 minutos).

## Controles

Los nombres se adaptan a tu control: HexPad detecta si es de Xbox, PlayStation o Nintendo y muestra las letras o símbolos que corresponden.

| Xbox | PlayStation | Acción |
|---|---|---|
| Stick izquierdo | Stick izquierdo | Mover el cursor |
| Stick derecho | Stick derecho | Cursor fino (lento) |
| Cruceta | Cruceta | Saltar entre casillas: tablero ↔ banco ↔ tienda, objetos a la izquierda, jugadores a la derecha |
| A | ✕ | Clic izquierdo · **mantener para arrastrar** unidades y objetos |
| B | ○ | Clic derecho (mover al tactician) |
| X | □ | Actualizar tienda |
| Y | △ | Comprar experiencia |
| RB | R1 | Vender |
| LT | L2 | Poner en el tablero / devolver al banco |
| RT | R2 | Clic izquierdo (alternativo) |
| L3 | L3 | Ir al banco |
| R3 | R3 | Centrar cámara |
| Menu | Options | Menú (Esc) |
| **LB +** cruceta | **L1 +** cruceta | Ir a tablero ↑ · tienda ↓ · objetos ← · jugadores → |
| **LB +** X / Y | **L1 +** □ / △ | Tablero anterior / siguiente |

**Jugadas comunes**
- **Comprar:** LB + ↓ → ← / → → A
- **Poner una unidad:** L3 → la elegís con ← / → → mantenés A → ↑ ↑ → soltás A
- **Equipar un objeto:** LB + ← → mantenés A → vas hasta la unidad → soltás A

Todos los botones se pueden cambiar en `config.toml` (botón **Abrir carpeta de ajustes** en la app).

## Características

- **Funciona con cualquier joystick** gracias a SDL2: Xbox, DualShock 4, DualSense, Switch Pro y genéricos. Lo podés conectar con la app abierta.
- **Cruceta inteligente**: navega por todas las casillas de la pantalla, incluidas las filas hexagonales desfasadas del tablero.
- **Cursor analógico** con zona muerta radial, curva de respuesta, precisión subpíxel y stick derecho para apuntar fino.
- **Arrastrar y soltar** con el joystick.
- **Calibración guiada** con el mismo joystick: marcás 12 puntos y calcula el resto.
- **Ver casillas**: las dibuja encima del juego para comprobar la calibración.
- **Seguro**: solo actúa con TFT en primer plano y suelta todas las teclas si hacés alt-tab.
- **Cualquier resolución, escalado de Windows y varios monitores**: lee la ventana del juego, así que no hay que configurar nada.
- Vibración al cambiar de zona, español e inglés, y ajustes que se mantienen entre actualizaciones.

## Preguntas frecuentes

**¿Me pueden banear?** HexPad traduce cada botón a una sola acción de mouse o teclado, igual que Steam Input, DS4Windows o JoyToKey. No usa macros, no automatiza decisiones y no lee la memoria ni la pantalla del juego. Aun así, Riot no avala oficialmente herramientas de terceros y podría cambiar su política, así que lo usás bajo tu responsabilidad.

**No detecta TFT.** Abrí el juego, tocá **Detectar ventana** en HexPad y hacé clic en la ventana de TFT antes de 5 segundos. HexPad se la acuerda, y así sigue funcionando aunque Riot vuelva a cambiar el cliente.

**No detecta el joystick.** Usá **Probar joystick**. Si Steam está abierto, Steam Input puede estar quedándose con el control: cerrá Steam o desactivá Steam Input para ese control.

**¿Por qué pide administrador?** El cliente de TFT corre con permisos de administrador y Windows no deja que un programa común le mande clics. HexPad necesita el mismo nivel, así que Windows lo pregunta cada vez que lo abrís.

**¿Funciona en Mac?** Todavía no. La parte que manda el mouse y el teclado es solo para Windows.

## Compilar desde el código

```bash
pip install -r requirements.txt
python -m hexpad                 # la app
python -m hexpad play            # modo consola
pip install pytest && pytest     # tests
pip install pyinstaller && pyinstaller hexpad.spec   # compilado para Windows
```

Para publicar una versión nueva no hay que compilar a mano: subís un tag como `v1.0.0` y GitHub Actions corre los tests, arma el `.exe`, el instalador y el zip portable, y publica el release. Ver [docs/RELEASING.md](docs/RELEASING.md).

## Apoyá el proyecto

HexPad es gratis y lo va a seguir siendo. Si te hizo las partidas más cómodas, podés invitarme un café en [Ko-fi](https://ko-fi.com/deezrespect) (desde cualquier país) o en [Cafecito](https://cafecito.app/deezrespect) (desde Argentina) ☕. Me ayuda a mantenerlo actualizado en cada parche de TFT.

## Licencia

[GPL-3.0](LICENSE) © 2026 DeezRespect

Podés usar, estudiar, modificar y compartir HexPad. Si distribuís una versión modificada, o lo incluís en otro programa que distribuís, ese programa también tiene que publicarse como código abierto con licencia GPL-3.0 y dar crédito al proyecto original.

---

<sub>HexPad es una herramienta independiente hecha por un fan y no usa ningún recurso de Riot Games. HexPad no está respaldado por Riot Games y no refleja las opiniones de Riot Games ni de nadie que participe oficialmente en la producción o gestión de sus propiedades. Riot Games, Teamfight Tactics y todas las propiedades asociadas son marcas comerciales o registradas de Riot Games, Inc.</sub>
