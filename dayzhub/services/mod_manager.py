"""Steam Workshop & local DayZ mod scanner, live update checker (Steam API), and update triggers."""

from __future__ import annotations

import os
import re
import shutil
import stat
import subprocess
import webbrowser
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import requests
from PySide6.QtCore import QThread, Signal

from dayzhub import DAYZ_APP_ID
from dayzhub.config import detect_workshop_dir
from dayzhub.models import ModInfo, ServerInfo
from dayzhub.services.steam_workshop import (
    STATE_DOWNLOADING,
    STATE_DOWNLOAD_PENDING,
    STATE_INSTALLED,
    STATE_NEEDS_UPDATE,
)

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
    empty_pbo_count = 0
    try:
        for root, _dirs, files in os.walk(mod_dir):
            for fn in files:
                fpath = Path(root) / fn
                fsize = 0
                try:
                    fsize = fpath.stat().st_size
                    size_bytes += fsize
                except OSError:
                    if fn.lower().endswith(".pbo"):
                        empty_pbo_count += 1
                    continue
                if fn.lower().endswith(".pbo"):
                    pbo_count += 1
                    if fsize <= 0:
                        empty_pbo_count += 1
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
        is_valid=(pbo_count > 0 and empty_pbo_count == 0),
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


def _format_http_error(exc: Exception) -> str:
    """Turn verbose requests/urllib3 exceptions into a concise user-facing error label."""
    if isinstance(exc, requests.exceptions.Timeout):
        return "Timeout"
    if isinstance(exc, requests.exceptions.HTTPError):
        code = getattr(getattr(exc, "response", None), "status_code", None)
        return f"HTTP {code}" if code else "HTTP error"
    if isinstance(exc, requests.exceptions.ConnectionError):
        return "Connection failed"
    txt = str(exc).strip()
    if len(txt) > 80:
        return txt[:77] + "..."
    return txt or "Network error"


def check_workshop_updates(workshop_ids: List[str], timeout: float = 8.0) -> Dict[str, dict]:
    """Query Steam Web API in parallel small batches for latest time_updated, file_size & title."""
    clean_ids = list(dict.fromkeys(wid.strip() for wid in workshop_ids if wid and wid.strip().isdigit()))
    if not clean_ids:
        return {}

    batch_size = 20
    batches = [clean_ids[i : i + batch_size] for i in range(0, len(clean_ids), batch_size)]
    req_timeout = (min(4.5, timeout), timeout)
    headers = {
        "Accept-Encoding": "gzip, deflate",
        "User-Agent": "DayZServerHub/1.0",
    }

    def _fetch_batch(batch: List[str]) -> Dict[str, dict]:
        payload = {"itemcount": len(batch)}
        for idx, wid in enumerate(batch):
            payload[f"publishedfileids[{idx}]"] = wid

        last_exc: Optional[Exception] = None
        for attempt in range(2):
            try:
                resp = requests.post(
                    STEAM_WORKSHOP_DETAILS_API,
                    data=payload,
                    headers=headers,
                    timeout=req_timeout,
                )
                resp.raise_for_status()
                data = resp.json()
                out: Dict[str, dict] = {}
                for detail in data.get("response", {}).get("publishedfiledetails") or []:
                    wid = str(detail.get("publishedfileid") or "")
                    if wid:
                        out[wid] = {
                            "title": str(detail.get("title") or ""),
                            "time_updated": int(detail.get("time_updated") or 0),
                            "file_size": int(detail.get("file_size") or 0),
                            "result": int(detail.get("result") or 0),
                        }
                return out
            except Exception as exc:
                last_exc = exc
                if attempt == 0 and isinstance(exc, (requests.exceptions.Timeout, requests.exceptions.ConnectionError)):
                    continue
                break
        assert last_exc is not None
        raise last_exc

    results: Dict[str, dict] = {}
    first_error: Optional[Exception] = None

    if len(batches) == 1:
        try:
            return _fetch_batch(batches[0])
        except Exception as exc:
            raise RuntimeError(_format_http_error(exc)) from exc

    with ThreadPoolExecutor(max_workers=min(3, len(batches))) as pool:
        futs = [pool.submit(_fetch_batch, b) for b in batches]
        for fut in as_completed(futs):
            try:
                results.update(fut.result())
            except Exception as exc:
                if first_error is None:
                    first_error = exc

    if not results and first_error is not None:
        raise RuntimeError(_format_http_error(first_error)) from first_error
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


