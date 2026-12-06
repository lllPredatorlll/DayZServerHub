"""Build standalone Windows DayZHub.exe using PyInstaller."""

from __future__ import annotations

import struct
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QGuiApplication

from dayzhub.ui.theme import ensure_svg_assets, svg_pixmap

ROOT = Path(__file__).resolve().parent
ASSETS_DIR = ROOT / "dayzhub" / "ui" / "assets"
ICO_PATH = ASSETS_DIR / "dayzhub.ico"

# Exclude large unused Qt modules so DayZHub.exe stays compact & fast to start
EXCLUDED_MODULES = [
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebEngineQuick",
    "PySide6.QtWebChannel",
    "PySide6.QtWebSockets",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.QtQml",
    "PySide6.QtQuick",
    "PySide6.QtQuickWidgets",
    "PySide6.QtQuick3D",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DRender",
    "PySide6.Qt3DInput",
    "PySide6.Qt3DLogic",
    "PySide6.Qt3DAnimation",
    "PySide6.Qt3DExtras",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
    "PySide6.QtGraphs",
    "PySide6.QtSql",
    "PySide6.QtTest",
    "PySide6.QtBluetooth",
    "PySide6.QtNfc",
    "PySide6.QtPositioning",
    "PySide6.QtSensors",
    "PySide6.QtSerialPort",
    "PySide6.QtRemoteObjects",
    "PySide6.QtDesigner",
    "PySide6.QtHelp",
    "PySide6.QtOpenGL",
    "PySide6.QtOpenGLWidgets",
    "PySide6.QtPrintSupport",
    "PySide6.QtSpatialAudio",
    "PySide6.QtTextToSpeech",
    "tkinter",
    "unittest",
]


def generate_ico(out_path: Path) -> None:
    """Render our vector app_logo SVG into a multi-resolution Windows .ico file."""
    app = QGuiApplication.instance() or QGuiApplication([])
    ensure_svg_assets()

    sizes = [16, 24, 32, 48, 64, 128, 256]
    png_blobs: list[tuple[int, bytes]] = []
    for sz in sizes:
        pm = svg_pixmap("app_logo", sz)
        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        pm.save(buf, "PNG")
        png_blobs.append((sz, bytes(buf.data())))

    # Standard ICO header + PNG-encoded image directory entries
    header = struct.pack("<HHH", 0, 1, len(png_blobs))
    entries = bytearray()
    data_offset = 6 + 16 * len(png_blobs)
    image_data = bytearray()

    for sz, blob in png_blobs:
        dim = 0 if sz >= 256 else sz
        entries.extend(
            struct.pack(
                "<BBBBHHII",
                dim,         # width
                dim,         # height
                0,           # color count
                0,           # reserved
                1,           # planes
                32,          # bit count
                len(blob),   # size in bytes
                data_offset, # offset
            )
        )
        image_data.extend(blob)
        data_offset += len(blob)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(header + bytes(entries) + bytes(image_data))
    print(f"Generated icon: {out_path} ({out_path.stat().st_size} bytes)")


def build() -> int:
    generate_ico(ICO_PATH)

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name",
        "DayZServerHub",
        "--icon",
        str(ICO_PATH),
        "--add-data",
        f"{ASSETS_DIR};dayzhub/ui/assets",
    ]
    for mod in EXCLUDED_MODULES:
        cmd.extend(["--exclude-module", mod])
    cmd.append(str(ROOT / "main.py"))

    print("Running PyInstaller...")
    proc = subprocess.run(cmd, cwd=str(ROOT))
    if proc.returncode == 0:
        exe_path = ROOT / "dist" / "DayZServerHub.exe"
        if exe_path.is_file():
            mb = exe_path.stat().st_size / (1024 * 1024)
            print(f"\nBuild succeeded: {exe_path} ({mb:.1f} MB)")
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(build())
