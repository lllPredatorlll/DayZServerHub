"""Modern stealth ultra-dark obsidian theme with recessed darker accents and crisp SVG icons."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict

from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer


def _resolve_assets_dir() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        bundled = Path(getattr(sys, "_MEIPASS")) / "dayzhub" / "ui" / "assets"
        if bundled.is_dir():
            return bundled
        return Path.home() / ".dayzhub" / "assets"
    return Path(__file__).resolve().parent / "assets"


ASSETS_DIR = _resolve_assets_dir()

SVG_ICONS: Dict[str, str] = {
    "app_logo": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
        '<rect x="3" y="3" width="58" height="58" rx="14" fill="#0A0C0F" stroke="#363C47" stroke-width="3"/>'
        '<rect x="11" y="11" width="42" height="6" rx="3" fill="#2A303B"/>'
        '<text x="32" y="46" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" '
        'font-weight="800" font-size="25" fill="#E6ECF5" letter-spacing="1">DZ</text>'
        "</svg>"
    ),
    "check_neon": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">'
        '<path d="M3.2 8.4 L6.5 11.7 L12.8 4.4" fill="none" stroke="#DCE3EE" '
        'stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>'
        "</svg>"
    ),
    "arrow_down": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 12 12">'
        '<path d="M2.5 4.2 L6 7.8 L9.5 4.2" fill="none" stroke="#858E9E" '
        'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>'
        "</svg>"
    ),
    "arrow_up": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 12 12">'
        '<path d="M2.5 7.8 L6 4.2 L9.5 7.8" fill="none" stroke="#858E9E" '
        'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>'
        "</svg>"
    ),
    "arrow_right_circle": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 28 28">'
        '<circle cx="14" cy="14" r="12" fill="#090B0E" stroke="#3B4250" stroke-width="1.8"/>'
        '<path d="M9.5 14 H18.5 M14.5 9.8 L18.7 14 L14.5 18.2" fill="none" stroke="#D2DAE6" '
        'stroke-width="2.0" stroke-linecap="round" stroke-linejoin="round"/>'
        "</svg>"
    ),
    "star_filled": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
        '<path d="M12 2.4 L14.9 8.5 L21.6 9.3 L16.7 13.9 L18 20.5 L12 17.2 '
        'L6 20.5 L7.3 13.9 L2.4 9.3 L9.1 8.5 Z" fill="#D4DCE8"/>'
        "</svg>"
    ),
    "star_outline": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
        '<path d="M12 3.2 L14.6 8.7 L20.7 9.5 L16.2 13.7 L17.3 19.7 L12 16.7 '
        'L6.7 19.7 L7.8 13.7 L3.3 9.5 L9.4 8.7 Z" fill="none" stroke="#4D5462" '
        'stroke-width="1.8" stroke-linejoin="round"/>'
        "</svg>"
    ),
    "person": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">'
        '<circle cx="8" cy="4.8" r="2.6" fill="#8C95A6"/>'
        '<path d="M3.2 13.6 C3.2 10.6 5.3 8.9 8 8.9 C10.7 8.9 12.8 10.6 12.8 13.6 Z" fill="#8C95A6"/>'
        "</svg>"
    ),
    "lock": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">'
        '<rect x="3.5" y="7" width="9" height="6.8" rx="1.6" fill="#C9A45A"/>'
        '<path d="M5.5 7 V5 C5.5 3.4 6.6 2.3 8 2.3 C9.4 2.3 10.5 3.4 10.5 5 V7" '
        'fill="none" stroke="#C9A45A" stroke-width="1.6"/>'
        "</svg>"
    ),
    "play": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20">'
        '<path d="M6 4.2 L16 10 L6 15.8 Z" fill="#F2F6FC"/>'
        "</svg>"
    ),
    "play_neon": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20">'
        '<path d="M6 4.2 L16 10 L6 15.8 Z" fill="#BAC3D2"/>'
        "</svg>"
    ),
    "manage": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20">'
        '<g stroke="#7C8596" stroke-width="1.6" stroke-linecap="round" fill="none">'
        '<line x1="3.5" y1="6" x2="16.5" y2="6"/>'
        '<line x1="3.5" y1="10" x2="16.5" y2="10"/>'
        '<line x1="3.5" y1="14" x2="16.5" y2="14"/>'
        '</g>'
        '<circle cx="7.2" cy="6" r="2.1" fill="#CFD7E4"/>'
        '<circle cx="13" cy="10" r="2.1" fill="#CFD7E4"/>'
        '<circle cx="8.8" cy="14" r="2.1" fill="#CFD7E4"/>'
        "</svg>"
    ),
    "info": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20">'
        '<circle cx="10" cy="10" r="7.8" fill="none" stroke="#8F98A8" stroke-width="1.6"/>'
        '<circle cx="10" cy="6.4" r="1.1" fill="#8F98A8"/>'
        '<rect x="9.1" y="9" width="1.8" height="5.1" rx="0.8" fill="#8F98A8"/>'
        "</svg>"
    ),
    "sun": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">'
        '<circle cx="8" cy="8" r="3.1" fill="#D4B56A"/>'
        '<g stroke="#D4B56A" stroke-width="1.3" stroke-linecap="round">'
        '<line x1="8" y1="1.6" x2="8" y2="3.2"/><line x1="8" y1="12.8" x2="8" y2="14.4"/>'
        '<line x1="1.6" y1="8" x2="3.2" y2="8"/><line x1="12.8" y1="8" x2="14.4" y2="8"/>'
        '<line x1="3.5" y1="3.5" x2="4.6" y2="4.6"/><line x1="11.4" y1="11.4" x2="12.5" y2="12.5"/>'
        '<line x1="12.5" y1="3.5" x2="11.4" y2="4.6"/><line x1="4.6" y1="11.4" x2="3.5" y2="12.5"/>'
        "</g></svg>"
    ),
    "moon": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">'
        '<path d="M10.8 2.4 C7.3 2.8 5.2 6.1 6.1 9.4 C6.9 12.1 9.5 13.7 12.2 13.1 '
        'C10.9 14.2 9.1 14.7 7.3 14.3 C4.2 13.6 2.2 10.6 2.8 7.5 '
        'C3.4 4.4 6.5 2.1 10.8 2.4 Z" fill="#99A8BD"/>'
        "</svg>"
    ),
    "win_min": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">'
        '<line x1="3.5" y1="8.5" x2="12.5" y2="8.5" stroke="#A6AFBF" stroke-width="1.6" stroke-linecap="round"/>'
        "</svg>"
    ),
    "win_max": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">'
        '<rect x="3.5" y="3.5" width="9" height="9" rx="2.2" fill="none" stroke="#A6AFBF" stroke-width="1.5"/>'
        "</svg>"
    ),
    "win_restore": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">'
        '<rect x="3" y="5" width="7.5" height="7.5" rx="1.8" fill="none" stroke="#A6AFBF" stroke-width="1.4"/>'
        '<path d="M5.5 5 V4.2 C5.5 3.5 6 3 6.7 3 H11.8 C12.5 3 13 3.5 13 4.2 V9.3 C13 10 12.5 10.5 11.8 10.5 H10.5" '
        'fill="none" stroke="#A6AFBF" stroke-width="1.4" stroke-linecap="round"/>'
        "</svg>"
    ),
    "win_close": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">'
        '<path d="M4.2 4.2 L11.8 11.8 M11.8 4.2 L4.2 11.8" stroke="#BCC5D4" stroke-width="1.6" stroke-linecap="round"/>'
        "</svg>"
    ),
    "external_link": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">'
        '<path d="M6.8 3.2 H4.1 C3.3 3.2 2.7 3.8 2.7 4.6 V11.9 C2.7 12.7 3.3 13.3 4.1 13.3 '
        'H11.4 C12.2 13.3 12.8 12.7 12.8 11.9 V9.2" '
        'fill="none" stroke="#9AA5B8" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>'
        '<path d="M9.3 2.7 H13.3 V6.7 M13.1 2.9 L7.6 8.4" '
        'fill="none" stroke="#DCE4F0" stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round"/>'
        "</svg>"
    ),
    "arrow_left": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">'
        '<path d="M12.5 8 H3.8 M7.4 4.2 L3.5 8 L7.4 11.8" '
        'fill="none" stroke="#DCE4F0" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/>'
        "</svg>"
    ),
    "trash": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">'
        '<path d="M2.8 4.4 H13.2 M6.2 4.4 V3.1 C6.2 2.6 6.6 2.2 7.1 2.2 H8.9 C9.4 2.2 9.8 2.6 9.8 3.1 V4.4 '
        'M4.2 4.4 L4.8 12.7 C4.9 13.3 5.4 13.8 6 13.8 H10 C10.6 13.8 11.1 13.3 11.2 12.7 L11.8 4.4" '
        'fill="none" stroke="#D2959E" stroke-width="1.45" stroke-linecap="round" stroke-linejoin="round"/>'
        '<line x1="6.7" y1="6.8" x2="6.9" y2="11.4" stroke="#D2959E" stroke-width="1.35" stroke-linecap="round"/>'
        '<line x1="9.3" y1="6.8" x2="9.1" y2="11.4" stroke="#D2959E" stroke-width="1.35" stroke-linecap="round"/>'
        "</svg>"
    ),
    "discord": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
        '<path fill="#DCE4F0" d="M19.27 5.33C17.94 4.71 16.5 4.26 15 4a.09.09 0 0 0-.07.03'
        'c-.18.33-.39.76-.53 1.09a16.09 16.09 0 0 0-4.8 0c-.14-.34-.35-.76-.54-1.09'
        '-.01-.02-.04-.03-.07-.03-1.5.26-2.93.71-4.27 1.33-.01 0-.02.01-.03.02'
        '-2.72 4.07-3.47 8.03-3.1 11.95 0 .02.01.04.03.05 1.8 1.32 3.53 2.12 5.24 2.65'
        '.03.01.06 0 .07-.02.4-.55.76-1.13 1.07-1.74.02-.04 0-.08-.04-.09'
        '-.57-.22-1.11-.48-1.64-.78-.04-.02-.04-.08-.01-.11.11-.08.22-.17.33-.25'
        '.02-.02.05-.02.07-.01 3.44 1.57 7.15 1.57 10.55 0 .02-.01.05-.01.07.01'
        '.11.09.22.17.33.26.04.03.04.09-.01.11-.52.31-1.07.56-1.64.78-.04.01-.05.06-.04.09'
        '.32.61.68 1.19 1.07 1.74.03.01.06.02.09.01 1.72-.53 3.45-1.33 5.25-2.65'
        '.02-.01.03-.03.03-.05.44-4.53-.73-8.46-3.1-11.95-.01-.01-.02-.02-.04-.02z'
        'M8.52 14.91c-1.03 0-1.89-.95-1.89-2.12s.84-2.12 1.89-2.12c1.06 0 1.9.96 1.89 2.12'
        ' 0 1.17-.84 2.12-1.89 2.12zm6.97 0c-1.03 0-1.89-.95-1.89-2.12s.84-2.12 1.89-2.12'
        'c1.06 0 1.9.96 1.89 2.12 0 1.17-.83 2.12-1.89 2.12z"/>'
        "</svg>"
    ),
    "bookmark": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">'
        '<path d="M4.2 2.4 H11.8 C12.4 2.4 12.8 2.8 12.8 3.4 V13.6 L8 10.6 L3.2 13.6 V3.4 '
        'C3.2 2.8 3.6 2.4 4.2 2.4 Z" fill="none" stroke="#DCE4F0" stroke-width="1.45" '
        'stroke-linejoin="round"/>'
        "</svg>"
    ),
    "bookmark_check": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">'
        '<path d="M4.2 2.4 H11.8 C12.4 2.4 12.8 2.8 12.8 3.4 V13.6 L8 10.6 L3.2 13.6 V3.4 '
        'C3.2 2.8 3.6 2.4 4.2 2.4 Z" fill="#173328" stroke="#38D389" stroke-width="1.45" '
        'stroke-linejoin="round"/>'
        '<path d="M5.7 6.8 L7.3 8.4 L10.4 5.2" fill="none" stroke="#38D389" stroke-width="1.6" '
        'stroke-linecap="round" stroke-linejoin="round"/>'
        "</svg>"
    ),
    "download": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">'
        '<path d="M8 2.3 V10.2 M8 10.2 L4.8 7.0 M8 10.2 L11.2 7.0" fill="none" stroke="#DCE4F0" '
        'stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round"/>'
        '<path d="M2.8 11.4 V12.5 C2.8 13.0 3.2 13.4 3.7 13.4 H12.3 C12.8 13.4 13.2 13.0 13.2 12.5 V11.4" '
        'fill="none" stroke="#9AA5B8" stroke-width="1.45" stroke-linecap="round" stroke-linejoin="round"/>'
        "</svg>"
    ),
    "download_check": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">'
        '<circle cx="8" cy="8" r="5.8" fill="#173328" stroke="#38D389" stroke-width="1.45"/>'
        '<path d="M5.3 8.1 L7.1 9.9 L10.8 6.1" fill="none" stroke="#38D389" stroke-width="1.65" '
        'stroke-linecap="round" stroke-linejoin="round"/>'
        "</svg>"
    ),
}

_PIXMAP_CACHE: Dict[tuple, QPixmap] = {}


def ensure_svg_assets() -> Path:
    """Materialize SVG files on disk so Qt QSS `url(...)` rules load crisp vector icons."""
    target_dir = ASSETS_DIR
    try:
        target_dir.mkdir(parents=True, exist_ok=True)
        for name, content in SVG_ICONS.items():
            path = target_dir / f"{name}.svg"
            if not path.is_file() or path.read_text(encoding="utf-8", errors="ignore") != content:
                path.write_text(content, encoding="utf-8")
        return target_dir
    except OSError:
        fallback = Path.home() / ".dayzhub" / "assets"
        fallback.mkdir(parents=True, exist_ok=True)
        for name, content in SVG_ICONS.items():
            path = fallback / f"{name}.svg"
            if not path.is_file() or path.read_text(encoding="utf-8", errors="ignore") != content:
                path.write_text(content, encoding="utf-8")
        return fallback


def svg_pixmap(name: str, size: int = 16) -> QPixmap:
    """Render an inline SVG icon to a crisp QPixmap."""
    key = (name, size)
    if key in _PIXMAP_CACHE:
        return _PIXMAP_CACHE[key]

    svg = SVG_ICONS.get(name, "")
    pm = QPixmap(QSize(size, size))
    pm.fill(Qt.GlobalColor.transparent)
    if svg:
        renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
        painter = QPainter(pm)
        renderer.render(painter)
        painter.end()
    _PIXMAP_CACHE[key] = pm
    return pm


def svg_icon(name: str, size: int = 18) -> QIcon:
    return QIcon(svg_pixmap(name, size))


def build_stylesheet() -> str:
    """Build the Dark Acrylic frosted obsidian QSS stylesheet over native DWM acrylic backdrop."""
    assets_dir = ensure_svg_assets()
    check_url = (assets_dir / "check_neon.svg").as_posix()
    arrow_url = (assets_dir / "arrow_down.svg").as_posix()
    arrow_up_url = (assets_dir / "arrow_up.svg").as_posix()

    return f"""
