"""Live DayZ server list fetcher (DZSA public API + Steam global players) & concurrent A2S ping engine."""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Optional, Set, Tuple

import requests
from PySide6.QtCore import QThread, Signal

from dayzhub import DAYZ_APP_ID
from dayzhub.models import ServerInfo
from dayzhub.services.a2s import A2SResult, measure_server_ping, probe_dayz_server, query_a2s_info

DZSA_SERVERS_API = "https://dayzsalauncher.com/api/v2/launcher/servers/dayz"
DZSA_SINGLE_QUERY_API = "https://dayzsalauncher.com/api/v1/query/{ip}/{query_port}"
STEAM_PLAYERS_API = (
    f"https://api.steampowered.com/ISteamUserStats/GetNumberOfCurrentPlayers/v1/?appid={DAYZ_APP_ID}"
)
HTTP_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) DayZHub/0.1.0",
    "Accept": "application/json",
    "Accept-Encoding": "gzip, deflate",
}

_DISCORD_URL_RE = re.compile(
    r"(?:https?://)?(?:(?:www\.)?(?:discord\.gg|discord\.com/invite|discordapp\.com/invite|dsc\.gg)/([A-Za-z0-9_-]{2,64})|(?:^|[\s|\[\(])\.gg/([A-Za-z0-9_-]{2,64}))",
    re.IGNORECASE,
)


def extract_discord_url(text: str) -> str:
    """Extract and normalize a Discord invite URL from a server name or description, if present."""
    if not text:
        return ""
    m = _DISCORD_URL_RE.search(text)
    if not m:
        return ""
    raw = m.group(0).strip().lstrip("|[(").strip()
    if raw.lower().startswith(".gg/"):
        return f"https://discord.gg/{raw[4:]}"
    if raw.lower().startswith(("http://", "https://")):
        return raw
    return f"https://{raw}"


def normalize_discord_url(raw: str) -> str:
    """Validate and normalize a user-entered Discord invite URL or invite code."""
    s = (raw or "").strip()
    if not s:
        return ""
    extracted = extract_discord_url(s)
    if extracted:
        return extracted
    # Allow bare invite code (e.g. 'mydayzserver') or full https:// link
    if re.fullmatch(r"[A-Za-z0-9_-]{2,64}", s):
        return f"https://discord.gg/{s}"
    if s.lower().startswith(("https://", "http://")):
        return s
    return ""


def _normalize_map_name(raw: str) -> str:
    if not raw:
        return "Unknown"
    mapping = {
        "chernarusplus": "ChernarusPlus",
        "enoch": "Livonia",
        "sakhal": "Sakhal",
        "deerisle": "DeerIsle",
        "namalsk": "Namalsk",
        "banov": "Banov",
        "esseker": "Esseker",
        "takistanplus": "TakistanPlus",
        "chiemsee": "Chiemsee",
        "iztek": "Iztek",
        "melkart": "Melkart",
        "pripyat": "Pripyat",
        "valning": "Valning",
        "alteria": "Alteria",
        "deadfall": "Deadfall",
        "hashima": "Hashima",
        "bitterroot": "Bitterroot",
        "pnw": "PNW",
        "rostow": "Rostow",
    }
    low = raw.strip().lower()
    return mapping.get(low, raw.strip())


def _parse_dzsa_server(item: dict) -> Optional[ServerInfo]:
    endpoint = item.get("endpoint") or {}
    ip = str(endpoint.get("ip") or "").strip()
    if not ip:
        return None

    query_port = int(endpoint.get("port") or 27016)
    game_port = int(item.get("gamePort") or 2302)

    raw_mods = item.get("mods") or []
    mods: List[str] = []
    mod_ids: List[str] = []
    for m in raw_mods:
        if isinstance(m, dict):
            m_name = str(m.get("name") or "").strip()
            m_id = str(m.get("steamWorkshopId") or "").strip()
            if m_name:
                mods.append(m_name)
                mod_ids.append(m_id)
        elif isinstance(m, str) and m.strip():
            mods.append(m.strip())
            mod_ids.append("")

    first_person_only = bool(item.get("firstPersonOnly", False))
    shard = str(item.get("shard") or "").lower()
    name = str(item.get("name") or f"{ip}:{game_port}").strip()
    raw_discord = str(item.get("discord") or "").strip()
    discord_url = normalize_discord_url(raw_discord) if raw_discord else extract_discord_url(name)

    return ServerInfo(
        id=f"{ip}:{game_port}",
        name=name,
        ip=ip,
        port=game_port,
        query_port=query_port,
        players=int(item.get("players") or 0),
        max_players=int(item.get("maxPlayers") or 0),
        map_name=_normalize_map_name(str(item.get("map") or "")),
        version=str(item.get("version") or ""),
        time=str(item.get("time") or ""),
        ping=None,
        online=True,
        password=bool(item.get("password", False)),
        third_person=not first_person_only,
        first_person=True,
        modded=bool(mods),
        official=(shard == "official"),
        mods=mods,
        mod_ids=mod_ids,
        discord_url=discord_url,
    )


