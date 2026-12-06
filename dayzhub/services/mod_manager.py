"""Steam Workshop & local DayZ mod scanner, live update checker (Steam API), and update triggers."""

from __future__ import annotations

import os
import re
import shutil
import stat
import subprocess
import webbrowser
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import requests
from PySide6.QtCore import QThread, Signal

from dayzhub import DAYZ_APP_ID
from dayzhub.config import detect_workshop_dir
from dayzhub.models import ModInfo

STEAM_WORKSHOP_DETAILS_API = (
    "https://api.steampowered.com/ISteamRemoteStorage/GetPublishedFileDetails/v1/"
)


def _parse_meta_cpp(mod_dir: Path) -> Tuple[str, str]:
    """Read name and publishedid from DayZ mod's meta.cpp or mod.cpp."""
    name = ""
    published_id = ""
    for fname in ("meta.cpp", "mod.cpp"):
        f = mod_dir / fname
        if f.is_file():
            try:
                text = f.read_text(encoding="utf-8", errors="ignore")
                if not name:
                    m = re.search(r'name\s*=\s*"([^"]+)"', text)
                    if m:
                        name = m.group(1).strip()
                if not published_id:
                    m2 = re.search(r"publishedid\s*=\s*(\d+)", text)
                    if m2:
                        published_id = m2.group(1).strip()
            except OSError:
                pass
    return name, published_id


def read_steam_workshop_timestamps(ws_dir: Optional[Path]) -> Dict[str, int]:
    """Parse Steam's appworkshop_221100.acf to get exact local timeupdated per Workshop ID."""
    result: Dict[str, int] = {}
    if ws_dir is None:
        return result
    # .../steamapps/workshop/content/221100 -> .../steamapps/workshop/appworkshop_221100.acf
    acf = ws_dir.parent.parent / f"appworkshop_{DAYZ_APP_ID}.acf"
    if not acf.is_file():
        return result
    try:
        text = acf.read_text(encoding="utf-8", errors="ignore")
        # Extract section inside "WorkshopItemsInstalled" { "1559212036" { ... "timeupdated" "1791897978" } }
        installed_idx = text.find('"WorkshopItemsInstalled"')
        if installed_idx == -1:
            return result
        sub = text[installed_idx:]
        end_idx = sub.find('"WorkshopItemDetails"')
        if end_idx != -1:
            sub = sub[:end_idx]

        pattern = re.compile(r'"(\d{6,14})"\s*\{([^}]*)\}', re.DOTALL)
        for match in pattern.finditer(sub):
            wid = match.group(1)
            body = match.group(2)
            tm = re.search(r'"timeupdated"\s*"(\d+)"', body)
            if tm:
                result[wid] = int(tm.group(1))
    except OSError:
        pass
    return result


def _inspect_mod_dir(mod_dir: Path, is_workshop: bool, acf_times: Dict[str, int]) -> ModInfo:
    name, published_id = _parse_meta_cpp(mod_dir)
    wid = published_id or (mod_dir.name if mod_dir.name.isdigit() else "")
    display_name = name or mod_dir.name

    size_bytes = 0
    pbo_count = 0
    try:
        for root, _dirs, files in os.walk(mod_dir):
            for fn in files:
                fpath = Path(root) / fn
                if fn.lower().endswith(".pbo"):
                    pbo_count += 1
                try:
                    size_bytes += fpath.stat().st_size
                except OSError:
                    pass
    except OSError:
        pass

    try:
        mtime = mod_dir.stat().st_mtime
    except OSError:
        mtime = 0.0

    return ModInfo(
        workshop_id=wid,
        name=display_name,
        path=str(mod_dir),
        size_bytes=size_bytes,
        modified_timestamp=mtime,
        steam_time_updated=acf_times.get(wid, 0),
        is_workshop=is_workshop,
        is_valid=(pbo_count > 0),
        pbo_count=pbo_count,
    )


def scan_installed_mods(dayz_path: str = "") -> List[ModInfo]:
    """Scan Steam Workshop (221100) and local DayZ @mod folders."""
    mods: List[ModInfo] = []
    seen_paths = set()

    ws_dir = detect_workshop_dir(dayz_path)
    acf_times = read_steam_workshop_timestamps(ws_dir)

    if ws_dir and ws_dir.is_dir():
        try:
            for child in ws_dir.iterdir():
                if child.is_dir():
                    resolved = str(child.resolve()).lower()
                    if resolved not in seen_paths:
                        seen_paths.add(resolved)
                        mods.append(_inspect_mod_dir(child, is_workshop=True, acf_times=acf_times))
        except OSError:
            pass

    if dayz_path:
        dayz_dir = Path(dayz_path)
        if dayz_dir.is_dir():
            try:
                for child in dayz_dir.iterdir():
                    if child.is_dir() and child.name.startswith("@"):
                        resolved = str(child.resolve()).lower()
                        if resolved not in seen_paths:
                            seen_paths.add(resolved)
                            mods.append(_inspect_mod_dir(child, is_workshop=False, acf_times=acf_times))
            except OSError:
                pass

    mods.sort(key=lambda m: m.name.lower())
    return mods


