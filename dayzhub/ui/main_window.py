"""Main modern frameless DayZHub launcher window with 8-direction resizing, remembered geometry & live pings."""

from __future__ import annotations

import time
import webbrowser
from dataclasses import asdict, fields
from typing import List, Optional

from PySide6.QtCore import QEvent, QModelIndex, QObject, QPoint, Qt, QTimer
from PySide6.QtGui import QColor, QMouseEvent, QResizeEvent
from PySide6.QtWidgets import (
    QApplication,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from dayzhub import APP_NAME, APP_VERSION
from dayzhub.config import detect_local_dayz_version, load_settings, save_settings
from dayzhub.i18n import Translator
from dayzhub.models import FilterState, LauncherSettings, ModInfo, ServerInfo
from dayzhub.services.a2s import A2SResult
from dayzhub.services.game_launcher import (
    is_dayz_process_running,
    launch_dayz,
    resolve_dayz_executable,
)
from dayzhub.services.mod_manager import scan_installed_mods
from dayzhub.services.server_fetcher import (
    ServerFetchWorker,
    ServerPingWorker,
    SinglePingWorker,
    SingleServerA2SWorker,
    extract_discord_url,
)
from dayzhub.services.server_subscriptions import (
    mark_server_downloaded,
    sync_downloaded_servers_with_live,
)
from dayzhub.services.steam_workshop import SteamWorkshopClient, format_bytes_short
from dayzhub.services.updater import (
    UpdateCheckWorker,
    UpdateDownloadWorker,
    UpdateReleaseInfo,
    apply_windows_update,
)
from dayzhub.ui.about_view import AboutView
from dayzhub.ui.connected_tabs import ConnectedTabBar
from dayzhub.ui.dialogs import AddServerDialog, ModernMessageDialog, PreLaunchModCheckDialog
from dayzhub.ui.filter_panel import FilterPanel
from dayzhub.ui.mods_view import ModsView
from dayzhub.ui.server_manage_view import ServerManageView
from dayzhub.ui.server_table import (
    COL_PLAYERS,
    ROLE_SERVER,
    ServerFilterProxyModel,
    ServerRowDelegate,
    ServerTableModel,
    ServerTableView,
)
from dayzhub.ui.settings_drawer import SettingsView
from dayzhub.ui.title_bar import TitleBar
from dayzhub.ui.win_frameless import (
    IS_WINDOWS,
    apply_native_frameless_style,
    handle_win_native_event,
)


class MainWindow(QMainWindow):
    """Primary modern frameless DayZServerHub launcher window with zero-flicker native DWM resize."""

    SHADOW_MARGIN = 0 if IS_WINDOWS else 10
    RESIZE_MARGIN = 8

    def __init__(self) -> None:
        super().__init__()
        # On Windows, omit FramelessWindowHint so Qt keeps a non-layered ARGB backing store
        # (required for true hardware-accelerated Windows 11 DWM Dark Acrylic backdrop),
        # while WM_NCCALCSIZE cleanly removes the native title bar.
        if IS_WINDOWS:
            self.setWindowFlags(Qt.WindowType.Window)
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        else:
            self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMinimumSize(940, 620)

        self._native_style_applied = False
        self._settings: LauncherSettings = load_settings()
        self._tr = Translator(self._settings.language)
        self._installed_mods: List[ModInfo] = []
        self._local_version: str = detect_local_dayz_version(self._settings.dayz_path)
        self._active_tab: str = "servers"
        self._override_cursor_active = False

        # Native Steamworks client (AppID 221100) — connects on launcher startup like DZSA
        self._steam = SteamWorkshopClient(self)

        self._fetch_worker: Optional[ServerFetchWorker] = None
        self._ping_worker: Optional[ServerPingWorker] = None
        self._single_ping_workers: List[SinglePingWorker] = []
        self._single_worker: Optional[SingleServerA2SWorker] = None

        # Remote auto-updater state
        self._update_check_worker: Optional[UpdateCheckWorker] = None
        self._update_download_worker: Optional[UpdateDownloadWorker] = None
        self._available_release: Optional[UpdateReleaseInfo] = None
        self._update_state: str = "idle"

        self._update_hide_timer = QTimer(self)
        self._update_hide_timer.setSingleShot(True)
        self._update_hide_timer.setInterval(4500)
        self._update_hide_timer.timeout.connect(self._hide_update_panel)

        # Steam session handoff to DayZ & auto-reconnect when DayZ exits
        self._steam_handed_to_game: bool = False
        self._dayz_launched_at: float = 0.0
        self._game_watch_timer = QTimer(self)
        self._game_watch_timer.setInterval(3000)
        self._game_watch_timer.timeout.connect(self._check_dayz_exited)

        # Brief status notice timer after launching DayZ
        self._launch_status_timer = QTimer(self)
        self._launch_status_timer.setSingleShot(True)
        self._launch_status_timer.setInterval(6000)
        self._launch_status_timer.timeout.connect(self._update_status_counts)

        # Debounce timer for auto-pinging unqueried servers after filtering
        self._filter_ping_timer = QTimer(self)
        self._filter_ping_timer.setSingleShot(True)
        self._filter_ping_timer.setInterval(450)
        self._filter_ping_timer.timeout.connect(self._ping_visible_unqueried)

        # Debounce timer for persisting window & column sizes
        self._save_geom_timer = QTimer(self)
        self._save_geom_timer.setSingleShot(True)
        self._save_geom_timer.setInterval(400)
        self._save_geom_timer.timeout.connect(self._persist_window_state)

        # Debounce timer for rescanning mods after Steamworks finishes downloading
        self._mod_rescan_timer = QTimer(self)
        self._mod_rescan_timer.setSingleShot(True)
        self._mod_rescan_timer.setInterval(900)
        self._mod_rescan_timer.timeout.connect(self._scan_mods)

        self._build_ui()
        self._steam.connection_changed.connect(self._on_steam_connection_changed)
        self._steam.mod_finished.connect(lambda _wid, ok: self._mod_rescan_timer.start() if ok else None)

        self._restore_window_geometry()
        self._restore_saved_filters()
        self._sync_proxy_context()
        self.retranslate()

        if not IS_WINDOWS:
            app = QApplication.instance()
            if app is not None:
                app.installEventFilter(self)

        QTimer.singleShot(80, self._initial_load)

    def _build_ui(self) -> None:
        self.outer_container = QWidget(self)
        self.outer_container.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setCentralWidget(self.outer_container)

        self.outer_layout = QVBoxLayout(self.outer_container)
        self.outer_layout.setContentsMargins(
            self.SHADOW_MARGIN, self.SHADOW_MARGIN, self.SHADOW_MARGIN, self.SHADOW_MARGIN
        )
        self.outer_layout.setSpacing(0)

        self.root_frame = QWidget(self.outer_container)
        self.root_frame.setObjectName("RootFrame")
        self.root_frame.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.outer_layout.addWidget(self.root_frame)

        self._shadow: Optional[QGraphicsDropShadowEffect] = None
        if not IS_WINDOWS:
            self._shadow = QGraphicsDropShadowEffect(self.root_frame)
            self._shadow.setBlurRadius(24)
            self._shadow.setOffset(0, 4)
            self._shadow.setColor(QColor(0, 0, 0, 170))
            self.root_frame.setGraphicsEffect(self._shadow)

        root_layout = QVBoxLayout(self.root_frame)
        root_layout.setContentsMargins(1, 1, 1, 1)
        root_layout.setSpacing(0)

        # 1. Clean Minimal Modern Title Bar (no support/donate/changelog/settings links)
        self.title_bar = TitleBar(self._tr, self)
        self.title_bar.maximize_toggled.connect(self._toggle_maximize)
        self.title_bar.steam_reconnect_requested.connect(self._connect_steam_client)
        root_layout.addWidget(self.title_bar)

        # 2. Connected Flowing Tab Bar + Seamlessly Joined Tab Content Window
        workspace_wrap = QWidget(self.root_frame)
        workspace_layout = QVBoxLayout(workspace_wrap)
        workspace_layout.setContentsMargins(14, 8, 14, 10)
        workspace_layout.setSpacing(0)

        self.tab_bar = ConnectedTabBar(workspace_wrap)
        self.btn_tab_servers = self.tab_bar.add_tab("servers")
        self.btn_tab_mods = self.tab_bar.add_tab("mods")
        self.btn_tab_settings = self.tab_bar.add_tab("settings")
        self.btn_tab_about = self.tab_bar.add_tab("about")
        self.tab_bar.finalize_tabs()
        self.tab_bar.tab_selected.connect(self._switch_tab)
        workspace_layout.addWidget(self.tab_bar)

        self.content_frame = QWidget(workspace_wrap)
        self.content_frame.setObjectName("TabContentFrame")
        self.content_frame.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        content_frame_layout = QVBoxLayout(self.content_frame)
        content_frame_layout.setContentsMargins(0, 0, 0, 0)
        content_frame_layout.setSpacing(0)

        # 3. Main Content Stack (Servers | Mods | Settings | About | Embedded Server Manage)
        self.stack = QStackedWidget(self.content_frame)

        # --- Page 0: Servers ---
        servers_page = QWidget(self.stack)
        servers_layout = QHBoxLayout(servers_page)
        servers_layout.setContentsMargins(12, 8, 12, 12)
        servers_layout.setSpacing(12)

        self.filter_panel = FilterPanel(self._tr, servers_page)
        self.filter_panel.filters_changed.connect(self._on_filters_changed)
        self.filter_panel.refresh_requested.connect(self._refresh_servers)
        servers_layout.addWidget(self.filter_panel, 0)

        self.server_model = ServerTableModel(self._tr, self)
        self.proxy_model = ServerFilterProxyModel(self)
        self.proxy_model.setSourceModel(self.server_model)

        self.server_table = ServerTableView(servers_page)
        self.server_table.setModel(self.proxy_model)
        self.server_table.configure_columns(self._settings.server_column_widths)
        self.server_table.horizontalHeader().sectionResized.connect(self._on_server_column_resized)

        self.row_delegate = ServerRowDelegate(self.server_table)
        self.row_delegate.star_clicked.connect(self._on_star_clicked)
        self.row_delegate.ping_clicked.connect(self._on_ping_clicked)
        self.row_delegate.play_clicked.connect(self._on_play_clicked)
        self.row_delegate.manage_clicked.connect(self._on_manage_clicked)
        self.server_table.setItemDelegate(self.row_delegate)

        self.server_table.sortByColumn(COL_PLAYERS, Qt.SortOrder.DescendingOrder)

        servers_layout.addWidget(self.server_table, 1)
        self.stack.addWidget(servers_page)

        # --- Page 1: Mods ---
        self.mods_view = ModsView(
            self._tr,
            settings=self._settings,
            steam_client=self._steam,
            live_servers_provider=self.server_model.all_servers,
            rescan_mods_provider=self._scan_mods_and_return,
            parent=self.stack,
        )
        self.mods_view.apply_column_widths(self._settings.mod_column_widths)
        self.mods_view.refresh_requested.connect(self._scan_mods)
        self.mods_view.column_widths_changed.connect(self._on_mod_columns_resized)
        self.mods_view.steam_required_error.connect(self._show_steam_required_msg)
        self.stack.addWidget(self.mods_view)

        # --- Page 2: Settings (standalone tab) ---
        self.settings_view = SettingsView(self._settings, self._tr, self.stack)
        self.settings_view.settings_changed.connect(self._on_settings_changed)
        self.settings_view.language_changed.connect(self._on_language_changed)
        self.settings_view.verify_mods_requested.connect(self._verify_all_mods)
        self.settings_view.unsubscribe_mods_requested.connect(self._unsubscribe_all_mods)
        self.stack.addWidget(self.settings_view)

        # --- Page 3: About (standalone tab) ---
        self.about_view = AboutView(self._tr, self.stack)
        self.about_view.check_updates_requested.connect(self._start_update_check)
        self.stack.addWidget(self.about_view)

        # --- Page 4: Embedded Server Management (inside main window, not modal) ---
        self.server_manage_view = ServerManageView(
            self._tr,
            settings=self._settings,
            steam_client=self._steam,
            live_servers_provider=self.server_model.all_servers,
            rescan_mods_provider=self._scan_mods_and_return,
            parent=self.stack,
        )
        self.server_manage_view.back_requested.connect(lambda: self._switch_tab("servers", animate=False))
        self.server_manage_view.play_requested.connect(self._launch_server)
        self.server_manage_view.server_updated.connect(self.server_model.upsert_server)
        self.server_manage_view.mods_changed.connect(self._mod_rescan_timer.start)
        self.server_manage_view.downloaded_changed.connect(self._sync_proxy_context)
        self.stack.addWidget(self.server_manage_view)

        content_frame_layout.addWidget(self.stack, 1)
        workspace_layout.addWidget(self.content_frame, 1)
        root_layout.addWidget(workspace_wrap, 1)

        # 4. Bottom Status / Action Bar (with inline startup auto-updater progress & status)
        self.bottom_bar = QWidget(self.root_frame)
        self.bottom_bar.setObjectName("BottomBar")
        self.bottom_bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        bottom_layout = QHBoxLayout(self.bottom_bar)
        bottom_layout.setContentsMargins(16, 0, 14, 0)
        bottom_layout.setSpacing(10)

        self.lbl_status = QLabel(self.bottom_bar)
        self.lbl_status.setObjectName("StatusLabel")
        bottom_layout.addWidget(self.lbl_status, 1)

        self.update_panel = QWidget(self.bottom_bar)
        self.update_panel.setStyleSheet("background: transparent;")
        upd_lay = QHBoxLayout(self.update_panel)
        upd_lay.setContentsMargins(0, 0, 4, 0)
        upd_lay.setSpacing(8)

        self.update_progress = QProgressBar(self.update_panel)
        self.update_progress.setObjectName("UpdateProgressBar")
        self.update_progress.setTextVisible(False)
        self.update_progress.setFixedSize(130, 8)
        self.update_progress.setRange(0, 100)
        self.update_progress.setValue(0)
        upd_lay.addWidget(self.update_progress, 0, Qt.AlignmentFlag.AlignVCenter)

        self.lbl_update = QLabel("", self.update_panel)
        self.lbl_update.setObjectName("UpdateStatusLabel")
        upd_lay.addWidget(self.lbl_update, 0, Qt.AlignmentFlag.AlignVCenter)

        self.btn_update_action = QPushButton(self.update_panel)
        self.btn_update_action.setProperty("class", "CrimsonBtn")
        self.btn_update_action.setStyleSheet("padding: 4px 10px; font-size: 11px;")
        self.btn_update_action.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_update_action.clicked.connect(self._on_update_action_clicked)
        self.btn_update_action.setVisible(False)
        upd_lay.addWidget(self.btn_update_action, 0, Qt.AlignmentFlag.AlignVCenter)

        self.update_panel.setVisible(False)
        bottom_layout.addWidget(self.update_panel, 0, Qt.AlignmentFlag.AlignVCenter)

        self.btn_add_server = QPushButton(self.bottom_bar)
        self.btn_add_server.setProperty("class", "FlatOutlineBtn")
        self.btn_add_server.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_add_server.clicked.connect(self._open_add_server_dialog)
        bottom_layout.addWidget(self.btn_add_server)

        root_layout.addWidget(self.bottom_bar)

        self._switch_tab("servers", animate=False)

    def _restore_window_geometry(self) -> None:
        geom = self._settings.window_geometries.get("main")
        if isinstance(geom, list) and len(geom) >= 2:
            w = max(940, int(geom[0]))
            h = max(620, int(geom[1]))
            self.resize(w, h)
        else:
            self.resize(1280, 760)
        if self._settings.window_maximized:
            QTimer.singleShot(0, self.showMaximized)

    def _persist_window_state(self) -> None:
        if not self.isMaximized():
            self._settings.window_geometries["main"] = [self.width(), self.height()]
        self._settings.window_maximized = self.isMaximized()
        self._settings.server_column_widths = self.server_table.export_column_widths()
        self._settings.mod_column_widths = self.mods_view.export_column_widths()
        self._settings.filters = asdict(self.filter_panel.current_state())
        save_settings(self._settings)

    def _on_server_column_resized(self, _col: int, _old: int, _new: int) -> None:
        self._save_geom_timer.start()

    def _on_mod_columns_resized(self, _widths: dict) -> None:
        self._save_geom_timer.start()

    def _connect_steam_client(self) -> None:
        """Initialize SteamAPI_Init(221100) so Steam treats DayZServerHub as its client right at launch."""
        self._steam.connect_steam(self._settings.dayz_path)

    def _on_steam_connection_changed(self, connected: bool, _detail: str) -> None:
        if connected:
            self._steam_handed_to_game = False
            self._game_watch_timer.stop()
            self.title_bar.set_steam_state("connected")
        elif self._steam_handed_to_game:
            self.title_bar.set_steam_state("in_game")
        else:
            self.title_bar.set_steam_state("offline")

    def _check_dayz_exited(self) -> None:
        """Automatically reconnect Steamworks once DayZ_BE.exe / DayZ_x64.exe exits."""
        if not self._steam_handed_to_game:
            self._game_watch_timer.stop()
            return
        # Allow BattlEye launcher (~12s) to hand off to DayZ_x64.exe before declaring exit
        if time.monotonic() - self._dayz_launched_at < 12.0:
            return
        if is_dayz_process_running():
            return
        self._game_watch_timer.stop()
        self._steam_handed_to_game = False
        self._connect_steam_client()

    def _show_steam_required_msg(self) -> None:
        ModernMessageDialog.show_info(
            self,
            self._tr.tr("steam_not_running_title"),
            self._tr.tr("steam_not_running_msg"),
            self._tr,
            self._settings,
        )

    def _initial_load(self) -> None:
        self._connect_steam_client()
        self._scan_mods()
        self._refresh_servers()
        self._start_update_check()

    # ===== Startup & On-Demand Remote Auto-Updater (Bottom Bar) =====

    def _set_update_ui_state(self, prop_state: str) -> None:
        for w in (self.lbl_update, self.update_progress):
            w.setProperty("state", prop_state)
            w.style().unpolish(w)
            w.style().polish(w)

    def _hide_update_panel(self) -> None:
        if self._update_state in ("up_to_date", "error", "idle"):
            self.update_panel.setVisible(False)
            self._update_state = "idle"

    def _start_update_check(self) -> None:
        if self._update_download_worker is not None and self._update_download_worker.isRunning():
            return
        if self._update_check_worker is not None and self._update_check_worker.isRunning():
            return

        self._update_hide_timer.stop()
        self._available_release = None
        self._update_state = "checking"
        self._set_update_ui_state("checking")
        self.update_progress.setRange(0, 0)  # indeterminate animated progress bar
        self.update_progress.setVisible(True)
        self.lbl_update.setText(self._tr.tr("update_checking"))
        self.btn_update_action.setVisible(False)
        self.update_panel.setVisible(True)

        worker = UpdateCheckWorker(parent=self)
        worker.update_available.connect(self._on_update_available)
        worker.up_to_date.connect(self._on_update_up_to_date)
        worker.check_failed.connect(self._on_update_check_failed)
        worker.finished.connect(self._cleanup_update_check_worker)
        self._update_check_worker = worker
        worker.start()

    def _cleanup_update_check_worker(self) -> None:
        w = self._update_check_worker
        self._update_check_worker = None
        if w is not None:
            w.deleteLater()

    def _on_update_up_to_date(self, version: str) -> None:
        self._update_state = "up_to_date"
        self._set_update_ui_state("ok")
        self.update_progress.setRange(0, 100)
        self.update_progress.setValue(100)
        self.update_progress.setVisible(True)
        self.lbl_update.setText(self._tr.tr("update_up_to_date", version=version))
        self.btn_update_action.setVisible(False)
        self.update_panel.setVisible(True)
        self._update_hide_timer.start()

    def _on_update_available(self, release: UpdateReleaseInfo) -> None:
        self._available_release = release
        self._update_state = "available"
        self._update_hide_timer.stop()
        self._set_update_ui_state("avail")
        self.update_progress.setRange(0, 100)
        self.update_progress.setValue(100)
        self.update_progress.setVisible(False)
        self.lbl_update.setText(self._tr.tr("update_available", version=release.version))
        self.btn_update_action.setText(self._tr.tr("update_btn_install"))
        self.btn_update_action.setEnabled(True)
        self.btn_update_action.setVisible(True)
        self.update_panel.setVisible(True)

    def _on_update_check_failed(self, _err: str) -> None:
        self._update_state = "error"
        self._set_update_ui_state("error")
        self.update_progress.setRange(0, 100)
        self.update_progress.setValue(0)
        self.update_progress.setVisible(False)
        self.lbl_update.setText(self._tr.tr("update_check_failed"))
        self.btn_update_action.setVisible(False)
        self.update_panel.setVisible(True)
        self._update_hide_timer.start()

    def _on_update_action_clicked(self) -> None:
        if self._available_release is None:
            return
        if self._update_download_worker is not None and self._update_download_worker.isRunning():
            return

        rel = self._available_release
        self._update_state = "downloading"
        self._update_hide_timer.stop()
        self._set_update_ui_state("checking")
        self.btn_update_action.setVisible(False)
        self.update_progress.setRange(0, 100)
        self.update_progress.setValue(0)
        self.update_progress.setVisible(True)
        self.lbl_update.setText(self._tr.tr("update_downloading_start", version=rel.version))
        self.update_panel.setVisible(True)

        worker = UpdateDownloadWorker(rel, parent=self)
        worker.progress.connect(self._on_update_download_progress)
        worker.download_finished.connect(self._on_update_download_finished)
        worker.download_failed.connect(self._on_update_download_failed)
        worker.finished.connect(self._cleanup_update_download_worker)
        self._update_download_worker = worker
        worker.start()

    def _cleanup_update_download_worker(self) -> None:
        w = self._update_download_worker
        self._update_download_worker = None
        if w is not None:
            w.deleteLater()

    def _on_update_download_progress(self, dl_bytes: int, total_bytes: int) -> None:
        ver = self._available_release.version if self._available_release else ""
        if total_bytes > 0:
            pct = min(100, int((dl_bytes * 100) // total_bytes))
            self.update_progress.setRange(0, 100)
            self.update_progress.setValue(pct)
            self.lbl_update.setText(
                self._tr.tr(
                    "update_downloading_pct",
                    version=ver,
                    pct=pct,
                    dl=format_bytes_short(dl_bytes),
                    tot=format_bytes_short(total_bytes),
                )
            )
        else:
            self.update_progress.setRange(0, 0)
            self.lbl_update.setText(
                self._tr.tr("update_downloading_bytes", version=ver, dl=format_bytes_short(dl_bytes))
            )

    def _on_update_download_finished(self, staged_path: str) -> None:
        self._update_state = "applying"
        self._set_update_ui_state("ok")
        self.update_progress.setRange(0, 100)
        self.update_progress.setValue(100)
        self.lbl_update.setText(self._tr.tr("update_restarting"))

        ok, detail = apply_windows_update(staged_path)
        if ok:
            def _exit_for_update() -> None:
                self.close()
                app = QApplication.instance()
                if app is not None:
                    app.quit()

            QTimer.singleShot(250, _exit_for_update)
            return

        if detail == "NOT_FROZEN" and self._available_release and self._available_release.html_url:
            webbrowser.open(self._available_release.html_url)
            self._on_update_up_to_date(APP_VERSION)
            return

        self._on_update_download_failed(detail)

    def _on_update_download_failed(self, err: str) -> None:
        if err == "CANCELLED":
            self._hide_update_panel()
            return
        self._update_state = "error"
        self._set_update_ui_state("error")
        self.update_progress.setRange(0, 100)
        self.update_progress.setValue(0)
        self.update_progress.setVisible(False)
        self.lbl_update.setText(self._tr.tr("update_download_failed"))
        if self._available_release is not None:
            self.btn_update_action.setText(self._tr.tr("update_btn_install"))
            self.btn_update_action.setVisible(True)
        else:
            self._update_hide_timer.start()

    def _refresh_update_panel_text(self) -> None:
        if self._update_state == "checking":
            self.lbl_update.setText(self._tr.tr("update_checking"))
        elif self._update_state == "up_to_date":
            self.lbl_update.setText(self._tr.tr("update_up_to_date", version=APP_VERSION))
        elif self._update_state == "available" and self._available_release is not None:
            self.lbl_update.setText(
                self._tr.tr("update_available", version=self._available_release.version)
            )
            self.btn_update_action.setText(self._tr.tr("update_btn_install"))
        elif self._update_state == "applying":
            self.lbl_update.setText(self._tr.tr("update_restarting"))
        elif self._update_state == "error":
            self.lbl_update.setText(self._tr.tr("update_check_failed"))

    # ===== 8-Direction Frameless Window Resizing & Maximize Handling =====

    def _edges_at_global_pos(self, global_pos: QPoint) -> Qt.Edge:
        if self.isMaximized() or not self.isVisible():
            return Qt.Edge(0)

        local = self.root_frame.mapFromGlobal(global_pos)
        rect = self.root_frame.rect()
        m = self.RESIZE_MARGIN
        outer = rect.adjusted(-5, -5, 5, 5)
        if not outer.contains(local):
            return Qt.Edge(0)

        edges = Qt.Edge(0)
        if local.x() <= m:
            edges |= Qt.Edge.LeftEdge
        elif local.x() >= rect.width() - m:
            edges |= Qt.Edge.RightEdge

        if local.y() <= m:
            edges |= Qt.Edge.TopEdge
        elif local.y() >= rect.height() - m:
            edges |= Qt.Edge.BottomEdge

        return edges

    def _cursor_for_edges(self, edges: Qt.Edge) -> Optional[Qt.CursorShape]:
        left = bool(edges & Qt.Edge.LeftEdge)
        right = bool(edges & Qt.Edge.RightEdge)
        top = bool(edges & Qt.Edge.TopEdge)
        bottom = bool(edges & Qt.Edge.BottomEdge)
        if (left and top) or (right and bottom):
            return Qt.CursorShape.SizeFDiagCursor
        if (right and top) or (left and bottom):
            return Qt.CursorShape.SizeBDiagCursor
        if left or right:
            return Qt.CursorShape.SizeHorCursor
        if top or bottom:
            return Qt.CursorShape.SizeVerCursor
        return None

    def _clear_resize_cursor(self) -> None:
        if self._override_cursor_active:
            QApplication.restoreOverrideCursor()
            self._override_cursor_active = False

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        etype = event.type()
        if etype in (QEvent.Type.MouseMove, QEvent.Type.HoverMove):
            if isinstance(watched, QWidget) and watched.window() is self and not self.isMaximized():
                if QApplication.mouseButtons() == Qt.MouseButton.NoButton:
                    gpos = (
                        event.globalPosition().toPoint()
                        if hasattr(event, "globalPosition")
                        else QPoint(-9999, -9999)
                    )
                    edges = self._edges_at_global_pos(gpos)
                    cursor = self._cursor_for_edges(edges)
                    if cursor is not None:
                        if self._override_cursor_active:
                            QApplication.changeOverrideCursor(cursor)
                        else:
                            QApplication.setOverrideCursor(cursor)
                            self._override_cursor_active = True
                    else:
                        self._clear_resize_cursor()
        elif etype == QEvent.Type.MouseButtonPress and isinstance(event, QMouseEvent):
            if (
                event.button() == Qt.MouseButton.LeftButton
                and isinstance(watched, QWidget)
                and watched.window() is self
                and not self.isMaximized()
            ):
                edges = self._edges_at_global_pos(event.globalPosition().toPoint())
                if edges != Qt.Edge(0):
                    wh = self.windowHandle()
                    if wh is not None and wh.startSystemResize(edges):
                        self._clear_resize_cursor()
                        return True
        elif etype == QEvent.Type.Leave and watched is self:
            self._clear_resize_cursor()

        return super().eventFilter(watched, event)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if IS_WINDOWS and not self._native_style_applied:
            self._native_style_applied = apply_native_frameless_style(int(self.winId()))

    def nativeEvent(self, eventType, message):
        if IS_WINDOWS:
            handled, result = handle_win_native_event(self, eventType, message, self.RESIZE_MARGIN)
            if handled:
                return True, result
        return super().nativeEvent(eventType, message)

    def _toggle_maximize(self) -> None:
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def _apply_maximized_chrome(self, is_max: bool) -> None:
        m = 0 if is_max else self.SHADOW_MARGIN
        self.outer_layout.setContentsMargins(m, m, m, m)
        if self._shadow is not None:
            self._shadow.setEnabled(not is_max)

        for widget in (self.root_frame, self.bottom_bar):
            widget.setProperty("maximized", "true" if is_max else "false")
            widget.style().unpolish(widget)
            widget.style().polish(widget)
        self.title_bar.set_maximized_state(is_max)

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.Type.WindowStateChange:
            self._clear_resize_cursor()
            self._apply_maximized_chrome(self.isMaximized())
            self._save_geom_timer.start()
        super().changeEvent(event)

    # ===== Connected Tabs (Servers | Mods | Settings | About) =====

    def _switch_tab(self, tab: str, animate: bool = True) -> None:
        tab_map = {"servers": 0, "mods": 1, "settings": 2, "about": 3}
        key = tab if tab in tab_map else "servers"
        if self.stack.currentIndex() == 4:
            self.server_manage_view.stop_workers()
        self._active_tab = key
        self.stack.setCurrentIndex(tab_map[key])
        self.tab_bar.set_active_tab(self._active_tab, animate=animate)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if hasattr(self, "_save_geom_timer") and self.isVisible():
            self._save_geom_timer.start()

    # ===== Servers Fetching & Live A2S/ICMP Ping =====

    def _stop_workers(self) -> None:
        for w in (self._fetch_worker, self._ping_worker, self._single_worker):
            if w is not None and w.isRunning():
                w.requestInterruption()
                w.wait(600)
        for w in list(self._single_ping_workers):
            if w.isRunning():
                w.requestInterruption()
                w.wait(400)
        self._single_ping_workers.clear()
        if hasattr(self, "mods_view"):
            self.mods_view.stop_workers()
        if hasattr(self, "server_manage_view"):
            self.server_manage_view.stop_workers()

    def _refresh_servers(self) -> None:
        self._stop_workers()
        self.filter_panel.set_refreshing(True)
        self.lbl_status.setText(self._tr.tr("status_loading"))

        self._fetch_worker = ServerFetchWorker(
            custom_servers=self._settings.custom_servers,
            parent=self,
        )
        self._fetch_worker.players_online_loaded.connect(self.title_bar.set_players_online)
        self._fetch_worker.servers_loaded.connect(self._on_servers_loaded)
        self._fetch_worker.error_occurred.connect(self._on_fetch_error)
        self._fetch_worker.start()

    def _on_servers_loaded(self, servers: List[ServerInfo]) -> None:
        self.filter_panel.set_refreshing(False)
        self.server_model.set_servers(servers, append=False)
        all_servers = self.server_model.all_servers()

        # Keep downloaded servers' mod snapshots up to date with fresh live data
        if sync_downloaded_servers_with_live(self._settings, all_servers):
            save_settings(self._settings)

        if self.title_bar._players_online is None:
            self.title_bar.set_players_online(sum(s.players for s in all_servers))

        maps = [s.map_name for s in all_servers if s.map_name]
        versions = [s.version for s in all_servers if s.version]
        self.filter_panel.set_available_facets(maps, versions)
        self._update_status_counts()

        # Ping all favourites & downloaded servers first + top 200 populated servers
        priority_set = set(self._settings.favourites) | set(self._settings.downloaded_servers.keys())
        priority = [s for s in all_servers if s.address in priority_set and s.ping is None]
        others = [s for s in all_servers if s.address not in priority_set and s.ping is None][:200]
        to_ping = priority + others
        if to_ping:
            self._start_ping_worker(to_ping)

    def _ping_visible_unqueried(self) -> None:
        """Auto-ping top 60 filtered/visible servers that don't have a ping yet."""
        if self._ping_worker is not None and self._ping_worker.isRunning():
            return
        pending: List[ServerInfo] = []
        row_count = min(60, self.proxy_model.rowCount())
        for r in range(row_count):
            srv: Optional[ServerInfo] = self.proxy_model.index(r, 0).data(ROLE_SERVER)
            if srv is not None and srv.ping is None:
                pending.append(srv)
        if pending:
            self._start_ping_worker(pending)

    def _start_ping_worker(self, servers: List[ServerInfo]) -> None:
        if self._ping_worker is not None and self._ping_worker.isRunning():
            self._ping_worker.requestInterruption()
            self._ping_worker.wait(400)

        self._ping_worker = ServerPingWorker(
            servers, query_threads=self._settings.query_threads, parent=self
        )
        self._ping_worker.ping_updated.connect(self._on_ping_updated)
        self._ping_worker.progress_updated.connect(self._on_ping_progress)
        self._ping_worker.finished_all.connect(self._update_status_counts)
        self._ping_worker.start()

    def _on_ping_updated(self, address: str, ping_ms: int, res: Optional[A2SResult]) -> None:
        self.server_model.update_ping_and_live(address, ping_ms, res)

    def _on_ping_progress(self, done: int, total: int) -> None:
        self.lbl_status.setText(self._tr.tr("status_pinging", done=done, total=total))

    def _on_fetch_error(self, message: str) -> None:
        self.filter_panel.set_refreshing(False)
        self.lbl_status.setText(self._tr.tr("status_error", error=message[:120]))

    def _update_status_counts(self) -> None:
        total = self.server_model.rowCount()
        shown = self.proxy_model.rowCount()
        self.lbl_status.setText(self._tr.tr("status_ready", shown=shown, total=total))

    # ===== Filters & Table Actions =====

    def _sync_proxy_context(self) -> None:
        favs = set(self._settings.favourites)
        dl_set = set(self._settings.downloaded_servers.keys())
        self.server_model.set_favourites(favs)
        self.server_model.set_downloaded(dl_set)
        self.proxy_model.set_context(
            favourites=favs,
            played_on=set(self._settings.played_on),
            hidden=set(self._settings.hidden),
            local_version=self._local_version,
            downloaded=dl_set,
        )
        self._update_status_counts()

    def _restore_saved_filters(self) -> None:
        raw = self._settings.filters
        if isinstance(raw, dict) and raw:
            valid_keys = {f.name for f in fields(FilterState)}
            cleaned = {k: v for k, v in raw.items() if k in valid_keys}
            try:
                state = FilterState(**cleaned)
            except TypeError:
                state = FilterState()
        else:
            state = FilterState()
        self.filter_panel.apply_filter_state(state)
        self.proxy_model.set_filters(self.filter_panel.current_state())

    def _on_filters_changed(self, state: FilterState) -> None:
        self.proxy_model.set_filters(state)
        self._settings.filters = asdict(state)
        self._save_geom_timer.start()
        self._update_status_counts()
        self._filter_ping_timer.start()

    def _server_from_proxy_index(self, proxy_index: QModelIndex) -> Optional[ServerInfo]:
        if not proxy_index.isValid():
            return None
        return proxy_index.data(ROLE_SERVER)

    def _on_star_clicked(self, proxy_index: QModelIndex) -> None:
        srv = self._server_from_proxy_index(proxy_index)
        if srv is None:
            return
        if srv.address in self._settings.favourites:
            self._settings.favourites.remove(srv.address)
        else:
            self._settings.favourites.append(srv.address)
        save_settings(self._settings)
        self._sync_proxy_context()

    def _on_ping_clicked(self, proxy_index: QModelIndex) -> None:
        """Click on a server's Ping cell to immediately refresh its ping & live A2S stats."""
        srv = self._server_from_proxy_index(proxy_index)
        if srv is None:
            return
        self.server_model.mark_ping_refreshing(srv.address)
        worker = SinglePingWorker(srv, self)
        worker.ping_ready.connect(self._on_ping_updated)
        worker.finished.connect(lambda w=worker: self._cleanup_single_ping_worker(w))
        self._single_ping_workers.append(worker)
        worker.start()

    def _cleanup_single_ping_worker(self, worker: SinglePingWorker) -> None:
        if worker in self._single_ping_workers:
            self._single_ping_workers.remove(worker)
        worker.deleteLater()

    def _on_play_clicked(self, proxy_index: QModelIndex) -> None:
        srv = self._server_from_proxy_index(proxy_index)
        if srv is not None:
            self._launch_server(srv)

    def _on_manage_clicked(self, proxy_index: QModelIndex) -> None:
        srv = self._server_from_proxy_index(proxy_index)
        if srv is not None:
            self._open_server_manage(srv)

    def _open_server_manage(self, srv: ServerInfo) -> None:
        self.server_manage_view.set_server(srv, self._installed_mods)
        self._active_tab = "servers"
        self.tab_bar.set_active_tab("servers", animate=False)
        self.stack.setCurrentIndex(4)

    def _launch_server(self, srv: ServerInfo) -> None:
        if resolve_dayz_executable(self._settings) is None:
            ModernMessageDialog.show_info(
                self,
                self._tr.tr("dlg_launch_error_title"),
                self._tr.tr("dlg_launch_no_path"),
                self._tr,
                self._settings,
            )
            self._switch_tab("settings")
            return

        if not self._steam.is_connected:
            self._connect_steam_client()
        is_first_launch = srv.address not in self._settings.played_on
        dlg = PreLaunchModCheckDialog(
            server=srv,
            installed_mods=self._installed_mods,
            steam=self._steam,
            tr=self._tr,
            rescan_mods_fn=self._scan_mods_and_return,
            settings=self._settings,
            is_first_launch=is_first_launch,
            auto_query=True,
            parent=self,
        )
        res = dlg.exec()
        if dlg.server_updated and not srv.id.startswith("direct-"):
            self.server_model.upsert_server(srv)
            if sync_downloaded_servers_with_live(self._settings, [srv]):
                save_settings(self._settings)
            self._sync_proxy_context()
            if (
                self.server_manage_view._server is not None
                and self.server_manage_view._server.address == srv.address
            ):
                self.server_manage_view.set_server(srv, self._installed_mods)
        if dlg.mods_modified:
            self._scan_mods()
        if res != PreLaunchModCheckDialog.DialogCode.Accepted or not dlg.should_launch:
            return
        mark_as_downloaded = dlg.mods_all_ready

        if mark_as_downloaded and not srv.id.startswith("direct-"):
            if mark_server_downloaded(self._settings, srv):
                save_settings(self._settings)
            self._sync_proxy_context()
            self.server_manage_view.refresh_downloaded_state()

        self._launch_dayz_now(srv)

    def _launch_dayz_now(self, srv: ServerInfo) -> None:
        # Cleanly release SteamAPI(221100) before launching DayZ_BE.exe so Steam has zero session conflict
        was_steam = self._steam.is_connected
        if was_steam:
            self._steam_handed_to_game = True
            self._dayz_launched_at = time.monotonic()
            self._steam.shutdown()

        ok, detail = launch_dayz(self._settings, server=srv, installed_mods=self._installed_mods)
        if not ok:
            self._steam_handed_to_game = False
            self._game_watch_timer.stop()
            if was_steam:
                self._connect_steam_client()
            msg = (
                self._tr.tr("dlg_launch_no_path")
                if detail == "EXECUTABLE_NOT_FOUND"
                else detail
            )
            ModernMessageDialog.show_info(
                self, self._tr.tr("dlg_launch_error_title"), msg, self._tr, self._settings
            )
            if detail == "EXECUTABLE_NOT_FOUND":
                self._switch_tab("settings")
            return

        if was_steam:
            self.title_bar.set_steam_state("in_game")
            self._game_watch_timer.start()

        if srv.address not in self._settings.played_on:
            self._settings.played_on.append(srv.address)
            save_settings(self._settings)
            self._sync_proxy_context()

        self.lbl_status.setText(self._tr.tr("status_launching_dayz", server=srv.name))
        self._launch_status_timer.start()

    # ===== Direct Connect / Add Custom Server =====

    def _open_add_server_dialog(self) -> None:
        dlg = AddServerDialog(self._tr, settings=self._settings, parent=self)
        if dlg.exec() != AddServerDialog.DialogCode.Accepted:
            return
        ip, port, qport = dlg.get_target()
        if not ip:
            return

        if dlg.direct_connect_requested:
            temp_srv = ServerInfo(
                id=f"direct-{ip}:{port}",
                name=f"{ip}:{port}",
                ip=ip,
                port=port,
                query_port=qport,
                is_custom=True,
            )
            self._launch_server(temp_srv)
            return

        existing = [
            c for c in self._settings.custom_servers if c.get("ip") == ip and int(c.get("port", 0)) == port
        ]
        if not existing:
            self._settings.custom_servers.append({"ip": ip, "port": port, "query_port": qport})
            save_settings(self._settings)

        self.lbl_status.setText(f"Querying {ip}:{qport} via A2S...")
        self._single_worker = SingleServerA2SWorker(ip, port, qport, self)
        self._single_worker.result_ready.connect(
            lambda res, det_qp, _ip=ip, _p=port: self._on_custom_server_probed(_ip, _p, det_qp, res)
        )
        self._single_worker.start()

    def _on_custom_server_probed(
        self, ip: str, port: int, detected_qp: int, res: Optional[A2SResult]
    ) -> None:
        if res is not None:
            srv = ServerInfo(
                id=f"custom-{ip}:{port}",
                name=res.name or f"{ip}:{port}",
                ip=ip,
                port=res.game_port or port,
                query_port=detected_qp,
                players=res.players,
                max_players=res.max_players,
                map_name=res.map_name or "Unknown",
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
                name=f"{ip}:{port}",
                ip=ip,
                port=port,
                query_port=detected_qp,
                online=False,
                ping=-1,
                is_custom=True,
            )
        if srv.address not in self._settings.favourites:
            self._settings.favourites.append(srv.address)
            save_settings(self._settings)
        self.server_model.upsert_server(srv)
        self._sync_proxy_context()

    # ===== Mods & Settings =====

    def _scan_mods(self) -> None:
        self._installed_mods = scan_installed_mods(self._settings.dayz_path)
        self.mods_view.set_mods(self._installed_mods, self._settings.dayz_path)
        self.server_manage_view.update_installed_mods(self._installed_mods)

    def _scan_mods_and_return(self) -> List[ModInfo]:
        self._scan_mods()
        return list(self._installed_mods)

    def _verify_all_mods(self) -> None:
        self._scan_mods()
        total = len(self._installed_mods)
        valid = sum(1 for m in self._installed_mods if m.is_valid)
        invalid = total - valid
        ModernMessageDialog.show_info(
            self,
            self._tr.tr("dlg_verify_title"),
            self._tr.tr("dlg_verify_done", total=total, valid=valid, invalid=invalid),
            self._tr,
            self._settings,
        )

    def _unsubscribe_all_mods(self) -> None:
        if not self._steam.ensure_connected(self._settings.dayz_path):
            self._show_steam_required_msg()
            return
        sub_ids = self._steam.get_subscribed_ids()
        if not sub_ids:
            ModernMessageDialog.show_info(
                self,
                self._tr.tr("dlg_unsub_confirm_title"),
                self._tr.tr("dlg_unsub_done", count=0),
                self._tr,
                self._settings,
            )
            return
        if ModernMessageDialog.ask_confirm(
            self,
            self._tr.tr("dlg_unsub_confirm_title"),
            self._tr.tr("dlg_unsub_native_msg", count=len(sub_ids)),
            self._tr,
            self._settings,
        ):
            removed = self._steam.unsubscribe_items(sub_ids)
            self._mod_rescan_timer.start()
            ModernMessageDialog.show_info(
                self,
                self._tr.tr("dlg_unsub_confirm_title"),
                self._tr.tr("dlg_unsub_done", count=removed),
                self._tr,
                self._settings,
            )

    def _on_settings_changed(self, settings: LauncherSettings) -> None:
        old_path = self._settings.dayz_path
        self._settings = settings
        self.server_manage_view.set_settings(settings)
        save_settings(settings)
        if settings.dayz_path != old_path:
            self._local_version = detect_local_dayz_version(settings.dayz_path)
            if not self._steam.is_connected:
                self._connect_steam_client()
            self._scan_mods()
            self._sync_proxy_context()

    def _on_language_changed(self, lang: str) -> None:
        self._tr.set_language(lang)
        self.retranslate()

    # ===== Live Retranslation =====

    def retranslate(self) -> None:
        self.setWindowTitle(APP_NAME)
        self.title_bar.retranslate(self._tr)
        self.tab_bar.set_tab_text("servers", self._tr.tr("tab_servers"))
        self.tab_bar.set_tab_text("mods", self._tr.tr("tab_mods"))
        self.tab_bar.set_tab_text("settings", self._tr.tr("tab_settings"))
        self.tab_bar.set_tab_text("about", self._tr.tr("tab_about"))
        self.filter_panel.retranslate(self._tr)
        self.server_model.retranslate(self._tr)
        self.mods_view.retranslate(self._tr)
        self.settings_view.retranslate(self._tr)
        self.about_view.retranslate(self._tr)
        self.server_manage_view.retranslate(self._tr)
        self.btn_add_server.setText(self._tr.tr("btn_add_server"))
        self._refresh_update_panel_text()
        self._update_status_counts()

    def closeEvent(self, event) -> None:
        self._clear_resize_cursor()
        self._persist_window_state()
        self._game_watch_timer.stop()
        self._update_hide_timer.stop()
        self._launch_status_timer.stop()
        if self._update_check_worker is not None and self._update_check_worker.isRunning():
            self._update_check_worker.requestInterruption()
            self._update_check_worker.wait(500)
        if self._update_download_worker is not None and self._update_download_worker.isRunning():
            self._update_download_worker.request_cancel()
            self._update_download_worker.wait(800)
        self._stop_workers()
        self._steam.shutdown()
        super().closeEvent(event)
