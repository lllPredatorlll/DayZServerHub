"""Downloaded server tracking and cross-server mod overlap / cleanup analysis."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

from dayzhub.models import LauncherSettings, ModInfo, ServerInfo
from dayzhub.services.mod_manager import index_mods_by_id_and_name


@dataclass
class SubscribedModAnalysis:
    """Analysis result for a single mod belonging to a downloaded server or cleanup scan."""

    mod_id: str
    mod_name: str
    installed_mod: Optional[ModInfo] = None
    shared_with_servers: List[str] = field(default_factory=list)

    @property
    def is_shared(self) -> bool:
        return len(self.shared_with_servers) > 0

    @property
    def size_bytes(self) -> int:
        return self.installed_mod.size_bytes if self.installed_mod is not None else 0

    @property
    def size_human(self) -> str:
        return self.installed_mod.size_human if self.installed_mod is not None else ""


@dataclass
class RemoveServerPlan:
    """Complete plan separating unique (safe-to-delete) mods from shared (keep) mods."""

    target_address: str
    target_name: str
    unique_mods: List[SubscribedModAnalysis] = field(default_factory=list)
    shared_mods: List[SubscribedModAnalysis] = field(default_factory=list)
    other_downloaded_count: int = 0

    @property
    def total_reclaim_bytes(self) -> int:
        return sum(m.size_bytes for m in self.unique_mods)

    @property
    def total_mods_count(self) -> int:
        return len(self.unique_mods) + len(self.shared_mods)


def format_size_bytes(num_bytes: int) -> str:
    size = float(max(0, num_bytes))
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024.0 or unit == "GB":
            return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024.0
    return f"{size:.1f} GB"


def build_downloaded_server_record(srv: ServerInfo) -> dict:
    """Create a serializable snapshot of a downloaded server including its mods & Workshop IDs."""
    return {
        "name": srv.name,
        "ip": srv.ip,
        "port": int(srv.port),
        "query_port": int(srv.query_port),
        "map_name": srv.map_name,
        "mods": list(srv.mods),
        "mod_ids": list(srv.mod_ids),
        "discord_url": srv.discord_url,
    }


def mark_server_downloaded(settings: LauncherSettings, srv: ServerInfo) -> bool:
    """Record or refresh a server inside settings.downloaded_servers. Returns True if changed."""
    addr = srv.address
    prev = settings.downloaded_servers.get(addr)
    new_rec = build_downloaded_server_record(srv)
    if prev is not None:
        if not new_rec["mods"] and not new_rec["mod_ids"]:
            new_rec["mods"] = list(prev.get("mods") or [])
            new_rec["mod_ids"] = list(prev.get("mod_ids") or [])
        if not new_rec["discord_url"]:
            new_rec["discord_url"] = str(prev.get("discord_url") or "")
        if not new_rec["map_name"]:
            new_rec["map_name"] = str(prev.get("map_name") or "")
    if prev == new_rec:
        return False
    settings.downloaded_servers[addr] = new_rec
    return True


def sync_downloaded_servers_with_live(
    settings: LauncherSettings, live_servers: List[ServerInfo]
) -> bool:
    """Keep downloaded servers' cached mod lists up to date when fresh server data arrives."""
    if not settings.downloaded_servers or not live_servers:
        return False

    by_addr = {s.address: s for s in live_servers}
    changed = False
    for addr, rec in list(settings.downloaded_servers.items()):
        live = by_addr.get(addr)
        if live is None:
            continue
        new_rec = build_downloaded_server_record(live)
        # Preserve previous mod list if live server momentarily returned empty mods
        if not new_rec["mods"] and not new_rec["mod_ids"]:
            new_rec["mods"] = list(rec.get("mods") or [])
            new_rec["mod_ids"] = list(rec.get("mod_ids") or [])
        if not new_rec["discord_url"]:
            new_rec["discord_url"] = str(rec.get("discord_url") or "")
        if new_rec != rec:
            settings.downloaded_servers[addr] = new_rec
            changed = True
    return changed


