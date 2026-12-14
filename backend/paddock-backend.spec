# -*- mode: python ; coding: utf-8 -*-
# Gera o sidecar do app: pyinstaller paddock-backend.spec
# Saida: dist/paddock-backend(.exe), um arquivo so.

from PyInstaller.utils.hooks import collect_submodules

hidden = collect_submodules("uvicorn") + collect_submodules("racecontrol")

a = Analysis(
    ["paddock_backend.py"],
    pathex=["."],
    binaries=[],
    datas=[("web/index.html", "web"), ("web/tv.html", "web"),
           ("web/audio/LEIA-ME.txt", "web/audio")],
    hiddenimports=hidden,
    excludes=["tkinter", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="paddock-backend",
    debug=False,
    strip=False,
    upx=False,
    console=True,   # o Tauri esconde a janela (CREATE_NO_WINDOW)
)
