"""Pure-Python Steam Source Engine A2S_INFO / A2S_RULES UDP client + Windows ICMP ping fallback.

Supports:
- Real-time UDP latency (ping) measurement via A2S_INFO (with Valve challenge handshake)
- Full A2S_INFO parsing (server name, map, players, max players, password, version, keywords)
- DayZ keyword parsing (in-game time, 1PP/3PP perspective)
- DayZ A2S_RULES mod list extraction
- Native Windows IcmpSendEcho (iphlpapi.dll) fallback when a server's firewall drops UDP A2S packets
"""

from __future__ import annotations

import ctypes
import os
import socket
import struct
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

A2S_HEADER = b"\xff\xff\xff\xff"
A2S_SPLIT_HEADER = b"\xfe\xff\xff\xff"
A2S_INFO_REQUEST = A2S_HEADER + b"TSource Engine Query\x00"
A2S_RULES_REQUEST = A2S_HEADER + b"V"

S2C_CHALLENGE = 0x41
S2A_INFO_SRC = 0x49
S2A_RULES = 0x45


@dataclass
class A2SResult:
    """Parsed live server response from Steam A2S_INFO (+ optional A2S_RULES)."""

    name: str = ""
    map_name: str = ""
    players: int = 0
    max_players: int = 0
    password: bool = False
    version: str = ""
    ping_ms: int = -1
    game_port: Optional[int] = None
    time_str: str = ""
    third_person: bool = True
    first_person: bool = True
    keywords: str = ""
    mods: List[Tuple[str, str]] = field(default_factory=list)  # list of (mod_name, workshop_id)
    rules_received: bool = False


def _read_cstring(data: bytes, offset: int) -> Tuple[str, int]:
    end = data.find(b"\x00", offset)
    if end == -1:
        return data[offset:].decode("utf-8", errors="replace"), len(data)
    return data[offset:end].decode("utf-8", errors="replace"), end + 1


def _parse_dayz_keywords(keywords: str) -> Tuple[str, bool]:
    """Extract DayZ in-game time (HH:MM) and 3PP status from A2S keywords string."""
    time_str = ""
    third_person = True
    if not keywords:
        return time_str, third_person

    for token in keywords.split(","):
        tok = token.strip()
        low = tok.lower()
        if low in ("no3rd", "1pp"):
            third_person = False
        elif len(tok) == 5 and tok[2] == ":" and tok[:2].isdigit() and tok[3:].isdigit():
            time_str = tok
    return time_str, third_person


def _parse_a2s_info(payload: bytes, ping_ms: int) -> Optional[A2SResult]:
    if len(payload) < 6 or payload[:4] != A2S_HEADER or payload[4] != S2A_INFO_SRC:
        return None

    offset = 6  # skip 4-byte header, 1-byte type (0x49), 1-byte protocol
    name, offset = _read_cstring(payload, offset)
    map_name, offset = _read_cstring(payload, offset)
    _folder, offset = _read_cstring(payload, offset)
    _game, offset = _read_cstring(payload, offset)

    if offset + 9 > len(payload):
        return A2SResult(name=name, map_name=map_name, ping_ms=ping_ms)

    _app_id = struct.unpack_from("<H", payload, offset)[0]
    offset += 2
    players = payload[offset]
    max_players = payload[offset + 1]
    visibility = payload[offset + 5]
    offset += 7

    version, offset = _read_cstring(payload, offset)

    game_port: Optional[int] = None
    keywords = ""
    if offset < len(payload):
        edf = payload[offset]
        offset += 1
        if edf & 0x80 and offset + 2 <= len(payload):
            game_port = struct.unpack_from("<H", payload, offset)[0]
            offset += 2
        if edf & 0x10 and offset + 8 <= len(payload):
            offset += 8  # SteamID
        if edf & 0x40 and offset + 2 <= len(payload):
            offset += 2  # SourceTV port
            _, offset = _read_cstring(payload, offset)
        if edf & 0x20 and offset < len(payload):
            keywords, offset = _read_cstring(payload, offset)

    time_str, third_person = _parse_dayz_keywords(keywords)
    return A2SResult(
        name=name,
        map_name=map_name,
        players=players,
        max_players=max_players,
        password=bool(visibility),
        version=version,
        ping_ms=ping_ms,
        game_port=game_port,
        time_str=time_str,
        third_person=third_person,
        first_person=True,
        keywords=keywords,
    )


def _unescape_dayz_rules(raw: bytes) -> bytes:
    """Decode DayZ's custom byte-escaping in A2S_RULES binary payloads."""
    out = bytearray()
    i = 0
    n = len(raw)
    while i < n:
        if raw[i] == 0x01 and i + 1 < n:
            nxt = raw[i + 1]
            if nxt == 0x01:
                out.append(0x01)
            elif nxt == 0x02:
                out.append(0x00)
            elif nxt == 0x03:
                out.append(0xFF)
            else:
                out.append(nxt)
            i += 2
        else:
            out.append(raw[i])
            i += 1
    return bytes(out)