/* ===== Global Base ===== */
QWidget {{
    color: #E3E9F2;
    font-family: "Segoe UI Variable", "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
    background-color: transparent;
}}

/* ===== Modern Native DWM Dark Acrylic Window Shell ===== */
QMainWindow {{
    background: transparent;
}}

QWidget#RootFrame {{
    background: qlineargradient(
        x1:0, y1:0, x2:0.3, y2:1,
        stop:0 rgba(16, 20, 29, 174),
        stop:0.55 rgba(12, 15, 22, 184),
        stop:1 rgba(9, 12, 18, 194)
    );
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 0px;
}}
QWidget#RootFrame[maximized="true"] {{
    border: none;
    border-radius: 0px;
}}

/* ===== Modern Top Title Bar (Frosted Acrylic) ===== */
QWidget#TitleBar {{
    background-color: rgba(18, 22, 32, 155);
    border-bottom: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 0px;
    min-height: 46px;
    max-height: 46px;
}}
QWidget#TitleBar[maximized="true"] {{
    border-radius: 0px;
}}

QLabel#BrandNameLabel {{
    color: #F2F6FC;
    font-size: 14.5px;
    font-weight: 700;
    letter-spacing: 0.5px;
    background: transparent;
}}

QFrame#OnlinePill {{
    background-color: rgba(8, 11, 17, 175);
    border: 1px solid rgba(255, 255, 255, 0.09);
    border-radius: 13px;
}}

