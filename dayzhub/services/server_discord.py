"""Automatic server Discord link discovery from server mods (Steam Workshop description & local mod.cpp)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import requests
from PySide6.QtCore import QThread, Signal

from dayzhub.models import ModInfo, ServerInfo
from dayzhub.services.mod_manager import STEAM_WORKSHOP_DETAILS_API, index_mods_by_id_and_name
from dayzhub.services.server_fetcher import extract_discord_url

# Explicit DayZServerHub tag supported in Steam Workshop descriptions and mod.cpp:
#   [DayZServerHub] https://discord.gg/code
#   DayZServerHub: https://discord.gg/code
#   DayZServerHub Discord: discord.gg/code
#   dayzserverhub_discord = "https://discord.gg/code";
_EXPLICIT_TAG_RE = re.compile(
    r"(?:\[\s*dayzserverhub\s*\]|dayzserverhub(?:[_\s-]*discord)?\s*[:=])\s*[\"']?"
    r"((?:https?://)?(?:(?:www\.)?(?:discord\.gg|discord\.com/invite|discordapp\.com/invite|dsc\.gg)/[A-Za-z0-9_-]{2,64}|\.gg/[A-Za-z0-9_-]{2,64}))",
    re.IGNORECASE,
)

# Standard DayZ mod.cpp action = "https://discord.gg/..."
_MOD_CPP_ACTION_RE = re.compile(r'action\s*=\s*"([^"]+)"', re.IGNORECASE)

# Generic words ignored when matching server name tokens to a server-specific modpack
_STOP_WORDS: Set[str] = {
    "dayz", "server", "servers", "vanilla", "modded", "hardcore", "survival",
    "pvp", "pve", "rp", "roleplay", "loot", "traders", "trader", "chernarus",
    "chernarusplus", "livonia", "namalsk", "sakhal", "deerisle", "wipe", "wiped",
    "fresh", "custom", "mods", "mod", "pack", "modpack", "map", "plus", "full",
    "high", "low", "max", "new", "best", "official", "community", "eu", "ru",
    "us", "uk", "de", "fr", "ua", "pl", "na", "au", "1pp", "3pp", "fpp", "tpp",
    "core", "base", "admin", "tools", "framework", "expansion", "building",
    "vehicles", "weapons", "clothing", "gear", "items", "helis", "cars", "guns",
}

_SERVER_PACK_HINTS = (
    "serverpack", "server_pack", "server pack", "modpack", "mod_pack", "mod pack",
    "servermod", "server_mod", "server mod", "repack", "loadingscreen", "loading screen",
    "branding", "serverfiles", "server_files",
)

# In-memory session cache: server_address -> (url, source_label)
_RESOLVED_CACHE: Dict[str, Tuple[str, str]] = {}


def extract_tagged_discord_url(text: str) -> str:
    """Extract an explicitly [DayZServerHub]-tagged Discord link from text, if present."""
    if not text:
        return ""
    m = _EXPLICIT_TAG_RE.search(text)
    if not m:
        return ""
    return extract_discord_url(m.group(1))


def _tokenize_name(name: str) -> Set[str]:
    tokens = re.findall(r"[A-Za-zА-Яа-яЁё0-9]{4,}", (name or "").lower())
    return {t for t in tokens if t not in _STOP_WORDS and not t.isdigit()}


def _is_likely_server_pack(server_name: str, mod_name: str, subscriptions: int = 0) -> bool:
    """Heuristic to distinguish a server's own modpack from public library mods like CF/VPP."""
    if subscriptions >= 50_000:
        return False
    m_low = (mod_name or "").lower()
    if any(hint in m_low for hint in _SERVER_PACK_HINTS):
        return True
    srv_tokens = _tokenize_name(server_name)
    mod_tokens = _tokenize_name(mod_name)
    if srv_tokens and mod_tokens and (srv_tokens & mod_tokens):
        return True
    return False