def fetch_global_dayz_players(timeout: float = 6.0) -> Optional[int]:
    """Fetch total live DayZ players online from Steam public Web API."""
    try:
        resp = requests.get(STEAM_PLAYERS_API, headers=HTTP_HEADERS, timeout=timeout)
        if resp.ok:
            data = resp.json()
            count = data.get("response", {}).get("player_count")
            if isinstance(count, int) and count >= 0:
                return count
    except Exception:
        pass
    return None


def fetch_dzsa_servers(timeout: float = 20.0) -> List[ServerInfo]:
    """Fetch the full live DayZ server directory from DZSA public API."""
    resp = requests.get(DZSA_SERVERS_API, headers=HTTP_HEADERS, timeout=timeout)
    resp.raise_for_status()
    payload = resp.json()

    servers: List[ServerInfo] = []
    seen: Set[str] = set()
    for item in payload.get("result") or []:
        srv = _parse_dzsa_server(item)
        if srv is not None and srv.address not in seen:
            seen.add(srv.address)
            servers.append(srv)

    servers.sort(key=lambda s: s.players, reverse=True)
    return servers


class ServerFetchWorker(QThread):
    """Background worker that fetches live DayZ servers, global player count, and custom servers."""

    servers_loaded = Signal(list)         # List[ServerInfo]
    players_online_loaded = Signal(int)
    error_occurred = Signal(str)

    def __init__(self, custom_servers: Optional[List[dict]] = None, parent=None) -> None:
        super().__init__(parent)
        self._custom_servers = custom_servers or []

    def run(self) -> None:
        # 1. Fetch global DayZ online count from Steam Web API
        total_online = fetch_global_dayz_players()
        if total_online is not None:
            self.players_online_loaded.emit(total_online)

        collected: List[ServerInfo] = []
        seen_addresses: Set[str] = set()

        # 2. Probe user-added custom servers via direct A2S first
        for entry in self._custom_servers:
            if self.isInterruptionRequested():
                return
            ip = str(entry.get("ip") or "").strip()
            port = int(entry.get("port") or 2302)
            qport = int(entry.get("query_port") or 27016)
            if not ip:
                continue
            res, detected_qp = probe_dayz_server(ip, port, qport, timeout=1.5)
            if res:
                srv = ServerInfo(
                    id=f"custom-{ip}:{port}",
                    name=res.name or f"{ip}:{port}",
                    ip=ip,
                    port=res.game_port or port,
                    query_port=detected_qp,
                    players=res.players,
                    max_players=res.max_players,
                    map_name=_normalize_map_name(res.map_name),
                    version=res.version,
                    time=res.time_str,
                    ping=res.ping_ms,
                    online=True,
                    password=res.password,
                    third_person=res.third_person,
                    first_person=True,
                    modded=bool(res.mods),
                    mods=[m[0] for m in res.mods],
                    mod_ids=[m[1] for m in res.mods],
                    discord_url=extract_discord_url(res.name or ""),
                    is_custom=True,
                )
            else:
                srv = ServerInfo(
                    id=f"custom-{ip}:{port}",
                    name=str(entry.get("name") or f"{ip}:{port}"),
                    ip=ip,
                    port=port,
                    query_port=qport,
                    online=False,
                    ping=-1,
                    is_custom=True,
                )
            seen_addresses.add(srv.address)
            collected.append(srv)

        # 3. Fetch full live DayZ server list
        try:
            if self.isInterruptionRequested():
                return
            live_servers = fetch_dzsa_servers(timeout=20.0)
            for srv in live_servers:
                if srv.address not in seen_addresses:
                    seen_addresses.add(srv.address)
                    collected.append(srv)
            self.servers_loaded.emit(collected)
        except Exception as exc:
            if collected:
                self.servers_loaded.emit(collected)
            self.error_occurred.emit(str(exc))


