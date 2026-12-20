"""Embedded Server Management view rendered inside the main window (not a modal dialog)."""

from __future__ import annotations

from datetime import datetime
import webbrowser
from typing import Callable, Dict, List, Optional

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from dayzhub.config import save_settings
from dayzhub.i18n import Translator
from dayzhub.models import LauncherSettings, ModInfo, ServerInfo
from dayzhub.services.a2s import A2SResult
from dayzhub.services.mod_manager import (
    ModUpdateCheckWorker,
    delete_mod_from_disk,
    index_mods_by_id_and_name,
    open_workshop_item,
)
from dayzhub.services.server_discord import (
    ServerDiscordResolveWorker,
    get_cached_discord,
    resolve_discord_from_local_mods,
)
from dayzhub.services.server_fetcher import SingleServerA2SWorker, extract_discord_url
from dayzhub.services.server_subscriptions import (
    RemoveServerPlan,
    analyze_server_removal,
    build_downloaded_server_record,
    mark_server_downloaded,
    sync_downloaded_servers_with_live,
)
from dayzhub.services.steam_workshop import (
    STATE_DOWNLOADING,
    STATE_DOWNLOAD_PENDING,
    STATE_INSTALLED,
    STATE_NEEDS_UPDATE,
    SteamWorkshopClient,
    format_bytes_short,
)
from dayzhub.ui.dialogs import (
    ModernMessageDialog,
    RemoveDownloadedServerDialog,
    ServerDiscordDialog,
)
from dayzhub.ui.theme import svg_icon