def _extract_server_mod_pairs(
    srv: Optional[ServerInfo], rec: Optional[dict]
) -> List[Tuple[str, str]]:
    """Return deduplicated list of (workshop_id, mod_name) for a server."""
    mods: List[str] = []
    mod_ids: List[str] = []
    if srv is not None and (srv.mods or srv.mod_ids):
        mods = list(srv.mods)
        mod_ids = list(srv.mod_ids)
    elif rec is not None:
        mods = [str(x) for x in (rec.get("mods") or [])]
        mod_ids = [str(x) for x in (rec.get("mod_ids") or [])]

    count = max(len(mods), len(mod_ids))
    result: List[Tuple[str, str]] = []
    seen_keys: Set[str] = set()
    for i in range(count):
        name = mods[i].strip() if i < len(mods) else ""
        wid = mod_ids[i].strip() if i < len(mod_ids) else ""
        if not name and wid:
            name = f"Workshop Mod {wid}"
        if not name and not wid:
            continue
        key = f"id:{wid}" if wid else f"name:{name.lower()}"
        if key in seen_keys:
            continue
        seen_keys.add(key)
        result.append((wid, name))
    return result


def analyze_server_removal(
    target_address: str,
    target_server: Optional[ServerInfo],
    downloaded_servers: Dict[str, dict],
    installed_mods: List[ModInfo],
    live_servers_by_addr: Optional[Dict[str, ServerInfo]] = None,
) -> RemoveServerPlan:
    """Compare target server's mods against all other downloaded servers to prevent removing shared mods."""
    live_map = live_servers_by_addr or {}
    target_rec = downloaded_servers.get(target_address)
    effective_target = target_server or live_map.get(target_address)
    target_name = (
        effective_target.name
        if effective_target is not None
        else str((target_rec or {}).get("name") or target_address)
    )

    by_id, by_name = index_mods_by_id_and_name(installed_mods)

    # Index all mods required by OTHER downloaded servers (by Workshop ID and normalized name)
    other_by_id: Dict[str, List[str]] = {}
    other_by_name: Dict[str, List[str]] = {}
    other_count = 0

    for addr, rec in downloaded_servers.items():
        if addr == target_address:
            continue
        other_count += 1
        other_live = live_map.get(addr)
        other_name = (
            other_live.name
            if other_live is not None
            else str(rec.get("name") or addr)
        )
        pairs = _extract_server_mod_pairs(other_live, rec)
        for wid, mname in pairs:
            # Resolve missing wid from installed mods if name matches
            if not wid and mname:
                im = by_name.get(mname.lower())
                if im and im.workshop_id:
                    wid = im.workshop_id
            if wid:
                lst = other_by_id.setdefault(wid, [])
                if other_name not in lst:
                    lst.append(other_name)
            if mname:
                low = mname.lower()
                lst2 = other_by_name.setdefault(low, [])
                if other_name not in lst2:
                    lst2.append(other_name)

    target_pairs = _extract_server_mod_pairs(effective_target, target_rec)
    unique_mods: List[SubscribedModAnalysis] = []
    shared_mods: List[SubscribedModAnalysis] = []

    for wid, mname in target_pairs:
        installed_mod = by_id.get(wid) if wid else None
        if installed_mod is None and mname:
            installed_mod = by_name.get(mname.lower())
            if installed_mod is not None and not wid and installed_mod.workshop_id:
                wid = installed_mod.workshop_id

        shared_servers: List[str] = []
        if wid and wid in other_by_id:
            for sname in other_by_id[wid]:
                if sname not in shared_servers:
                    shared_servers.append(sname)
        if mname and mname.lower() in other_by_name:
            for sname in other_by_name[mname.lower()]:
                if sname not in shared_servers:
                    shared_servers.append(sname)
        if installed_mod is not None and installed_mod.name.lower() in other_by_name:
            for sname in other_by_name[installed_mod.name.lower()]:
                if sname not in shared_servers:
                    shared_servers.append(sname)

        entry = SubscribedModAnalysis(
            mod_id=wid,
            mod_name=mname,
            installed_mod=installed_mod,
            shared_with_servers=shared_servers,
        )
        if entry.is_shared:
            shared_mods.append(entry)
        else:
            unique_mods.append(entry)

    return RemoveServerPlan(
        target_address=target_address,
        target_name=target_name,
        unique_mods=unique_mods,
        shared_mods=shared_mods,
        other_downloaded_count=other_count,
    )