class ServerPingWorker(QThread):
    """Concurrent A2S_INFO ping & live-stats refresher using configurable query_threads."""

    ping_updated = Signal(str, int, object)  # server.address, ping_ms, Optional[A2SResult]
    progress_updated = Signal(int, int)      # done, total
    finished_all = Signal()

    def __init__(self, servers: List[ServerInfo], query_threads: int = 10, parent=None) -> None:
        super().__init__(parent)
        self._servers = list(servers)
        self._threads = max(1, min(64, query_threads))

    def run(self) -> None:
        total = len(self._servers)
        if total == 0:
            self.finished_all.emit()
            return

        done = 0

        def _query_one(srv: ServerInfo) -> Tuple[str, int, object]:
            if self.isInterruptionRequested():
                return srv.address, -1, None
            ping_ms, res = measure_server_ping(srv.ip, srv.port, srv.query_port, timeout=1.1)
            return srv.address, ping_ms, res

        with ThreadPoolExecutor(max_workers=self._threads) as pool:
            futures = [pool.submit(_query_one, srv) for srv in self._servers]
            for fut in as_completed(futures):
                if self.isInterruptionRequested():
                    pool.shutdown(wait=False, cancel_futures=True)
                    return
                try:
                    addr, ping_ms, res = fut.result()
                    self.ping_updated.emit(addr, ping_ms, res)
                except Exception:
                    pass
                done += 1
                if done % 3 == 0 or done == total:
                    self.progress_updated.emit(done, total)

        self.finished_all.emit()


class SinglePingWorker(QThread):
    """Refreshes ping + live A2S stats for a single clicked server row."""

    ping_ready = Signal(str, int, object)  # server.address, ping_ms, Optional[A2SResult]

    def __init__(self, server: ServerInfo, parent=None) -> None:
        super().__init__(parent)
        self._server = server

    def run(self) -> None:
        ping_ms, res = measure_server_ping(
            self._server.ip, self._server.port, self._server.query_port, timeout=1.5
        )
        self.ping_ready.emit(self._server.address, ping_ms, res)


def fetch_dzsa_single_server(
    ip: str, query_port: int, timeout: float = 4.5
) -> Optional[A2SResult]:
    """Query DZSA's live single-server endpoint when direct UDP A2S/A2S_RULES is firewalled."""
    if not ip or not query_port:
        return None
    url = DZSA_SINGLE_QUERY_API.format(ip=ip, query_port=int(query_port))
    try:
        resp = requests.get(url, headers=HTTP_HEADERS, timeout=(min(3.5, timeout), timeout))
        if not resp.ok:
            return None
        payload = resp.json()
        item = payload.get("result") if isinstance(payload, dict) else None
        if not isinstance(item, dict) or not item.get("name"):
            return None
        raw_mods = item.get("mods") or []
        mods: List[Tuple[str, str]] = []
        for m in raw_mods:
            if isinstance(m, dict):
                m_name = str(m.get("name") or "").strip()
                m_id = str(m.get("steamWorkshopId") or "").strip()
                if m_name or m_id:
                    mods.append((m_name or f"Workshop Mod {m_id}", m_id))
            elif isinstance(m, str) and m.strip():
                mods.append((m.strip(), ""))
        return A2SResult(
            name=str(item.get("name") or "").strip(),
            map_name=_normalize_map_name(str(item.get("map") or "")),
            players=int(item.get("players") or 0),
            max_players=int(item.get("maxPlayers") or 0),
            password=bool(item.get("password", False)),
            version=str(item.get("version") or ""),
            ping_ms=-1,
            game_port=int(item.get("gamePort") or 0) or None,
            time_str=str(item.get("time") or ""),
            third_person=not bool(item.get("firstPersonOnly", False)),
            first_person=True,
            mods=mods,
            rules_received=True,
        )
    except Exception:
        return None


class SingleServerA2SWorker(QThread):
    """Queries a single server with A2S_INFO + A2S_RULES (with DZSA live-query fallback)."""

    result_ready = Signal(object, int)  # Optional[A2SResult], detected_query_port

    def __init__(
        self,
        ip: str,
        port: int,
        query_port: Optional[int] = None,
        parent=None,
        quick: bool = False,
    ) -> None:
        super().__init__(parent)
        self._ip = ip
        self._port = port
        self._query_port = query_port
        self._quick = quick

    def run(self) -> None:
        timeout = 1.4 if self._quick else 2.0
        res, qp = probe_dayz_server(
            self._ip, self._port, self._query_port, timeout=timeout, quick=self._quick
        )
        # If direct UDP A2S timed out or A2S_RULES was blocked by server DDoS protection,
        # fall back to DZSA's live single-server query endpoint.
        if res is None or not res.rules_received:
            dzsa_res = fetch_dzsa_single_server(self._ip, qp, timeout=4.5)
            if dzsa_res is not None:
                if res is not None:
                    # Keep direct UDP ping and merge fresh DZSA mod list
                    res.mods = dzsa_res.mods
                    res.rules_received = True
                    if not res.name and dzsa_res.name:
                        res.name = dzsa_res.name
                else:
                    res = dzsa_res
        self.result_ready.emit(res, qp)
