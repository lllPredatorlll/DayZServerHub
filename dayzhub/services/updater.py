"""Remote GitHub Releases auto-updater for DayZServerHub with SHA-256 verification and atomic Windows swap."""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple

import requests
from PySide6.QtCore import QThread, Signal

from dayzhub import APP_NAME, APP_VERSION, GITHUB_REPO


@dataclass
class UpdateReleaseInfo:
    version: str
    tag_name: str
    download_url: str
    asset_name: str = "DayZServerHub.exe"
    asset_size: int = 0
    sha256: str = ""
    sha256_url: str = ""
    html_url: str = ""
    notes: str = ""


def parse_version(version_str: str) -> Tuple[int, ...]:
    """Parse a semantic version string such as 'v1.2.3' into a comparable integer tuple."""
    cleaned = (version_str or "").strip().lstrip("vV")
    nums = [int(p) for p in re.findall(r"\d+", cleaned)]
    return tuple(nums) if nums else (0,)


def is_newer_version(remote_ver: str, current_ver: str = APP_VERSION) -> bool:
    """Return True if remote_ver is strictly newer than current_ver."""
    r = parse_version(remote_ver)
    c = parse_version(current_ver)
    max_len = max(len(r), len(c))
    r_pad = r + (0,) * (max_len - len(r))
    c_pad = c + (0,) * (max_len - len(c))
    return r_pad > c_pad


def _http_headers() -> dict:
    return {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{APP_NAME}/{APP_VERSION}",
    }


def _fetch_from_version_json(repo: str, timeout: float = 8.0) -> Optional[UpdateReleaseInfo]:
    """Fallback manifest check from raw version.json on main/master branch if GitHub API is rate-limited."""
    for branch in ("main", "master"):
        url = f"https://raw.githubusercontent.com/{repo}/{branch}/version.json"
        try:
            resp = requests.get(url, headers={"User-Agent": f"{APP_NAME}/{APP_VERSION}"}, timeout=timeout)
            if resp.status_code != 200:
                continue
            data = resp.json()
            ver = str(data.get("version") or data.get("tag") or "").strip().lstrip("vV")
            dl = str(data.get("download_url") or "").strip()
            if not ver or not dl:
                continue
            tag = str(data.get("tag") or f"v{ver}").strip()
            return UpdateReleaseInfo(
                version=ver,
                tag_name=tag,
                download_url=dl,
                asset_name=str(data.get("asset_name") or "DayZServerHub.exe"),
                asset_size=int(data.get("size") or 0),
                sha256=str(data.get("sha256") or "").strip().lower(),
                html_url=str(data.get("html_url") or f"https://github.com/{repo}/releases/tag/{tag}"),
                notes=str(data.get("notes") or ""),
            )
        except Exception:
            continue
    return None


def fetch_latest_release(
    repo: str = GITHUB_REPO, timeout: float = 10.0
) -> Optional[UpdateReleaseInfo]:
    """Query GitHub Releases API for the latest DayZServerHub release (with version.json fallback)."""
    api_url = f"https://api.github.com/repos/{repo}/releases/latest"
    try:
        resp = requests.get(api_url, headers=_http_headers(), timeout=timeout)
    except Exception:
        return _fetch_from_version_json(repo, timeout=timeout)

    if resp.status_code == 404:
        # No published release yet; try version.json fallback just in case
        return _fetch_from_version_json(repo, timeout=timeout)

    if resp.status_code != 200:
        return _fetch_from_version_json(repo, timeout=timeout)

    try:
        data = resp.json()
    except Exception:
        return _fetch_from_version_json(repo, timeout=timeout)

    tag = str(data.get("tag_name") or "").strip()
    ver = tag.lstrip("vV") or str(data.get("name") or "").strip().lstrip("vV")
    html_url = str(data.get("html_url") or f"https://github.com/{repo}/releases")
    notes = str(data.get("body") or "").strip()

    assets = data.get("assets") or []
    exe_asset = None
    sha_asset = None
    for a in assets:
        name = str(a.get("name") or "")
        low = name.lower()
        if low == "dayzserverhub.exe":
            exe_asset = a
        elif low.endswith(".exe") and "setup" not in low and "installer" not in low and exe_asset is None:
            exe_asset = a
        elif low in ("dayzserverhub.exe.sha256", "sha256sums.txt") or low.endswith(".sha256"):
            sha_asset = a

    if exe_asset is None:
        return _fetch_from_version_json(repo, timeout=timeout)

    return UpdateReleaseInfo(
        version=ver,
        tag_name=tag or f"v{ver}",
        download_url=str(exe_asset.get("browser_download_url") or ""),
        asset_name=str(exe_asset.get("name") or "DayZServerHub.exe"),
        asset_size=int(exe_asset.get("size") or 0),
        sha256_url=str(sha_asset.get("browser_download_url") or "") if sha_asset else "",
        html_url=html_url,
        notes=notes,
    )


