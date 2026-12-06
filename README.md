# DayZServerHub

Modern standalone **DayZ Standalone** server browser and native **Steam Workshop** mod launcher for Windows, developed by **MoDiE** (**MoDiE Software**).

**Website:** https://dayzserverhub.modiesoftware.workers.dev/

## Features

- **Native Steamworks SDK (`ISteamUGC`, AppID `221100`)** — install, update, and unsubscribe from Steam Workshop mods directly inside the launcher with real-time download progress, plus seamless Steam session handoff when launching DayZ and automatic reconnection on exit.
- **Smart Server Subscriptions & Overlap-Aware Mod Cleanup** — subscribe to servers to track their mods; when unsubscribing, DayZServerHub checks overlapping mods across all your other subscribed servers and lets you selectively remove only unused mods (with a live **Re-check Overlaps** button).
- **Server Discord Integration & Auto-Discovery** — one-click Discord button per server with custom link editing and automatic discovery from Steam Workshop mod descriptions, `mod.cpp` / `meta.cpp`, and server names.
- **8 UI Languages** — English, Русский, Українська, Deutsch, Français, Español, Polski, 简体中文.
- **Zero-Flicker Native Windows DWM Frameless UI** — smooth 8-direction resizing, connected tab bar animations, embedded Server Management view, and remembered column/window sizes.
- **Automatic Remote Updates** — checks GitHub Releases on startup with an inline progress bar and one-click self-updating `DayZServerHub.exe` verified by SHA-256 checksum.

## For Server Owners — Automatic Discord Link

To make your server's Discord invite link appear automatically in **DayZServerHub** (even before players download your mods), add this line to the **Steam Workshop description** of any mod used on your server (or to `mod.cpp` / `meta.cpp`):

```text
[DayZServerHub] https://discord.gg/your_invite
```

Also supported:
- `DayZServerHub: https://discord.gg/your_invite`
- `dayzserverhub_discord = "https://discord.gg/your_invite";`
- `action = "https://discord.gg/your_invite";` inside your server modpack's `mod.cpp` (`ServerPack` / `ModPack`)
- `discord.gg/...` in the server name

## Download

Download **`DayZServerHub_Setup_<version>.exe`** (Windows Installer — recommended) or the standalone **`DayZServerHub.exe`** from the [Releases](https://github.com/lllPredatorlll/DayZServerHub/releases/latest) page.

## Build From Source

```powershell
python -m venv .venv
.venv\Scripts\pip install PySide6 requests pyinstaller
.venv\Scripts\python.exe build_exe.py
.venv\Scripts\python.exe build_installer.py
```

Outputs:
- Standalone executable: `dist\DayZServerHub.exe`
- Windows installer (Inno Setup 6): `dist\DayZServerHub_Setup_<version>.exe`

## License

Copyright © 2026 **MoDiE Software** (**MoDiE**). All rights reserved.  
Copying, modifying, redistributing, or commercial use is strictly prohibited without prior written permission. See [LICENSE](LICENSE) for full terms.

