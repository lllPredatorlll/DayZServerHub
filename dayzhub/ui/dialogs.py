"""Modern frameless resizable dark-ash modal dialogs with remembered window sizes and mod updater."""

from __future__ import annotations

from datetime import datetime
from typing import Callable, Dict, List, Optional, Tuple

from PySide6.QtCore import QEvent, QObject, QPoint, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QMouseEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QDialog,
    QFormLayout,
    QFrame,
    QGraphicsDropShadowEffect,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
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
    ModReadinessEntry,
    ModUpdateCheckWorker,
    ServerModsCheckResult,
    diff_server_mod_lists,
    evaluate_server_mods_readiness,
    index_mods_by_id_and_name,
    open_workshop_item,
)
from dayzhub.services.server_fetcher import SingleServerA2SWorker, normalize_discord_url
from dayzhub.services.server_subscriptions import (
    RemoveServerPlan,
    SubscribedModAnalysis,
    UnusedModsPlan,
    format_size_bytes,
)
from dayzhub.services.steam_workshop import (
    STATE_DOWNLOADING,
    STATE_DOWNLOAD_PENDING,
    STATE_INSTALLED,
    STATE_NEEDS_UPDATE,
    SteamWorkshopClient,
    format_bytes_short,
)
from dayzhub.ui.theme import svg_icon, svg_pixmap


