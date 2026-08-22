# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

from PyInstaller.utils.hooks import collect_dynamic_libs

from app.version import APP_ID, APP_NAME, MINIMUM_MACOS, __version__

ROOT = Path(SPECPATH)

REQUIRED_BUILD_INPUTS = (
    ROOT / "resources" / "bin" / "ffmpeg",
    ROOT / "resources" / "bin" / "ffprobe",
    ROOT / "resources" / "FotoLoggerRounded.icns",
    ROOT / "THIRD_PARTY_NOTICES.md",
)
missing = [str(path) for path in REQUIRED_BUILD_INPUTS if not path.is_file()]
if missing:
    raise SystemExit(
        "Missing required macOS build inputs:\n  - " + "\n  - ".join(missing)
    )

a = Analysis(
    [str(ROOT / "run_desktop.py")],
    pathex=[str(ROOT)],
    binaries=[
        (str(ROOT / "resources" / "bin" / "ffmpeg"), "bin"),
        (str(ROOT / "resources" / "bin" / "ffprobe"), "bin"),
    ] + collect_dynamic_libs("rawpy"),
    datas=[
        (str(ROOT / "templates"), "templates"),
        (str(ROOT / "static"), "static"),
        (str(ROOT / "resources" / "app-icon-1024.png"), "resources"),
        (str(ROOT / "THIRD_PARTY_NOTICES.md"), "."),
    ],
    hiddenimports=["pillow_heif", "rawpy", "exifread"],
    excludes=["tkinter", "pytest", "mypy", "ruff"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=APP_NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    target_arch="arm64",
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name=APP_NAME,
)
app = BUNDLE(
    coll,
    name=f"{APP_NAME}.app",
    icon=str(ROOT / "resources" / "FotoLoggerRounded.icns"),
    bundle_identifier=APP_ID,
    version=__version__,
    info_plist={
        "CFBundleDisplayName": APP_NAME,
        "CFBundleName": APP_NAME,
        "CFBundleShortVersionString": __version__,
        "CFBundleVersion": __version__,
        "CFBundlePackageType": "APPL",
        "LSMinimumSystemVersion": MINIMUM_MACOS,
        "LSApplicationCategoryType": "public.app-category.photography",
        "NSHighResolutionCapable": True,
        "NSRequiresAquaSystemAppearance": False,
        "CFBundleDocumentTypes": [
            {
                "CFBundleTypeName": "Media",
                "CFBundleTypeRole": "Viewer",
                "LSHandlerRank": "Alternate",
                "LSItemContentTypes": ["public.image", "public.movie"],
            }
        ],
    },
)
