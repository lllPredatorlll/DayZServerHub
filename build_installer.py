"""Build the Windows installer DayZServerHub_Setup_<version>.exe using Inno Setup 6."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QLinearGradient, QPainter, QPen

from dayzhub import APP_NAME, APP_VERSION
from dayzhub.ui.theme import ensure_svg_assets, svg_pixmap

ROOT = Path(__file__).resolve().parent
INSTALLER_DIR = ROOT / "installer"
ISS_PATH = INSTALLER_DIR / "DayZServerHub.iss"


def find_iscc() -> Path | None:
    found = shutil.which("ISCC.exe") or shutil.which("ISCC")
    if found:
        return Path(found)
    candidates = [
        Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
        Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
        Path.home() / "AppData" / "Local" / "Programs" / "Inno Setup 6" / "ISCC.exe",
    ]
    for p in candidates:
        if p.is_file():
            return p
    return None


def generate_wizard_images() -> None:
    """Render sleek dark-ash Inno Setup wizard sidebar (164x314) and header icon (55x55) BMPs."""
    app = QGuiApplication.instance() or QGuiApplication([])
    ensure_svg_assets()
    INSTALLER_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Left wizard banner: 164 x 314 (24-bit BMP)
    banner = QImage(164, 314, QImage.Format.Format_RGB888)
    p = QPainter(banner)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    grad = QLinearGradient(0, 0, 164, 314)
    grad.setColorAt(0.0, QColor("#12151C"))
    grad.setColorAt(0.65, QColor("#0D1016"))
    grad.setColorAt(1.0, QColor("#18131B"))
    p.fillRect(0, 0, 164, 314, grad)

    # Subtle crimson top accent line
    p.fillRect(0, 0, 164, 4, QColor("#D9465F"))

    # Logo centered in upper half
    logo = svg_pixmap("app_logo", 84)
    p.drawPixmap(40, 56, logo)

    # App title & publisher
    p.setPen(QColor("#F2F6FC"))
    p.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
    p.drawText(QRectF(8, 154, 148, 28), Qt.AlignmentFlag.AlignCenter, APP_NAME)

    p.setPen(QColor("#8C97AA"))
    p.setFont(QFont("Segoe UI", 8))
    p.drawText(QRectF(8, 180, 148, 22), Qt.AlignmentFlag.AlignCenter, f"v{APP_VERSION}")

    p.setPen(QPen(QColor("#262C38"), 1))
    p.drawLine(28, 260, 136, 260)

    p.setPen(QColor("#6E7789"))
    p.setFont(QFont("Segoe UI", 8))
    p.drawText(QRectF(8, 270, 148, 22), Qt.AlignmentFlag.AlignCenter, "MoDiE Software")
    p.end()
    banner.save(str(INSTALLER_DIR / "wizard_banner.bmp"), "BMP")

    # 2. Top-right small icon: 55 x 55 (24-bit BMP)
    small = QImage(55, 55, QImage.Format.Format_RGB888)
    small.fill(QColor("#FFFFFF"))
    ps = QPainter(small)
    ps.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    ps.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    ps.drawPixmap(4, 4, svg_pixmap("app_logo", 47))
    ps.end()
    small.save(str(INSTALLER_DIR / "wizard_small.bmp"), "BMP")


def build_installer() -> int:
    exe_path = ROOT / "dist" / "DayZServerHub.exe"
    if not exe_path.is_file():
        print(f"ERROR: {exe_path} not found. Run build_exe.py first.", file=sys.stderr)
        return 1

    iscc = find_iscc()
    if iscc is None:
        print("ERROR: Inno Setup 6 (ISCC.exe) not found.", file=sys.stderr)
        return 1

    generate_wizard_images()

    cmd = [
        str(iscc),
        f"/DMyAppVersion={APP_VERSION}",
        str(ISS_PATH),
    ]
    print(f"Running Inno Setup: {' '.join(cmd)}")
    proc = subprocess.run(cmd, cwd=str(ROOT))
    if proc.returncode == 0:
        out_setup = ROOT / "dist" / f"DayZServerHub_Setup_{APP_VERSION}.exe"
        if out_setup.is_file():
            mb = out_setup.stat().st_size / (1024 * 1024)
            print(f"\nInstaller built: {out_setup} ({mb:.1f} MB)")
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(build_installer())
