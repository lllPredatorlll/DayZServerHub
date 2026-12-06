"""Data models for DayZHub launcher."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class ServerInfo:
    """Represents a DayZ Standalone server entry."""

    id: str
    name: str
    ip: str
    port: int
    query_port: int
    players: int = 0
    max_players: int = 0
    map_name: str = ""
    version: str = ""
    time: str = ""
    ping: Optional[int] = None  # None = not queried, -1 = timeout, -2 = refreshing now
    online: bool = True
    password: bool = False
    third_person: bool = True
    first_person: bool = True
    modded: bool = False
    official: bool = False
    country: str = ""
    mods: List[str] = field(default_factory=list)
    mod_ids: List[str] = field(default_factory=list)
    discord_url: str = ""
    is_custom: bool = False

    @property
    def address(self) -> str:
        return f"{self.ip}:{self.port}"

    @property
    def query_address(self) -> str:
        return f"{self.ip}:{self.query_port}"

    @property
    def mods_summary(self) -> str:
        if self.mods:
            return ", ".join(self.mods)
        if self.modded:
            return "Modded server"
        return "Vanilla"

    @property
    def is_full(self) -> bool:
        return self.max_players > 0 and self.players >= self.max_players


@dataclass
class ModInfo:
    """Represents a locally installed DayZ Steam Workshop or local mod."""

    workshop_id: str
    name: str
    path: str
    size_bytes: int = 0
    modified_timestamp: float = 0.0
    steam_time_updated: int = 0  # From appworkshop_221100.acf if available
    is_workshop: bool = True
    is_valid: bool = True
    pbo_count: int = 0

    @property
    def effective_updated_ts(self) -> int:
        if self.steam_time_updated > 0:
            return self.steam_time_updated
        return int(self.modified_timestamp)

    @property
    def size_human(self) -> str:
        size = float(self.size_bytes)
        for unit in ("B", "KB", "MB", "GB"):
            if size < 1024.0 or unit == "GB":
                return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
            size /= 1024.0
        return f"{size:.1f} GB"


@dataclass
class FilterState:
    """Current server browser filter values."""

    search: str = ""
    map_name: str = ""
    version: str = ""
    max_ping: int = 0  # 0 means Any
    favourites_only: bool = False
    downloaded_only: bool = False
    played_on: bool = False
    has_players: bool = False
    hide_password: bool = False
    modded_only: bool = False
    vanilla_only: bool = False
    online_only: bool = False
    first_person: bool = False
    third_person: bool = False
    not_full: bool = False
    same_version: bool = False
    show_hidden: bool = False


@dataclass
class LauncherSettings:
    """Persistent launcher settings, preferences, and remembered window/column geometries."""

    language: str = "en"  # "en", "ru", "uk", "de", "fr", "es", "pl", "zh"
    dayz_path: str = ""
    no_splash: bool = True
    no_benchmark: bool = False
    no_pause: bool = True
    script_debug: bool = False
    window_mode: bool = False
    additional_parameters: str = ""
    additional_mods: str = ""
    ingame_name: str = "Survivor"
    skip_battleye: bool = False
    run_as_admin: bool = False
    discord_presence: bool = True
    query_threads: int = 10
    favourites: List[str] = field(default_factory=list)
    played_on: List[str] = field(default_factory=list)
    hidden: List[str] = field(default_factory=list)
    custom_servers: List[dict] = field(default_factory=list)
    downloaded_servers: Dict[str, dict] = field(default_factory=dict)  # addr -> server/mod snapshot
    server_discords: Dict[str, str] = field(default_factory=dict)      # addr -> custom discord invite URL
    window_geometries: Dict[str, List[int]] = field(default_factory=dict)  # key -> [w, h] or [x, y, w, h]
    window_maximized: bool = False
    server_column_widths: Dict[str, int] = field(default_factory=dict)
    mod_column_widths: Dict[str, int] = field(default_factory=dict)
    filters: Dict[str, object] = field(default_factory=dict)