def index_mods_by_id_and_name(mods: List[ModInfo]) -> Tuple[Dict[str, ModInfo], Dict[str, ModInfo]]:
    by_id: Dict[str, ModInfo] = {}
    by_name: Dict[str, ModInfo] = {}
    for m in mods:
        if m.workshop_id:
            by_id[m.workshop_id] = m
        by_name[m.name.lower()] = m
    return by_id, by_name


def check_workshop_updates(workshop_ids: List[str], timeout: float = 12.0) -> Dict[str, dict]:
    """Query Steam Web API for latest time_updated, file_size, and title for Workshop IDs."""
    clean_ids = [wid.strip() for wid in workshop_ids if wid and wid.strip().isdigit()]
    if not clean_ids:
        return {}

    results: Dict[str, dict] = {}
    batch_size = 50
    for i in range(0, len(clean_ids), batch_size):
        batch = clean_ids[i : i + batch_size]
        payload = {"itemcount": len(batch)}
        for idx, wid in enumerate(batch):
            payload[f"publishedfileids[{idx}]"] = wid
        resp = requests.post(STEAM_WORKSHOP_DETAILS_API, data=payload, timeout=timeout)
        resp.raise_for_status()
        data = resp.json()
        for detail in data.get("response", {}).get("publishedfiledetails") or []:
            wid = str(detail.get("publishedfileid") or "")
            if wid:
                results[wid] = {
                    "title": str(detail.get("title") or ""),
                    "time_updated": int(detail.get("time_updated") or 0),
                    "file_size": int(detail.get("file_size") or 0),
                    "result": int(detail.get("result") or 0),
                }
    return results


class ModUpdateCheckWorker(QThread):
    """Background worker querying Steam Workshop metadata for one or many Workshop IDs."""

    checked = Signal(dict)     # Dict[workshop_id, detail_dict]
    failed = Signal(str)

    def __init__(self, workshop_ids: List[str], parent=None) -> None:
        super().__init__(parent)
        self._ids = list(workshop_ids)

    def run(self) -> None:
        try:
            details = check_workshop_updates(self._ids)
            self.checked.emit(details)
        except Exception as exc:
            self.failed.emit(str(exc))


def trigger_steam_mod_update(workshop_ids: List[str], validate_installed: bool = False) -> int:
    """Trigger Steam client to open/update/install selected Workshop mods.

    Uses Steam protocol URLs (`steam://url/CommunityFilePage/<id>` and `steam://validate/221100`)
    which work natively with the running Steam client without requiring credentials.
    """
    clean = [wid.strip() for wid in workshop_ids if wid and wid.strip().isdigit()]
    if not clean:
        return 0

    for wid in clean:
        _open_steam_uri(f"steam://url/CommunityFilePage/{wid}")

    if validate_installed:
        _open_steam_uri(f"steam://validate/{DAYZ_APP_ID}")

    return len(clean)


def _open_steam_uri(uri: str) -> None:
    if os.name == "nt":
        try:
            os.startfile(uri)  # type: ignore[attr-defined]
            return
        except OSError:
            pass
    webbrowser.open(uri)


def open_workshop_item(workshop_id: str) -> None:
    if not workshop_id:
        return
    webbrowser.open(f"https://steamcommunity.com/sharedfiles/filedetails/?id={workshop_id}")


def open_workshop_subscriptions() -> None:
    webbrowser.open(f"https://steamcommunity.com/app/{DAYZ_APP_ID}/workshop/")


def open_in_explorer(path: str) -> None:
    if not path or not Path(path).exists():
        return
    if os.name == "nt":
        os.startfile(path)  # type: ignore[attr-defined]
    else:
        subprocess.Popen(["xdg-open", path])


def _handle_remove_readonly(func, path: str, _exc_info) -> None:
    try:
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
        func(path)
    except OSError:
        pass


def delete_mod_from_disk(mod_path: str, dayz_path: str = "") -> Tuple[bool, str]:
    """Safely delete a DayZ Workshop or local @mod directory from disk."""
    if not mod_path:
        return False, "Empty path"
    try:
        target = Path(mod_path).resolve()
    except OSError as exc:
        return False, str(exc)

    if not target.exists():
        return True, ""
    if not target.is_dir():
        return False, "Target is not a directory"

    # Safety guard: only allow deleting direct children of Workshop 221100 / !Workshop or @mod in DayZ dir
    allowed = False
    ws_dir = detect_workshop_dir(dayz_path)
    if ws_dir is not None and ws_dir.exists():
        try:
            if target.parent == ws_dir.resolve():
                allowed = True
        except OSError:
            pass

    if not allowed and target.parent.name == str(DAYZ_APP_ID) and target.parent.parent.name.lower() == "content":
        allowed = True

    if not allowed and dayz_path:
        try:
            dz = Path(dayz_path).resolve()
            if target.parent == dz and target.name.startswith("@"):
                allowed = True
            elif target.parent == (dz / "!Workshop"):
                allowed = True
        except OSError:
            pass

    if not allowed:
        return False, "Refused to delete directory outside DayZ mod folders"

    try:
        shutil.rmtree(target, onexc=_handle_remove_readonly)
        if target.exists():
            return False, "Some files could not be removed (folder may be in use)"
        return True, ""
    except TypeError:
        # Fallback for Python < 3.12 signature
        try:
            shutil.rmtree(target, onerror=_handle_remove_readonly)
            return (not target.exists()), ""
        except OSError as exc:
            return False, str(exc)
    except OSError as exc:
        return False, str(exc)

