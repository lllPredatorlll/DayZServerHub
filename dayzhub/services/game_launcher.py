"""DayZ Standalone command builder and launcher (BattlEye, mods, nickname, UAC)."""

from __future__ import annotations

import ctypes
import os
import shlex
import subprocess
from pathlib import Path
from typing import List, Optional, Tuple

from dayzhub.models import LauncherSettings, ModInfo, ServerInfo
from dayzhub.services.mod_manager import index_mods_by_id_and_name


def resolve_dayz_executable(settings: LauncherSettings) -> Optional[Path]:
    """Return DayZ_BE.exe (default) or DayZ_x64.exe (when skip_battleye is enabled)."""
    if not settings.dayz_path:
        return None
    base = Path(settings.dayz_path)
    if not base.is_dir():
        return None

    if settings.skip_battleye:
        order = ("DayZ_x64.exe", "DayZ_BE.exe")
    else:
        order = ("DayZ_BE.exe", "DayZ_x64.exe")

    for name in order:
        exe = base / name
        if exe.is_file():
            return exe
    return None


def build_launch_args(
    settings: LauncherSettings,
    server: Optional[ServerInfo] = None,
    installed_mods: Optional[List[ModInfo]] = None,
) -> List[str]:
    """Build DayZ Standalone launch arguments from settings and optional target server."""
    args: List[str] = []

    if settings.no_splash:
        args.append("-nosplash")
    if settings.no_benchmark:
        args.append("-noBenchmark")
    if settings.no_pause:
        args.append("-noPause")
    if settings.script_debug:
        args.append("-scriptDebug=true")
    if settings.window_mode:
        args.append("-window")

    if settings.ingame_name.strip():
        args.append(f"-name={settings.ingame_name.strip()}")

    if server is not None:
        args.append(f"-connect={server.ip}")
        args.append(f"-port={server.port}")

    # Resolve server mods strictly by Workshop ID when present (falls back to name only when no ID)
    mod_paths: List[str] = []
    if installed_mods and server and (server.mod_ids or server.mods):
        by_id, by_name = index_mods_by_id_and_name(installed_mods)
        mods = server.mods or []
        mod_ids = server.mod_ids or []
        count = max(len(mods), len(mod_ids))
        for i in range(count):
            wid = str(mod_ids[i]).strip() if i < len(mod_ids) and mod_ids[i] else ""
            mname = mods[i].strip() if i < len(mods) and mods[i] else ""
            resolved = None
            if wid.isdigit():
                resolved = by_id.get(wid)
            elif mname:
                resolved = by_name.get(mname.lower())
            if resolved is not None and resolved.path not in mod_paths:
                mod_paths.append(resolved.path)

    if settings.additional_mods.strip():
        for extra in settings.additional_mods.split(";"):
            extra = extra.strip()
            if extra and extra not in mod_paths:
                mod_paths.append(extra)

    if mod_paths:
        args.append("-mod=" + ";".join(mod_paths))

    if settings.additional_parameters.strip():
        try:
            args.extend(shlex.split(settings.additional_parameters.strip(), posix=False))
        except ValueError:
            args.extend(settings.additional_parameters.strip().split())

    return args


def launch_dayz(
    settings: LauncherSettings,
    server: Optional[ServerInfo] = None,
    installed_mods: Optional[List[ModInfo]] = None,
) -> Tuple[bool, str]:
    """Launch DayZ Standalone with the configured arguments.

    Returns (success, formatted_command_or_error).
    """
    exe = resolve_dayz_executable(settings)
    if exe is None:
        return False, "EXECUTABLE_NOT_FOUND"

    args = build_launch_args(settings, server=server, installed_mods=installed_mods)
    cmd_display = subprocess.list2cmdline([str(exe), *args])

    try:
        if settings.run_as_admin and os.name == "nt":
            param_str = subprocess.list2cmdline(args)
            res = ctypes.windll.shell32.ShellExecuteW(
                None, "runas", str(exe), param_str, str(exe.parent), 1
            )
            if int(res) <= 32:
                return False, f"ShellExecuteW error code: {res}"
        else:
            subprocess.Popen([str(exe), *args], cwd=str(exe.parent))
        return True, cmd_display
    except Exception as exc:
        return False, str(exc)


def is_dayz_process_running() -> bool:
    """Fast zero-subprocess check whether DayZ_x64.exe or DayZ_BE.exe is running on Windows."""
    if os.name != "nt":
        return False
    try:
        from ctypes import wintypes

        TH32CS_SNAPPROCESS = 0x00000002

        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [
                ("dwSize", wintypes.DWORD),
                ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
                ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", wintypes.DWORD),
                ("szExeFile", wintypes.WCHAR * 260),
            ]

        kernel32 = ctypes.windll.kernel32
        snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if snap in (-1, 0, ctypes.c_void_p(-1).value):
            return False
        try:
            entry = PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
            targets = {"dayz_x64.exe", "dayz_be.exe"}
            if kernel32.Process32FirstW(snap, ctypes.byref(entry)):
                while True:
                    if entry.szExeFile.lower() in targets:
                        return True
                    if not kernel32.Process32NextW(snap, ctypes.byref(entry)):
                        break
        finally:
            kernel32.CloseHandle(snap)
    except Exception:
        return False
    return False