@dataclass
class ModReadinessEntry:
    """Pre-launch readiness state of a single mod required by a server."""

    name: str
    workshop_id: str
    status: str  # "ok" | "missing" | "outdated" | "corrupted" | "downloading" | "unknown_id"
    installed_mod: Optional[ModInfo] = None
    remote_time_updated: int = 0
    remote_file_size: int = 0
    steam_state: int = 0
    integrity_note: str = ""


@dataclass
class ServerModsCheckResult:
    """Aggregated pre-launch readiness check result for all mods of a server."""

    entries: List[ModReadinessEntry] = field(default_factory=list)
    api_error: str = ""

    @property
    def missing_entries(self) -> List[ModReadinessEntry]:
        return [e for e in self.entries if e.status == "missing"]

    @property
    def outdated_entries(self) -> List[ModReadinessEntry]:
        return [e for e in self.entries if e.status == "outdated"]

    @property
    def corrupted_entries(self) -> List[ModReadinessEntry]:
        return [e for e in self.entries if e.status == "corrupted"]

    @property
    def downloading_entries(self) -> List[ModReadinessEntry]:
        return [e for e in self.entries if e.status == "downloading"]

    @property
    def unresolved_entries(self) -> List[ModReadinessEntry]:
        return [e for e in self.entries if e.status == "unknown_id"]

    @property
    def ok_entries(self) -> List[ModReadinessEntry]:
        return [e for e in self.entries if e.status == "ok"]

    @property
    def actionable_wids(self) -> List[str]:
        seen = set()
        result: List[str] = []
        for e in self.entries:
            if e.status in ("missing", "outdated", "corrupted", "downloading") and e.workshop_id.isdigit():
                if e.workshop_id not in seen:
                    seen.add(e.workshop_id)
                    result.append(e.workshop_id)
        return result

    @property
    def pending_download_bytes(self) -> int:
        return sum(
            e.remote_file_size
            for e in self.entries
            if e.status in ("missing", "outdated", "corrupted") and e.remote_file_size > 0
        )

    @property
    def is_ready(self) -> bool:
        return (
            not self.missing_entries
            and not self.outdated_entries
            and not self.corrupted_entries
            and not self.downloading_entries
            and not self.unresolved_entries
        )


def diff_server_mod_lists(
    old_mods: List[str],
    old_ids: List[str],
    new_mods: List[str],
    new_ids: List[str],
) -> Tuple[List[Tuple[str, str]], List[Tuple[str, str]]]:
    """Compare cached vs live server mod lists and return (added, removed) as (name, wid) tuples."""

    def _canonical(mods: List[str], ids: List[str]) -> Dict[str, Tuple[str, str]]:
        out: Dict[str, Tuple[str, str]] = {}
        count = max(len(mods), len(ids))
        for i in range(count):
            name = mods[i].strip() if i < len(mods) and mods[i] else ""
            wid = str(ids[i]).strip() if i < len(ids) and ids[i] else ""
            if wid and not wid.isdigit():
                wid = ""
            key = f"id:{wid}" if wid else f"name:{name.lower()}"
            if key == "name:":
                continue
            out[key] = (name or (f"Workshop Mod {wid}" if wid else ""), wid)
        return out

    old_map = _canonical(old_mods or [], old_ids or [])
    new_map = _canonical(new_mods or [], new_ids or [])

    added = [val for k, val in new_map.items() if k not in old_map]
    removed = [val for k, val in old_map.items() if k not in new_map]
    return added, removed


def verify_mod_integrity(mod: ModInfo) -> Tuple[bool, str]:
    """Perform deep disk integrity verification on an installed mod directory."""
    if not mod.path:
        return False, "missing_path"
    mod_dir = Path(mod.path)
    if not mod_dir.is_dir():
        return False, "missing_dir"
    if not mod.is_valid or mod.pbo_count <= 0:
        return False, "no_valid_pbo"

    pbo_checked = 0
    try:
        for root, _dirs, files in os.walk(mod_dir):
            for fn in files:
                if not fn.lower().endswith(".pbo"):
                    continue
                fpath = Path(root) / fn
                try:
                    if fpath.stat().st_size <= 0:
                        return False, "empty_pbo"
                    # Fast header readability check on PBO file
                    with fpath.open("rb") as fh:
                        hdr = fh.read(4)
                    if len(hdr) < 4:
                        return False, "truncated_pbo"
                    pbo_checked += 1
                except OSError:
                    return False, "unreadable_pbo"
    except OSError:
        return False, "scan_error"

    if pbo_checked <= 0:
        return False, "no_valid_pbo"
    return True, ""


