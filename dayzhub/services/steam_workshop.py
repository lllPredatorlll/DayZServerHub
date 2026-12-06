"""Native Steamworks SDK (steam_api64.dll) client for in-launcher Workshop mod management.

Mirrors how DZSA Launcher integrates with Steam:
- Sets SteamAppId=221100 and initializes SteamAPI_Init() at launcher startup so Steam
  treats DayZHub as an active DayZ Workshop client.
- Uses ISteamUGC flat C API directly to subscribe, download, update, unsubscribe, and
  monitor real-time download progress without opening Steam UI or external URLs.
- Cleanly shuts down SteamAPI before launching DayZ_BE.exe / DayZ_x64.exe and on exit.
"""

from __future__ import annotations

import ctypes
import os
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PySide6.QtCore import QObject, QTimer, Signal

DAYZ_APP_ID = "221100"

# Steamworks EItemState bitflags (isteamugc.h)
STATE_NONE = 0
STATE_SUBSCRIBED = 1
STATE_LEGACY_ITEM = 2
STATE_INSTALLED = 4
STATE_NEEDS_UPDATE = 8
STATE_DOWNLOADING = 16
STATE_DOWNLOAD_PENDING = 32


def format_bytes_short(num: int) -> str:
    val = float(max(0, num))
    for unit in ("B", "KB", "MB", "GB"):
        if val < 1024.0 or unit == "GB":
            return f"{val:.1f} {unit}" if unit != "B" else f"{int(val)} B"
        val /= 1024.0
    return f"{val:.1f} GB"


def find_steam_api_dll(dayz_path: str = "") -> Optional[Path]:
    """Locate official 64-bit steam_api64.dll from DayZ install or app directory."""
    candidates: List[Path] = []
    if dayz_path:
        candidates.append(Path(dayz_path) / "steam_api64.dll")
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        candidates.append(exe_dir / "steam_api64.dll")
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidates.append(Path(meipass) / "steam_api64.dll")
    candidates.append(Path(__file__).resolve().parent.parent.parent / "steam_api64.dll")

    for p in candidates:
        if p.is_file():
            return p
    return None