class _DialogTitleBar(QWidget):
    """Custom frameless title bar for all modal dialogs (no Windows title bar)."""

    def __init__(self, title: str, dialog: QDialog) -> None:
        super().__init__(dialog)
        self._dialog = dialog
        self._drag_pos: Optional[QPoint] = None
        self.setObjectName("DialogTitleBar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedHeight(42)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 0, 10, 0)
        layout.setSpacing(8)

        logo = QLabel(self)
        logo.setPixmap(svg_pixmap("app_logo", 20))
        logo.setFixedSize(20, 20)
        layout.addWidget(logo)

        self.title_label = QLabel(title, self)
        self.title_label.setObjectName("DialogTitleLabel")
        layout.addWidget(self.title_label, 1)

        btn_close = QPushButton(self)
        btn_close.setObjectName("WinCloseBtn")
        btn_close.setProperty("class", "WinCtrl")
        btn_close.setIcon(svg_icon("win_close", 13))
        btn_close.setIconSize(QSize(13, 13))
        btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_close.clicked.connect(dialog.reject)
        layout.addWidget(btn_close)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() > 5:
            wh = self._dialog.windowHandle()
            if wh is not None and wh.startSystemMove():
                event.accept()
                return
            self._drag_pos = event.globalPosition().toPoint() - self._dialog.frameGeometry().topLeft()
            event.accept()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_pos is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self._dialog.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._drag_pos = None
        super().mouseReleaseEvent(event)


class ModernDialog(QDialog):
    """Base frameless rounded dark-ash dialog with 8-direction resizing and size memory."""

    SHADOW_MARGIN = 10
    RESIZE_MARGIN = 8

    def __init__(
        self,
        title: str,
        settings: Optional[LauncherSettings] = None,
        geometry_key: str = "",
        default_size: Tuple[int, int] = (540, 360),
        min_size: Tuple[int, int] = (380, 220),
        resizable: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._settings = settings
        self._geometry_key = geometry_key
        self._resizable = resizable
        self._override_cursor_active = False

        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMinimumSize(min_size[0] + self.SHADOW_MARGIN * 2, min_size[1] + self.SHADOW_MARGIN * 2)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(
            self.SHADOW_MARGIN, self.SHADOW_MARGIN, self.SHADOW_MARGIN, self.SHADOW_MARGIN
        )
        outer.setSpacing(0)

        self.shell = QWidget(self)
        self.shell.setObjectName("DialogShell")
        self.shell.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        outer.addWidget(self.shell)

        shadow = QGraphicsDropShadowEffect(self.shell)
        shadow.setBlurRadius(22)
        shadow.setOffset(0, 4)
        shadow.setColor(QColor(0, 0, 0, 175))
        self.shell.setGraphicsEffect(shadow)

        shell_layout = QVBoxLayout(self.shell)
        shell_layout.setContentsMargins(1, 1, 1, 1)
        shell_layout.setSpacing(0)

        self.dialog_title_bar = _DialogTitleBar(title, self)
        shell_layout.addWidget(self.dialog_title_bar)

        self.body_widget = QWidget(self.shell)
        self.body_layout = QVBoxLayout(self.body_widget)
        self.body_layout.setContentsMargins(18, 14, 18, 16)
        self.body_layout.setSpacing(12)
        shell_layout.addWidget(self.body_widget, 1)

        # Restore remembered size or apply default, clamped to available screen geometry
        w, h = default_size
        if settings and geometry_key and geometry_key in settings.window_geometries:
            saved = settings.window_geometries[geometry_key]
            if isinstance(saved, list) and len(saved) >= 2:
                w = max(min_size[0], int(saved[0]))
                h = max(min_size[1], int(saved[1]))
        screen = parent.screen() if parent is not None else QApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            w = min(w, max(min_size[0], avail.width() - 60))
            h = min(h, max(min_size[1], avail.height() - 80))
        self.resize(w + self.SHADOW_MARGIN * 2, h + self.SHADOW_MARGIN * 2)

        if resizable:
            app = QApplication.instance()
            if app is not None:
                app.installEventFilter(self)

    def _edges_at_global_pos(self, global_pos: QPoint) -> Qt.Edge:
        if not self._resizable or not self.isVisible():
            return Qt.Edge(0)
        local = self.shell.mapFromGlobal(global_pos)
        rect = self.shell.rect()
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
        if self._resizable and isinstance(watched, QWidget) and watched.window() is self:
            etype = event.type()
            if etype in (QEvent.Type.MouseMove, QEvent.Type.HoverMove):
                if QApplication.mouseButtons() == Qt.MouseButton.NoButton and hasattr(event, "globalPosition"):
                    edges = self._edges_at_global_pos(event.globalPosition().toPoint())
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
                if event.button() == Qt.MouseButton.LeftButton:
                    edges = self._edges_at_global_pos(event.globalPosition().toPoint())
                    if edges != Qt.Edge(0):
                        wh = self.windowHandle()
                        if wh is not None and wh.startSystemResize(edges):
                            self._clear_resize_cursor()
                            return True
        return super().eventFilter(watched, event)

    def _save_geometry_now(self) -> None:
        self._clear_resize_cursor()
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)
        if self._settings and self._geometry_key:
            w = max(200, self.width() - self.SHADOW_MARGIN * 2)
            h = max(140, self.height() - self.SHADOW_MARGIN * 2)
            self._settings.window_geometries[self._geometry_key] = [w, h]
            save_settings(self._settings)

    def done(self, result: int) -> None:
        self._save_geometry_now()
        super().done(result)


class ModernMessageDialog(ModernDialog):
    """Frameless dark-ash replacement for QMessageBox (zero Windows title bars)."""

    def __init__(
        self,
        title: str,
        message: str,
        tr: Translator,
        settings: Optional[LauncherSettings] = None,
        confirm: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            title=title,
            settings=settings,
            geometry_key="",  # Never reuse a stale shared height across unrelated message dialogs
            default_size=(450, 185),
            min_size=(360, 165),
            resizable=True,
            parent=parent,
        )
        lbl = QLabel(message, self.body_widget)
        lbl.setWordWrap(True)
        lbl.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lbl.setStyleSheet("color: #DDE7F2; font-size: 13px; background: transparent;")

        scroll = QScrollArea(self.body_widget)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        scroll.viewport().setStyleSheet("background: transparent;")
        scroll.setWidget(lbl)
        self.body_layout.addWidget(scroll, 1)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        if confirm:
            btn_no = QPushButton(tr.tr("btn_no"), self.body_widget)
            btn_no.setProperty("class", "FlatOutlineBtn")
            btn_no.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_no.clicked.connect(self.reject)

            btn_yes = QPushButton(tr.tr("btn_yes"), self.body_widget)
            btn_yes.setProperty("class", "CrimsonBtn")
            btn_yes.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_yes.clicked.connect(self.accept)

            btn_row.addWidget(btn_no)
            btn_row.addWidget(btn_yes)
        else:
            btn_ok = QPushButton(tr.tr("btn_ok"), self.body_widget)
            btn_ok.setProperty("class", "CrimsonBtn")
            btn_ok.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_ok.clicked.connect(self.accept)
            btn_row.addWidget(btn_ok)

        self.body_layout.addLayout(btn_row)

        # Size tightly to message content (compact for short alerts, scrollable for long ones)
        content_w = 450
        text_w = content_w - 40
        lbl.setFixedWidth(text_w)
        lbl.adjustSize()
        text_h = lbl.heightForWidth(text_w)
        if text_h <= 0:
            text_h = lbl.sizeHint().height()
        lbl.setMaximumWidth(16777215)
        lbl.setMinimumWidth(0)

        # Title bar (42) + body margins (30) + spacing (12) + button row (36) + comfortable padding (16)
        ideal_h = max(175, min(460, text_h + 136))
        self.resize(content_w + self.SHADOW_MARGIN * 2, ideal_h + self.SHADOW_MARGIN * 2)

    @staticmethod
    def show_info(
        parent: QWidget, title: str, message: str, tr: Translator, settings: Optional[LauncherSettings] = None
    ) -> None:
        ModernMessageDialog(title, message, tr, settings=settings, confirm=False, parent=parent).exec()

    @staticmethod
    def ask_confirm(
        parent: QWidget, title: str, message: str, tr: Translator, settings: Optional[LauncherSettings] = None
    ) -> bool:
        dlg = ModernMessageDialog(title, message, tr, settings=settings, confirm=True, parent=parent)
        return dlg.exec() == QDialog.DialogCode.Accepted


class ServerManageDialog(ModernDialog):
    """Server Management dialog with full info + Steam Workshop mod update checker & selective updater."""

    play_requested = Signal(ServerInfo)
    server_updated = Signal(ServerInfo)
    mods_changed = Signal()

    def __init__(
        self,
        server: ServerInfo,
        installed_mods: List[ModInfo],
        tr: Translator,
        settings: LauncherSettings,
        steam_client: Optional[SteamWorkshopClient] = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            title=tr.tr("dlg_server_manage"),
            settings=settings,
            geometry_key="server_manage",
            default_size=(820, 580),
            min_size=(680, 460),
            resizable=True,
            parent=parent,
        )
        self._server = server
        self._installed_mods = installed_mods
        self._tr = tr
        self._steam = steam_client
        self._a2s_worker: Optional[SingleServerA2SWorker] = None
        self._check_workers: List[ModUpdateCheckWorker] = []

        if self._steam is not None:
            self._steam.download_progress.connect(self._on_steam_download_progress)
            self._steam.mod_finished.connect(self._on_steam_mod_finished)

        # Track per-row mod data & checkboxes for selective updates
        self._mod_rows: List[dict] = []  # [{"name", "wid", "installed_mod", "cb", "status_item", "btn_check", "btn_update", "outdated"}]

        # Server title
        self.lbl_name = QLabel(server.name, self.body_widget)
        self.lbl_name.setWordWrap(True)
        self.lbl_name.setStyleSheet("font-size: 16px; font-weight: 700; color: #F4F9FF;")
        self.body_layout.addWidget(self.lbl_name)

        # Metadata card
        meta_card = QWidget(self.body_widget)
        meta_card.setStyleSheet(
            "background-color: #0C0E12; border: 1px solid #222630; border-radius: 10px;"
        )
        grid = QGridLayout(meta_card)
        grid.setContentsMargins(14, 10, 14, 10)
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(6)

        self.val_addr = self._add_meta(grid, 0, 0, tr.tr("label_address"), server.address)
        self.val_qport = self._add_meta(grid, 0, 2, tr.tr("label_query_port"), str(server.query_port))
        self.val_map = self._add_meta(grid, 1, 0, tr.tr("label_map"), server.map_name or "—")
        self.val_players = self._add_meta(
            grid, 1, 2, tr.tr("label_players"), f"{server.players}/{server.max_players}"
        )
        self.val_version = self._add_meta(grid, 2, 0, tr.tr("label_version"), server.version or "—")
        self.val_time = self._add_meta(grid, 2, 2, tr.tr("label_time"), server.time or "--:--")
        self.val_ping = self._add_meta(
            grid,
            3,
            0,
            tr.tr("label_ping"),
            f"{server.ping} ms" if (server.ping is not None and server.ping >= 0) else "—",
        )
        persp = tr.tr("perspective_3pp") if server.third_person else tr.tr("perspective_1pp")
        if server.password:
            persp += f" • {tr.tr('password_protected')}"
        self.val_persp = self._add_meta(grid, 3, 2, tr.tr("label_perspective"), persp)

        self.body_layout.addWidget(meta_card)

        # Mods management toolbar
        mods_bar = QHBoxLayout()
        mods_bar.setSpacing(8)

        self.lbl_mods = QLabel(self.body_widget)
        self.lbl_mods.setStyleSheet("font-weight: 700; font-size: 13.5px; color: #E6ECF5;")
        mods_bar.addWidget(self.lbl_mods)

        self.cb_select_all = QCheckBox(tr.tr("btn_select_all"), self.body_widget)
        self.cb_select_all.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cb_select_all.toggled.connect(self._toggle_select_all)
        mods_bar.addWidget(self.cb_select_all)

        mods_bar.addStretch(1)

        self.btn_check_all = QPushButton(tr.tr("btn_check_updates"), self.body_widget)
        self.btn_check_all.setProperty("class", "FlatOutlineBtn")
        self.btn_check_all.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_check_all.clicked.connect(self._check_all_mod_updates)
        mods_bar.addWidget(self.btn_check_all)

        self.btn_update_selected = QPushButton(tr.tr("btn_update_selected"), self.body_widget)
        self.btn_update_selected.setProperty("class", "CrimsonBtn")
        self.btn_update_selected.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_update_selected.clicked.connect(self._update_selected_mods)
        mods_bar.addWidget(self.btn_update_selected)

        self.body_layout.addLayout(mods_bar)

        # Mod check summary status label
        self.lbl_mod_status = QLabel("", self.body_widget)
        self.lbl_mod_status.setStyleSheet("color: #8E98A8; font-size: 11.5px;")
        self.lbl_mod_status.setVisible(False)
        self.body_layout.addWidget(self.lbl_mod_status)

        # Mods table with checkboxes, stretching Mod Name, resizable Status, and right-pinned Actions
        self.mods_table = QTableWidget(0, 4, self.body_widget)
        self.mods_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.mods_table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.mods_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.mods_table.setShowGrid(False)
        self.mods_table.verticalHeader().setVisible(False)
        self.mods_table.verticalHeader().setDefaultSectionSize(38)
        self.mods_table.setHorizontalHeaderLabels(
            ["", tr.tr("mods_col_name"), tr.tr("mods_col_status"), tr.tr("mods_col_actions")]
        )

        hh = self.mods_table.horizontalHeader()
        hh.setHighlightSections(False)
        hh.setStretchLastSection(False)
        hh.setMinimumSectionSize(38)
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        hh.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.mods_table.setColumnWidth(0, 44)
        self.mods_table.setColumnWidth(2, 165)
        self.mods_table.setColumnWidth(3, 292)

        self.body_layout.addWidget(self.mods_table, 1)

        # Bottom action buttons
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        self.btn_copy = QPushButton(tr.tr("dlg_copy_ip"), self.body_widget)
        self.btn_copy.setProperty("class", "FlatOutlineBtn")
        self.btn_copy.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_copy.clicked.connect(self._copy_ip)

        self.btn_a2s = QPushButton(tr.tr("dlg_refresh_a2s"), self.body_widget)
        self.btn_a2s.setProperty("class", "FlatOutlineBtn")
        self.btn_a2s.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_a2s.clicked.connect(self._query_live_a2s)

        self.btn_play = QPushButton(tr.tr("dlg_play"), self.body_widget)
        self.btn_play.setProperty("class", "CrimsonBtn")
        self.btn_play.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_play.clicked.connect(self._on_play)

        self.btn_close = QPushButton(tr.tr("dlg_close"), self.body_widget)
        self.btn_close.setProperty("class", "FlatOutlineBtn")
        self.btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_close.clicked.connect(self.accept)

        btn_row.addWidget(self.btn_copy)
        btn_row.addWidget(self.btn_a2s)
        btn_row.addStretch(1)
        btn_row.addWidget(self.btn_play)
        btn_row.addWidget(self.btn_close)
        self.body_layout.addLayout(btn_row)

        self._populate_mods()

    def _add_meta(self, grid: QGridLayout, row: int, col: int, key: str, value: str) -> QLabel:
        k_lbl = QLabel(f"{key}:", self.body_widget)
        k_lbl.setStyleSheet("color: #8C99AE; border: none; background: transparent;")
        v_lbl = QLabel(value, self.body_widget)
        v_lbl.setStyleSheet("color: #F0F6FC; font-weight: 600; border: none; background: transparent;")
        v_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        grid.addWidget(k_lbl, row, col)
        grid.addWidget(v_lbl, row, col + 1)
        return v_lbl

    def _populate_mods(self) -> None:
        self._mod_rows.clear()
        self.mods_table.setRowCount(0)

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

        self.mods_table.setRowCount(count)
        for i in range(count):
            name = mods[i] if i < len(mods) else f"Workshop Mod {mod_ids[i]}"
            wid = mod_ids[i] if i < len(mod_ids) else ""
            installed_mod = by_id.get(wid) if wid else None
            if installed_mod is None:
                installed_mod = by_name.get(name.lower())
                if installed_mod and not wid:
                    wid = installed_mod.workshop_id

            # Col 0: Checkbox cleanly centered with zero overflow into Mod Name column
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
            # Query live Steamworks state if connected
            st = (
                self._steam.get_item_state(wid)
                if (wid and self._steam is not None and self._steam.is_connected)
                else 0
            )
            is_installed = (installed_mod is not None) or bool(st & STATE_INSTALLED)
            is_downloading = bool(st & (STATE_DOWNLOADING | STATE_DOWNLOAD_PENDING))
            needs_update = bool(st & STATE_NEEDS_UPDATE)

            # Pre-check missing or outdated mods for convenience
            if wid and (not is_installed or needs_update):
                cb.setChecked(True)
            cb_lay.addWidget(cb)
            self.mods_table.setCellWidget(i, 0, cb_wrap)

            # Col 1: Mod name + ID
            title_txt = f"{name}  [{wid}]" if wid else name
            name_item = QTableWidgetItem(title_txt)
            name_item.setToolTip(title_txt)
            self.mods_table.setItem(i, 1, name_item)

            # Col 2: Status
            if is_downloading:
                dl, tot = self._steam.get_item_download_info(wid) if self._steam else (0, 0)
                status_txt = self._format_dl_text(st, dl, tot)
                status_color = QColor("#C6D0DF")
            elif needs_update:
                status_txt = self._tr.tr("mod_needs_update_steam")
                status_color = QColor("#C6D0DF")
            elif is_installed:
                status_txt = self._tr.tr("mod_installed")
                status_color = QColor("#6CC79E")
            else:
                status_txt = self._tr.tr("mod_missing")
                status_color = QColor("#D4B062")

            status_item = QTableWidgetItem(status_txt)
            status_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            status_item.setForeground(status_color)
            self.mods_table.setItem(i, 2, status_item)

            # Col 3: Per-mod Check, Update/Install, and Steam Workshop link buttons
            act_w = QWidget()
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
        outdated_count = 0
        missing_count = 0
        ok_count = 0

        for row in self._mod_rows:
            wid = row["wid"]
            if wid not in details:
                continue
            row["btn_check"].setEnabled(True)

            # Skip overwriting rows currently downloading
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
                row["status_item"].setForeground(QColor("#F2C057"))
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
                row["btn_update"].setStyleSheet("padding: 3px 8px; font-size: 11px;")
                row["btn_update"].style().unpolish(row["btn_update"])
                row["btn_update"].style().polish(row["btn_update"])
            else:
                ok_count += 1
                row["outdated"] = False
                row["status_item"].setText(self._tr.tr("mod_up_to_date"))
                row["status_item"].setForeground(QColor("#38E8B0"))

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

    def _start_native_downloads(self, wids: List[str]) -> None:
        """Subscribe & download mods silently inside DayZHub via Steamworks (no Steam popup)."""
        dayz_path = self._settings.dayz_path if self._settings else ""
        if self._steam is None or not self._steam.ensure_connected(dayz_path):
            ModernMessageDialog.show_info(
                self,
                self._tr.tr("steam_not_running_title"),
                self._tr.tr("steam_not_running_msg"),
                self._tr,
                self._settings,
            )
            return

        started = self._steam.subscribe_and_download(wids, high_priority=True)
        if not started:
            return

        started_set = set(started)
        for row in self._mod_rows:
            if row["wid"] in started_set:
                row["status_item"].setText(self._tr.tr("mod_subscribing"))
                row["status_item"].setForeground(QColor("#C6D0DF"))
                row["btn_update"].setEnabled(False)

        self.lbl_mod_status.setText(self._tr.tr("mod_download_started_bar", count=len(started)))
        self.lbl_mod_status.setStyleSheet("color: #C6D0DF; font-size: 11.5px;")
        self.lbl_mod_status.setVisible(True)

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
                    row["status_item"].setForeground(QColor("#38E8B0"))
                    row["btn_update"].setText(self._tr.tr("btn_update_one"))
                    row["btn_update"].setProperty("class", "FlatOutlineBtn")
                    row["btn_update"].setStyleSheet("padding: 3px 8px; font-size: 11px;")
                    row["btn_update"].style().unpolish(row["btn_update"])
                    row["btn_update"].style().polish(row["btn_update"])
                    self.mods_changed.emit()
                else:
                    row["status_item"].setText(self._tr.tr("mod_check_error"))
                    row["status_item"].setForeground(QColor("#FF6B81"))
                break

    def _update_single_mod(self, row_idx: int) -> None:
        if not (0 <= row_idx < len(self._mod_rows)):
            return
        row = self._mod_rows[row_idx]
        wid = row["wid"]
        if not wid:
            return
        self._start_native_downloads([wid])

    def _update_selected_mods(self) -> None:
        selected_rows = [r for r in self._mod_rows if r["wid"] and r["cb"].isChecked()]
        if not selected_rows:
            ModernMessageDialog.show_info(
                self,
                self._tr.tr("mod_update_started_title"),
                self._tr.tr("mod_none_selected"),
                self._tr,
                self._settings,
            )
            return
        self._start_native_downloads([r["wid"] for r in selected_rows])

    def _copy_ip(self) -> None:
        QApplication.clipboard().setText(self._server.address)
        self.btn_copy.setText(self._tr.tr("dlg_copied"))
        QTimer.singleShot(1400, lambda: self.btn_copy.setText(self._tr.tr("dlg_copy_ip")))

    def _on_play(self) -> None:
        self.play_requested.emit(self._server)

    def _query_live_a2s(self) -> None:
        self.btn_a2s.setEnabled(False)
        self._a2s_worker = SingleServerA2SWorker(
            self._server.ip, self._server.port, self._server.query_port, self
        )
        self._a2s_worker.result_ready.connect(self._on_a2s_ready)
        self._a2s_worker.start()

    def _on_a2s_ready(self, res: Optional[A2SResult], detected_qp: int) -> None:
        self.btn_a2s.setEnabled(True)
        if res is None:
            self.val_ping.setText("Timeout")
            return
        self._server.query_port = detected_qp
        if res.ping_ms >= 0:
            self._server.ping = res.ping_ms
        self._server.online = True
        if res.name:
            self._server.name = res.name
            self.lbl_name.setText(res.name)
        if res.max_players > 0:
            self._server.players = res.players
            self._server.max_players = res.max_players
        if res.version:
            self._server.version = res.version
        if res.time_str:
            self._server.time = res.time_str
        self._server.third_person = res.third_person
        self._server.password = res.password
        if res.mods:
            self._server.mods = [m[0] for m in res.mods]
            self._server.mod_ids = [m[1] for m in res.mods]
            self._server.modded = True

        self.val_qport.setText(str(self._server.query_port))
        self.val_players.setText(f"{self._server.players}/{self._server.max_players}")
        self.val_version.setText(self._server.version or "—")
        self.val_time.setText(self._server.time or "--:--")
        self.val_ping.setText(f"{self._server.ping} ms")
        self._populate_mods()
        self.server_updated.emit(self._server)

    def done(self, result: int) -> None:
        if self._steam is not None:
            try:
                self._steam.download_progress.disconnect(self._on_steam_download_progress)
            except Exception:
                pass
            try:
                self._steam.mod_finished.disconnect(self._on_steam_mod_finished)
            except Exception:
                pass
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
        super().done(result)


class AddServerDialog(ModernDialog):
    """Frameless dark-ash dialog to add a custom DayZ server via IP:Port or direct-connect."""

    def __init__(
        self, tr: Translator, settings: Optional[LauncherSettings] = None, parent: QWidget | None = None
    ) -> None:
        super().__init__(
            title=tr.tr("dlg_add_title"),
            settings=settings,
            geometry_key="add_server",
            default_size=(535, 285),
            min_size=(500, 255),
            resizable=True,
            parent=parent,
        )
        self._tr = tr
        self.direct_connect_requested = False

        desc = QLabel(tr.tr("dlg_add_desc"), self.body_widget)
        desc.setWordWrap(True)
        desc.setStyleSheet("color: #9AA9BD; font-size: 12px;")
        self.body_layout.addWidget(desc)

        form = QFormLayout()
        form.setSpacing(10)

        self.edit_ip = QLineEdit(self.body_widget)
        self.edit_ip.setPlaceholderText("193.25.252.57  or  193.25.252.57:2302")
        self.spin_port = QSpinBox(self.body_widget)
        self.spin_port.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.spin_port.setRange(1, 65535)
        self.spin_port.setValue(2302)
        self.spin_qport = QSpinBox(self.body_widget)
        self.spin_qport.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.spin_qport.setRange(1, 65535)
        self.spin_qport.setValue(27016)

        form.addRow(tr.tr("dlg_ip_label"), self.edit_ip)
        form.addRow(tr.tr("dlg_port_label"), self.spin_port)
        form.addRow(tr.tr("dlg_qport_label"), self.spin_qport)
        self.body_layout.addLayout(form)

        self.body_layout.addStretch(1)

        row = QHBoxLayout()
        row.setSpacing(8)
        btn_cancel = QPushButton(tr.tr("dlg_cancel"), self.body_widget)
        btn_cancel.setProperty("class", "FlatOutlineBtn")
        btn_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_cancel.clicked.connect(self.reject)

        btn_add = QPushButton(tr.tr("dlg_add_btn"), self.body_widget)
        btn_add.setProperty("class", "FlatOutlineBtn")
        btn_add.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_add.clicked.connect(self._on_add)

        btn_connect = QPushButton(tr.tr("dlg_connect_btn"), self.body_widget)
        btn_connect.setProperty("class", "CrimsonBtn")
        btn_connect.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_connect.clicked.connect(self._on_connect)

        row.addWidget(btn_cancel)
        row.addStretch(1)
        row.addWidget(btn_add)
        row.addWidget(btn_connect)
        self.body_layout.addLayout(row)

    def _on_add(self) -> None:
        if self.edit_ip.text().strip():
            self.direct_connect_requested = False
            self.accept()

    def _on_connect(self) -> None:
        if self.edit_ip.text().strip():
            self.direct_connect_requested = True
            self.accept()

    def get_target(self) -> Tuple[str, int, int]:
        raw = self.edit_ip.text().strip()
        port = self.spin_port.value()
        if ":" in raw:
            host, p_str = raw.rsplit(":", 1)
            raw = host.strip()
            if p_str.strip().isdigit():
                port = int(p_str.strip())
        return raw, port, self.spin_qport.value()


class ServerDiscordDialog(ModernDialog):
    """Frameless dialog to set, clear, or open a specific server's Discord invite link."""

    _TAG_EXAMPLE_URL = "https://discord.gg/your_invite"

    def __init__(
        self,
        server_name: str,
        current_url: str,
        tr: Translator,
        settings: Optional[LauncherSettings] = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            title=tr.tr("dlg_srv_discord_title"),
            settings=settings,
            geometry_key="server_discord_dialog",
            default_size=(580, 420),
            min_size=(490, 390),
            resizable=True,
            parent=parent,
        )
        self._tr = tr
        self.result_url: str = current_url
        self.open_after_save: bool = False
        self.cleared: bool = False

        lbl_desc = QLabel(tr.tr("dlg_srv_discord_desc", server=server_name), self.body_widget)
        lbl_desc.setWordWrap(True)
        lbl_desc.setStyleSheet("color: #CFD8E6; font-size: 12.5px;")
        self.body_layout.addWidget(lbl_desc)

        self.edit_url = QLineEdit(self.body_widget)
        self.edit_url.setPlaceholderText(tr.tr("dlg_srv_discord_placeholder"))
        self.edit_url.setText(current_url)
        self.edit_url.setClearButtonEnabled(True)
        self.edit_url.textChanged.connect(self._refresh_tag_preview)
        self.body_layout.addWidget(self.edit_url)

        self.lbl_error = QLabel("", self.body_widget)
        self.lbl_error.setStyleSheet("color: #F08594; font-size: 11.5px;")
        self.lbl_error.setVisible(False)
        self.body_layout.addWidget(self.lbl_error)

        # Server owner auto-detection instruction card
        guide_card = QFrame(self.body_widget)
        guide_card.setObjectName("DiscordOwnerGuide")
        guide_card.setStyleSheet(
            "QFrame#DiscordOwnerGuide {"
            "  background-color: #0D1016;"
            "  border: 1px solid #252A36;"
            "  border-radius: 9px;"
            "}"
        )
        guide_lay = QVBoxLayout(guide_card)
        guide_lay.setContentsMargins(13, 11, 13, 11)
        guide_lay.setSpacing(7)

        lbl_guide_title = QLabel(tr.tr("dlg_srv_discord_owner_title"), guide_card)
        lbl_guide_title.setStyleSheet(
            "color: #E8EEF7; font-size: 12px; font-weight: 700; border: none; background: transparent;"
        )
        guide_lay.addWidget(lbl_guide_title)

        lbl_guide_desc = QLabel(tr.tr("dlg_srv_discord_owner_desc"), guide_card)
        lbl_guide_desc.setWordWrap(True)
        lbl_guide_desc.setStyleSheet(
            "color: #9BA6B8; font-size: 11.5px; border: none; background: transparent;"
        )
        guide_lay.addWidget(lbl_guide_desc)

        tag_row = QHBoxLayout()
        tag_row.setSpacing(8)

        self.lbl_tag_code = QLabel(guide_card)
        self.lbl_tag_code.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.lbl_tag_code.setStyleSheet(
            "background-color: #151923;"
            "border: 1px solid #2D3444;"
            "border-radius: 6px;"
            "padding: 5px 9px;"
            "color: #8DD7FF;"
            "font-family: Consolas, 'Cascadia Mono', monospace;"
            "font-size: 11.5px;"
        )
        tag_row.addWidget(self.lbl_tag_code, 1)

        self.btn_copy_tag = QPushButton(tr.tr("dlg_srv_discord_copy_tag"), guide_card)
        self.btn_copy_tag.setProperty("class", "FlatOutlineBtn")
        self.btn_copy_tag.setStyleSheet("padding: 5px 10px; font-size: 11px;")
        self.btn_copy_tag.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_copy_tag.clicked.connect(self._on_copy_tag)
        tag_row.addWidget(self.btn_copy_tag)

        guide_lay.addLayout(tag_row)

        lbl_guide_alt = QLabel(tr.tr("dlg_srv_discord_owner_alt"), guide_card)
        lbl_guide_alt.setWordWrap(True)
        lbl_guide_alt.setStyleSheet(
            "color: #7D889B; font-size: 11px; border: none; background: transparent;"
        )
        guide_lay.addWidget(lbl_guide_alt)

        self.body_layout.addWidget(guide_card)
        self._refresh_tag_preview()

        self.body_layout.addStretch(1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        btn_cancel = QPushButton(tr.tr("dlg_cancel"), self.body_widget)
        btn_cancel.setProperty("class", "FlatOutlineBtn")
        btn_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(btn_cancel)

        if current_url:
            btn_clear = QPushButton(tr.tr("dlg_srv_discord_clear"), self.body_widget)
            btn_clear.setProperty("class", "DangerOutlineBtn")
            btn_clear.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_clear.clicked.connect(self._on_clear)
            btn_row.addWidget(btn_clear)

        btn_row.addStretch(1)

        btn_save = QPushButton(tr.tr("dlg_srv_discord_save"), self.body_widget)
        btn_save.setProperty("class", "FlatOutlineBtn")
        btn_save.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_save.clicked.connect(lambda: self._on_save(open_url=False))
        btn_row.addWidget(btn_save)

        btn_save_open = QPushButton(tr.tr("dlg_srv_discord_save_open"), self.body_widget)
        btn_save_open.setProperty("class", "CrimsonBtn")
        btn_save_open.setIcon(svg_icon("discord", 15))
        btn_save_open.setIconSize(QSize(15, 15))
        btn_save_open.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_save_open.clicked.connect(lambda: self._on_save(open_url=True))
        btn_row.addWidget(btn_save_open)

        self.body_layout.addLayout(btn_row)

    def _current_tag_snippet(self) -> str:
        raw = self.edit_url.text().strip()
        normalized = normalize_discord_url(raw) if raw else ""
        target = normalized or self._TAG_EXAMPLE_URL
        return f"[DayZServerHub] {target}"

    def _refresh_tag_preview(self) -> None:
        self.lbl_tag_code.setText(self._current_tag_snippet())

    def _on_copy_tag(self) -> None:
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(self._current_tag_snippet())
        self.btn_copy_tag.setText(self._tr.tr("dlg_copied"))
        QTimer.singleShot(
            1500,
            lambda: self.btn_copy_tag.setText(self._tr.tr("dlg_srv_discord_copy_tag")),
        )

    def _on_clear(self) -> None:
        self.result_url = ""
        self.cleared = True
        self.open_after_save = False
        self.accept()

    def _on_save(self, open_url: bool) -> None:
        raw = self.edit_url.text().strip()
        if not raw:
            self._on_clear()
            return
        normalized = normalize_discord_url(raw)
        if not normalized:
            self.lbl_error.setText(self._tr.tr("dlg_srv_discord_invalid"))
            self.lbl_error.setVisible(True)
            return
        self.result_url = normalized
        self.open_after_save = open_url
        self.cleared = False
        self.accept()


class RemoveDownloadedServerDialog(ModernDialog):
    """Smart downloaded-server removal dialog showing unique (delete) vs shared (keep) mods."""

    ACTION_CANCEL = 0
    ACTION_REMOVE_ONLY = 1
    ACTION_REMOVE_AND_DELETE = 2

    def __init__(
        self,
        plan: RemoveServerPlan,
        tr: Translator,
        recheck_fn: Optional[Callable[[], RemoveServerPlan]] = None,
        settings: Optional[LauncherSettings] = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            title=tr.tr("dlg_unsub_srv_title"),
            settings=settings,
            geometry_key="remove_downloaded_server_dialog",
            default_size=(680, 540),
            min_size=(540, 400),
            resizable=True,
            parent=parent,
        )
        self._tr = tr
        self._plan = plan
        self._recheck_fn = recheck_fn
        self.chosen_action: int = self.ACTION_CANCEL
        self._unique_items: List[Tuple[QListWidgetItem, SubscribedModAnalysis]] = []

        # Top summary + Re-check Overlaps button
        top_row = QHBoxLayout()
        top_row.setSpacing(10)

        self.lbl_header = QLabel(self.body_widget)
        self.lbl_header.setWordWrap(True)
        self.lbl_header.setStyleSheet("color: #E2E9F4; font-size: 12.5px; font-weight: 600;")
        top_row.addWidget(self.lbl_header, 1)

        self.btn_recheck = QPushButton(tr.tr("dlg_unsub_srv_recheck"), self.body_widget)
        self.btn_recheck.setProperty("class", "FlatOutlineBtn")
        self.btn_recheck.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_recheck.clicked.connect(self._on_recheck)
        self.btn_recheck.setVisible(recheck_fn is not None)
        top_row.addWidget(self.btn_recheck, 0, Qt.AlignmentFlag.AlignTop)
        self.body_layout.addLayout(top_row)

        self.lbl_recheck_status = QLabel("", self.body_widget)
        self.lbl_recheck_status.setStyleSheet("color: #7CE0AF; font-size: 11.5px;")
        self.lbl_recheck_status.setVisible(False)
        self.body_layout.addWidget(self.lbl_recheck_status)

        # Section 1: Unique mods to delete (checkable)
        self.lbl_unique_hdr = QLabel(self.body_widget)
        self.lbl_unique_hdr.setStyleSheet("color: #E6AAB4; font-size: 12px; font-weight: 700; padding-top: 2px;")
        self.body_layout.addWidget(self.lbl_unique_hdr)

        self.list_unique = QListWidget(self.body_widget)
        self.list_unique.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.list_unique.itemChanged.connect(self._update_delete_btn_count)
        self.body_layout.addWidget(self.list_unique, 3)

        # Section 2: Shared mods to keep (read-only)
        self.lbl_shared_hdr = QLabel(self.body_widget)
        self.lbl_shared_hdr.setStyleSheet("color: #7CE0AF; font-size: 12px; font-weight: 700; padding-top: 2px;")
        self.body_layout.addWidget(self.lbl_shared_hdr)

        self.list_shared = QListWidget(self.body_widget)
        self.list_shared.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.body_layout.addWidget(self.list_shared, 2)

        # Bottom action buttons
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        btn_cancel = QPushButton(tr.tr("dlg_cancel"), self.body_widget)
        btn_cancel.setProperty("class", "FlatOutlineBtn")
        btn_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(btn_cancel)

        btn_row.addStretch(1)

        self.btn_remove_only = QPushButton(tr.tr("dlg_unsub_srv_only"), self.body_widget)
        self.btn_remove_only.setProperty("class", "FlatOutlineBtn")
        self.btn_remove_only.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_remove_only.clicked.connect(self._on_remove_only)
        btn_row.addWidget(self.btn_remove_only)

        self.btn_remove_delete = QPushButton(self.body_widget)
        self.btn_remove_delete.setProperty("class", "DangerOutlineBtn")
        self.btn_remove_delete.setIcon(svg_icon("trash", 14))
        self.btn_remove_delete.setIconSize(QSize(14, 14))
        self.btn_remove_delete.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_remove_delete.clicked.connect(self._on_remove_delete)
        btn_row.addWidget(self.btn_remove_delete)

        self.body_layout.addLayout(btn_row)

        self._render_plan(plan)

    def _render_plan(self, plan: RemoveServerPlan) -> None:
        self._plan = plan
        self._unique_items.clear()

        self.lbl_header.setText(
            self._tr.tr(
                "dlg_unsub_srv_header",
                server=plan.target_name,
                others=plan.other_downloaded_count,
            )
        )
        self.lbl_unique_hdr.setText(
            self._tr.tr(
                "dlg_unsub_srv_unique_hdr",
                count=len(plan.unique_mods),
                size=format_size_bytes(plan.total_reclaim_bytes),
            )
        )
        self.lbl_shared_hdr.setText(
            self._tr.tr("dlg_unsub_srv_shared_hdr", count=len(plan.shared_mods))
        )

        self.list_unique.blockSignals(True)
        self.list_unique.clear()
        if not plan.unique_mods:
            empty_u = QListWidgetItem(self._tr.tr("dlg_unsub_srv_unique_none"))
            empty_u.setForeground(QColor("#808A9B"))
            empty_u.setFlags(Qt.ItemFlag.NoItemFlags)
            self.list_unique.addItem(empty_u)
        else:
            for entry in plan.unique_mods:
                id_part = f" [{entry.mod_id}]" if entry.mod_id else ""
                size_part = (
                    f" — {entry.size_human}"
                    if entry.installed_mod is not None
                    else f" — {self._tr.tr('dlg_unsub_srv_not_installed')}"
                )
                item = QListWidgetItem(f"{entry.mod_name}{id_part}{size_part}")
                item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Checked)
                self.list_unique.addItem(item)
                self._unique_items.append((item, entry))
        self.list_unique.blockSignals(False)

        self.list_shared.clear()
        if not plan.shared_mods:
            empty_s = QListWidgetItem(self._tr.tr("dlg_unsub_srv_shared_none"))
            empty_s.setForeground(QColor("#808A9B"))
            empty_s.setFlags(Qt.ItemFlag.NoItemFlags)
            self.list_shared.addItem(empty_s)
        else:
            for entry in plan.shared_mods:
                id_part = f" [{entry.mod_id}]" if entry.mod_id else ""
                servers_str = ", ".join(entry.shared_with_servers[:3])
                if len(entry.shared_with_servers) > 3:
                    servers_str += f" (+{len(entry.shared_with_servers) - 3})"
                used_part = self._tr.tr("dlg_unsub_srv_used_by", servers=servers_str)
                item = QListWidgetItem(f"{entry.mod_name}{id_part}  •  {used_part}")
                item.setForeground(QColor("#8FD9B5"))
                item.setFlags(Qt.ItemFlag.ItemIsEnabled)
                self.list_shared.addItem(item)

        self._update_delete_btn_count()

    def _update_delete_btn_count(self) -> None:
        selected = len(self.selected_mods_to_delete())
        self.btn_remove_delete.setText(self._tr.tr("dlg_unsub_srv_and_delete", count=selected))
        self.btn_remove_delete.setEnabled(selected > 0)

    def _on_recheck(self) -> None:
        if self._recheck_fn is None:
            return
        fresh_plan = self._recheck_fn()
        self._render_plan(fresh_plan)
        self.lbl_recheck_status.setText(
            self._tr.tr(
                "dlg_unsub_srv_rechecked",
                others=fresh_plan.other_downloaded_count,
                unique=len(fresh_plan.unique_mods),
                shared=len(fresh_plan.shared_mods),
            )
        )
        self.lbl_recheck_status.setVisible(True)

    def _on_remove_only(self) -> None:
        self.chosen_action = self.ACTION_REMOVE_ONLY
        self.accept()

    def _on_remove_delete(self) -> None:
        self.chosen_action = self.ACTION_REMOVE_AND_DELETE
        self.accept()

    @property
    def plan(self) -> RemoveServerPlan:
        return self._plan

    def selected_mods_to_delete(self) -> List[SubscribedModAnalysis]:
        return [
            entry
            for item, entry in self._unique_items
            if item.checkState() == Qt.CheckState.Checked
        ]


class CleanupUnusedModsDialog(ModernDialog):
    """Dialog showing all mods NOT present in any subscribed server for selective unsubscribe/delete."""

    ACTION_CANCEL = 0
    ACTION_UNSUB_ONLY = 1
    ACTION_UNSUB_AND_DELETE = 2

    def __init__(
        self,
        plan: UnusedModsPlan,
        tr: Translator,
        recheck_fn: Optional[Callable[[], UnusedModsPlan]] = None,
        settings: Optional[LauncherSettings] = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            title=tr.tr("dlg_cleanup_title"),
            settings=settings,
            geometry_key="cleanup_unused_mods_dialog",
            default_size=(700, 560),
            min_size=(560, 420),
            resizable=True,
            parent=parent,
        )
        self._tr = tr
        self._plan = plan
        self._recheck_fn = recheck_fn
        self.chosen_action: int = self.ACTION_CANCEL
        self._unused_items: List[Tuple[QListWidgetItem, SubscribedModAnalysis]] = []

        # Top header + Re-check button
        top_row = QHBoxLayout()
        top_row.setSpacing(10)

        self.lbl_header = QLabel(self.body_widget)
        self.lbl_header.setWordWrap(True)
        self.lbl_header.setStyleSheet("color: #E2E9F4; font-size: 12.5px; font-weight: 600;")
        top_row.addWidget(self.lbl_header, 1)

        self.btn_recheck = QPushButton(tr.tr("dlg_unsub_srv_recheck"), self.body_widget)
        self.btn_recheck.setProperty("class", "FlatOutlineBtn")
        self.btn_recheck.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_recheck.clicked.connect(self._on_recheck)
        self.btn_recheck.setVisible(recheck_fn is not None)
        top_row.addWidget(self.btn_recheck, 0, Qt.AlignmentFlag.AlignTop)
        self.body_layout.addLayout(top_row)

        # Warning banner when user has 0 subscribed servers
        self.lbl_no_subs_warn = QLabel(tr.tr("dlg_cleanup_no_subs_warn"), self.body_widget)
        self.lbl_no_subs_warn.setWordWrap(True)
        self.lbl_no_subs_warn.setStyleSheet(
            "background-color: #221B10; border: 1px solid #594422; border-radius: 7px;"
            "padding: 8px 10px; color: #ECC47B; font-size: 11.5px;"
        )
        self.lbl_no_subs_warn.setVisible(False)
        self.body_layout.addWidget(self.lbl_no_subs_warn)

        self.lbl_recheck_status = QLabel("", self.body_widget)
        self.lbl_recheck_status.setStyleSheet("color: #7CE0AF; font-size: 11.5px;")
        self.lbl_recheck_status.setVisible(False)
        self.body_layout.addWidget(self.lbl_recheck_status)

        # Section 1: Unused mods (checkable + Select all toggle)
        unused_hdr_row = QHBoxLayout()
        unused_hdr_row.setSpacing(8)
        self.lbl_unused_hdr = QLabel(self.body_widget)
        self.lbl_unused_hdr.setStyleSheet(
            "color: #E6AAB4; font-size: 12px; font-weight: 700; padding-top: 2px;"
        )
        unused_hdr_row.addWidget(self.lbl_unused_hdr, 1)

        self.cb_select_all = QCheckBox(tr.tr("btn_select_all"), self.body_widget)
        self.cb_select_all.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cb_select_all.toggled.connect(self._toggle_select_all)
        unused_hdr_row.addWidget(self.cb_select_all)
        self.body_layout.addLayout(unused_hdr_row)

        self.list_unused = QListWidget(self.body_widget)
        self.list_unused.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.list_unused.itemChanged.connect(self._update_action_buttons)
        self.body_layout.addWidget(self.list_unused, 3)

        # Section 2: Mods used by subscribed servers (kept)
        self.lbl_kept_hdr = QLabel(self.body_widget)
        self.lbl_kept_hdr.setStyleSheet(
            "color: #7CE0AF; font-size: 12px; font-weight: 700; padding-top: 2px;"
        )
        self.body_layout.addWidget(self.lbl_kept_hdr)

        self.list_kept = QListWidget(self.body_widget)
        self.list_kept.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.body_layout.addWidget(self.list_kept, 2)

        # Bottom action buttons
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        btn_cancel = QPushButton(tr.tr("dlg_cancel"), self.body_widget)
        btn_cancel.setProperty("class", "FlatOutlineBtn")
        btn_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(btn_cancel)

        btn_row.addStretch(1)

        self.btn_unsub_only = QPushButton(self.body_widget)
        self.btn_unsub_only.setProperty("class", "FlatOutlineBtn")
        self.btn_unsub_only.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_unsub_only.clicked.connect(self._on_unsub_only)
        btn_row.addWidget(self.btn_unsub_only)

        self.btn_unsub_delete = QPushButton(self.body_widget)
        self.btn_unsub_delete.setProperty("class", "DangerOutlineBtn")
        self.btn_unsub_delete.setIcon(svg_icon("trash", 14))
        self.btn_unsub_delete.setIconSize(QSize(14, 14))
        self.btn_unsub_delete.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_unsub_delete.clicked.connect(self._on_unsub_delete)
        btn_row.addWidget(self.btn_unsub_delete)

        self.body_layout.addLayout(btn_row)
        self._render_plan(plan)

    def _render_plan(self, plan: UnusedModsPlan) -> None:
        self._plan = plan
        self._unused_items.clear()

        self.lbl_header.setText(
            self._tr.tr("dlg_cleanup_header", servers=plan.downloaded_servers_count)
        )
        self.lbl_no_subs_warn.setVisible(plan.downloaded_servers_count == 0)
        self.lbl_unused_hdr.setText(
            self._tr.tr(
                "dlg_cleanup_unused_hdr",
                count=len(plan.unused_mods),
                size=format_size_bytes(plan.total_reclaim_bytes),
            )
        )
        self.lbl_kept_hdr.setText(
            self._tr.tr("dlg_cleanup_kept_hdr", count=len(plan.kept_mods))
        )

        # When there are 0 downloaded servers, leave unchecked by default for safety
        default_checked = plan.downloaded_servers_count > 0

        self.list_unused.blockSignals(True)
        self.list_unused.clear()
        if not plan.unused_mods:
            empty_u = QListWidgetItem(self._tr.tr("dlg_cleanup_unused_none"))
            empty_u.setForeground(QColor("#808A9B"))
            empty_u.setFlags(Qt.ItemFlag.NoItemFlags)
            self.list_unused.addItem(empty_u)
        else:
            for entry in plan.unused_mods:
                id_part = f" [{entry.mod_id}]" if entry.mod_id else ""
                size_part = (
                    f" — {entry.size_human}"
                    if entry.installed_mod is not None
                    else f" — {self._tr.tr('dlg_unsub_srv_not_installed')}"
                )
                item = QListWidgetItem(f"{entry.mod_name}{id_part}{size_part}")
                item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(
                    Qt.CheckState.Checked if default_checked else Qt.CheckState.Unchecked
                )
                self.list_unused.addItem(item)
                self._unused_items.append((item, entry))
        self.list_unused.blockSignals(False)

        self.cb_select_all.blockSignals(True)
        self.cb_select_all.setEnabled(bool(plan.unused_mods))
        self.cb_select_all.setChecked(bool(plan.unused_mods) and default_checked)
        self.cb_select_all.blockSignals(False)

        self.list_kept.clear()
        if not plan.kept_mods:
            empty_k = QListWidgetItem(self._tr.tr("dlg_cleanup_kept_none"))
            empty_k.setForeground(QColor("#808A9B"))
            empty_k.setFlags(Qt.ItemFlag.NoItemFlags)
            self.list_kept.addItem(empty_k)
        else:
            for entry in plan.kept_mods:
                id_part = f" [{entry.mod_id}]" if entry.mod_id else ""
                servers_str = ", ".join(entry.shared_with_servers[:3])
                if len(entry.shared_with_servers) > 3:
                    servers_str += f" (+{len(entry.shared_with_servers) - 3})"
                used_part = self._tr.tr("dlg_unsub_srv_used_by", servers=servers_str)
                item = QListWidgetItem(f"{entry.mod_name}{id_part}  •  {used_part}")
                item.setForeground(QColor("#8FD9B5"))
                item.setFlags(Qt.ItemFlag.ItemIsEnabled)
                self.list_kept.addItem(item)

        self._update_action_buttons()

    def _toggle_select_all(self, checked: bool) -> None:
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        self.list_unused.blockSignals(True)
        for item, _entry in self._unused_items:
            item.setCheckState(state)
        self.list_unused.blockSignals(False)
        self._update_action_buttons()

    def _update_action_buttons(self) -> None:
        selected = self.selected_mods()
        cnt = len(selected)
        ws_cnt = sum(1 for m in selected if m.mod_id)
        self.btn_unsub_only.setText(self._tr.tr("dlg_cleanup_unsub_only", count=ws_cnt))
        self.btn_unsub_only.setEnabled(ws_cnt > 0)
        self.btn_unsub_delete.setText(self._tr.tr("dlg_cleanup_unsub_delete", count=cnt))
        self.btn_unsub_delete.setEnabled(cnt > 0)

    def _on_recheck(self) -> None:
        if self._recheck_fn is None:
            return
        fresh = self._recheck_fn()
        self._render_plan(fresh)
        self.lbl_recheck_status.setText(
            self._tr.tr(
                "dlg_cleanup_rechecked",
                servers=fresh.downloaded_servers_count,
                unused=len(fresh.unused_mods),
                kept=len(fresh.kept_mods),
            )
        )
        self.lbl_recheck_status.setVisible(True)

    def _on_unsub_only(self) -> None:
        self.chosen_action = self.ACTION_UNSUB_ONLY
        self.accept()

    def _on_unsub_delete(self) -> None:
        self.chosen_action = self.ACTION_UNSUB_AND_DELETE
        self.accept()

    @property
    def plan(self) -> UnusedModsPlan:
        return self._plan

    def selected_mods(self) -> List[SubscribedModAnalysis]:
        return [
            entry
            for item, entry in self._unused_items
            if item.checkState() == Qt.CheckState.Checked
        ]


class PreLaunchModCheckDialog(ModernDialog):
    """Pre-launch dialog that verifies all server mods are installed & up to date before launching DayZ.

    - Auto-launches seamlessly when all mods are installed and up to date.
    - Displays missing / outdated mods with estimated size and downloads/updates them natively via Steamworks.
    - Rescans disk and auto-launches DayZ as soon as downloads complete.
    """

    _STATUS_SORT_ORDER = {
        "downloading": 0,
        "corrupted": 1,
        "missing": 2,
        "outdated": 3,
        "unknown_id": 4,
        "ok": 5,
    }

    def __init__(
        self,
        server: ServerInfo,
        installed_mods: List[ModInfo],
        steam: Optional[SteamWorkshopClient],
        tr: Translator,
        rescan_mods_fn: Optional[Callable[[], List[ModInfo]]] = None,
        settings: Optional[LauncherSettings] = None,
        is_first_launch: bool = False,
        auto_launch_delay_ms: int = 350,
        auto_query: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            title=tr.tr("dlg_prelaunch_title"),
            settings=settings,
            geometry_key="prelaunch_mod_check",
            default_size=(740, 460),
            min_size=(620, 360),
            resizable=True,
            parent=parent,
        )
        self._server = server
        self._installed_mods: List[ModInfo] = list(installed_mods)
        self._steam = steam
        self._tr = tr
        self._rescan_mods_fn = rescan_mods_fn
        self._is_first_launch = is_first_launch
        self._auto_launch_delay_ms = max(0, int(auto_launch_delay_ms))
        self._auto_query = bool(auto_query)
        self._pre_query_mods: Tuple[List[str], List[str]] = (list(server.mods), list(server.mod_ids))
        self._a2s_fallback_note: str = ""
        self._added_mod_keys: set[str] = set()

        self.should_launch: bool = False
        self.mods_all_ready: bool = False
        self.server_updated: bool = False
        self.mods_modified: bool = False
        self.mods_list_changed: bool = False

        self._a2s_worker: Optional[SingleServerA2SWorker] = None
        self._check_worker: Optional[ModUpdateCheckWorker] = None
        self._check_result: Optional[ServerModsCheckResult] = None
        self._row_by_wid: Dict[str, dict] = {}
        self._active_wids: List[str] = []
        self._finished_ok: set[str] = set()
        self._finished_failed: set[str] = set()
        self._mod_progress: Dict[str, Tuple[int, int]] = {}
        self._cleaned_up: bool = False
        self._auto_launch_timer = QTimer(self)
        self._auto_launch_timer.setSingleShot(True)
        self._auto_launch_timer.timeout.connect(self._accept_for_launch)

        # Header row: server title + optional "First launch" badge
        hdr_row = QHBoxLayout()
        hdr_row.setSpacing(10)

        self.lbl_server = QLabel(self.body_widget)
        self.lbl_server.setStyleSheet(
            "color: #EDF1F7; font-size: 14px; font-weight: 700; background: transparent;"
        )
        self.lbl_server.setMinimumWidth(120)
        self.lbl_server.setText(server.name or server.address)
        self.lbl_server.setToolTip(f"{server.name}\n{server.address}")
        hdr_row.addWidget(self.lbl_server, 1)

        if is_first_launch:
            self.lbl_first_badge = QLabel(tr.tr("dlg_prelaunch_first_badge"), self.body_widget)
            self.lbl_first_badge.setStyleSheet(
                "background-color: #162231; border: 1px solid #2B4566; border-radius: 9px;"
                "padding: 2px 9px; color: #8AC0FA; font-size: 11px; font-weight: 600;"
            )
            hdr_row.addWidget(self.lbl_first_badge, 0, Qt.AlignmentFlag.AlignRight)

        self.body_layout.addLayout(hdr_row)

        # Status line
        self.lbl_status = QLabel("", self.body_widget)
        self.lbl_status.setWordWrap(True)
        self.lbl_status.setStyleSheet("color: #BAC4D4; font-size: 12.5px;")
        self.body_layout.addWidget(self.lbl_status)

        # Overall progress bar
        self.progress_bar = QProgressBar(self.body_widget)
        self.progress_bar.setObjectName("UpdateProgressBar")
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setRange(0, 0)
        self.body_layout.addWidget(self.progress_bar)

        # Info banner when live auto-query detects added/removed server mods
        self.lbl_changes = QLabel("", self.body_widget)
        self.lbl_changes.setWordWrap(True)
        self.lbl_changes.setStyleSheet(
            "background-color: #1B2634; border: 1px solid #35577D; border-radius: 7px;"
            "padding: 8px 10px; color: #9FD0FF; font-size: 11.5px; font-weight: 600;"
        )
        self.lbl_changes.setVisible(False)
        self.body_layout.addWidget(self.lbl_changes)

        # Warning banner (Steam offline / API failure / missing Workshop IDs / download error)
        self.lbl_warn = QLabel("", self.body_widget)
        self.lbl_warn.setWordWrap(True)
        self.lbl_warn.setStyleSheet(
            "background-color: #262016; border: 1px solid #5D4A29; border-radius: 7px;"
            "padding: 8px 10px; color: #ECC47B; font-size: 11.5px;"
        )
        self.lbl_warn.setVisible(False)
        self.body_layout.addWidget(self.lbl_warn)

        # Mod list table
        self.mods_table = QTableWidget(0, 2, self.body_widget)
        self.mods_table.setHorizontalHeaderLabels(
            [tr.tr("mods_col_name"), tr.tr("mods_col_status")]
        )
        self.mods_table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.mods_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.mods_table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.mods_table.setWordWrap(False)
        self.mods_table.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.mods_table.verticalHeader().setVisible(False)
        self.mods_table.verticalHeader().setDefaultSectionSize(34)
        self.mods_table.setAlternatingRowColors(False)
        self.mods_table.setShowGrid(False)
        header = self.mods_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setMinimumSectionSize(150)
        self.body_layout.addWidget(self.mods_table, 1)

        # Action buttons row
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        self.btn_cancel = QPushButton(tr.tr("dlg_cancel"), self.body_widget)
        self.btn_cancel.setProperty("class", "FlatOutlineBtn")
        self.btn_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(self.btn_cancel)

        self.btn_recheck = QPushButton(tr.tr("dlg_prelaunch_btn_recheck"), self.body_widget)
        self.btn_recheck.setProperty("class", "FlatOutlineBtn")
        self.btn_recheck.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_recheck.clicked.connect(self._begin_check)
        self.btn_recheck.setVisible(False)
        btn_row.addWidget(self.btn_recheck)

        btn_row.addStretch(1)

        self.btn_launch_anyway = QPushButton(
            tr.tr("dlg_prelaunch_btn_launch_anyway"), self.body_widget
        )
        self.btn_launch_anyway.setProperty("class", "FlatOutlineBtn")
        self.btn_launch_anyway.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_launch_anyway.clicked.connect(self._on_launch_anyway)
        self.btn_launch_anyway.setVisible(False)
        btn_row.addWidget(self.btn_launch_anyway)

        self.btn_download = QPushButton("", self.body_widget)
        self.btn_download.setProperty("class", "CrimsonBtn")
        self.btn_download.setIcon(svg_icon("play", 13))
        self.btn_download.setIconSize(QSize(13, 13))
        self.btn_download.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_download.clicked.connect(self._on_download_clicked)
        self.btn_download.setVisible(False)
        btn_row.addWidget(self.btn_download)

        self.body_layout.addLayout(btn_row)

        if self._steam is not None:
            self._steam.download_progress.connect(self._on_steam_download_progress)
            self._steam.mod_finished.connect(self._on_steam_mod_finished)

        QTimer.singleShot(0, self._begin_check)

    @property
    def latest_installed_mods(self) -> List[ModInfo]:
        return list(self._installed_mods)

    def _set_progress_state(self, state: str) -> None:
        if self.progress_bar.property("state") != state:
            self.progress_bar.setProperty("state", state)
            self.progress_bar.style().unpolish(self.progress_bar)
            self.progress_bar.style().polish(self.progress_bar)

    def _show_warn(self, text: str) -> None:
        self.lbl_warn.setText(text)
        self.lbl_warn.setVisible(bool(text))

    def _stop_workers(self) -> None:
        if self._a2s_worker is not None and self._a2s_worker.isRunning():
            try:
                self._a2s_worker.result_ready.disconnect()
            except Exception:
                pass
            self._a2s_worker.setParent(None)
            self._a2s_worker.finished.connect(self._a2s_worker.deleteLater)
        self._a2s_worker = None

        if self._check_worker is not None and self._check_worker.isRunning():
            try:
                self._check_worker.checked.disconnect()
                self._check_worker.failed.disconnect()
            except Exception:
                pass
            self._check_worker.setParent(None)
            self._check_worker.finished.connect(self._check_worker.deleteLater)
        self._check_worker = None

    def _cleanup(self) -> None:
        if self._cleaned_up:
            return
        self._cleaned_up = True
        self._auto_launch_timer.stop()
        self._stop_workers()
        if self._steam is not None:
            try:
                self._steam.download_progress.disconnect(self._on_steam_download_progress)
            except Exception:
                pass
            try:
                self._steam.mod_finished.disconnect(self._on_steam_mod_finished)
            except Exception:
                pass

    def done(self, result: int) -> None:
        self._cleanup()
        super().done(result)

    def _accept_for_launch(self) -> None:
        if self._cleaned_up:
            return
        self.should_launch = True
        self.accept()

    def _on_launch_anyway(self) -> None:
        self.mods_all_ready = False
        self._accept_for_launch()

    def _begin_check(self) -> None:
        if self._cleaned_up:
            return
        self._auto_launch_timer.stop()
        self._stop_workers()
        self.mods_all_ready = False
        self.mods_list_changed = False
        self._a2s_fallback_note = ""
        self._added_mod_keys.clear()
        self._active_wids.clear()
        self._finished_ok.clear()
        self._finished_failed.clear()
        self._mod_progress.clear()

        self._show_warn("")
        self.lbl_changes.setText("")
        self.lbl_changes.setVisible(False)
        self._set_progress_state("")
        self.progress_bar.setRange(0, 0)
        self.btn_download.setVisible(False)
        self.btn_recheck.setVisible(False)
        self.btn_launch_anyway.setVisible(False)

        if self._rescan_mods_fn is not None:
            self._installed_mods = list(self._rescan_mods_fn())

        # Always auto-query live server before launch (catches mods added/removed by admin)
        needs_a2s = bool(
            self._auto_query
            or (self._server.modded and not self._server.mod_ids and not self._server.mods)
            or self._server.id.startswith("direct-")
        )
        if needs_a2s and self._server.ip:
            self._pre_query_mods = (list(self._server.mods), list(self._server.mod_ids))
            self.lbl_status.setStyleSheet("color: #BAC4D4; font-size: 12.5px;")
            self.lbl_status.setText(self._tr.tr("dlg_prelaunch_probing_a2s"))
            self.mods_table.setRowCount(0)
            self._a2s_worker = SingleServerA2SWorker(
                self._server.ip,
                self._server.port,
                self._server.query_port,
                parent=self,
                quick=not self._server.id.startswith("direct-"),
            )
            self._a2s_worker.result_ready.connect(self._on_a2s_ready)
            self._a2s_worker.start()
            return

        self._start_mod_check()

    def _on_a2s_ready(self, res: Optional[A2SResult], detected_qp: int) -> None:
        self._a2s_worker = None
        if self._cleaned_up:
            return
        has_cached_mods = bool(self._server.mods or self._server.mod_ids)
        if res is None:
            # If we already have cached mods (or non-direct server), warn and still run deep check
            if has_cached_mods or (not self._server.modded and not self._server.id.startswith("direct-")):
                self._a2s_fallback_note = self._tr.tr("dlg_prelaunch_a2s_fallback_warn")
                self._start_mod_check()
                return
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(0)
            self._show_warn(self._tr.tr("dlg_prelaunch_a2s_warn"))
            self.lbl_status.setStyleSheet("color: #ECC47B; font-size: 12.5px;")
            self.lbl_status.setText(self._tr.tr("dlg_prelaunch_a2s_warn"))
            self.btn_recheck.setVisible(True)
            self.btn_launch_anyway.setVisible(True)
            return

        self._server.query_port = detected_qp
        if res.ping_ms >= 0:
            self._server.ping = res.ping_ms
        self._server.online = True
        if res.name and (not self._server.name or self._server.id.startswith("direct-")):
            self._server.name = res.name
            self.lbl_server.setText(self._server.name)
            self.lbl_server.setToolTip(f"{self._server.name}\n{self._server.address}")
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
            new_mods = [m[0] for m in res.mods]
            new_ids = [m[1] for m in res.mods]
            old_mods, old_ids = self._pre_query_mods
            had_prior = bool(old_mods or old_ids) and not self._server.id.startswith("direct-")
            added, removed = diff_server_mod_lists(old_mods, old_ids, new_mods, new_ids)

            self._server.mods = new_mods
            self._server.mod_ids = new_ids
            self._server.modded = bool(new_mods)

            if had_prior and (added or removed):
                self.mods_list_changed = True
                for name, wid in added:
                    self._added_mod_keys.add(f"id:{wid}" if wid else f"name:{name.lower()}")
                details_parts: List[str] = []
                if added:
                    names = ", ".join(n for n, _ in added[:3])
                    if len(added) > 3:
                        names += f" (+{len(added) - 3})"
                    details_parts.append(f"+ {names}")
                if removed:
                    names = ", ".join(n for n, _ in removed[:3])
                    if len(removed) > 3:
                        names += f" (+{len(removed) - 3})"
                    details_parts.append(f"- {names}")
                banner = self._tr.tr(
                    "dlg_prelaunch_mods_changed",
                    added=len(added),
                    removed=len(removed),
                )
                if details_parts:
                    banner += "\n" + "   |   ".join(details_parts)
                self.lbl_changes.setText(banner)
                self.lbl_changes.setVisible(True)
        elif has_cached_mods:
            # A2S_INFO succeeded, but A2S_RULES was dropped/blocked -> safely preserve cached mod list
            self._a2s_fallback_note = self._tr.tr("dlg_prelaunch_a2s_fallback_warn")
        elif res.mods:
            self._server.mods = [m[0] for m in res.mods]
            self._server.mod_ids = [m[1] for m in res.mods]
            self._server.modded = True

        self.server_updated = True
        self._start_mod_check()

    def _collect_server_wids(self) -> List[str]:
        by_id, by_name = index_mods_by_id_and_name(self._installed_mods)
        mods = self._server.mods or []
        mod_ids = self._server.mod_ids or []
        count = max(len(mods), len(mod_ids))
        seen = set()
        wids: List[str] = []
        for i in range(count):
            wid = str(mod_ids[i]).strip() if i < len(mod_ids) and mod_ids[i] else ""
            if not wid.isdigit():
                name = mods[i].strip() if i < len(mods) and mods[i] else ""
                m = by_name.get(name.lower()) if name else None
                wid = m.workshop_id if (m is not None and m.workshop_id.isdigit()) else ""
            if wid.isdigit() and wid not in seen:
                seen.add(wid)
                wids.append(wid)
        return wids

    def _start_mod_check(self) -> None:
        total = max(len(self._server.mods), len(self._server.mod_ids))
        if total == 0:
            self.mods_all_ready = True
            self._set_progress_state("ok")
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(100)
            self.lbl_status.setStyleSheet("color: #6CC79E; font-size: 12.5px; font-weight: 600;")
            self.lbl_status.setText(self._tr.tr("dlg_prelaunch_vanilla_ready"))
            self._auto_launch_timer.start(self._auto_launch_delay_ms)
            return

        # Pre-populate table while Steam Workshop check runs
        prelim = evaluate_server_mods_readiness(
            self._server,
            self._installed_mods,
            workshop_details=None,
            steam_states=self._read_steam_states(),
        )
        self._populate_table(prelim.entries, checking=True)

        self.lbl_status.setStyleSheet("color: #BAC4D4; font-size: 12.5px;")
        self.lbl_status.setText(self._tr.tr("dlg_prelaunch_checking", count=len(prelim.entries)))
        self.progress_bar.setRange(0, 0)

        wids = self._collect_server_wids()
        if not wids:
            self._on_updates_checked({})
            return

        self._check_worker = ModUpdateCheckWorker(wids, self)
        self._check_worker.checked.connect(self._on_updates_checked)
        self._check_worker.failed.connect(self._on_updates_failed)
        self._check_worker.start()

    def _read_steam_states(self) -> Dict[str, int]:
        states: Dict[str, int] = {}
        if self._steam is None or not self._steam.is_connected:
            return states
        for wid in self._collect_server_wids():
            states[wid] = self._steam.get_item_state(wid)
        return states

    def _on_updates_checked(self, details: Dict[str, dict]) -> None:
        self._check_worker = None
        if self._cleaned_up:
            return
        self._apply_evaluation(details, api_error="")

    def _on_updates_failed(self, err: str) -> None:
        self._check_worker = None
        if self._cleaned_up:
            return
        self._apply_evaluation({}, api_error=err or "Network error")

    def _apply_evaluation(self, details: Dict[str, dict], api_error: str) -> None:
        result = evaluate_server_mods_readiness(
            self._server,
            self._installed_mods,
            workshop_details=details,
            steam_states=self._read_steam_states(),
            api_error=api_error,
        )
        self._check_result = result
        self._populate_table(result.entries, checking=False)

        total = len(result.entries)
        ok_cnt = len(result.ok_entries)
        missing_cnt = len(result.missing_entries)
        outdated_cnt = len(result.outdated_entries) + len(result.corrupted_entries)
        downloading_cnt = len(result.downloading_entries)
        unresolved_cnt = len(result.unresolved_entries)

        if result.is_ready and not api_error:
            if self._a2s_fallback_note:
                self._show_warn(self._a2s_fallback_note)
            self.mods_all_ready = True
            self._set_progress_state("ok")
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(100)
            self.lbl_status.setStyleSheet("color: #6CC79E; font-size: 12.5px; font-weight: 600;")
            self.lbl_status.setText(self._tr.tr("dlg_prelaunch_all_ready", count=total))
            self._auto_launch_timer.start(self._auto_launch_delay_ms)
            return

        # All local mods passed deep integrity check & Steamworks ISteamUGC confirmed 0 updates needed,
        # even though the optional Steam Web API HTTP check timed out -> auto-launch cleanly!
        steam_connected = bool(self._steam is not None and self._steam.is_connected)
        if result.is_ready and api_error and steam_connected:
            notes: List[str] = []
            if self._a2s_fallback_note:
                notes.append(self._a2s_fallback_note)
            notes.append(self._tr.tr("dlg_prelaunch_api_warn", error=api_error))
            self._show_warn("\n".join(notes))
            self.mods_all_ready = True
            self._set_progress_state("ok")
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(100)
            self.lbl_status.setStyleSheet("color: #6CC79E; font-size: 12.5px; font-weight: 600;")
            self.lbl_status.setText(self._tr.tr("dlg_prelaunch_steam_ready", count=total))
            delay = max(self._auto_launch_delay_ms, 850) if self._auto_launch_delay_ms > 0 else 0
            self._auto_launch_timer.start(delay)
            return

        # Warning messages if any
        warnings: List[str] = []
        if self._a2s_fallback_note:
            warnings.append(self._a2s_fallback_note)
        if api_error:
            warnings.append(self._tr.tr("dlg_prelaunch_api_warn", error=api_error))
        if unresolved_cnt > 0:
            warnings.append(self._tr.tr("dlg_prelaunch_unknown_id_warn", count=unresolved_cnt))
        self._show_warn("\n".join(warnings))

        # If all non-ok mods are already actively downloading in Steam, track them automatically!
        if downloading_cnt > 0 and missing_cnt == 0 and outdated_cnt == 0:
            self._active_wids = [
                e.workshop_id for e in result.downloading_entries if e.workshop_id.isdigit()
            ]
            self._finished_ok.clear()
            self._finished_failed.clear()
            self._mod_progress = {wid: (0, 0) for wid in self._active_wids}
            self.progress_bar.setRange(0, 100)
            self._refresh_download_progress_ui()
            self.btn_launch_anyway.setVisible(True)
            return

        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(int((ok_cnt * 100) // max(1, total)))

        actionable = result.actionable_wids
        if actionable:
            est_bytes = result.pending_download_bytes
            if est_bytes > 0:
                summary = self._tr.tr(
                    "dlg_prelaunch_summary_need_size",
                    missing=missing_cnt,
                    outdated=outdated_cnt,
                    size=format_size_bytes(est_bytes),
                    ok=ok_cnt,
                    total=total,
                )
            else:
                summary = self._tr.tr(
                    "dlg_prelaunch_summary_need",
                    missing=missing_cnt,
                    outdated=outdated_cnt,
                    ok=ok_cnt,
                    total=total,
                )
            self.lbl_status.setStyleSheet("color: #E8C078; font-size: 12.5px; font-weight: 600;")
            self.lbl_status.setText(summary)
            self.btn_download.setText(
                self._tr.tr("dlg_prelaunch_btn_download", count=len(actionable))
            )
            self.btn_download.setEnabled(True)
            self.btn_download.setVisible(True)
        else:
            # All local mods exist & passed deep check, but Web API failed while Steam is offline
            # (or unresolved name-only mods exist)
            self._set_progress_state("warn")
            self.lbl_status.setStyleSheet("color: #E8C078; font-size: 12.5px; font-weight: 600;")
            if unresolved_cnt == 0 and missing_cnt == 0 and outdated_cnt == 0:
                self.lbl_status.setText(
                    self._tr.tr("dlg_prelaunch_local_ready_warn", ok=ok_cnt, total=total)
                )
            else:
                self.lbl_status.setText(
                    self._tr.tr(
                        "dlg_prelaunch_summary_need",
                        missing=missing_cnt + unresolved_cnt,
                        outdated=outdated_cnt,
                        ok=ok_cnt,
                        total=total,
                    )
                )
            self.btn_download.setVisible(False)

        self.btn_recheck.setVisible(True)
        self.btn_launch_anyway.setVisible(True)

    def _populate_table(self, entries: List[ModReadinessEntry], checking: bool) -> None:
        self._row_by_wid.clear()
        sorted_entries = sorted(
            entries,
            key=lambda e: (self._STATUS_SORT_ORDER.get(e.status, 9), e.name.lower()),
        )
        self.mods_table.setRowCount(len(sorted_entries))

        for row_idx, entry in enumerate(sorted_entries):
            ekey = f"id:{entry.workshop_id}" if entry.workshop_id else f"name:{entry.name.lower()}"
            prefix = "+ " if ekey in self._added_mod_keys else ""
            title = f"{prefix}{entry.name}  [{entry.workshop_id}]" if entry.workshop_id else f"{prefix}{entry.name}"
            name_item = QTableWidgetItem(title)
            name_item.setToolTip(title)
            if prefix:
                name_item.setForeground(QColor("#9FD0FF"))
            self.mods_table.setItem(row_idx, 0, name_item)

            if checking:
                status_txt = self._tr.tr("mod_checking")
                status_color = QColor("#A6B2C5")
            elif entry.status == "ok":
                status_txt = self._tr.tr("mod_up_to_date")
                status_color = QColor("#6CC79E")
            elif entry.status == "corrupted":
                status_txt = self._tr.tr("dlg_prelaunch_mod_corrupted")
                status_color = QColor("#FF6B81")
            elif entry.status == "missing":
                size_part = (
                    f" ({format_size_bytes(entry.remote_file_size)})"
                    if entry.remote_file_size > 0
                    else ""
                )
                status_txt = f"{self._tr.tr('mod_missing')}{size_part}"
                status_color = QColor("#D4B062")
            elif entry.status == "outdated":
                if entry.remote_time_updated > 0:
                    date_str = datetime.fromtimestamp(entry.remote_time_updated).strftime("%d.%m.%Y")
                    status_txt = self._tr.tr("mod_update_avail", date=date_str)
                else:
                    status_txt = self._tr.tr("mod_needs_update_steam")
                status_color = QColor("#F0A47B")
            elif entry.status == "downloading":
                dl, tot = (
                    self._steam.get_item_download_info(entry.workshop_id)
                    if (self._steam and entry.workshop_id)
                    else (0, 0)
                )
                status_txt = self._format_dl_text(entry.steam_state, dl, tot)
                status_color = QColor("#8EC0F6")
            else:
                status_txt = self._tr.tr("dlg_prelaunch_mod_unknown_id")
                status_color = QColor("#E88292")

            status_item = QTableWidgetItem(status_txt)
            status_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            status_item.setForeground(status_color)
            self.mods_table.setItem(row_idx, 1, status_item)

            if entry.workshop_id:
                self._row_by_wid[entry.workshop_id] = {
                    "entry": entry,
                    "status_item": status_item,
                }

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

    def _on_download_clicked(self) -> None:
        if self._check_result is None:
            return
        wids = (
            list(self._finished_failed)
            if self._finished_failed
            else self._check_result.actionable_wids
        )
        if not wids:
            return

        dayz_path = self._settings.dayz_path if self._settings else ""
        if self._steam is None or not self._steam.ensure_connected(dayz_path):
            self._show_warn(self._tr.tr("dlg_prelaunch_steam_warn"))
            return

        self._show_warn("")
        started = self._steam.subscribe_and_download(wids, high_priority=True)
        if not started:
            self._show_warn(self._tr.tr("dlg_prelaunch_steam_warn"))
            return

        self._active_wids = list(started)
        self._finished_ok.clear()
        self._finished_failed.clear()
        self._mod_progress = {wid: (0, 0) for wid in started}

        self.btn_download.setEnabled(False)
        self.btn_recheck.setEnabled(False)
        self._set_progress_state("")
        self.progress_bar.setRange(0, 100)

        for wid in started:
            row = self._row_by_wid.get(wid)
            if row is not None:
                row["status_item"].setText(self._tr.tr("mod_subscribing"))
                row["status_item"].setForeground(QColor("#8EC0F6"))

        self._refresh_download_progress_ui()

    def _refresh_download_progress_ui(self) -> None:
        total = len(self._active_wids)
        if total == 0:
            return
        done = len(self._finished_ok)
        fraction_sum = float(done)
        for wid in self._active_wids:
            if wid in self._finished_ok or wid in self._finished_failed:
                continue
            dl, tot = self._mod_progress.get(wid, (0, 0))
            if tot > 0:
                fraction_sum += min(1.0, max(0.0, float(dl) / float(tot)))

        pct = min(99 if done < total else 100, int((fraction_sum * 100.0) / float(total)))
        self.progress_bar.setValue(pct)
        self.lbl_status.setStyleSheet("color: #9DC4F5; font-size: 12.5px; font-weight: 600;")
        self.lbl_status.setText(
            self._tr.tr("dlg_prelaunch_downloading", done=done, total=total)
        )

    def _on_steam_download_progress(
        self, wid: str, state: int, dl_bytes: int, total_bytes: int
    ) -> None:
        if self._cleaned_up or wid not in self._active_wids:
            return
        self._mod_progress[wid] = (dl_bytes, total_bytes)
        row = self._row_by_wid.get(wid)
        if row is not None:
            row["status_item"].setText(self._format_dl_text(state, dl_bytes, total_bytes))
            row["status_item"].setForeground(QColor("#8EC0F6"))
        self._refresh_download_progress_ui()

    def _on_steam_mod_finished(self, wid: str, ok: bool) -> None:
        if self._cleaned_up or wid not in self._active_wids:
            return
        row = self._row_by_wid.get(wid)
        if ok:
            self._finished_ok.add(wid)
            self._finished_failed.discard(wid)
            self.mods_modified = True
            if row is not None:
                row["status_item"].setText(self._tr.tr("dlg_prelaunch_mod_ready"))
                row["status_item"].setForeground(QColor("#6CC79E"))
        else:
            self._finished_failed.add(wid)
            if row is not None:
                row["status_item"].setText(self._tr.tr("dlg_prelaunch_mod_failed"))
                row["status_item"].setForeground(QColor("#FF6B81"))

        self._refresh_download_progress_ui()

        if len(self._finished_ok) + len(self._finished_failed) >= len(self._active_wids):
            if self._finished_failed:
                self._show_warn(
                    self._tr.tr("dlg_prelaunch_dl_error", failed=len(self._finished_failed))
                )
                self.lbl_status.setStyleSheet("color: #FF6B81; font-size: 12.5px; font-weight: 600;")
                self.lbl_status.setText(
                    self._tr.tr("dlg_prelaunch_dl_error", failed=len(self._finished_failed))
                )
                self.btn_download.setText(
                    self._tr.tr("dlg_prelaunch_btn_download", count=len(self._finished_failed))
                )
                self.btn_download.setEnabled(True)
                self.btn_download.setVisible(True)
                self.btn_recheck.setEnabled(True)
                self.btn_recheck.setVisible(True)
                self.btn_launch_anyway.setVisible(True)
            else:
                self._finalize_after_downloads(attempt=0)

    def _finalize_after_downloads(self, attempt: int = 0) -> None:
        if self._cleaned_up:
            return
        self.lbl_status.setStyleSheet("color: #9DC4F5; font-size: 12.5px;")
        self.lbl_status.setText(self._tr.tr("dlg_prelaunch_finalizing"))

        if self._rescan_mods_fn is not None:
            self._installed_mods = list(self._rescan_mods_fn())

        # Give Steam up to ~1.6s if it is still flushing a freshly downloaded mod to disk
        by_id, _by_name = index_mods_by_id_and_name(self._installed_mods)
        missing_on_disk = [
            wid for wid in self._active_wids if wid not in by_id or not by_id[wid].is_valid
        ]
        if missing_on_disk and attempt < 2 and self._rescan_mods_fn is not None:
            QTimer.singleShot(800, lambda a=attempt + 1: self._finalize_after_downloads(a))
            return

        unresolved = (
            self._check_result.unresolved_entries if self._check_result is not None else []
        )
        if unresolved:
            self._show_warn(
                self._tr.tr("dlg_prelaunch_unknown_id_warn", count=len(unresolved))
            )
            self.btn_recheck.setEnabled(True)
            self.btn_recheck.setVisible(True)
            self.btn_launch_anyway.setVisible(True)
            return

        total = len(self._check_result.entries) if self._check_result else len(self._active_wids)
        self.mods_all_ready = True
        self._set_progress_state("ok")
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100)
        self.lbl_status.setStyleSheet("color: #6CC79E; font-size: 12.5px; font-weight: 600;")
        self.lbl_status.setText(self._tr.tr("dlg_prelaunch_all_ready", count=total))
        self._auto_launch_timer.start(self._auto_launch_delay_ms)