QFrame#SteamPill {{
    background-color: rgba(8, 11, 17, 175);
    border: 1px solid rgba(255, 255, 255, 0.09);
    border-radius: 13px;
}}
QFrame#SteamPill[connected="false"] {{
    background-color: rgba(14, 12, 9, 185);
    border: 1px solid rgba(201, 164, 90, 0.32);
}}
QFrame#SteamPill[connected="false"]:hover {{
    background-color: rgba(28, 32, 42, 200);
    border-color: rgba(255, 255, 255, 0.22);
}}

QLabel#OnlinePillText {{
    color: #C7D0DE;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.4px;
    background: transparent;
    border: none;
}}

QLabel#SteamPillText {{
    color: #7CE0AF;
    font-size: 10.5px;
    font-weight: 700;
    letter-spacing: 0.5px;
    background: transparent;
    border: none;
}}
QLabel#SteamPillText[connected="false"] {{
    color: #D4B062;
}}

QPushButton.WinCtrl {{
    background-color: rgba(12, 15, 22, 155);
    border: 1px solid rgba(255, 255, 255, 0.09);
    border-radius: 8px;
    min-width: 28px;
    max-width: 28px;
    min-height: 28px;
    max-height: 28px;
}}
QPushButton.WinCtrl:hover {{
    background-color: rgba(34, 41, 56, 205);
    border-color: rgba(255, 255, 255, 0.22);
}}
QPushButton#WinCloseBtn:hover {{
    background-color: rgba(192, 48, 68, 225);
    border-color: rgba(230, 82, 102, 240);
}}