def evaluate_server_mods_readiness(
    server: ServerInfo,
    installed_mods: List[ModInfo],
    workshop_details: Optional[Dict[str, dict]] = None,
    steam_states: Optional[Dict[str, int]] = None,
    api_error: str = "",
    deep_check: bool = True,
) -> ServerModsCheckResult:
    """Evaluate whether all mods required by `server` are installed, intact, and up to date."""
    by_id, by_name = index_mods_by_id_and_name(installed_mods)
    details = workshop_details or {}
    states = steam_states or {}

    mods = server.mods or []
    mod_ids = server.mod_ids or []
    count = max(len(mods), len(mod_ids))

    entries: List[ModReadinessEntry] = []
    seen_keys = set()

    for i in range(count):
        raw_name = mods[i].strip() if i < len(mods) and mods[i] else ""
        wid = str(mod_ids[i]).strip() if i < len(mod_ids) and mod_ids[i] else ""
        if wid and not wid.isdigit():
            wid = ""

        # Strict Workshop ID matching: never mask a replaced Workshop ID with an old mod of the same name
        if wid:
            installed_mod = by_id.get(wid)
        else:
            installed_mod = by_name.get(raw_name.lower()) if raw_name else None
            if installed_mod is not None and installed_mod.workshop_id.isdigit():
                wid = installed_mod.workshop_id

        dedup_key = f"id:{wid}" if wid else f"name:{raw_name.lower()}"
        if dedup_key in seen_keys or dedup_key == "name:":
            continue
        seen_keys.add(dedup_key)

        info = details.get(wid) or {}
        remote_ts = int(info.get("time_updated") or 0)
        remote_size = int(info.get("file_size") or 0)
        remote_title = str(info.get("title") or "").strip()

        display_name = (
            raw_name
            or (installed_mod.name if installed_mod else "")
            or remote_title
            or (f"Workshop Mod {wid}" if wid else "Unknown Mod")
        )

        st = int(states.get(wid, 0)) if wid else 0
        is_downloading = bool(st & (STATE_DOWNLOADING | STATE_DOWNLOAD_PENDING))
        integrity_note = ""

        if is_downloading:
            status = "downloading"
        elif installed_mod is None:
            # Do not trust stale Steam STATE_INSTALLED if the folder is actually absent from disk
            status = "missing" if wid.isdigit() else "unknown_id"
        else:
            is_intact = True
            if deep_check:
                if not installed_mod.is_valid:
                    is_intact = False
                    integrity_note = "invalid_pbo"
                elif installed_mod.path and Path(installed_mod.path).exists():
                    is_intact, integrity_note = verify_mod_integrity(installed_mod)
                if (
                    is_intact
                    and remote_size > 100_000
                    and installed_mod.size_bytes > 0
                    and installed_mod.size_bytes < int(remote_size * 0.85)
                ):
                    is_intact = False
                    integrity_note = "size_mismatch"

            if not is_intact:
                status = "corrupted" if wid.isdigit() else "unknown_id"
            else:
                local_ts = installed_mod.effective_updated_ts
                steam_needs_upd = bool(st & STATE_NEEDS_UPDATE)
                web_needs_upd = remote_ts > 0 and local_ts > 0 and remote_ts > local_ts + 300
                status = "outdated" if (steam_needs_upd or web_needs_upd) else "ok"

        entries.append(
            ModReadinessEntry(
                name=display_name,
                workshop_id=wid,
                status=status,
                installed_mod=installed_mod,
                remote_time_updated=remote_ts,
                remote_file_size=remote_size,
                steam_state=st,
                integrity_note=integrity_note,
            )
        )

    return ServerModsCheckResult(entries=entries, api_error=api_error)


