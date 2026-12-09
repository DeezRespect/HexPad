# PyInstaller: genera dist/HexPad/HexPad.exe (carpeta, sin consola).
# Se usa "onedir" y sin UPX porque los .exe de un solo archivo comprimidos
# disparan más falsos positivos en los antivirus.
# Uso: pyinstaller hexpad.spec

a = Analysis(
    ["run_hexpad.py"],
    datas=[("hexpad/defaults", "hexpad/defaults"), ("hexpad/assets", "hexpad/assets"), ("hexpad/ui", "hexpad/ui")],
    hiddenimports=["pygame._sdl2.controller", "webview", "clr", "pystray._win32"],
    excludes=["numpy", "pytest", "tkinter", "matplotlib"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="HexPad",
    icon="hexpad/assets/icon.ico",
    console=False,
    upx=False,
    uac_admin=True,   # TFT corre como administrador: sin esto Windows bloquea el joystick
    version="installer/version_info.txt",
)
coll = COLLECT(exe, a.binaries, a.datas, name="HexPad", upx=False)