def _parse_dayz_mods_from_rules(rules: Dict[bytes, bytes]) -> List[Tuple[str, str]]:
    """Decode DayZ binary mod list embedded inside A2S_RULES key/value chunks."""
    chunks: List[Tuple[int, bytes]] = []
    for k, v in rules.items():
        if len(k) == 2:
            idx = struct.unpack("<H", k)[0]
            chunks.append((idx, v))
    if not chunks:
        return []
    chunks.sort(key=lambda x: x[0])
    blob = _unescape_dayz_rules(b"".join(v for _, v in chunks))

    mods: List[Tuple[str, str]] = []
    try:
        if len(blob) < 6:
            return []
        offset = 4
        dlc_flags = struct.unpack_from("<H", blob, 2)[0]
        dlc_count = bin(dlc_flags).count("1")
        offset += dlc_count * 4
        if offset >= len(blob):
            return []
        mod_count = blob[offset]
        offset += 1
        for _ in range(mod_count):
            if offset + 5 > len(blob):
                break
            offset += 4
            flags = blob[offset]
            offset += 1
            id_len = flags & 0x0F
            if id_len == 0:
                id_len = 4
            if offset + id_len + 1 > len(blob):
                break
            if id_len == 4:
                wid = str(struct.unpack_from("<I", blob, offset)[0])
            elif id_len == 8:
                wid = str(struct.unpack_from("<Q", blob, offset)[0])
            else:
                wid = str(int.from_bytes(blob[offset : offset + id_len], "little"))
            offset += id_len
            name_len = blob[offset]
            offset += 1
            if offset + name_len > len(blob):
                break
            mod_name = blob[offset : offset + name_len].decode("utf-8", errors="replace").strip()
            offset += name_len
            if mod_name:
                mods.append((mod_name, wid))
    except Exception:
        return mods
    return mods