@dataclass
class UnusedModsPlan:
    """Plan separating mods not used by any downloaded server from mods kept for downloaded servers."""

    downloaded_servers_count: int = 0
    unused_mods: List[SubscribedModAnalysis] = field(default_factory=list)
    kept_mods: List[SubscribedModAnalysis] = field(default_factory=list)

    @property
    def total_reclaim_bytes(self) -> int:
        return sum(m.size_bytes for m in self.unused_mods)


def analyze_unused_mods(
    downloaded_servers: Dict[str, dict],
    installed_mods: List[ModInfo],
    steam_subscribed_ids: Optional[List[str]] = None,
    live_servers_by_addr: Optional[Dict[str, ServerInfo]] = None,
) -> UnusedModsPlan:
    """Find all installed or Steam-subscribed mods not required by ANY downloaded server."""
    live_map = live_servers_by_addr or {}
    _by_id, by_name = index_mods_by_id_and_name(installed_mods)

    used_by_id: Dict[str, List[str]] = {}
    used_by_name: Dict[str, List[str]] = {}

    for addr, rec in downloaded_servers.items():
        live = live_map.get(addr)
        srv_name = live.name if live is not None else str(rec.get("name") or addr)
        pairs = _extract_server_mod_pairs(live, rec)
        for wid, mname in pairs:
            if not wid and mname:
                im = by_name.get(mname.lower())
                if im and im.workshop_id:
                    wid = im.workshop_id
            if wid:
                lst = used_by_id.setdefault(wid, [])
                if srv_name not in lst:
                    lst.append(srv_name)
            if mname:
                low = mname.lower()
                lst2 = used_by_name.setdefault(low, [])
                if srv_name not in lst2:
                    lst2.append(srv_name)

    unused_mods: List[SubscribedModAnalysis] = []
    kept_mods: List[SubscribedModAnalysis] = []
    seen_wids: Set[str] = set()

    for mod in installed_mods:
        wid = (mod.workshop_id or "").strip()
        if wid:
            seen_wids.add(wid)

        servers: List[str] = []
        if wid and wid in used_by_id:
            for sname in used_by_id[wid]:
                if sname not in servers:
                    servers.append(sname)
        low_name = (mod.name or "").strip().lower()
        if low_name and low_name in used_by_name:
            for sname in used_by_name[low_name]:
                if sname not in servers:
                    servers.append(sname)

        entry = SubscribedModAnalysis(
            mod_id=wid,
            mod_name=mod.name or (f"Workshop Mod {wid}" if wid else mod.path),
            installed_mod=mod,
            shared_with_servers=servers,
        )
        if entry.is_shared:
            kept_mods.append(entry)
        else:
            unused_mods.append(entry)

    # Also include Steam Workshop subscriptions not currently on disk
    for raw_wid in steam_subscribed_ids or []:
        wid = str(raw_wid).strip()
        if not wid or wid in seen_wids:
            continue
        seen_wids.add(wid)
        if wid in used_by_id:
            kept_mods.append(
                SubscribedModAnalysis(
                    mod_id=wid,
                    mod_name=f"Workshop Mod {wid}",
                    installed_mod=None,
                    shared_with_servers=list(used_by_id[wid]),
                )
            )
        else:
            unused_mods.append(
                SubscribedModAnalysis(
                    mod_id=wid,
                    mod_name=f"Workshop Mod {wid}",
                    installed_mod=None,
                    shared_with_servers=[],
                )
            )

    unused_mods.sort(key=lambda m: (-m.size_bytes, m.mod_name.lower()))
    kept_mods.sort(key=lambda m: m.mod_name.lower())

    return UnusedModsPlan(
        downloaded_servers_count=len(downloaded_servers),
        unused_mods=unused_mods,
        kept_mods=kept_mods,
    )