class ServerManageView(QWidget):
    """In-window Server Management page with Discord link, downloaded servers, A2S query & mod controls."""

    back_requested = Signal()
    play_requested = Signal(ServerInfo)
    server_updated = Signal(ServerInfo)
    mods_changed = Signal()
    downloaded_changed = Signal()

    def __init__(
        self,
        tr: Translator,
        settings: LauncherSettings,
        steam_client: Optional[SteamWorkshopClient] = None,
        live_servers_provider: Optional[Callable[[], List[ServerInfo]]] = None,
        rescan_mods_provider: Optional[Callable[[], List[ModInfo]]] = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._tr = tr
        self._settings = settings
        self._steam = steam_client
        self._live_servers_provider = live_servers_provider
        self._rescan_mods_provider = rescan_mods_provider
        self._server: Optional[ServerInfo] = None
        self._installed_mods: List[ModInfo] = []
        self._a2s_worker: Optional[SingleServerA2SWorker] = None
        self._discord_worker: Optional[ServerDiscordResolveWorker] = None
        self._discord_source: str = ""
        self._check_workers: List[ModUpdateCheckWorker] = []
        self._mod_rows: List[dict] = []
        self._remote_details: Dict[str, dict] = {}
        self._sort_col: int = 1
        self._sort_order: Qt.SortOrder = Qt.SortOrder.AscendingOrder

        if self._steam is not None:
            self._steam.download_progress.connect(self._on_steam_download_progress)
            self._steam.mod_finished.connect(self._on_steam_mod_finished)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 12)
        layout.setSpacing(10)

        # 1. Top Header Bar: Back button + Server name + Quick action buttons
        top_bar = QHBoxLayout()
        top_bar.setSpacing(8)

        self.btn_back = QPushButton(self)
        self.btn_back.setProperty("class", "FlatOutlineBtn")
        self.btn_back.setIcon(svg_icon("arrow_left", 14))
        self.btn_back.setIconSize(QSize(14, 14))
        self.btn_back.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_back.clicked.connect(self.back_requested.emit)
        top_bar.addWidget(self.btn_back)

        self.lbl_name = QLabel("", self)
        self.lbl_name.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.lbl_name.setStyleSheet(
            "font-size: 15.5px; font-weight: 700; color: #F2F6FC; padding-left: 6px;"
        )
        self.lbl_name.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        top_bar.addWidget(self.lbl_name, 1)

        self.btn_discord = QPushButton(self)
        self.btn_discord.setProperty("class", "FlatOutlineBtn")
        self.btn_discord.setIcon(svg_icon("discord", 15))
        self.btn_discord.setIconSize(QSize(15, 15))
        self.btn_discord.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_discord.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.btn_discord.clicked.connect(self._on_discord_clicked)
        self.btn_discord.customContextMenuRequested.connect(lambda _pos: self._open_discord_dialog())
        top_bar.addWidget(self.btn_discord)

        self.btn_download_server = QPushButton(self)
        self.btn_download_server.setProperty("class", "FlatOutlineBtn")
        self.btn_download_server.setIcon(svg_icon("download", 14))
        self.btn_download_server.setIconSize(QSize(14, 14))
        self.btn_download_server.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_download_server.clicked.connect(self._on_download_server_clicked)
        top_bar.addWidget(self.btn_download_server)

        self.btn_copy = QPushButton(self)
        self.btn_copy.setProperty("class", "FlatOutlineBtn")
        self.btn_copy.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_copy.clicked.connect(self._copy_ip)
        top_bar.addWidget(self.btn_copy)

        self.btn_a2s = QPushButton(self)
        self.btn_a2s.setProperty("class", "FlatOutlineBtn")
        self.btn_a2s.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_a2s.clicked.connect(self._query_live_a2s)
        top_bar.addWidget(self.btn_a2s)

        self.btn_play = QPushButton(self)
        self.btn_play.setProperty("class", "CrimsonBtn")
        self.btn_play.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_play.clicked.connect(self._on_play)
        top_bar.addWidget(self.btn_play)

        layout.addLayout(top_bar)

        # 2. Compact Metadata Card (4 columns x 2 rows)
        meta_card = QFrame(self)
        meta_card.setProperty("class", "SettingsCard")
        grid = QGridLayout(meta_card)
        grid.setContentsMargins(16, 10, 16, 10)
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(6)

        self.k_addr, self.val_addr = self._add_meta(grid, 0, 0)
        self.k_map, self.val_map = self._add_meta(grid, 0, 2)
        self.k_ver, self.val_version = self._add_meta(grid, 0, 4)
        self.k_ping, self.val_ping = self._add_meta(grid, 0, 6)

        self.k_qport, self.val_qport = self._add_meta(grid, 1, 0)
        self.k_players, self.val_players = self._add_meta(grid, 1, 2)
        self.k_time, self.val_time = self._add_meta(grid, 1, 4)
        self.k_persp, self.val_persp = self._add_meta(grid, 1, 6)

        for stretch_col in (1, 3, 5, 7):
            grid.setColumnStretch(stretch_col, 1)

        layout.addWidget(meta_card)

        # 3. Mods management toolbar
        mods_bar = QHBoxLayout()
        mods_bar.setSpacing(8)

        self.lbl_mods = QLabel(self)
        self.lbl_mods.setStyleSheet("font-weight: 700; font-size: 13.5px; color: #E6ECF5;")
        mods_bar.addWidget(self.lbl_mods)

        self.cb_select_all = QCheckBox(self)
        self.cb_select_all.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cb_select_all.toggled.connect(self._toggle_select_all)
        mods_bar.addWidget(self.cb_select_all)

        mods_bar.addStretch(1)

        self.btn_check_all = QPushButton(self)
        self.btn_check_all.setProperty("class", "FlatOutlineBtn")
        self.btn_check_all.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_check_all.clicked.connect(self._check_all_mod_updates)
        mods_bar.addWidget(self.btn_check_all)

        self.btn_update_selected = QPushButton(self)
        self.btn_update_selected.setProperty("class", "CrimsonBtn")
        self.btn_update_selected.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_update_selected.clicked.connect(self._update_selected_mods)
        mods_bar.addWidget(self.btn_update_selected)

        layout.addLayout(mods_bar)

        # Mod summary status banner
        self.lbl_mod_status = QLabel("", self)
        self.lbl_mod_status.setStyleSheet("color: #8E98A8; font-size: 11.5px;")
        self.lbl_mod_status.setVisible(False)
        layout.addWidget(self.lbl_mod_status)

        # 4. Mods table: Checkbox (Fixed) | Mod Name (Stretch) | Status (Interactive) | Actions (Fixed right)
        self.mods_table = QTableWidget(0, 4, self)
        self.mods_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.mods_table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.mods_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.mods_table.setShowGrid(False)
        self.mods_table.verticalHeader().setVisible(False)
        self.mods_table.verticalHeader().setDefaultSectionSize(40)

        hh = self.mods_table.horizontalHeader()
        hh.setHighlightSections(False)
        hh.setStretchLastSection(False)
        hh.setMinimumSectionSize(38)
        hh.setSectionsClickable(True)
        hh.setSortIndicatorShown(True)
        hh.setSortIndicator(self._sort_col, self._sort_order)
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        hh.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.mods_table.setColumnWidth(0, 44)
        self.mods_table.setColumnWidth(2, 175)
        self.mods_table.setColumnWidth(3, 296)
        hh.sectionClicked.connect(self._on_mods_header_clicked)

        layout.addWidget(self.mods_table, 1)

        self.retranslate(tr)

    def _add_meta(self, grid: QGridLayout, row: int, col: int) -> tuple[QLabel, QLabel]:
        k_lbl = QLabel("", self)
        k_lbl.setStyleSheet("color: #8C99AE; border: none; background: transparent; font-size: 12px;")
        v_lbl = QLabel("—", self)
        v_lbl.setStyleSheet(
            "color: #F0F6FC; font-weight: 600; border: none; background: transparent; font-size: 12.5px;"
        )
        v_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        grid.addWidget(k_lbl, row, col)
        grid.addWidget(v_lbl, row, col + 1)
        return k_lbl, v_lbl

    def set_settings(self, settings: LauncherSettings) -> None:
        self._settings = settings

    def set_server(self, server: ServerInfo, installed_mods: List[ModInfo]) -> None:
        self.stop_workers()
        if self._server is None or self._server.address != server.address:
            self._remote_details.clear()
        self._server = server
        self._installed_mods = list(installed_mods)
        self._discord_source = ""
        self.lbl_mod_status.setVisible(False)
        self.cb_select_all.blockSignals(True)
        self.cb_select_all.setChecked(False)
        self.cb_select_all.blockSignals(False)
        self._render_header_meta()
        self._populate_mods()
        self._resolve_server_discord_from_mods()

    def _on_mods_header_clicked(self, col: int) -> None:
        hh = self.mods_table.horizontalHeader()
        if col == 3:
            hh.setSortIndicator(self._sort_col, self._sort_order)
            return
        if col == self._sort_col:
            self._sort_order = (
                Qt.SortOrder.DescendingOrder
                if self._sort_order == Qt.SortOrder.AscendingOrder
                else Qt.SortOrder.AscendingOrder
            )
        else:
            self._sort_col = col
            self._sort_order = Qt.SortOrder.AscendingOrder
        hh.setSortIndicator(self._sort_col, self._sort_order)
        self._populate_mods(preserve_checked=True)

    def update_installed_mods(self, installed_mods: List[ModInfo]) -> None:
        self._installed_mods = list(installed_mods)
        if self._server is not None and self.isVisible():
            self._populate_mods()

    def _update_elided_title(self) -> None:
        if self._server is None:
            self.lbl_name.setText("")
            return
        full_name = self._server.name or ""
        avail = max(80, self.lbl_name.width() - 10)
        elided = self.lbl_name.fontMetrics().elidedText(full_name, Qt.TextElideMode.ElideRight, avail)
        self.lbl_name.setText(elided)
        self.lbl_name.setToolTip(full_name)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._update_elided_title()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.mods_table.updateGeometries()
        QTimer.singleShot(0, self._update_elided_title)

    def _render_header_meta(self) -> None:
        srv = self._server
        if srv is None:
            return
        self._update_elided_title()
        self.val_addr.setText(srv.address)
        self.val_qport.setText(str(srv.query_port))
        self.val_map.setText(srv.map_name or "—")
        self.val_players.setText(f"{srv.players}/{srv.max_players}")
        self.val_version.setText(srv.version or "—")
        self.val_time.setText(srv.time or "--:--")
        self.val_ping.setText(f"{srv.ping} ms" if (srv.ping is not None and srv.ping >= 0) else "—")
        persp = self._tr.tr("perspective_3pp") if srv.third_person else self._tr.tr("perspective_1pp")
        if srv.password:
            persp += f" • {self._tr.tr('password_protected')}"
        self.val_persp.setText(persp)
        self._update_discord_button()
        self._update_download_button()

    def _populate_mods(self, preserve_checked: bool = False) -> None:
        prev_checked: Optional[Dict[str, bool]] = None
        if preserve_checked and self._mod_rows:
            prev_checked = {r["key"]: r["cb"].isChecked() for r in self._mod_rows}

        self._mod_rows.clear()
        for old_row in range(self.mods_table.rowCount()):
            for col in (0, 3):
                old_w = self.mods_table.cellWidget(old_row, col)
                if old_w is not None:
                    self.mods_table.removeCellWidget(old_row, col)
                    old_w.hide()
                    old_w.setParent(None)
                    old_w.deleteLater()
        self.mods_table.clearContents()
        self.mods_table.setRowCount(0)
        if self._server is None:
            return

        by_id, by_name = index_mods_by_id_and_name(self._installed_mods)
        mods = self._server.mods
        mod_ids = self._server.mod_ids

        count = max(len(mods), len(mod_ids))
        self.lbl_mods.setText(self._tr.tr("dlg_mods_count", count=count))
        self.btn_check_all.setEnabled(count > 0)
        self.btn_update_selected.setEnabled(count > 0)
        self.cb_select_all.setEnabled(count > 0)

        if count == 0:
            self.mods_table.setRowCount(1)
            empty_item = QTableWidgetItem(self._tr.tr("dlg_no_mods"))
            empty_item.setForeground(QColor("#8C99AE"))
            self.mods_table.setItem(0, 1, empty_item)
            return

        # Build sortable mod entries first (preserving checkboxes & checked remote update status)
        entries: List[dict] = []
        for i in range(count):
            name = mods[i] if i < len(mods) else f"Workshop Mod {mod_ids[i]}"
            wid = str(mod_ids[i]).strip() if i < len(mod_ids) and mod_ids[i] else ""
            if wid and not wid.isdigit():
                wid = ""

            if wid:
                installed_mod = by_id.get(wid)
            else:
                installed_mod = by_name.get(name.lower())
                if installed_mod and installed_mod.workshop_id.isdigit():
                    wid = installed_mod.workshop_id

            entry_key = f"id:{wid}" if wid else f"name:{name.lower()}:{i}"
            st = (
                self._steam.get_item_state(wid)
                if (wid and self._steam is not None and self._steam.is_connected)
                else 0
            )
            is_installed = (installed_mod is not None and installed_mod.is_valid)
            is_downloading = bool(st & (STATE_DOWNLOADING | STATE_DOWNLOAD_PENDING))
            steam_needs_upd = bool(st & STATE_NEEDS_UPDATE)

            remote_info = self._remote_details.get(wid) if wid else None
            remote_ts = int(remote_info.get("time_updated") or 0) if remote_info else 0
            local_ts = installed_mod.effective_updated_ts if installed_mod else 0
            web_needs_upd = remote_ts > 0 and local_ts > 0 and remote_ts > local_ts + 300
            needs_update = is_installed and (steam_needs_upd or web_needs_upd)

            if is_downloading:
                dl, tot = self._steam.get_item_download_info(wid) if self._steam else (0, 0)
                status_txt = self._format_dl_text(st, dl, tot)
                status_color = QColor("#8EC0F6")
                status_rank = 0
            elif not is_installed:
                status_txt = self._tr.tr("mod_missing")
                status_color = QColor("#D4B062")
                status_rank = 1
            elif needs_update:
                if remote_ts > 0:
                    date_str = datetime.fromtimestamp(remote_ts).strftime("%d.%m.%Y")
                    status_txt = self._tr.tr("mod_update_avail", date=date_str)
                else:
                    status_txt = self._tr.tr("mod_needs_update_steam")
                status_color = QColor("#F0A47B")
                status_rank = 2
            elif remote_info is not None:
                status_txt = self._tr.tr("mod_up_to_date")
                status_color = QColor("#6CC79E")
                status_rank = 4
            else:
                status_txt = self._tr.tr("mod_installed")
                status_color = QColor("#6CC79E")
                status_rank = 5

            default_checked = bool(wid and (not is_installed or needs_update))
            is_checked = prev_checked.get(entry_key, default_checked) if prev_checked is not None else default_checked

            entries.append(
                {
                    "key": entry_key,
                    "name": name,
                    "wid": wid,
                    "installed_mod": installed_mod,
                    "is_installed": is_installed,
                    "is_downloading": is_downloading,
                    "needs_update": needs_update,
                    "status_txt": status_txt,
                    "status_color": status_color,
                    "status_rank": status_rank,
                    "checked": is_checked,
                }
            )

        reverse = self._sort_order == Qt.SortOrder.DescendingOrder
        if self._sort_col == 0:
            entries.sort(
                key=lambda e: (0 if e["checked"] else 1, e["name"].lower()),
                reverse=reverse,
            )
        elif self._sort_col == 1:
            entries.sort(key=lambda e: e["name"].lower(), reverse=reverse)
        elif self._sort_col == 2:
            entries.sort(
                key=lambda e: (e["status_rank"], e["status_txt"].lower(), e["name"].lower()),
                reverse=reverse,
            )

        self.mods_table.setRowCount(len(entries))
        for i, ent in enumerate(entries):
            name = ent["name"]
            wid = ent["wid"]
            installed_mod = ent["installed_mod"]
            is_installed = ent["is_installed"]
            is_downloading = ent["is_downloading"]
            needs_update = ent["needs_update"]

            # Col 0: Centered checkbox
            cb_wrap = QWidget()
            cb_wrap.setStyleSheet("background: transparent;")
            cb_lay = QHBoxLayout(cb_wrap)
            cb_lay.setContentsMargins(0, 0, 0, 0)
            cb_lay.setSpacing(0)
            cb_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cb = QCheckBox(cb_wrap)
            cb.setStyleSheet("QCheckBox { spacing: 0px; padding: 0px; margin: 0px; }")
            cb.setFixedSize(19, 19)
            cb.setCursor(Qt.CursorShape.PointingHandCursor)
            cb.setEnabled(bool(wid))
            cb.setChecked(ent["checked"] and bool(wid))
            cb_lay.addWidget(cb)
            self.mods_table.setCellWidget(i, 0, cb_wrap)

            # Col 1: Mod name + Workshop ID
            title_txt = f"{name}  [{wid}]" if wid else name
            name_item = QTableWidgetItem(title_txt)
            name_item.setToolTip(title_txt)
            self.mods_table.setItem(i, 1, name_item)

            # Col 2: Status
            status_item = QTableWidgetItem(ent["status_txt"])
            status_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            status_item.setForeground(ent["status_color"])
            self.mods_table.setItem(i, 2, status_item)

            # Col 3: Per-mod Check, Update/Install, and Steam Workshop link buttons
            act_w = QWidget()
            act_w.setStyleSheet("background: transparent;")
            act_lay = QHBoxLayout(act_w)
            act_lay.setContentsMargins(4, 3, 4, 3)
            act_lay.setSpacing(5)

            btn_check = QPushButton(self._tr.tr("btn_check_one"), act_w)
            btn_check.setProperty("class", "FlatOutlineBtn")
            btn_check.setStyleSheet("padding: 3px 7px; font-size: 11px;")
            btn_check.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_check.setEnabled(bool(wid))
            btn_check.clicked.connect(lambda _=False, row_idx=i: self._check_single_mod(row_idx))
            act_lay.addWidget(btn_check)

            btn_update = QPushButton(
                self._tr.tr("btn_update_one") if is_installed else self._tr.tr("btn_install_one"),
                act_w,
            )
            btn_update.setProperty("class", "CrimsonBtn" if needs_update else "FlatOutlineBtn")
            btn_update.setStyleSheet("padding: 3px 7px; font-size: 11px;")
            btn_update.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_update.setEnabled(bool(wid) and not is_downloading)
            btn_update.clicked.connect(lambda _=False, row_idx=i: self._update_single_mod(row_idx))
            act_lay.addWidget(btn_update)

            btn_steam = QPushButton(self._tr.tr("btn_steam_link"), act_w)
            btn_steam.setProperty("class", "FlatOutlineBtn")
            btn_steam.setIcon(svg_icon("external_link", 12))
            btn_steam.setIconSize(QSize(12, 12))
            btn_steam.setToolTip(self._tr.tr("tip_steam_link"))
            btn_steam.setStyleSheet("padding: 3px 7px; font-size: 11px;")
            btn_steam.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_steam.setEnabled(bool(wid))
            btn_steam.clicked.connect(lambda _=False, mod_wid=wid: open_workshop_item(mod_wid))
            act_lay.addWidget(btn_steam)

            self.mods_table.setCellWidget(i, 3, act_w)

            self._mod_rows.append(
                {
                    "key": ent["key"],
                    "name": name,
                    "wid": wid,
                    "installed_mod": installed_mod,
                    "is_installed": is_installed,
                    "cb": cb,
                    "status_item": status_item,
                    "btn_check": btn_check,
                    "btn_update": btn_update,
                    "outdated": needs_update,
                }
            )

    def _toggle_select_all(self, checked: bool) -> None:
        for row in self._mod_rows:
            if row["cb"].isEnabled():
                row["cb"].setChecked(checked)

    def _cleanup_check_worker(self, worker: ModUpdateCheckWorker) -> None:
        if worker in self._check_workers:
            self._check_workers.remove(worker)
        worker.deleteLater()

    def _check_all_mod_updates(self) -> None:
        ids = [r["wid"] for r in self._mod_rows if r["wid"]]
        if not ids:
            return
        self.btn_check_all.setEnabled(False)
        for row in self._mod_rows:
            if row["wid"]:
                row["status_item"].setText(self._tr.tr("mod_checking"))
                row["status_item"].setForeground(QColor("#C6D0DF"))
                row["btn_check"].setEnabled(False)

        worker = ModUpdateCheckWorker(ids, self)
        worker.checked.connect(lambda details: self._apply_update_results(details, show_summary=True))
        worker.failed.connect(self._on_check_failed)
        worker.finished.connect(lambda w=worker: self._cleanup_check_worker(w))
        self._check_workers.append(worker)
        worker.start()

    def _check_single_mod(self, row_idx: int) -> None:
        if not (0 <= row_idx < len(self._mod_rows)):
            return
        row = self._mod_rows[row_idx]
        wid = row["wid"]
        if not wid:
            return
        row["status_item"].setText(self._tr.tr("mod_checking"))
        row["status_item"].setForeground(QColor("#C6D0DF"))
        row["btn_check"].setEnabled(False)

        worker = ModUpdateCheckWorker([wid], self)
        worker.checked.connect(lambda details: self._apply_update_results(details, show_summary=False))
        worker.failed.connect(lambda _err, r=row: self._on_single_check_failed(r))
        worker.finished.connect(lambda w=worker: self._cleanup_check_worker(w))
        self._check_workers.append(worker)
        worker.start()

    def _on_single_check_failed(self, row: dict) -> None:
        row["btn_check"].setEnabled(True)
        row["status_item"].setText(self._tr.tr("mod_check_error"))
        row["status_item"].setForeground(QColor("#FF6B81"))

    def _on_check_failed(self, _err: str) -> None:
        self.btn_check_all.setEnabled(True)
        for row in self._mod_rows:
            if row["wid"]:
                row["btn_check"].setEnabled(True)
                row["status_item"].setText(self._tr.tr("mod_check_error"))
                row["status_item"].setForeground(QColor("#FF6B81"))

    def _format_dl_text(self, state: int, dl_bytes: int, total_bytes: int) -> str:
        if state & STATE_DOWNLOADING:
            if total_bytes > 0:
                pct = min(100, int((dl_bytes * 100) // total_bytes))
                return self._tr.tr(
                    "mod_downloading_pct",
                    pct=pct,
                    dl=format_bytes_short(dl_bytes),
                    tot=format_bytes_short(total_bytes),
                )
            return self._tr.tr("mod_downloading")
        if state & STATE_DOWNLOAD_PENDING:
            return self._tr.tr("mod_queued")
        return self._tr.tr("mod_subscribing")

    def _apply_update_results(self, details: Dict[str, dict], show_summary: bool) -> None:
        self.btn_check_all.setEnabled(True)
        self._remote_details.update(details)
        outdated_count = 0
        missing_count = 0
        ok_count = 0

        for row in self._mod_rows:
            wid = row["wid"]
            if wid not in details:
                continue
            row["btn_check"].setEnabled(True)
            if self._steam is not None and self._steam.is_tracking(wid):
                continue

            info = details[wid]
            remote_ts = int(info.get("time_updated") or 0)
            installed_mod: Optional[ModInfo] = row["installed_mod"]
            st = (
                self._steam.get_item_state(wid)
                if (self._steam is not None and self._steam.is_connected)
                else 0
            )
            is_installed = (installed_mod is not None) or bool(st & STATE_INSTALLED)
            row["is_installed"] = is_installed

            if not is_installed:
                missing_count += 1
                row["outdated"] = True
                row["cb"].setChecked(True)
                row["status_item"].setText(self._tr.tr("mod_missing"))
                row["status_item"].setForeground(QColor("#D4B062"))
                continue

            local_ts = installed_mod.effective_updated_ts if installed_mod else 0
            steam_needs_upd = bool(st & STATE_NEEDS_UPDATE)
            web_needs_upd = remote_ts > 0 and local_ts > 0 and remote_ts > local_ts + 300

            if steam_needs_upd or web_needs_upd:
                outdated_count += 1
                row["outdated"] = True
                row["cb"].setChecked(True)
                if remote_ts > 0:
                    date_str = datetime.fromtimestamp(remote_ts).strftime("%d.%m.%Y")
                    row["status_item"].setText(self._tr.tr("mod_update_avail", date=date_str))
                else:
                    row["status_item"].setText(self._tr.tr("mod_needs_update_steam"))
                row["status_item"].setForeground(QColor("#C6D0DF"))
                row["btn_update"].setProperty("class", "CrimsonBtn")
                row["btn_update"].setStyleSheet("padding: 3px 7px; font-size: 11px;")
                row["btn_update"].style().unpolish(row["btn_update"])
                row["btn_update"].style().polish(row["btn_update"])
            else:
                ok_count += 1
                row["outdated"] = False
                row["status_item"].setText(self._tr.tr("mod_up_to_date"))
                row["status_item"].setForeground(QColor("#6CC79E"))

        if show_summary:
            total = outdated_count + missing_count + ok_count
            self.lbl_mod_status.setText(
                self._tr.tr(
                    "mod_update_summary",
                    total=total,
                    outdated=outdated_count,
                    missing=missing_count,
                    ok=ok_count,
                )
            )
            self.lbl_mod_status.setVisible(True)

    def _start_native_downloads(self, wids: List[str]) -> List[str]:
        dayz_path = self._settings.dayz_path if self._settings else ""
        if self._steam is None or not self._steam.ensure_connected(dayz_path):
            ModernMessageDialog.show_info(
                self.window(),
                self._tr.tr("steam_not_running_title"),
                self._tr.tr("steam_not_running_msg"),
                self._tr,
                self._settings,
            )
            return []

        started = self._steam.subscribe_and_download(wids, high_priority=True)
        if not started:
            return []

        started_set = set(started)
        for row in self._mod_rows:
            if row["wid"] in started_set:
                row["status_item"].setText(self._tr.tr("mod_subscribing"))
                row["status_item"].setForeground(QColor("#C6D0DF"))
                row["btn_update"].setEnabled(False)

        self.lbl_mod_status.setText(self._tr.tr("mod_download_started_bar", count=len(started)))
        self.lbl_mod_status.setStyleSheet("color: #C6D0DF; font-size: 11.5px;")
        self.lbl_mod_status.setVisible(True)
        return started

    def _on_steam_download_progress(
        self, wid: str, state: int, dl_bytes: int, total_bytes: int
    ) -> None:
        for row in self._mod_rows:
            if row["wid"] == wid:
                row["status_item"].setText(self._format_dl_text(state, dl_bytes, total_bytes))
                row["status_item"].setForeground(QColor("#C6D0DF"))
                row["btn_update"].setEnabled(False)
                break

    def _on_steam_mod_finished(self, wid: str, ok: bool) -> None:
        for row in self._mod_rows:
            if row["wid"] == wid:
                row["btn_update"].setEnabled(True)
                if ok:
                    row["is_installed"] = True
                    row["outdated"] = False
                    row["cb"].setChecked(False)
                    row["status_item"].setText(self._tr.tr("mod_installed"))
                    row["status_item"].setForeground(QColor("#6CC79E"))
                    row["btn_update"].setText(self._tr.tr("btn_update_one"))
                    row["btn_update"].setProperty("class", "FlatOutlineBtn")
                    row["btn_update"].setStyleSheet("padding: 3px 7px; font-size: 11px;")
                    row["btn_update"].style().unpolish(row["btn_update"])
                    row["btn_update"].style().polish(row["btn_update"])
                    self.mods_changed.emit()
                    if (
                        self._server is not None
                        and self._mod_rows
                        and all(r["is_installed"] and not r["outdated"] for r in self._mod_rows)
                    ):
                        if mark_server_downloaded(self._settings, self._server):
                            save_settings(self._settings)
                            self._update_download_button()
                            self.downloaded_changed.emit()
                else:
                    row["status_item"].setText(self._tr.tr("mod_check_error"))
                    row["status_item"].setForeground(QColor("#FF6B81"))
                break

    def _update_single_mod(self, row_idx: int) -> None:
        if not (0 <= row_idx < len(self._mod_rows)):
            return
        wid = self._mod_rows[row_idx]["wid"]
        if wid:
            self._start_native_downloads([wid])

    def _update_selected_mods(self) -> None:
        selected_rows = [r for r in self._mod_rows if r["wid"] and r["cb"].isChecked()]
        if not selected_rows:
            ModernMessageDialog.show_info(
                self.window(),
                self._tr.tr("mod_update_started_title"),
                self._tr.tr("mod_none_selected"),
                self._tr,
                self._settings,
            )
            return
        self._start_native_downloads([r["wid"] for r in selected_rows])

    # ===== Server Discord Link =====

    def _effective_discord_url(self) -> str:
        if self._server is None:
            return ""
        custom = str(self._settings.server_discords.get(self._server.address) or "").strip()
        if custom:
            return custom
        if self._server.discord_url:
            return self._server.discord_url
        return extract_discord_url(self._server.name)

    def _update_discord_button(self) -> None:
        self.btn_discord.setText(self._tr.tr("btn_server_discord"))
        url = self._effective_discord_url()
        if url:
            has_custom = bool(
                self._server
                and str(self._settings.server_discords.get(self._server.address) or "").strip()
            )
            display_url = f"{url}  [{self._discord_source}]" if (self._discord_source and not has_custom) else url
            self.btn_discord.setToolTip(self._tr.tr("tip_server_discord_open", url=display_url))
        else:
            self.btn_discord.setToolTip(self._tr.tr("tip_server_discord_set"))

    def _resolve_server_discord_from_mods(self) -> None:
        """Auto-discover server Discord link from local mod.cpp or Steam Workshop mod descriptions."""
        if self._server is None or self._effective_discord_url():
            return

        # 1. Instant local check: mod.cpp / meta.cpp on installed server mods
        local_url, local_src = resolve_discord_from_local_mods(self._server, self._installed_mods)
        if local_url:
            self._server.discord_url = local_url
            self._discord_source = local_src
            self._update_discord_button()
            return

        # 2. Cached Workshop result for this session
        cached = get_cached_discord(self._server.address)
        if cached is not None:
            c_url, c_src = cached
            if c_url:
                self._server.discord_url = c_url
                self._discord_source = c_src
                self._update_discord_button()
            return

        # 3. Asynchronous Steam Workshop description lookup (works before downloading any mod)
        if any(wid.strip().isdigit() for wid in self._server.mod_ids):
            self._discord_worker = ServerDiscordResolveWorker(self._server, self)
            self._discord_worker.resolved.connect(self._on_discord_resolved)
            self._discord_worker.start()

    def _on_discord_resolved(self, server_address: str, url: str, source: str) -> None:
        if self._server is None or self._server.address != server_address or not url:
            return
        if not self._server.discord_url:
            self._server.discord_url = url
            self._discord_source = source
            if self._server.address in self._settings.downloaded_servers:
                self._settings.downloaded_servers[self._server.address] = build_downloaded_server_record(
                    self._server
                )
                save_settings(self._settings)
            self._update_discord_button()

    def _on_discord_clicked(self) -> None:
        if self._server is None:
            return
        url = self._effective_discord_url()
        if url:
            webbrowser.open(url)
        else:
            self._open_discord_dialog()

    def _open_discord_dialog(self) -> None:
        if self._server is None:
            return
        current = self._effective_discord_url()
        dlg = ServerDiscordDialog(
            server_name=self._server.name,
            current_url=current,
            tr=self._tr,
            settings=self._settings,
            parent=self.window(),
        )
        if dlg.exec() != ServerDiscordDialog.DialogCode.Accepted:
            return
        if dlg.cleared:
            self._settings.server_discords.pop(self._server.address, None)
        else:
            self._settings.server_discords[self._server.address] = dlg.result_url
        save_settings(self._settings)
        self._update_discord_button()
        if dlg.open_after_save and dlg.result_url:
            webbrowser.open(dlg.result_url)

    # ===== Downloaded Server & Overlap-Aware Removal =====

    def _is_downloaded(self) -> bool:
        return (
            self._server is not None
            and self._server.address in self._settings.downloaded_servers
        )

    def refresh_downloaded_state(self) -> None:
        """Refresh the download/remove server button if downloaded state changed externally."""
        self._update_download_button()

    def _update_download_button(self) -> None:
        is_dl = self._is_downloaded()
        cls = "SubscribedBtn" if is_dl else "FlatOutlineBtn"
        if self.btn_download_server.property("class") != cls:
            self.btn_download_server.setProperty("class", cls)
            self.btn_download_server.style().unpolish(self.btn_download_server)
            self.btn_download_server.style().polish(self.btn_download_server)
        self.btn_download_server.setIcon(svg_icon("download_check" if is_dl else "download", 14))
        self.btn_download_server.setText(
            self._tr.tr("btn_remove_downloaded" if is_dl else "btn_download_server")
        )
        self.btn_download_server.setToolTip(
            self._tr.tr("tip_remove_downloaded" if is_dl else "tip_download_server")
        )

    def _build_remove_plan(self, rescan: bool = False) -> RemoveServerPlan:
        assert self._server is not None
        if rescan and self._rescan_mods_provider is not None:
            self._installed_mods = list(self._rescan_mods_provider())
        live_list = self._live_servers_provider() if self._live_servers_provider else []
        if live_list:
            if sync_downloaded_servers_with_live(self._settings, live_list):
                save_settings(self._settings)
        live_by_addr = {s.address: s for s in live_list}
        live_by_addr[self._server.address] = self._server
        return analyze_server_removal(
            target_address=self._server.address,
            target_server=self._server,
            downloaded_servers=self._settings.downloaded_servers,
            installed_mods=self._installed_mods,
            live_servers_by_addr=live_by_addr,
        )

    def _on_download_server_clicked(self) -> None:
        if self._server is None:
            return
        if not self._is_downloaded():
            self._download_current_server()
        else:
            self._remove_downloaded_server()

    def _download_current_server(self) -> None:
        if self._server is None:
            return
        pending_wids = [
            r["wid"] for r in self._mod_rows if r["wid"] and (not r["is_installed"] or r["outdated"])
        ]
        if pending_wids:
            started = self._start_native_downloads(pending_wids)
            if not started:
                return
            mark_server_downloaded(self._settings, self._server)
            save_settings(self._settings)
            self._update_download_button()
            self.lbl_mod_status.setText(
                self._tr.tr(
                    "status_downloading_server",
                    server=self._server.name,
                    count=len(started),
                )
            )
            self.lbl_mod_status.setVisible(True)
            self.downloaded_changed.emit()
            return

        mark_server_downloaded(self._settings, self._server)
        save_settings(self._settings)
        self._update_download_button()
        self.lbl_mod_status.setText(
            self._tr.tr(
                "status_downloaded_server",
                server=self._server.name,
                mods=max(len(self._server.mods), len(self._server.mod_ids)),
            )
        )
        self.lbl_mod_status.setVisible(True)
        self.downloaded_changed.emit()

    def _remove_downloaded_server(self) -> None:
        if self._server is None:
            return
        srv = self._server
        plan = self._build_remove_plan(rescan=False)
        dlg = RemoveDownloadedServerDialog(
            plan=plan,
            tr=self._tr,
            recheck_fn=lambda: self._build_remove_plan(rescan=True),
            settings=self._settings,
            parent=self.window(),
        )
        if dlg.exec() != RemoveDownloadedServerDialog.DialogCode.Accepted:
            return
        if dlg.chosen_action == RemoveDownloadedServerDialog.ACTION_CANCEL:
            return

        # Remove server from downloaded list
        self._settings.downloaded_servers.pop(srv.address, None)
        save_settings(self._settings)
        self._update_download_button()
        self.downloaded_changed.emit()

        if dlg.chosen_action == RemoveDownloadedServerDialog.ACTION_REMOVE_ONLY:
            ModernMessageDialog.show_info(
                self.window(),
                self._tr.tr("dlg_unsub_srv_title"),
                self._tr.tr("dlg_unsub_srv_done_only", server=srv.name),
                self._tr,
                self._settings,
            )
            return

        # ACTION_REMOVE_AND_DELETE: unsubscribe & delete ONLY selected non-overlapping mods
        selected = dlg.selected_mods_to_delete()
        wids_to_unsub = [m.mod_id for m in selected if m.mod_id]
        if wids_to_unsub and self._steam is not None:
            if self._steam.ensure_connected(self._settings.dayz_path):
                self._steam.unsubscribe_items(wids_to_unsub)

        deleted_count = 0
        for entry in selected:
            if entry.installed_mod is not None:
                ok, _err = delete_mod_from_disk(entry.installed_mod.path, self._settings.dayz_path)
                if ok:
                    deleted_count += 1
            elif entry.mod_id:
                deleted_count += 1

        if self._rescan_mods_provider is not None:
            self._installed_mods = list(self._rescan_mods_provider())
        self._populate_mods()
        self.mods_changed.emit()

        kept_count = len(dlg.plan.shared_mods)
        ModernMessageDialog.show_info(
            self.window(),
            self._tr.tr("dlg_unsub_srv_title"),
            self._tr.tr(
                "dlg_unsub_srv_done",
                server=srv.name,
                deleted=deleted_count,
                kept=kept_count,
            ),
            self._tr,
            self._settings,
        )

    def _copy_ip(self) -> None:
        if self._server is None:
            return
        QApplication.clipboard().setText(self._server.address)
        self.btn_copy.setText(self._tr.tr("dlg_copied"))
        QTimer.singleShot(1400, lambda: self.btn_copy.setText(self._tr.tr("dlg_copy_ip")))

    def _on_play(self) -> None:
        if self._server is not None:
            self.play_requested.emit(self._server)

    def _query_live_a2s(self) -> None:
        if self._server is None:
            return
        self.btn_a2s.setEnabled(False)
        self._a2s_worker = SingleServerA2SWorker(
            self._server.ip, self._server.port, self._server.query_port, self
        )
        self._a2s_worker.result_ready.connect(self._on_a2s_ready)
        self._a2s_worker.start()

    def _on_a2s_ready(self, res: Optional[A2SResult], detected_qp: int) -> None:
        self.btn_a2s.setEnabled(True)
        if self._server is None:
            return
        if res is None:
            self.val_ping.setText("Timeout")
            return
        self._server.query_port = detected_qp
        self._server.ping = res.ping_ms
        self._server.online = True
        if res.name:
            self._server.name = res.name
            if not self._server.discord_url:
                self._server.discord_url = extract_discord_url(res.name)
        if res.max_players > 0:
            self._server.players = res.players
            self._server.max_players = res.max_players
        if res.version:
            self._server.version = res.version
        if res.time_str:
            self._server.time = res.time_str
        self._server.third_person = res.third_person
        self._server.password = res.password
        if res.rules_received:
            self._server.mods = [m[0] for m in res.mods]
            self._server.mod_ids = [m[1] for m in res.mods]
            self._server.modded = bool(res.mods)
        elif res.mods:
            self._server.mods = [m[0] for m in res.mods]
            self._server.mod_ids = [m[1] for m in res.mods]
            self._server.modded = True

        # Keep cached downloaded-server snapshot in sync if this server is downloaded
        if self._server.address in self._settings.downloaded_servers:
            self._settings.downloaded_servers[self._server.address] = build_downloaded_server_record(
                self._server
            )
            save_settings(self._settings)

        self._render_header_meta()
        self._populate_mods()
        self._resolve_server_discord_from_mods()
        self.server_updated.emit(self._server)

    def stop_workers(self) -> None:
        for w in list(self._check_workers):
            if w.isRunning():
                try:
                    w.checked.disconnect()
                    w.failed.disconnect()
                except Exception:
                    pass
                w.setParent(None)
                w.finished.connect(w.deleteLater)
        self._check_workers.clear()
        if self._a2s_worker is not None and self._a2s_worker.isRunning():
            try:
                self._a2s_worker.result_ready.disconnect()
            except Exception:
                pass
            self._a2s_worker.setParent(None)
            self._a2s_worker.finished.connect(self._a2s_worker.deleteLater)
            self._a2s_worker = None
        if self._discord_worker is not None and self._discord_worker.isRunning():
            try:
                self._discord_worker.resolved.disconnect()
            except Exception:
                pass
            self._discord_worker.setParent(None)
            self._discord_worker.finished.connect(self._discord_worker.deleteLater)
            self._discord_worker = None

    def retranslate(self, tr: Translator) -> None:
        self._tr = tr
        self.btn_back.setText(tr.tr("btn_back_servers"))
        self.btn_copy.setText(tr.tr("dlg_copy_ip"))
        self.btn_a2s.setText(tr.tr("dlg_refresh_a2s"))
        self.btn_play.setText(tr.tr("dlg_play"))
        self._update_discord_button()
        self._update_download_button()

        self.k_addr.setText(f"{tr.tr('label_address')}:")
        self.k_qport.setText(f"{tr.tr('label_query_port')}:")
        self.k_map.setText(f"{tr.tr('label_map')}:")
        self.k_players.setText(f"{tr.tr('label_players')}:")
        self.k_ver.setText(f"{tr.tr('label_version')}:")
        self.k_time.setText(f"{tr.tr('label_time')}:")
        self.k_ping.setText(f"{tr.tr('label_ping')}:")
        self.k_persp.setText(f"{tr.tr('label_perspective')}:")

        self.cb_select_all.setText(tr.tr("btn_select_all"))
        self.btn_check_all.setText(tr.tr("btn_check_updates"))
        self.btn_update_selected.setText(tr.tr("btn_update_selected"))
        self.mods_table.setHorizontalHeaderLabels(
            ["", tr.tr("mods_col_name"), tr.tr("mods_col_status"), tr.tr("mods_col_actions")]
        )
        if self._server is not None:
            self._render_header_meta()
            self._populate_mods()