/* ===== Connected Flowing Tabs (Servers | Mods | Settings | About) ===== */
QPushButton.MainTab {{
    background: transparent;
    border: none;
    border-radius: 9px;
    color: #8892A4;
    font-size: 15.5px;
    font-weight: 500;
    padding: 0px 20px;
}}
QPushButton.MainTab:hover {{
    color: #D6DFEC;
}}
QPushButton.MainTab[active="true"] {{
    color: #F5F8FD;
    background: transparent;
    border: none;
    font-weight: 600;
}}

QWidget#TabContentFrame {{
    background-color: rgba(10, 13, 20, 172);
    border-left: 1px solid rgba(255, 255, 255, 0.12);
    border-right: 1px solid rgba(255, 255, 255, 0.12);
    border-bottom: 1px solid rgba(255, 255, 255, 0.12);
    border-top: none;
    border-bottom-left-radius: 12px;
    border-bottom-right-radius: 12px;
}}

/* ===== Left Filters Card (Frosted Acrylic) ===== */
QWidget#FilterPanel {{
    background-color: rgba(18, 22, 31, 152);
    border: 1px solid rgba(255, 255, 255, 0.09);
    border-radius: 12px;
}}

QLabel#FiltersHeading {{
    color: #EDF2FA;
    font-size: 14px;
    font-weight: 600;
    letter-spacing: 0.4px;
    padding-bottom: 2px;
}}