def query_a2s_info(ip: str, query_port: int, timeout: float = 1.4, fetch_mods: bool = False) -> Optional[A2SResult]:
    """Query a DayZ server via Steam A2S_INFO (and optionally A2S_RULES for mods)."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(timeout)
    try:
        target = (ip, int(query_port))
        t0 = time.perf_counter()
        sock.sendto(A2S_INFO_REQUEST, target)
        data, _ = sock.recvfrom(4096)
        ping_ms = max(1, int((time.perf_counter() - t0) * 1000))

        # Handle Steam A2S challenge response
        if len(data) >= 9 and data[:4] == A2S_HEADER and data[4] == S2C_CHALLENGE:
            challenge = data[5:9]
            t1 = time.perf_counter()
            sock.sendto(A2S_INFO_REQUEST + challenge, target)
            data, _ = sock.recvfrom(4096)
            ping_ms = max(1, int((time.perf_counter() - t1) * 1000))

        result = _parse_a2s_info(data, ping_ms)
        if result is None:
            return None

        if fetch_mods:
            try:
                rules_ok, mods = _query_a2s_rules_mods(sock, target)
                result.rules_received = rules_ok
                result.mods = mods
            except Exception:
                result.rules_received = False
        return result
    except OSError:
        return None
    finally:
        sock.close()


def _recv_a2s_response(sock: socket.socket) -> bytes:
    """Receive a single or Source-Engine multi-packet split UDP response."""
    data, _ = sock.recvfrom(65535)
    if len(data) < 12 or data[:4] != A2S_SPLIT_HEADER:
        return data

    # Source Engine split-packet format:
    # int32 (-2), int32 req_id, byte total, byte number, int16 max_packet_size
    req_id = struct.unpack_from("<I", data, 4)[0]
    compressed = bool(req_id & 0x80000000)
    total = data[8]
    pkt_num = data[9]
    if total <= 0 or total > 64:
        return data

    packets: Dict[int, bytes] = {pkt_num: data[12:]}
    deadline = time.monotonic() + max(1.2, float(sock.gettimeout() or 1.5))
    while len(packets) < total and time.monotonic() < deadline:
        try:
            chunk, _ = sock.recvfrom(65535)
        except OSError:
            break
        if len(chunk) < 12 or chunk[:4] != A2S_SPLIT_HEADER:
            continue
        c_req = struct.unpack_from("<I", chunk, 4)[0]
        if c_req != req_id:
            continue
        packets[chunk[9]] = chunk[12:]

    if len(packets) < total:
        return b""
    joined = b"".join(packets[i] for i in range(total) if i in packets)
    if compressed and len(joined) > 8:
        try:
            import bz2

            joined = bz2.decompress(joined[8:])
        except Exception:
            return b""
    return joined


def _query_a2s_rules_mods(sock: socket.socket, target: Tuple[str, int]) -> Tuple[bool, List[Tuple[str, str]]]:
    sock.sendto(A2S_RULES_REQUEST + b"\xff\xff\xff\xff", target)
    data = _recv_a2s_response(sock)
    if len(data) >= 9 and data[:4] == A2S_HEADER and data[4] == S2C_CHALLENGE:
        challenge = data[5:9]
        sock.sendto(A2S_RULES_REQUEST + challenge, target)
        data = _recv_a2s_response(sock)

    if len(data) < 7 or data[:4] != A2S_HEADER or data[4] != S2A_RULES:
        return False, []

    rule_count = struct.unpack_from("<H", data, 5)[0]
    offset = 7
    rules: Dict[bytes, bytes] = {}
    for _ in range(rule_count):
        k_end = data.find(b"\x00", offset)
        if k_end == -1:
            break
        key = data[offset:k_end]
        offset = k_end + 1
        v_end = data.find(b"\x00", offset)
        if v_end == -1:
            break
        val = data[offset:v_end]
        offset = v_end + 1
        rules[key] = val

    return True, _parse_dayz_mods_from_rules(rules)


class _ICMP_ECHO_REPLY(ctypes.Structure):
    _fields_ = [
        ("Address", ctypes.c_uint32),
        ("Status", ctypes.c_uint32),
        ("RoundTripTime", ctypes.c_uint32),
        ("DataSize", ctypes.c_uint16),
        ("Reserved", ctypes.c_uint16),
        ("Data", ctypes.c_void_p),
        ("Options_Ttl", ctypes.c_ubyte),
        ("Options_Tos", ctypes.c_ubyte),
        ("Options_Flags", ctypes.c_ubyte),
        ("Options_OptionsSize", ctypes.c_ubyte),
        ("Options_OptionsData", ctypes.c_void_p),
    ]


def icmp_ping(host: str, timeout_ms: int = 1100) -> Optional[int]:
    """Measure real network RTT via Windows IcmpSendEcho (requires no admin privileges)."""
    if os.name != "nt":
        return None
    try:
        ip_str = socket.gethostbyname(host)
        addr_int = struct.unpack("<I", socket.inet_aton(ip_str))[0]
    except OSError:
        return None

    try:
        iphlpapi = ctypes.windll.iphlpapi
        iphlpapi.IcmpCreateFile.restype = ctypes.c_void_p
        iphlpapi.IcmpCloseHandle.argtypes = [ctypes.c_void_p]
        iphlpapi.IcmpSendEcho.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_void_p,
            ctypes.c_uint16,
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_uint32,
        ]
        iphlpapi.IcmpSendEcho.restype = ctypes.c_uint32

        handle = iphlpapi.IcmpCreateFile()
        if not handle:
            return None
        try:
            payload = b"dayzhub"
            reply_buf = (ctypes.c_byte * 1024)()
            ret = iphlpapi.IcmpSendEcho(
                handle,
                ctypes.c_uint32(addr_int),
                payload,
                len(payload),
                None,
                reply_buf,
                len(reply_buf),
                ctypes.c_uint32(timeout_ms),
            )
            if ret > 0:
                rep = ctypes.cast(reply_buf, ctypes.POINTER(_ICMP_ECHO_REPLY)).contents
                if rep.Status == 0:
                    return max(1, int(rep.RoundTripTime))
        finally:
            iphlpapi.IcmpCloseHandle(handle)
    except Exception:
        return None
    return None


def measure_server_ping(
    ip: str,
    game_port: int,
    query_port: int,
    timeout: float = 1.1,
) -> Tuple[int, Optional[A2SResult]]:
    """Measure ping via A2S_INFO, alternative Steam query port, and Windows ICMP fallback."""
    # 1. Primary Steam A2S query port
    res = query_a2s_info(ip, query_port, timeout=timeout, fetch_mods=False)
    if res is not None:
        return res.ping_ms, res

    # 2. Fallback common DayZ query port (27016) if different
    alt_ports = []
    for p in (27016, game_port + 1):
        if 1 <= p <= 65535 and p != query_port and p not in alt_ports:
            alt_ports.append(p)
    for qp in alt_ports:
        res2 = query_a2s_info(ip, qp, timeout=0.6, fetch_mods=False)
        if res2 is not None:
            return res2.ping_ms, res2

    # 3. Fallback real ICMP echo ping (for DDoS-filtered hosts dropping A2S UDP)
    rtt = icmp_ping(ip, timeout_ms=int(timeout * 1000))
    if rtt is not None:
        return rtt, None

    return -1, None


def probe_dayz_server(
    ip: str,
    port: int,
    query_port: Optional[int] = None,
    timeout: float = 1.8,
    quick: bool = False,
) -> Tuple[Optional[A2SResult], int]:
    """Try common DayZ Steam query ports if the exact query_port is unknown."""
    ports_to_try: List[int] = []
    if query_port and query_port > 0:
        ports_to_try.append(query_port)
    candidates = (27016, port + 1) if quick else (27016, port + 24714, port + 1, port, 27017, 27015)
    for candidate in candidates:
        if 1 <= candidate <= 65535 and candidate not in ports_to_try:
            ports_to_try.append(candidate)

    for idx, qp in enumerate(ports_to_try):
        t = timeout if idx == 0 else min(timeout, 0.85 if quick else timeout)
        res = query_a2s_info(ip, qp, timeout=t, fetch_mods=True)
        if res is not None:
            return res, qp
    return None, query_port or 27016