def resolve_discord_from_local_mods(
    server: ServerInfo, installed_mods: List[ModInfo]
) -> Tuple[str, str]:
    """Scan installed mods' mod.cpp/meta.cpp for [DayZServerHub] tag or server-pack action link."""
    if not installed_mods or (not server.mods and not server.mod_ids):
        return "", ""

    by_id, by_name = index_mods_by_id_and_name(installed_mods)
    matched_mods: List[Tuple[str, ModInfo]] = []
    seen_paths: Set[str] = set()

    count = max(len(server.mods), len(server.mod_ids))
    for i in range(count):
        m_name = server.mods[i] if i < len(server.mods) else ""
        wid = server.mod_ids[i] if i < len(server.mod_ids) else ""
        im = by_id.get(wid) if wid else None
        if im is None and m_name:
            im = by_name.get(m_name.lower())
        if im is not None and im.path not in seen_paths:
            seen_paths.add(im.path)
            matched_mods.append((m_name or im.name, im))

    fallback_url = ""
    fallback_mod = ""

    for disp_name, mod in matched_mods:
        mod_dir = Path(mod.path)
        for fname in ("mod.cpp", "meta.cpp"):
            fpath = mod_dir / fname
            if not fpath.is_file():
                continue
            try:
                text = fpath.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue

            # Priority 1: Explicit [DayZServerHub] tag in any mod of this server
            tagged = extract_tagged_discord_url(text)
            if tagged:
                return tagged, f"mod.cpp ({disp_name})"

            # Priority 2: Standard mod.cpp `action = "https://discord.gg/..."` on likely server pack
            if not fallback_url and _is_likely_server_pack(server.name, disp_name):
                am = _MOD_CPP_ACTION_RE.search(text)
                if am:
                    cand = extract_discord_url(am.group(1))
                    if cand:
                        fallback_url = cand
                        fallback_mod = disp_name

    if fallback_url:
        return fallback_url, f"mod.cpp ({fallback_mod})"
    return "", ""


def resolve_discord_from_workshop_api(
    server: ServerInfo, timeout: float = 10.0
) -> Tuple[str, str]:
    """Query Steam Workshop descriptions for the server's mods (works even before installing mods)."""
    clean_ids: List[str] = []
    seen: Set[str] = set()
    for wid in server.mod_ids:
        w = (wid or "").strip()
        if w.isdigit() and w not in seen:
            seen.add(w)
            clean_ids.append(w)

    if not clean_ids:
        return "", ""

    fallback_url = ""
    fallback_mod = ""

    # Query in batches of 50 via Steam public GetPublishedFileDetails API
    for i in range(0, len(clean_ids), 50):
        batch = clean_ids[i : i + 50]
        payload: Dict[str, object] = {"itemcount": len(batch)}
        for idx, wid in enumerate(batch):
            payload[f"publishedfileids[{idx}]"] = wid

        resp = requests.post(STEAM_WORKSHOP_DETAILS_API, data=payload, timeout=timeout)
        resp.raise_for_status()
        details = resp.json().get("response", {}).get("publishedfiledetails") or []

        for item in details:
            title = str(item.get("title") or "")
            desc = str(item.get("description") or "")
            subs = int(item.get("subscriptions") or 0)
            if not desc:
                continue

            # Priority 1: Explicit [DayZServerHub] tag in Steam Workshop description
            tagged = extract_tagged_discord_url(desc)
            if tagged:
                return tagged, f"Workshop ({title or item.get('publishedfileid', '')})"

            # Priority 2: Discord link in a server-specific modpack's Workshop description
            if not fallback_url and _is_likely_server_pack(server.name, title, subscriptions=subs):
                cand = extract_discord_url(desc)
                if cand:
                    fallback_url = cand
                    fallback_mod = title or str(item.get("publishedfileid") or "")

    if fallback_url:
        return fallback_url, f"Workshop ({fallback_mod})"
    return "", ""


def get_cached_discord(server_address: str) -> Optional[Tuple[str, str]]:
    return _RESOLVED_CACHE.get(server_address)


class ServerDiscordResolveWorker(QThread):
    """Background worker discovering a server's Discord link from its Workshop mods."""

    resolved = Signal(str, str, str)  # server_address, discord_url, source_label

    def __init__(self, server: ServerInfo, parent=None) -> None:
        super().__init__(parent)
        self._server = server

    def run(self) -> None:
        addr = self._server.address
        if addr in _RESOLVED_CACHE:
            url, src = _RESOLVED_CACHE[addr]
            self.resolved.emit(addr, url, src)
            return
        try:
            url, src = resolve_discord_from_workshop_api(self._server)
        except Exception:
            url, src = "", ""
        _RESOLVED_CACHE[addr] = (url, src)
        self.resolved.emit(addr, url, src)