QScrollArea#FilterCheckContainer {{
    background-color: rgba(9, 12, 18, 145);
    border: 1px solid rgba(255, 255, 255, 0.07);
    border-radius: 9px;
}}
QScrollArea#FilterCheckContainer > QWidget > QWidget {{
    background-color: transparent;
}}

QLabel.FilterFieldLabel {{
    color: #A2ACB9;
    font-size: 12px;
}}

/* ===== Inputs & Combos (Recessed Acrylic) ===== */
QLineEdit, QSpinBox {{
    background-color: rgba(9, 12, 18, 178);
    color: #EDF2FA;
    border: 1px solid rgba(255, 255, 255, 0.10);
    border-radius: 8px;
    padding: 5px 10px;
    min-height: 20px;
    selection-background-color: rgba(74, 92, 122, 210);
    selection-color: #FFFFFF;
}}
QLineEdit:hover, QSpinBox:hover {{
    border-color: rgba(255, 255, 255, 0.20);
}}
QLineEdit:focus, QSpinBox:focus {{
    border-color: rgba(130, 160, 210, 0.55);
    background-color: rgba(7, 9, 14, 210);
}}

QComboBox {{
    background-color: rgba(9, 12, 18, 178);
    color: #E3E9F2;
    border: 1px solid rgba(255, 255, 255, 0.10);
    border-radius: 8px;
    padding: 4px 26px 4px 10px;
    min-height: 20px;
}}
QComboBox:hover {{
    border-color: rgba(255, 255, 255, 0.20);
}}
QComboBox:focus {{
    border-color: rgba(130, 160, 210, 0.55);
}}
QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 24px;
    border: none;
    background: transparent;
}}
QComboBox::down-arrow {{
    image: url("{arrow_url}");
    width: 11px;
    height: 11px;
}}
QComboBox QAbstractItemView {{
    background-color: rgba(15, 19, 28, 242);
    color: #E3E9F2;
    border: 1px solid rgba(255, 255, 255, 0.14);
    border-radius: 8px;
    padding: 4px;
    selection-background-color: rgba(34, 43, 60, 225);
    selection-color: #FFFFFF;
    outline: none;
}}