def _fetch_expected_sha256(release: UpdateReleaseInfo, timeout: float = 8.0) -> str:
    if release.sha256:
        return release.sha256.strip().lower()
    if not release.sha256_url:
        return ""
    try:
        resp = requests.get(
            release.sha256_url,
            headers={"User-Agent": f"{APP_NAME}/{APP_VERSION}"},
            timeout=timeout,
        )
        if resp.status_code != 200:
            return ""
        m = re.search(r"\b([0-9a-fA-F]{64})\b", resp.text)
        return m.group(1).lower() if m else ""
    except Exception:
        return ""


class UpdateCheckWorker(QThread):
    """Background worker checking GitHub Releases for a newer DayZServerHub version."""

    update_available = Signal(object)  # UpdateReleaseInfo
    up_to_date = Signal(str)           # current APP_VERSION
    check_failed = Signal(str)         # error detail

    def __init__(
        self,
        repo: str = GITHUB_REPO,
        current_version: str = APP_VERSION,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._repo = repo
        self._current_version = current_version

    def run(self) -> None:
        try:
            release = fetch_latest_release(self._repo, timeout=10.0)
            if release is None or not release.version or not release.download_url:
                self.up_to_date.emit(self._current_version)
                return
            if is_newer_version(release.version, self._current_version):
                self.update_available.emit(release)
            else:
                self.up_to_date.emit(self._current_version)
        except Exception as exc:
            self.check_failed.emit(str(exc))


class UpdateDownloadWorker(QThread):
    """Background streaming downloader for the latest DayZServerHub.exe release asset."""

    progress = Signal(int, int)      # (downloaded_bytes, total_bytes)
    download_finished = Signal(str)  # staged_exe_path
    download_failed = Signal(str)    # error_message

    def __init__(self, release: UpdateReleaseInfo, parent=None) -> None:
        super().__init__(parent)
        self._release = release
        self._cancelled = False

    def request_cancel(self) -> None:
        self._cancelled = True

    def _choose_staging_path(self) -> Path:
        if getattr(sys, "frozen", False):
            candidate_dir = Path(sys.executable).resolve().parent
            probe = candidate_dir / ".dayzhub_write_test"
            try:
                probe.write_text("ok", encoding="utf-8")
                probe.unlink(missing_ok=True)
                return candidate_dir / f"{Path(sys.executable).name}.new"
            except OSError:
                pass
        tmp_dir = Path(tempfile.gettempdir()) / "DayZServerHub_update"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        return tmp_dir / (self._release.asset_name or "DayZServerHub.exe")

    def run(self) -> None:
        staged = self._choose_staging_path()
        try:
            expected_sha = _fetch_expected_sha256(self._release)
            with requests.get(
                self._release.download_url,
                headers={"User-Agent": f"{APP_NAME}/{APP_VERSION}"},
                stream=True,
                timeout=(10, 60),
            ) as resp:
                resp.raise_for_status()
                total = int(resp.headers.get("Content-Length") or self._release.asset_size or 0)
                downloaded = 0
                hasher = hashlib.sha256()

                with staged.open("wb") as fh:
                    for chunk in resp.iter_content(chunk_size=65536):
                        if self._cancelled:
                            break
                        if not chunk:
                            continue
                        fh.write(chunk)
                        hasher.update(chunk)
                        downloaded += len(chunk)
                        self.progress.emit(downloaded, total)

            if self._cancelled:
                staged.unlink(missing_ok=True)
                self.download_failed.emit("CANCELLED")
                return

            # Basic PE header & size sanity check
            if not staged.is_file() or staged.stat().st_size < 1024 * 1024:
                staged.unlink(missing_ok=True)
                self.download_failed.emit("Downloaded file is incomplete or corrupted.")
                return

            with staged.open("rb") as fh:
                magic = fh.read(2)
            if magic != b"MZ":
                staged.unlink(missing_ok=True)
                self.download_failed.emit("Downloaded file is not a valid Windows executable.")
                return

            if expected_sha:
                actual_sha = hasher.hexdigest().lower()
                if actual_sha != expected_sha:
                    staged.unlink(missing_ok=True)
                    self.download_failed.emit("SHA-256 checksum mismatch for downloaded update.")
                    return

            self.download_finished.emit(str(staged))
        except Exception as exc:
            try:
                staged.unlink(missing_ok=True)
            except OSError:
                pass
            self.download_failed.emit(str(exc))


def apply_windows_update(staged_exe_path: str) -> Tuple[bool, str]:
    """Launch a detached helper batch script that replaces DayZServerHub.exe after exit and restarts it."""
    staged = Path(staged_exe_path).resolve()
    if not staged.is_file():
        return False, "Staged update binary does not exist."

    if os.name != "nt" or not getattr(sys, "frozen", False):
        return False, "NOT_FROZEN"

    target = Path(sys.executable).resolve()
    pid = os.getpid()

    script_path = Path(tempfile.gettempdir()) / f"dayzhub_update_{pid}.cmd"
    # Use PowerShell-free pure cmd.exe with retry loop for zero dependency issues
    script_body = (
        "@echo off\r\n"
        "setlocal\r\n"
        f'set "PID={pid}"\r\n'
        f'set "SRC={staged}"\r\n'
        f'set "DST={target}"\r\n'
        "set /a WAIT=0\r\n"
        ":waitloop\r\n"
        'tasklist /FI "PID eq %PID%" 2>NUL | find /I "%PID%" >NUL\r\n'
        "if not errorlevel 1 (\r\n"
        "    set /a WAIT+=1\r\n"
        "    if %WAIT% LSS 40 (\r\n"
        "        timeout /t 1 /nobreak >NUL\r\n"
        "        goto waitloop\r\n"
        "    )\r\n"
        ")\r\n"
        "timeout /t 1 /nobreak >NUL\r\n"
        "set /a TRIES=0\r\n"
        ":copyloop\r\n"
        'move /Y "%SRC%" "%DST%" >NUL 2>&1\r\n'
        "if errorlevel 1 (\r\n"
        "    set /a TRIES+=1\r\n"
        "    if %TRIES% LSS 20 (\r\n"
        "        timeout /t 1 /nobreak >NUL\r\n"
        "        goto copyloop\r\n"
        "    )\r\n"
        "    exit /b 1\r\n"
        ")\r\n"
        'start "" "%DST%"\r\n'
        'del "%~f0" >NUL 2>&1\r\n'
    )
    script_path.write_text(script_body, encoding="utf-8")

    creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) | getattr(
        subprocess, "DETACHED_PROCESS", 0x00000008
    )
    subprocess.Popen(
        ["cmd.exe", "/c", str(script_path)],
        creationflags=creation_flags,
        close_fds=True,
    )
    return True, str(target)
