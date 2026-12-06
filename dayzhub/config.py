"""Configuration persistence and Steam/DayZ installation auto-detection."""

from __future__ import annotations

import ctypes
import json
import os
import re
from dataclasses import asdict
from pathlib import Path
from typing import List, Optional

from dayzhub.models import LauncherSettings

CONFIG_DIR = Path.home() / ".dayzhub"
CONFIG_FILE = CONFIG_DIR / "settings.json"


def _read_steam_root_from_registry() -> Optional[Path]:
    if os.name != "nt":
        return None
    try:
        import winreg

        candidates = [
            (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
        ]
        for hive, subkey, value_name in candidates:
            try:
                with winreg.OpenKey(hive, subkey) as key:
                    val, _ = winreg.QueryValueEx(key, value_name)
                    if val and Path(val).exists():
                        return Path(val)
            except OSError:
                continue
    except Exception:
        return None
    return None


def find_steam_libraries() -> List[Path]:
    """Return all detected Steam library root paths (containing steamapps)."""
    libraries: List[Path] = []
    steam_root = _read_steam_root_from_registry()

    default_roots = [
        Path(r"C:\Program Files (x86)\Steam"),
        Path(r"C:\Program Files\Steam"),
        Path(r"D:\Steam"),
        Path(r"D:\SteamLibrary"),
        Path(r"E:\Steam"),
        Path(r"E:\SteamLibrary"),
        Path(r"F:\Steam"),
        Path(r"F:\SteamLibrary"),
    ]
    if steam_root:
        default_roots.insert(0, steam_root)

    seen = set()

    def _add(p: Path) -> None:
        norm = str(p.resolve()) if p.exists() else str(p)
        key = norm.lower()
        if key not in seen and p.exists():
            seen.add(key)
            libraries.append(p)

    for root in default_roots:
        if root.exists():
            _add(root)
            vdf = root / "steamapps" / "libraryfolders.vdf"
            if vdf.is_file():
                try:
                    content = vdf.read_text(encoding="utf-8", errors="ignore")
                    for match in re.finditer(r'"path"\s+"([^"]+)"', content):
                        raw = match.group(1).replace("\\\\", "\\")
                        _add(Path(raw))
                except OSError:
                    pass
    return libraries


def detect_dayz_path() -> str:
    """Attempt to locate DayZ Standalone installation folder."""
    for lib in find_steam_libraries():
        candidate = lib / "steamapps" / "common" / "DayZ"
        if (candidate / "DayZ_x64.exe").is_file() or (candidate / "DayZ_BE.exe").is_file():
            return str(candidate)
    return ""


def detect_workshop_dir(dayz_path: str = "") -> Optional[Path]:
    """Find Steam Workshop content folder for DayZ (AppID 221100)."""
    if dayz_path:
        p = Path(dayz_path)
        # .../steamapps/common/DayZ -> .../steamapps/workshop/content/221100
        if p.parent.name.lower() == "common" and p.parent.parent.name.lower() == "steamapps":
            ws = p.parent.parent / "workshop" / "content" / "221100"
            if ws.is_dir():
                return ws
        # Check !Workshop inside DayZ folder as fallback
        local_ws = p / "!Workshop"
        if local_ws.is_dir():
            return local_ws

    for lib in find_steam_libraries():
        ws = lib / "steamapps" / "workshop" / "content" / "221100"
        if ws.is_dir():
            return ws
    return None


def detect_local_dayz_version(dayz_path: str) -> str:
    """Read DayZ_x64.exe file version on Windows (e.g. '1.26.158964')."""
    if os.name != "nt" or not dayz_path:
        return ""
    exe = Path(dayz_path) / "DayZ_x64.exe"
    if not exe.is_file():
        return ""
    try:
        version_dll = ctypes.windll.version
        size = version_dll.GetFileVersionInfoSizeW(str(exe), None)
        if not size:
            return ""
        buf = ctypes.create_string_buffer(size)
        if not version_dll.GetFileVersionInfoW(str(exe), 0, size, buf):
            return ""

        class VS_FIXEDFILEINFO(ctypes.Structure):
            _fields_ = [
                ("dwSignature", ctypes.c_uint32),
                ("dwStrucVersion", ctypes.c_uint32),
                ("dwFileVersionMS", ctypes.c_uint32),
                ("dwFileVersionLS", ctypes.c_uint32),
                ("dwProductVersionMS", ctypes.c_uint32),
                ("dwProductVersionLS", ctypes.c_uint32),
                ("dwFileFlagsMask", ctypes.c_uint32),
                ("dwFileFlags", ctypes.c_uint32),
                ("dwFileOS", ctypes.c_uint32),
                ("dwFileType", ctypes.c_uint32),
                ("dwFileSubtype", ctypes.c_uint32),
                ("dwFileDateMS", ctypes.c_uint32),
                ("dwFileDateLS", ctypes.c_uint32),
            ]

        ptr = ctypes.c_void_p()
        length = ctypes.c_uint()
        if not version_dll.VerQueryValueW(buf, "\\", ctypes.byref(ptr), ctypes.byref(length)):
            return ""
        info = ctypes.cast(ptr, ctypes.POINTER(VS_FIXEDFILEINFO)).contents
        major = (info.dwFileVersionMS >> 16) & 0xFFFF
        minor = info.dwFileVersionMS & 0xFFFF
        build = (info.dwFileVersionLS >> 16) & 0xFFFF
        rev = info.dwFileVersionLS & 0xFFFF
        if rev:
            return f"{major}.{minor}.{rev}"
        return f"{major}.{minor}.{build}"
    except Exception:
        return ""


def load_settings() -> LauncherSettings:
    """Load launcher settings from disk, auto-detecting DayZ path if missing."""
    settings = LauncherSettings()
    if CONFIG_FILE.is_file():
        try:
            raw = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                # Seamlessly migrate legacy subscribed_servers -> downloaded_servers
                legacy_subs = raw.get("subscribed_servers")
                if isinstance(legacy_subs, dict) and legacy_subs:
                    merged = dict(legacy_subs)
                    if isinstance(raw.get("downloaded_servers"), dict):
                        merged.update(raw["downloaded_servers"])
                    raw["downloaded_servers"] = merged
                # Migrate legacy filter key subscribed_only -> downloaded_only
                raw_filters = raw.get("filters")
                if isinstance(raw_filters, dict) and "subscribed_only" in raw_filters:
                    if "downloaded_only" not in raw_filters:
                        raw_filters["downloaded_only"] = bool(raw_filters["subscribed_only"])
                    raw_filters.pop("subscribed_only", None)

                valid_fields = set(asdict(settings).keys())
                filtered = {k: v for k, v in raw.items() if k in valid_fields}
                settings = LauncherSettings(**filtered)
        except Exception:
            settings = LauncherSettings()

    if not settings.dayz_path:
        settings.dayz_path = detect_dayz_path()

    settings.query_threads = max(1, min(64, int(settings.query_threads or 10)))
    return settings


def save_settings(settings: LauncherSettings) -> None:
    """Persist launcher settings to disk."""
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        CONFIG_FILE.write_text(
            json.dumps(asdict(settings), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    except OSError:
        pass