/* ===== Modern Rounded Checkboxes (Acrylic) ===== */
QCheckBox {{
    spacing: 8px;
    color: #CBD4E2;
    font-size: 12.5px;
}}
QCheckBox::indicator {{
    width: 17px;
    height: 17px;
    background-color: rgba(10, 13, 19, 185);
    border: 1px solid rgba(255, 255, 255, 0.16);
    border-radius: 5px;
}}
QCheckBox::indicator:hover {{
    border-color: rgba(255, 255, 255, 0.34);
}}
QCheckBox::indicator:checked {{
    background-color: rgba(12, 22, 34, 225);
    border: 1px solid rgba(125, 165, 220, 0.55);
    image: url("{check_url}");
}}

/* ===== Modern Rounded Buttons (Frosted Dark Acrylic) ===== */
QPushButton.FlatOutlineBtn {{
    background-color: rgba(24, 29, 40, 170);
    color: #DCE4F0;
    border: 1px solid rgba(255, 255, 255, 0.11);
    border-radius: 8px;
    padding: 7px 14px;
    font-size: 11.5px;
    font-weight: 600;
    letter-spacing: 0.6px;
}}
QPushButton.FlatOutlineBtn:hover {{
    background-color: rgba(36, 44, 60, 205);
    border-color: rgba(255, 255, 255, 0.24);
    color: #FFFFFF;
}}
QPushButton.FlatOutlineBtn:pressed {{
    background-color: rgba(10, 13, 19, 220);
    border-color: rgba(255, 255, 255, 0.28);
}}
QPushButton.FlatOutlineBtn:disabled {{
    color: #555E6F;
    border-color: rgba(255, 255, 255, 0.05);
    background-color: rgba(16, 19, 26, 120);
}}

QPushButton.CrimsonBtn {{
    background-color: rgba(13, 21, 32, 215);
    color: #F3F7FD;
    border: 1px solid rgba(118, 152, 204, 0.38);
    border-radius: 8px;
    padding: 7px 16px;
    font-size: 11.5px;
    font-weight: 700;
    letter-spacing: 0.6px;
}}
QPushButton.CrimsonBtn:hover {{
    background-color: rgba(26, 38, 56, 230);
    border-color: rgba(148, 184, 236, 0.62);
    color: #FFFFFF;
}}
QPushButton.CrimsonBtn:pressed {{
    background-color: rgba(8, 12, 19, 235);
    border-color: rgba(118, 152, 204, 0.45);
}}
QPushButton.CrimsonBtn:disabled {{
    color: #555E6F;
    border-color: rgba(255, 255, 255, 0.06);
    background-color: rgba(12, 15, 22, 145);
}}

