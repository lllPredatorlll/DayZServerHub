"""Mods tab displaying installed Steam Workshop (221100) and local DayZ mods with resizable columns & update checks."""

from __future__ import annotations

from datetime import datetime
from typing import Callable, Dict, List, Optional

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from dayzhub.config import detect_workshop_dir, save_settings
from dayzhub.i18n import Translator
from dayzhub.models import LauncherSettings, ModInfo, ServerInfo
from dayzhub.services.mod_manager import (
    ModUpdateCheckWorker,
    delete_mod_from_disk,
    open_in_explorer,
    open_workshop_item,
)
from dayzhub.services.server_subscriptions import (
    UnusedModsPlan,
    analyze_unused_mods,
    sync_downloaded_servers_with_live,
)
from dayzhub.services.steam_workshop import (
    STATE_DOWNLOADING,
    STATE_DOWNLOAD_PENDING,
    STATE_NEEDS_UPDATE,
    SteamWorkshopClient,
    format_bytes_short,
)
from dayzhub.ui.dialogs import CleanupUnusedModsDialog, ModernMessageDialog
from dayzhub.ui.theme import svg_icon


class ModsView(QWidget):
    """Installed Steam Workshop and local @mod manager tab with resizable columns & update checker."""

    refresh_requested = Signal()
    column_widths_changed = Signal(dict)
    steam_required_error = Signal()

    DEFAULT_WIDTHS = {1: 125, 2: 90, 3: 175, 4: 452}

    def __init__(
        self,
        tr: Translator,
        settings: Optional[LauncherSettings] = None,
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
        self._mods: List[ModInfo] = []
        self._dayz_path: str = ""
        self._remote_info: Dict[str, dict] = {}
        self._dl_status: Dict[str, str] = {}
        self._workers: List[ModUpdateCheckWorker] = []
        self._restoring_widths: bool = False
        self._sort_col: int = 0
        self._sort_order: Qt.SortOrder = Qt.SortOrder.AscendingOrder

        if self._steam is not None:
            self._steam.download_progress.connect(self._on_steam_download_progress)
            self._steam.mod_finished.connect(self._on_steam_mod_finished)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 12)
        layout.setSpacing(10)

        # Toolbar
        top_bar = QHBoxLayout()
        top_bar.setSpacing(8)

        self.search_input = QLineEdit(self)
        self.search_input.setClearButtonEnabled(True)
        self.search_input.setMinimumWidth(170)
        self.search_input.setMaximumWidth(250)
        self.search_input.textChanged.connect(self._render_table)
        top_bar.addWidget(self.search_input)

        self.lbl_summary = QLabel(self)
        self.lbl_summary.setStyleSheet("color: #848D9D; font-size: 12px; padding-left: 4px;")
        top_bar.addWidget(self.lbl_summary)
        top_bar.addStretch(1)

        self.btn_cleanup_unused = QPushButton(self)
        self.btn_cleanup_unused.setProperty("class", "DangerOutlineBtn")
        self.btn_cleanup_unused.setIcon(svg_icon("trash", 14))
        self.btn_cleanup_unused.setIconSize(QSize(14, 14))
        self.btn_cleanup_unused.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_cleanup_unused.clicked.connect(self._cleanup_unused_mods)
        top_bar.addWidget(self.btn_cleanup_unused)

        self.btn_check_updates = QPushButton(self)
        self.btn_check_updates.setProperty("class", "CrimsonBtn")
        self.btn_check_updates.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_check_updates.clicked.connect(self._check_all_updates)
        top_bar.addWidget(self.btn_check_updates)

        self.btn_open_folder = QPushButton(self)
        self.btn_open_folder.setProperty("class", "FlatOutlineBtn")
        self.btn_open_folder.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_open_folder.clicked.connect(self._open_workshop_folder)
        top_bar.addWidget(self.btn_open_folder)

        self.btn_refresh = QPushButton(self)
        self.btn_refresh.setProperty("class", "FlatOutlineBtn")
        self.btn_refresh.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_refresh.clicked.connect(self.refresh_requested.emit)
        top_bar.addWidget(self.btn_refresh)

        layout.addLayout(top_bar)

        # Empty-state banner
        self.lbl_empty = QLabel(self)
        self.lbl_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_empty.setStyleSheet("color: #778090; font-size: 13px; padding: 48px;")
        self.lbl_empty.setVisible(False)
        layout.addWidget(self.lbl_empty)

        # Table: Mod Name stretches with window width, middle cols resizable, Actions pinned right
        self.table = QTableWidget(0, 5, self)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(42)

        hh = self.table.horizontalHeader()
        hh.setHighlightSections(False)
        hh.setStretchLastSection(False)
        hh.setMinimumSectionSize(60)
        hh.setSectionsClickable(True)
        hh.setSortIndicatorShown(True)
        hh.setSortIndicator(self._sort_col, self._sort_order)
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        hh.setSectionResizeMode(3, QHeaderView.ResizeMode.Interactive)
        hh.setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        hh.sectionResized.connect(self._on_section_resized)
        hh.sectionClicked.connect(self._on_header_clicked)

        layout.addWidget(self.table, 1)
        self.apply_column_widths({})
        self.retranslate(tr)

    def apply_column_widths(self, saved: Optional[Dict[str, int]]) -> None:
        self._restoring_widths = True
        try:
            widths = saved or {}
            for col, default_w in self.DEFAULT_WIDTHS.items():
                if col == 4:
                    self.table.setColumnWidth(col, default_w)
                else:
                    w = widths.get(str(col), default_w)
                    self.table.setColumnWidth(col, max(60, min(420, int(w))))
        finally:
            self._restoring_widths = False

    def export_column_widths(self) -> Dict[str, int]:
        return {str(col): self.table.columnWidth(col) for col in (1, 2, 3)}

    def _on_section_resized(self, _col: int, _old: int, _new: int) -> None:
        if not self._restoring_widths:
            self.column_widths_changed.emit(self.export_column_widths())

    def _on_header_clicked(self, col: int) -> None:
        hh = self.table.horizontalHeader()
        if col == 4:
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
            self._sort_order = (
                Qt.SortOrder.DescendingOrder if col == 2 else Qt.SortOrder.AscendingOrder
            )
        hh.setSortIndicator(self._sort_col, self._sort_order)
        self._render_table()

    def _compute_mod_status(self, mod: ModInfo) -> tuple[int, bool, str, QColor]:
        """Return (sort_rank, is_outdated, status_text, status_color) for a mod."""
        is_outdated = False
        st = (
            self._steam.get_item_state(mod.workshop_id)
            if (mod.workshop_id and self._steam is not None and self._steam.is_connected)
            else 0
        )
        if mod.workshop_id in self._dl_status:
            return 0, False, self._dl_status[mod.workshop_id], QColor("#C6D0DF")
        if st & (STATE_DOWNLOADING | STATE_DOWNLOAD_PENDING):
            dl, tot = self._steam.get_item_download_info(mod.workshop_id) if self._steam else (0, 0)
            return 0, False, self._format_dl_text(st, dl, tot), QColor("#C6D0DF")
        if st & STATE_NEEDS_UPDATE:
            return 1, True, self._tr.tr("mod_needs_update_steam"), QColor("#F0A47B")

        remote = self._remote_info.get(mod.workshop_id)
        if remote and int(remote.get("time_updated") or 0) > 0:
            remote_ts = int(remote["time_updated"])
            local_ts = mod.effective_updated_ts
            if local_ts > 0 and remote_ts > local_ts + 300:
                is_outdated = True
                date_str = datetime.fromtimestamp(remote_ts).strftime("%d.%m.%Y")
                return 1, is_outdated, self._tr.tr("mod_update_avail", date=date_str), QColor("#F0A47B")
            return 3, False, self._tr.tr("mod_up_to_date"), QColor("#38E8B0")

        if mod.is_valid:
            return 3, False, self._tr.tr("mods_status_ok", pbos=mod.pbo_count), QColor("#38E8B0")
        return 2, False, self._tr.tr("mods_status_warn"), QColor("#F2C057")

    def set_mods(self, mods: List[ModInfo], dayz_path: str) -> None:
        self._mods = list(mods)
        self._dayz_path = dayz_path
        self._render_table()

    def _open_workshop_folder(self) -> None:
        ws = detect_workshop_dir(self._dayz_path)
        if ws and ws.is_dir():
            open_in_explorer(str(ws))
        elif self._dayz_path:
            open_in_explorer(self._dayz_path)

    def _cleanup_worker(self, worker: ModUpdateCheckWorker) -> None:
        if worker in self._workers:
            self._workers.remove(worker)
        worker.deleteLater()

    def stop_workers(self) -> None:
        for w in list(self._workers):
            if w.isRunning():
                w.requestInterruption()
                w.wait(400)
        self._workers.clear()

    def _check_all_updates(self) -> None:
        ids = [m.workshop_id for m in self._mods if m.workshop_id]
        if not ids:
            return
        self.btn_check_updates.setEnabled(False)
        worker = ModUpdateCheckWorker(ids, self)
        worker.checked.connect(self._on_updates_checked)
        worker.failed.connect(lambda _err: self.btn_check_updates.setEnabled(True))
        worker.finished.connect(lambda w=worker: self._cleanup_worker(w))
        self._workers.append(worker)
        worker.start()

    def _check_single_update(self, wid: str) -> None:
        if not wid:
            return
        worker = ModUpdateCheckWorker([wid], self)
        worker.checked.connect(self._on_updates_checked)
        worker.finished.connect(lambda w=worker: self._cleanup_worker(w))
        self._workers.append(worker)
        worker.start()

    def _on_updates_checked(self, details: Dict[str, dict]) -> None:
        self.btn_check_updates.setEnabled(True)
        self._remote_info.update(details)
        self._render_table()

    def _format_total_size(self, mods: List[ModInfo]) -> str:
        total = float(sum(m.size_bytes for m in mods))
        for unit in ("B", "KB", "MB", "GB"):
            if total < 1024.0 or unit == "GB":
                return f"{total:.1f} {unit}" if unit != "B" else f"{int(total)} B"
            total /= 1024.0
        return f"{total:.1f} GB"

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

    def _update_single_mod(self, wid: str) -> None:
        if not wid:
            return
        if self._steam is None or not self._steam.ensure_connected(self._dayz_path):
            self.steam_required_error.emit()
            return
        started = self._steam.subscribe_and_download([wid], high_priority=True)
        if started:
            self._dl_status[wid] = self._tr.tr("mod_subscribing")
            self._update_row_status_inplace(wid, self._dl_status[wid], QColor("#C6D0DF"))

    def _on_steam_download_progress(
        self, wid: str, state: int, dl_bytes: int, total_bytes: int
    ) -> None:
        txt = self._format_dl_text(state, dl_bytes, total_bytes)
        self._dl_status[wid] = txt
        self._update_row_status_inplace(wid, txt, QColor("#C6D0DF"))

    def _on_steam_mod_finished(self, wid: str, ok: bool) -> None:
        self._dl_status.pop(wid, None)
        if ok:
            self._update_row_status_inplace(wid, self._tr.tr("mod_up_to_date"), QColor("#38E8B0"))
        else:
            self._update_row_status_inplace(wid, self._tr.tr("mod_check_error"), QColor("#FF6B81"))

    def _update_row_status_inplace(self, wid: str, text: str, color: QColor) -> None:
        for row in range(self.table.rowCount()):
            id_item = self.table.item(row, 1)
            if id_item is not None and id_item.text() == wid:
                st_item = self.table.item(row, 3)
                if st_item is not None:
                    st_item.setText(text)
                    st_item.setForeground(color)
                break

    def _render_table(self) -> None:
        q = self.search_input.text().strip().lower()
        filtered = [
            m
            for m in self._mods
            if not q or q in m.name.lower() or q in m.workshop_id.lower() or q in m.path.lower()
        ]

        self.lbl_summary.setText(
            self._tr.tr("mods_summary", count=len(filtered), size=self._format_total_size(filtered))
        )

        is_empty = len(self._mods) == 0
        self.lbl_empty.setVisible(is_empty)
        self.table.setVisible(not is_empty)
        if is_empty:
            return

        # Cleanly detach & hide any previous cell widgets to prevent Qt ghosting at (0, 0)
        for old_row in range(self.table.rowCount()):
            old_w = self.table.cellWidget(old_row, 4)
            if old_w is not None:
                self.table.removeCellWidget(old_row, 4)
                old_w.hide()
                old_w.setParent(None)
                old_w.deleteLater()
        self.table.clearContents()
        self.table.setRowCount(0)

        # Compute status once and sort using typed column keys (safe with cellWidget rows)
        rows_data = [(mod, self._compute_mod_status(mod)) for mod in filtered]
        reverse = self._sort_order == Qt.SortOrder.DescendingOrder
        if self._sort_col == 0:
            rows_data.sort(key=lambda item: item[0].name.lower(), reverse=reverse)
        elif self._sort_col == 1:
            rows_data.sort(
                key=lambda item: (
                    (0, int(item[0].workshop_id))
                    if item[0].workshop_id.isdigit()
                    else (1, item[0].name.lower())
                ),
                reverse=reverse,
            )
        elif self._sort_col == 2:
            rows_data.sort(
                key=lambda item: (item[0].size_bytes, item[0].name.lower()),
                reverse=reverse,
            )
        elif self._sort_col == 3:
            rows_data.sort(
                key=lambda item: (item[1][0], item[1][2].lower(), item[0].name.lower()),
                reverse=reverse,
            )

        self.table.setRowCount(len(rows_data))
        for row, (mod, (_rank, is_outdated, status_txt, status_color)) in enumerate(rows_data):
            name_item = QTableWidgetItem(mod.name)
            name_item.setToolTip(mod.path)
            self.table.setItem(row, 0, name_item)

            id_item = QTableWidgetItem(mod.workshop_id or "Local")
            id_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row, 1, id_item)

            size_item = QTableWidgetItem(mod.size_human)
            size_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row, 2, size_item)

            status_item = QTableWidgetItem(status_txt)
            status_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            status_item.setForeground(status_color)
            self.table.setItem(row, 3, status_item)

            # Action buttons container (all actions run natively inside DayZServerHub)
            act_widget = QWidget()
            act_widget.setStyleSheet("background: transparent;")
            act_layout = QHBoxLayout(act_widget)
            act_layout.setContentsMargins(6, 4, 6, 4)
            act_layout.setSpacing(5)

            if mod.workshop_id:
                btn_chk = QPushButton(self._tr.tr("btn_check_one"), act_widget)
                btn_chk.setProperty("class", "FlatOutlineBtn")
                btn_chk.setStyleSheet("padding: 3px 7px; font-size: 11px;")
                btn_chk.setCursor(Qt.CursorShape.PointingHandCursor)
                btn_chk.clicked.connect(lambda _=False, wid=mod.workshop_id: self._check_single_update(wid))
                act_layout.addWidget(btn_chk)

                btn_upd = QPushButton(self._tr.tr("btn_update_one"), act_widget)
                btn_upd.setProperty("class", "CrimsonBtn" if is_outdated else "FlatOutlineBtn")
                btn_upd.setStyleSheet("padding: 3px 7px; font-size: 11px;")
                btn_upd.setCursor(Qt.CursorShape.PointingHandCursor)
                btn_upd.clicked.connect(lambda _=False, wid=mod.workshop_id: self._update_single_mod(wid))
                act_layout.addWidget(btn_upd)

                btn_steam = QPushButton(self._tr.tr("btn_steam_link"), act_widget)
                btn_steam.setProperty("class", "FlatOutlineBtn")
                btn_steam.setIcon(svg_icon("external_link", 12))
                btn_steam.setIconSize(QSize(12, 12))
                btn_steam.setToolTip(self._tr.tr("tip_steam_link"))
                btn_steam.setStyleSheet("padding: 3px 7px; font-size: 11px;")
                btn_steam.setCursor(Qt.CursorShape.PointingHandCursor)
                btn_steam.clicked.connect(lambda _=False, wid=mod.workshop_id: open_workshop_item(wid))
                act_layout.addWidget(btn_steam)
            else:
                act_layout.addStretch(1)

            btn_dir = QPushButton(self._tr.tr("mods_open_dir"), act_widget)
            btn_dir.setProperty("class", "FlatOutlineBtn")
            btn_dir.setStyleSheet("padding: 3px 7px; font-size: 11px;")
            btn_dir.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_dir.clicked.connect(lambda _=False, p=mod.path: open_in_explorer(p))
            act_layout.addWidget(btn_dir)

            btn_del = QPushButton(self._tr.tr("btn_delete_mod"), act_widget)
            btn_del.setProperty("class", "DangerOutlineBtn")
            btn_del.setIcon(svg_icon("trash", 12))
            btn_del.setIconSize(QSize(12, 12))
            btn_del.setToolTip(self._tr.tr("tip_delete_mod"))
            btn_del.setStyleSheet("padding: 3px 7px; font-size: 11px;")
            btn_del.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_del.clicked.connect(lambda _=False, m=mod: self._delete_mod(m))
            act_layout.addWidget(btn_del)

            self.table.setCellWidget(row, 4, act_widget)

        self.table.updateGeometries()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.table.updateGeometries()

    def _delete_mod(self, mod: ModInfo) -> None:
        """Ask for confirmation, unsubscribe from Steam Workshop (if applicable), and delete mod files."""
        if mod.workshop_id:
            confirm_msg = self._tr.tr(
                "dlg_del_mod_confirm_ws",
                name=mod.name,
                wid=mod.workshop_id,
                size=mod.size_human,
            )
        else:
            confirm_msg = self._tr.tr(
                "dlg_del_mod_confirm_local",
                name=mod.name,
                size=mod.size_human,
            )

        if not ModernMessageDialog.ask_confirm(
            self.window(),
            self._tr.tr("dlg_del_mod_title"),
            confirm_msg,
            self._tr,
            self._settings,
        ):
            return

        unsub_sent = False
        if mod.workshop_id and self._steam is not None:
            if self._steam.ensure_connected(self._dayz_path):
                unsub_sent = self._steam.unsubscribe_items([mod.workshop_id]) > 0

        ok, err = delete_mod_from_disk(mod.path, self._dayz_path)
        self.refresh_requested.emit()

        if not ok:
            ModernMessageDialog.show_info(
                self.window(),
                self._tr.tr("dlg_del_mod_title"),
                self._tr.tr("dlg_del_mod_err", name=mod.name, error=err),
                self._tr,
                self._settings,
            )
            return

        if mod.workshop_id:
            msg_key = "dlg_del_mod_ok" if unsub_sent else "dlg_del_mod_ok_no_steam"
        else:
            msg_key = "dlg_del_mod_ok_local"
        ModernMessageDialog.show_info(
            self.window(),
            self._tr.tr("dlg_del_mod_title"),
            self._tr.tr(msg_key, name=mod.name),
            self._tr,
            self._settings,
        )

    def _build_unused_mods_plan(self, rescan: bool = False) -> UnusedModsPlan:
        if rescan and self._rescan_mods_provider is not None:
            self._mods = list(self._rescan_mods_provider())

        live_list = self._live_servers_provider() if self._live_servers_provider else []
        if self._settings is not None and live_list:
            if sync_downloaded_servers_with_live(self._settings, live_list):
                save_settings(self._settings)

        live_by_addr = {s.address: s for s in live_list}
        steam_ids: List[str] = []
        if self._steam is not None and self._steam.is_connected:
            steam_ids = self._steam.get_subscribed_ids()

        dl_servers = self._settings.downloaded_servers if self._settings is not None else {}
        return analyze_unused_mods(
            downloaded_servers=dl_servers,
            installed_mods=self._mods,
            steam_subscribed_ids=steam_ids,
            live_servers_by_addr=live_by_addr,
        )

    def _cleanup_unused_mods(self) -> None:
        """Open confirmation dialog to unsubscribe/delete mods not present in any downloaded server."""
        plan = self._build_unused_mods_plan(rescan=False)
        dlg = CleanupUnusedModsDialog(
            plan=plan,
            tr=self._tr,
            recheck_fn=lambda: self._build_unused_mods_plan(rescan=True),
            settings=self._settings,
            parent=self.window(),
        )
        if dlg.exec() != CleanupUnusedModsDialog.DialogCode.Accepted:
            return
        if dlg.chosen_action == CleanupUnusedModsDialog.ACTION_CANCEL:
            return

        selected = dlg.selected_mods()
        if not selected:
            return

        wids_to_unsub = [m.mod_id for m in selected if m.mod_id]
        unsub_count = 0
        if wids_to_unsub and self._steam is not None:
            if self._steam.ensure_connected(self._dayz_path):
                unsub_count = self._steam.unsubscribe_items(wids_to_unsub)

        kept_count = len(dlg.plan.kept_mods)
        if dlg.chosen_action == CleanupUnusedModsDialog.ACTION_UNSUB_ONLY:
            self.refresh_requested.emit()
            ModernMessageDialog.show_info(
                self.window(),
                self._tr.tr("dlg_cleanup_title"),
                self._tr.tr("dlg_cleanup_done_unsub", unsub=unsub_count, kept=kept_count),
                self._tr,
                self._settings,
            )
            return

        deleted_count = 0
        for entry in selected:
            if entry.installed_mod is not None:
                ok, _err = delete_mod_from_disk(entry.installed_mod.path, self._dayz_path)
                if ok:
                    deleted_count += 1
            elif entry.mod_id and unsub_count > 0:
                deleted_count += 1

        self.refresh_requested.emit()
        ModernMessageDialog.show_info(
            self.window(),
            self._tr.tr("dlg_cleanup_title"),
            self._tr.tr(
                "dlg_cleanup_done_delete",
                deleted=deleted_count,
                unsub=unsub_count,
                kept=kept_count,
            ),
            self._tr,
            self._settings,
        )

    def retranslate(self, tr: Translator) -> None:
        self._tr = tr
        self.search_input.setPlaceholderText(tr.tr("mods_search_placeholder"))
        self.btn_cleanup_unused.setText(tr.tr("mods_cleanup_unused"))
        self.btn_cleanup_unused.setToolTip(tr.tr("tip_mods_cleanup_unused"))
        self.btn_check_updates.setText(tr.tr("mods_check_updates"))
        self.btn_refresh.setText(tr.tr("mods_refresh"))
        self.btn_open_folder.setText(tr.tr("mods_open_folder"))
        self.lbl_empty.setText(tr.tr("mods_empty"))
        self.table.setHorizontalHeaderLabels(
            [
                tr.tr("mods_col_name"),
                tr.tr("mods_col_id"),
                tr.tr("mods_col_size"),
                tr.tr("mods_col_status"),
                tr.tr("mods_col_actions"),
            ]
        )
        self._render_table()