class SteamWorkshopClient(QObject):
    """In-process Steamworks ISteamUGC wrapper with live download tracking."""

    connection_changed = Signal(bool, str)  # (connected, detail)
    download_progress = Signal(str, int, int, int)  # (workshop_id, state_flags, dl_bytes, total_bytes)
    mod_finished = Signal(str, bool)  # (workshop_id, installed_ok)

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._dll: Optional[ctypes.CDLL] = None
        self._dll_path: Optional[Path] = None
        self._ugc_ptr: int = 0
        self._connected: bool = False
        self._dayz_path: str = ""

        # Track mods actively queued/downloading: wid -> {"started": float, "kicked": bool}
        self._tracked: Dict[str, dict] = {}

        # Pump SteamAPI_RunCallbacks() regularly while connected
        self._cb_timer = QTimer(self)
        self._cb_timer.setInterval(250)
        self._cb_timer.timeout.connect(self._pump_callbacks)

        # Poll download progress while tracked items exist
        self._dl_timer = QTimer(self)
        self._dl_timer.setInterval(400)
        self._dl_timer.timeout.connect(self._poll_downloads)

    @property
    def is_connected(self) -> bool:
        return self._connected and self._ugc_ptr != 0

    def _load_dll(self, dayz_path: str) -> Optional[ctypes.CDLL]:
        dll_path = find_steam_api_dll(dayz_path)
        if dll_path is None:
            return None
        if self._dll is not None and self._dll_path == dll_path:
            return self._dll

        dll = ctypes.CDLL(str(dll_path))
        dll.SteamAPI_Init.restype = ctypes.c_bool
        dll.SteamAPI_Shutdown.restype = None
        dll.SteamAPI_RunCallbacks.restype = None

        # Configure ISteamUGC flat C API signatures
        dll.SteamAPI_ISteamUGC_GetNumSubscribedItems.argtypes = [ctypes.c_void_p]
        dll.SteamAPI_ISteamUGC_GetNumSubscribedItems.restype = ctypes.c_uint32

        dll.SteamAPI_ISteamUGC_GetSubscribedItems.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_uint64),
            ctypes.c_uint32,
        ]
        dll.SteamAPI_ISteamUGC_GetSubscribedItems.restype = ctypes.c_uint32

        dll.SteamAPI_ISteamUGC_GetItemState.argtypes = [ctypes.c_void_p, ctypes.c_uint64]
        dll.SteamAPI_ISteamUGC_GetItemState.restype = ctypes.c_uint32

        dll.SteamAPI_ISteamUGC_GetItemDownloadInfo.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint64,
            ctypes.POINTER(ctypes.c_uint64),
            ctypes.POINTER(ctypes.c_uint64),
        ]
        dll.SteamAPI_ISteamUGC_GetItemDownloadInfo.restype = ctypes.c_bool

        dll.SteamAPI_ISteamUGC_GetItemInstallInfo.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint64,
            ctypes.POINTER(ctypes.c_uint64),
            ctypes.c_char_p,
            ctypes.c_uint32,
            ctypes.POINTER(ctypes.c_uint32),
        ]
        dll.SteamAPI_ISteamUGC_GetItemInstallInfo.restype = ctypes.c_bool

        dll.SteamAPI_ISteamUGC_SubscribeItem.argtypes = [ctypes.c_void_p, ctypes.c_uint64]
        dll.SteamAPI_ISteamUGC_SubscribeItem.restype = ctypes.c_uint64

        dll.SteamAPI_ISteamUGC_UnsubscribeItem.argtypes = [ctypes.c_void_p, ctypes.c_uint64]
        dll.SteamAPI_ISteamUGC_UnsubscribeItem.restype = ctypes.c_uint64

        dll.SteamAPI_ISteamUGC_DownloadItem.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint64,
            ctypes.c_bool,
        ]
        dll.SteamAPI_ISteamUGC_DownloadItem.restype = ctypes.c_bool

        self._dll = dll
        self._dll_path = dll_path
        return dll

    def _acquire_ugc_pointer(self, dll: ctypes.CDLL) -> int:
        """Dynamically locate the exported SteamAPI_SteamUGC_vXXX accessor."""
        for ver in ("v021", "v020", "v019", "v018", "v017", "v016", "v015", "v014"):
            fn = getattr(dll, f"SteamAPI_SteamUGC_{ver}", None)
            if fn is not None:
                fn.restype = ctypes.c_void_p
                ptr = fn()
                if ptr:
                    return int(ptr)
        return 0

    def connect_steam(self, dayz_path: str = "") -> bool:
        """Initialize SteamAPI_Init() with AppID 221100 so Steam recognizes DayZHub as its client."""
        if dayz_path:
            self._dayz_path = dayz_path
        if self.is_connected:
            return True

        try:
            dll = self._load_dll(self._dayz_path)
            if dll is None:
                self._connected = False
                self._ugc_ptr = 0
                self.connection_changed.emit(False, "steam_api64.dll not found")
                return False

            os.environ["SteamAppId"] = DAYZ_APP_ID
            os.environ["SteamGameId"] = DAYZ_APP_ID

            if not dll.SteamAPI_Init():
                self._connected = False
                self._ugc_ptr = 0
                self.connection_changed.emit(False, "Steam client not running")
                return False

            ugc_ptr = self._acquire_ugc_pointer(dll)
            if not ugc_ptr:
                dll.SteamAPI_Shutdown()
                self._connected = False
                self._ugc_ptr = 0
                self.connection_changed.emit(False, "ISteamUGC unavailable")
                return False

            self._ugc_ptr = ugc_ptr
            self._connected = True
            self._cb_timer.start()
            self.connection_changed.emit(True, "Connected")
            return True
        except Exception as exc:
            self._connected = False
            self._ugc_ptr = 0
            self.connection_changed.emit(False, str(exc))
            return False

    def ensure_connected(self, dayz_path: str = "") -> bool:
        if self.is_connected:
            return True
        return self.connect_steam(dayz_path or self._dayz_path)

    def shutdown(self) -> None:
        """Cleanly disconnect from Steamworks (e.g. right before launching DayZ_BE.exe or on exit)."""
        self._cb_timer.stop()
        self._dl_timer.stop()
        self._tracked.clear()
        if self._connected and self._dll is not None:
            try:
                self._dll.SteamAPI_Shutdown()
            except Exception:
                pass
        was_connected = self._connected
        self._connected = False
        self._ugc_ptr = 0
        if was_connected:
            self.connection_changed.emit(False, "Disconnected")

    def _pump_callbacks(self) -> None:
        if self._connected and self._dll is not None:
            try:
                self._dll.SteamAPI_RunCallbacks()
            except Exception:
                pass

    # ===== ISteamUGC Operations =====

    def get_item_state(self, workshop_id: str) -> int:
        if not self.is_connected or not workshop_id.isdigit() or self._dll is None:
            return STATE_NONE
        try:
            return int(self._dll.SteamAPI_ISteamUGC_GetItemState(self._ugc_ptr, int(workshop_id)))
        except Exception:
            return STATE_NONE

    def get_item_download_info(self, workshop_id: str) -> Tuple[int, int]:
        if not self.is_connected or not workshop_id.isdigit() or self._dll is None:
            return 0, 0
        try:
            dl = ctypes.c_uint64(0)
            tot = ctypes.c_uint64(0)
            ok = self._dll.SteamAPI_ISteamUGC_GetItemDownloadInfo(
                self._ugc_ptr, int(workshop_id), ctypes.byref(dl), ctypes.byref(tot)
            )
            if ok:
                return int(dl.value), int(tot.value)
        except Exception:
            pass
        return 0, 0

    def get_item_install_info(self, workshop_id: str) -> Optional[Tuple[int, str, int]]:
        if not self.is_connected or not workshop_id.isdigit() or self._dll is None:
            return None
        try:
            sz = ctypes.c_uint64(0)
            buf = ctypes.create_string_buffer(1024)
            ts = ctypes.c_uint32(0)
            ok = self._dll.SteamAPI_ISteamUGC_GetItemInstallInfo(
                self._ugc_ptr, int(workshop_id), ctypes.byref(sz), buf, 1024, ctypes.byref(ts)
            )
            if ok:
                return int(sz.value), buf.value.decode("utf-8", errors="ignore"), int(ts.value)
        except Exception:
            pass
        return None

    def get_subscribed_ids(self) -> List[str]:
        if not self.is_connected or self._dll is None:
            return []
        try:
            count = int(self._dll.SteamAPI_ISteamUGC_GetNumSubscribedItems(self._ugc_ptr))
            if count <= 0:
                return []
            arr = (ctypes.c_uint64 * count)()
            got = int(self._dll.SteamAPI_ISteamUGC_GetSubscribedItems(self._ugc_ptr, arr, count))
            return [str(arr[i]) for i in range(got)]
        except Exception:
            return []

    def is_tracking(self, workshop_id: str) -> bool:
        return workshop_id in self._tracked

    def subscribe_and_download(self, workshop_ids: List[str], high_priority: bool = True) -> List[str]:
        """Silently subscribe and queue high-priority background download inside Steam."""
        if not self.is_connected or self._dll is None:
            return []

        started: List[str] = []
        now = time.monotonic()
        for raw_id in workshop_ids:
            wid = str(raw_id).strip()
            if not wid.isdigit():
                continue
            fid = int(wid)
            try:
                state = int(self._dll.SteamAPI_ISteamUGC_GetItemState(self._ugc_ptr, fid))
                if not (state & STATE_SUBSCRIBED):
                    self._dll.SteamAPI_ISteamUGC_SubscribeItem(self._ugc_ptr, fid)
                self._dll.SteamAPI_ISteamUGC_DownloadItem(self._ugc_ptr, fid, bool(high_priority))
                self._tracked[wid] = {"started": now, "kicked": False}
                started.append(wid)
                # Emit immediate initial state for responsive UI
                dl, tot = self.get_item_download_info(wid)
                new_state = int(self._dll.SteamAPI_ISteamUGC_GetItemState(self._ugc_ptr, fid))
                self.download_progress.emit(wid, new_state, dl, tot)
            except Exception:
                continue

        if started:
            self._pump_callbacks()
            if not self._dl_timer.isActive():
                self._dl_timer.start()
        return started

    def unsubscribe_items(self, workshop_ids: List[str]) -> int:
        """Silently unsubscribe from Workshop items without opening Steam UI."""
        if not self.is_connected or self._dll is None:
            return 0
        count = 0
        for raw_id in workshop_ids:
            wid = str(raw_id).strip()
            if not wid.isdigit():
                continue
            try:
                self._dll.SteamAPI_ISteamUGC_UnsubscribeItem(self._ugc_ptr, int(wid))
                self._tracked.pop(wid, None)
                count += 1
            except Exception:
                continue
        if count:
            self._pump_callbacks()
        return count

    def _poll_downloads(self) -> None:
        if not self.is_connected or not self._tracked or self._dll is None:
            self._dl_timer.stop()
            return

        now = time.monotonic()
        finished_ids: List[Tuple[str, bool]] = []

        for wid, meta in list(self._tracked.items()):
            fid = int(wid)
            state = self.get_item_state(wid)
            dl, tot = self.get_item_download_info(wid)
            elapsed = now - meta["started"]

            # Give Steam a second kick ~0.8s after subscribing so download starts promptly
            if (
                not meta["kicked"]
                and elapsed >= 0.8
                and not (state & (STATE_DOWNLOADING | STATE_DOWNLOAD_PENDING))
                and (not (state & STATE_INSTALLED) or bool(state & STATE_NEEDS_UPDATE))
            ):
                try:
                    self._dll.SteamAPI_ISteamUGC_DownloadItem(self._ugc_ptr, fid, True)
                except Exception:
                    pass
                meta["kicked"] = True

            self.download_progress.emit(wid, state, dl, tot)

            is_active = bool(state & (STATE_DOWNLOADING | STATE_DOWNLOAD_PENDING))
            is_installed = bool(state & STATE_INSTALLED)
            needs_update = bool(state & STATE_NEEDS_UPDATE)

            # Complete when installed, up-to-date, and no longer actively downloading
            # (wait at least 1.2s so an already-installed mod given an update kick has time to start)
            if is_installed and not is_active and not needs_update and elapsed >= 1.2:
                finished_ids.append((wid, True))
            # Safety timeout for stuck/unavailable private items (15 minutes)
            elif elapsed > 900.0 and not is_active:
                finished_ids.append((wid, is_installed))

        for wid, ok in finished_ids:
            self._tracked.pop(wid, None)
            self.mod_finished.emit(wid, ok)

        if not self._tracked:
            self._dl_timer.stop()