QPushButton.DangerOutlineBtn {{
    background-color: rgba(24, 22, 29, 175);
    color: #DCE4F0;
    border: 1px solid rgba(255, 255, 255, 0.10);
    border-radius: 8px;
    padding: 7px 12px;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.5px;
}}
QPushButton.DangerOutlineBtn:hover {{
    background-color: rgba(38, 16, 22, 215);
    border-color: rgba(204, 88, 108, 0.68);
    color: #FFFFFF;
}}

QPushButton.SubscribedBtn {{
    background-color: rgba(11, 28, 22, 195);
    color: #7CE0AF;
    border: 1px solid rgba(56, 211, 137, 0.42);
    border-radius: 8px;
    padding: 7px 12px;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.5px;
}}
QPushButton.SubscribedBtn:hover {{
    background-color: rgba(34, 16, 22, 210);
    border-color: rgba(204, 88, 108, 0.68);
    color: #F2B5BE;
}}

/* ===== Server & Mods Table Card (Acrylic Glass) ===== */
QTableView {{
    background-color: rgba(14, 17, 25, 142);
    border: 1px solid rgba(255, 255, 255, 0.09);
    border-radius: 12px;
    gridline-color: transparent;
    selection-background-color: rgba(9, 12, 18, 210);
    selection-color: #FFFFFF;
    outline: none;
    padding: 2px;
}}
QTableView::item {{
    border: none;
    padding: 2px 6px;
}}
QTableView::item:hover {{
    background-color: rgba(28, 34, 46, 155);
}}
QTableView::item:selected {{
    background-color: rgba(9, 12, 18, 210);
}}

QHeaderView {{
    background-color: transparent;
}}
QHeaderView::section {{
    background-color: rgba(20, 25, 35, 182);
    color: #9DA8B9;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.7px;
    padding: 8px 8px;
    border: none;
    border-right: 1px solid rgba(255, 255, 255, 0.07);
    border-bottom: 1px solid rgba(255, 255, 255, 0.09);
}}
QHeaderView::section:first {{
    border-top-left-radius: 10px;
}}
QHeaderView::section:last {{
    border-right: none;
    border-top-right-radius: 10px;
}}
QHeaderView::section:hover {{
    color: #F2F6FC;
    background-color: rgba(32, 40, 56, 205);
}}
QHeaderView::down-arrow {{
    image: url("{arrow_url}");
    width: 9px;
    height: 9px;
    subcontrol-origin: padding;
    subcontrol-position: right center;
    padding-right: 3px;
}}
QHeaderView::up-arrow {{
    image: url("{arrow_up_url}");
    width: 9px;
    height: 9px;
    subcontrol-origin: padding;
    subcontrol-position: right center;
    padding-right: 3px;
}}

/* ===== Standalone Settings & About Cards ===== */
QWidget#SettingsPage {{
    background-color: transparent;
}}
QFrame.SettingsCard {{
    background-color: rgba(18, 22, 31, 156);
    border: 1px solid rgba(255, 255, 255, 0.09);
    border-radius: 12px;
}}
QLabel.SettingsCardTitle {{
    color: #F2F6FC;
    font-size: 14.5px;
    font-weight: 600;
    letter-spacing: 0.3px;
    padding-bottom: 4px;
}}
QLabel.SettingsSectionLabel {{
    color: #ACB6C6;
    font-size: 12.5px;
    font-weight: 500;
    padding-top: 4px;
}}
QLabel#VersionFooterLabel {{
    color: #747E90;
    font-size: 11.5px;
}}
QFrame.SettingsDivider {{
    background-color: rgba(255, 255, 255, 0.08);
    max-height: 1px;
    min-height: 1px;
}}

