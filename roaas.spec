# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller-спецификация сборки ROAAS (app.py + пакет roaas/).

Сборка:
    pyinstaller roaas.spec --noconfirm

Результат:
    dist/ROAAS/        — папка с приложением (Windows/Linux)
    dist/ROAAS.app     — бандл приложения (macOS)
"""
import sys

from PyInstaller.utils.hooks import collect_submodules

# Гарантированно тянем весь наш пакет и зависимости с динамическим импортом.
hidden = (
    collect_submodules("roaas")
    + ["matplotlib.backends.backend_tkagg", "numpy"]
)

a = Analysis(
    ["app.py"],
    pathex=["."],
    binaries=[],
    datas=[],
    hiddenimports=hidden,
    hookspath=[],
    runtime_hooks=[],
    excludes=["PyQt5", "PyQt6", "PySide2", "PySide6", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="ROAAS",
    debug=False,
    strip=False,
    upx=False,
    console=False,          # оконное приложение, без терминала
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="ROAAS",
)

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="ROAAS.app",
        bundle_identifier="com.roaas.tu204",
        info_plist={
            "CFBundleName": "ROAAS",
            "CFBundleDisplayName": "ROAAS — предотвращение выкатывания ВС",
            "NSHighResolutionCapable": True,
        },
    )