/* ===== Bottom Status Bar (Frosted Acrylic) ===== */
QWidget#BottomBar {{
    background-color: rgba(11, 14, 21, 172);
    border-top: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 0px;
    min-height: 46px;
    max-height: 46px;
}}
QWidget#BottomBar[maximized="true"] {{
    border-radius: 0px;
}}
QLabel#StatusLabel {{
    color: #8E98A9;
    font-size: 12px;
}}
QLabel#UpdateStatusLabel {{
    color: #B0BBCF;
    font-size: 11.5px;
    font-weight: 500;
}}
QLabel#UpdateStatusLabel[state="ok"] {{
    color: #6CC79E;
}}
QLabel#UpdateStatusLabel[state="avail"] {{
    color: #F0C27B;
    font-weight: 600;
}}
QLabel#UpdateStatusLabel[state="error"] {{
    color: #E88292;
}}
QProgressBar#UpdateProgressBar {{
    background-color: rgba(20, 25, 36, 190);
    border: 1px solid rgba(255, 255, 255, 0.10);
    border-radius: 4px;
    min-height: 8px;
    max-height: 8px;
}}
QProgressBar#UpdateProgressBar::chunk {{
    background-color: #D9465F;
    border-radius: 3px;
}}
QProgressBar#UpdateProgressBar[state="ok"]::chunk {{
    background-color: #38D389;
}}

/* ===== Modern Frameless Dialogs (Dark Acrylic Glass) ===== */
QDialog {{
    background: transparent;
}}
QWidget#DialogShell {{
    background: qlineargradient(
        x1:0, y1:0, x2:0.25, y2:1,
        stop:0 rgba(20, 24, 34, 236),
        stop:1 rgba(13, 16, 23, 244)
    );
    border: 1px solid rgba(255, 255, 255, 0.13);
    border-radius: 14px;
}}
QWidget#DialogTitleBar {{
    background-color: rgba(24, 29, 41, 210);
    border-bottom: 1px solid rgba(255, 255, 255, 0.09);
    border-top-left-radius: 13px;
    border-top-right-radius: 13px;
    min-height: 42px;
    max-height: 42px;
}}
QLabel#DialogTitleLabel {{
    color: #F2F6FC;
    font-size: 13.5px;
    font-weight: 600;
    letter-spacing: 0.4px;
}}
QListWidget {{
    background-color: rgba(9, 12, 18, 175);
    border: 1px solid rgba(255, 255, 255, 0.09);
    border-radius: 9px;
    color: #E3E9F2;
    outline: none;
    padding: 4px;
}}
QListWidget::item {{
    padding: 6px 8px;
    border-bottom: 1px solid rgba(255, 255, 255, 0.05);
    border-radius: 5px;
}}
QListWidget::item:selected {{
    background-color: rgba(24, 32, 46, 210);
}}
QTextBrowser {{
    background-color: rgba(9, 12, 18, 175);
    border: 1px solid rgba(255, 255, 255, 0.09);
    border-radius: 9px;
    color: #E3E9F2;
    padding: 10px;
}}

/* ===== Modern Slim Pill Scrollbars ===== */
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 4px 2px 4px 0px;
}}
QScrollBar::handle:vertical {{
    background: rgba(255, 255, 255, 0.16);
    border-radius: 4px;
    min-height: 30px;
}}
QScrollBar::handle:vertical:hover {{
    background: rgba(255, 255, 255, 0.30);
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 8px;
    margin: 0px 4px 2px 4px;
}}
QScrollBar::handle:horizontal {{
    background: rgba(255, 255, 255, 0.16);
    border-radius: 4px;
    min-width: 30px;
}}
QScrollBar::handle:horizontal:hover {{
    background: rgba(255, 255, 255, 0.30);
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0px;
}}

QToolTip {{
    background-color: rgba(12, 16, 24, 240);
    color: #EDF2FA;
    border: 1px solid rgba(255, 255, 255, 0.15);
    border-radius: 6px;
    padding: 5px 9px;
    font-size: 12px;
}}
"""
