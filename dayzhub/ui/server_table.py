"""High-performance server table with resizable columns, clickable ping refresh, and Manage action."""

from __future__ import annotations

from typing import Dict, List, Optional, Set

from PySide6.QtCore import (
    QAbstractTableModel,
    QEvent,
    QModelIndex,
    QRect,
    QSortFilterProxyModel,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor, QFont, QFontMetrics, QMouseEvent, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableView,
    QWidget,
)

from dayzhub.i18n import Translator
from dayzhub.models import FilterState, ServerInfo
from dayzhub.services.a2s import A2SResult
from dayzhub.ui.theme import svg_pixmap

COL_FAV = 0
COL_NAME = 1
COL_MAP = 2
COL_PLAYERS = 3
COL_TIME = 4
COL_PING = 5
COL_PLAY = 6
COL_MANAGE = 7
COL_COUNT = 8

ROLE_SERVER = Qt.ItemDataRole.UserRole + 1
ROLE_SORT = Qt.ItemDataRole.UserRole + 2
ROLE_IS_FAV = Qt.ItemDataRole.UserRole + 3
ROLE_IS_DOWNLOADED = Qt.ItemDataRole.UserRole + 4


class ServerTableModel(QAbstractTableModel):
    """Backing table model storing DayZ servers and incremental A2S/ICMP ping updates."""

    def __init__(self, tr: Translator, parent=None) -> None:
        super().__init__(parent)
        self._tr = tr
        self._servers: List[ServerInfo] = []
        self._addr_to_row: Dict[str, int] = {}
        self._favourites: Set[str] = set()
        self._downloaded: Set[str] = set()

    def set_favourites(self, favs: Set[str]) -> None:
        self._favourites = set(favs)
        if self._servers:
            top = self.index(0, COL_FAV)
            bot = self.index(len(self._servers) - 1, COL_FAV)
            self.dataChanged.emit(top, bot, [ROLE_IS_FAV, ROLE_SORT])

    def set_downloaded(self, downloaded: Set[str]) -> None:
        self._downloaded = set(downloaded)
        if self._servers:
            top = self.index(0, COL_NAME)
            bot = self.index(len(self._servers) - 1, COL_NAME)
            self.dataChanged.emit(top, bot, [ROLE_IS_DOWNLOADED])

    def set_servers(self, servers: List[ServerInfo], append: bool = False) -> None:
        if not append:
            self.beginResetModel()
            self._servers = list(servers)
            self._rebuild_index()
            self.endResetModel()
        else:
            new_items = [s for s in servers if s.address not in self._addr_to_row]
            if not new_items:
                return
            start = len(self._servers)
            self.beginInsertRows(QModelIndex(), start, start + len(new_items) - 1)
            self._servers.extend(new_items)
            self._rebuild_index()
            self.endInsertRows()

    def upsert_server(self, srv: ServerInfo) -> None:
        row = self._addr_to_row.get(srv.address)
        if row is not None:
            self._servers[row] = srv
            self.dataChanged.emit(self.index(row, 0), self.index(row, COL_COUNT - 1))
        else:
            self.beginInsertRows(QModelIndex(), 0, 0)
            self._servers.insert(0, srv)
            self._rebuild_index()
            self.endInsertRows()

    def mark_ping_refreshing(self, address: str) -> None:
        row = self._addr_to_row.get(address)
        if row is None:
            return
        self._servers[row].ping = -2  # refreshing sentinel
        idx = self.index(row, COL_PING)
        self.dataChanged.emit(idx, idx)

    def update_ping_and_live(self, address: str, ping_ms: int, res: Optional[A2SResult]) -> None:
        row = self._addr_to_row.get(address)
        if row is None:
            return
        srv = self._servers[row]
        srv.ping = ping_ms
        if res is not None:
            srv.online = True
            if res.players >= 0 and res.max_players > 0:
                srv.players = res.players
                srv.max_players = res.max_players
            if res.time_str:
                srv.time = res.time_str
            if res.version:
                srv.version = res.version
            srv.password = res.password
            srv.third_person = res.third_person
        self.dataChanged.emit(self.index(row, COL_NAME), self.index(row, COL_PING))

    def all_servers(self) -> List[ServerInfo]:
        return self._servers

    def server_at(self, row: int) -> Optional[ServerInfo]:
        if 0 <= row < len(self._servers):
            return self._servers[row]
        return None

    def _rebuild_index(self) -> None:
        self._addr_to_row = {s.address: i for i, s in enumerate(self._servers)}

    def retranslate(self, tr: Translator) -> None:
        self._tr = tr
        self.headerDataChanged.emit(Qt.Orientation.Horizontal, 0, COL_COUNT - 1)

    # --- Qt overrides ---
    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._servers)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return COL_COUNT

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            headers = [
                "★",
                self._tr.tr("col_name"),
                self._tr.tr("col_map"),
                self._tr.tr("col_players"),
                self._tr.tr("col_time"),
                self._tr.tr("col_ping"),
                "",
                "",
            ]
            if 0 <= section < len(headers):
                return headers[section]
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.TextAlignmentRole:
            if section in (COL_FAV, COL_PLAYERS, COL_TIME, COL_PING, COL_PLAY, COL_MANAGE):
                return int(Qt.AlignmentFlag.AlignCenter)
            return int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
        return None

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        srv = self._servers[index.row()]
        col = index.column()

        if role == ROLE_SERVER:
            return srv
        if role == ROLE_IS_FAV:
            return srv.address in self._favourites
        if role == ROLE_IS_DOWNLOADED:
            return srv.address in self._downloaded

        if role == ROLE_SORT:
            if col == COL_FAV:
                return 0 if srv.address in self._favourites else 1
            if col == COL_NAME:
                return srv.name.lower()
            if col == COL_MAP:
                return srv.map_name.lower()
            if col == COL_PLAYERS:
                return srv.players
            if col == COL_TIME:
                return srv.time or "99:99"
            if col == COL_PING:
                if srv.ping is None or srv.ping == -2:
                    return 9998
                return 9999 if srv.ping < 0 else srv.ping
            return 0

        if role == Qt.ItemDataRole.DisplayRole:
            if col == COL_MAP:
                return srv.map_name or "—"
            if col == COL_PLAYERS:
                return f"{srv.players}/{srv.max_players}" if srv.max_players else str(srv.players)
            if col == COL_TIME:
                return srv.time or "--:--"
            if col == COL_PING:
                if srv.ping is None or srv.ping == -2:
                    return "..."
                if srv.ping < 0:
                    return "—"
                return f"{srv.ping} ms"

        if role == Qt.ItemDataRole.ToolTipRole:
            if col == COL_NAME:
                mods_txt = ", ".join(srv.mods[:12])
                if len(srv.mods) > 12:
                    mods_txt += f" (+{len(srv.mods) - 12})"
                return f"{srv.name}\n{srv.address}\n{mods_txt or 'Vanilla'}"
            if col == COL_FAV:
                return self._tr.tr("tip_favourite")
            if col == COL_PING:
                return self._tr.tr("tip_ping_refresh")
            if col == COL_PLAY:
                return self._tr.tr("tip_play")
            if col == COL_MANAGE:
                return self._tr.tr("tip_manage")

        return None


class ServerFilterProxyModel(QSortFilterProxyModel):
    """Applies all filter checkboxes, search query, map, version, and max ping."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._filters = FilterState()
        self._favourites: Set[str] = set()
        self._downloaded: Set[str] = set()
        self._played_on: Set[str] = set()
        self._hidden: Set[str] = set()
        self._local_version: str = ""
        self.setSortRole(ROLE_SORT)
        self.setDynamicSortFilter(True)

    def set_context(
        self,
        favourites: Set[str],
        played_on: Set[str],
        hidden: Set[str],
        local_version: str = "",
        downloaded: Optional[Set[str]] = None,
    ) -> None:
        self._favourites = set(favourites)
        self._downloaded = set(downloaded or set())
        self._played_on = set(played_on)
        self._hidden = set(hidden)
        self._local_version = local_version.strip()
        self.invalidateFilter()

    def set_filters(self, filters: FilterState) -> None:
        self._filters = filters
        self.invalidateFilter()

    def filterAcceptsRow(self, source_row: int, source_parent: QModelIndex) -> bool:
        model: ServerTableModel = self.sourceModel()  # type: ignore[assignment]
        srv = model.server_at(source_row)
        if srv is None:
            return False

        f = self._filters
        addr = srv.address

        is_hidden = addr in self._hidden
        if is_hidden and not f.show_hidden:
            return False

        if f.favourites_only and addr not in self._favourites:
            return False
        if f.downloaded_only and addr not in self._downloaded:
            return False
        if f.played_on and addr not in self._played_on:
            return False
        if f.has_players and srv.players <= 0:
            return False
        if f.hide_password and srv.password:
            return False
        if f.modded_only and not srv.modded:
            return False
        if f.vanilla_only and srv.modded:
            return False
        if f.online_only and not srv.online:
            return False
        if f.first_person and not f.third_person:
            if srv.third_person:
                return False
        elif f.third_person and not f.first_person:
            if not srv.third_person:
                return False
        if f.not_full and srv.is_full:
            return False
        if f.same_version and self._local_version:
            local_prefix = ".".join(self._local_version.split(".")[:2])
            if local_prefix and not srv.version.startswith(local_prefix):
                return False

        if f.map_name and srv.map_name.lower() != f.map_name.lower():
            return False
        if f.version and srv.version != f.version:
            return False
        if f.max_ping > 0:
            if srv.ping is None or srv.ping < 0 or srv.ping > f.max_ping:
                return False

        if f.search:
            q = f.search.lower()
            haystack = f"{srv.name} {srv.address} {srv.map_name} {' '.join(srv.mods)}".lower()
            if q not in haystack:
                return False

        return True


class ServerRowDelegate(QStyledItemDelegate):
    """Custom delegate rendering 2-line server cells, clickable ping refresh, Play & Manage icons."""

    star_clicked = Signal(QModelIndex)
    ping_clicked = Signal(QModelIndex)
    play_clicked = Signal(QModelIndex)
    manage_clicked = Signal(QModelIndex)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._font_title = QFont("Segoe UI", 10, QFont.Weight.Bold)
        self._font_sub = QFont("Segoe UI", 8)
        self._font_cell = QFont("Segoe UI", 9)
        self._font_ping = QFont("Segoe UI", 9, QFont.Weight.DemiBold)
        self._font_badge = QFont("Segoe UI", 7, QFont.Weight.Bold)
        self._hover_row: int = -1
        self._hover_btn: tuple[int, int] = (-1, -1)
        self._pressed_btn: tuple[int, int] = (-1, -1)

    @staticmethod
    def action_btn_rect(cell_rect: QRect) -> QRect:
        w, h = 30, 28
        x = cell_rect.left() + (cell_rect.width() - w) // 2
        y = cell_rect.top() + (cell_rect.height() - h) // 2
        return QRect(x, y, w, h)

    def set_hover_state(
        self,
        hover_row: int,
        hover_btn: tuple[int, int],
        pressed_btn: Optional[tuple[int, int]] = None,
    ) -> bool:
        new_pressed = self._pressed_btn if pressed_btn is None else pressed_btn
        changed = (
            hover_row != self._hover_row
            or hover_btn != self._hover_btn
            or new_pressed != self._pressed_btn
        )
        self._hover_row = hover_row
        self._hover_btn = hover_btn
        self._pressed_btn = new_pressed
        return changed

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = option.rect
        row = index.row()
        is_selected = bool(option.state & QStyle.StateFlag.State_Selected)
        is_row_hover = (row == self._hover_row) or bool(option.state & QStyle.StateFlag.State_MouseOver)

        # Dark acrylic translucent row background with recessed selection
        if is_selected:
            painter.fillRect(rect, QColor(9, 12, 18, 210))
        elif is_row_hover:
            painter.fillRect(rect, QColor(28, 34, 46, 155))
        else:
            painter.fillRect(rect, QColor(15, 18, 25, 115))

        # Subtle frosted glass divider hairline
        painter.setPen(QPen(QColor(255, 255, 255, 14), 1))
        painter.drawLine(rect.left(), rect.bottom(), rect.right(), rect.bottom())

        srv: Optional[ServerInfo] = index.data(ROLE_SERVER)
        if srv is None:
            painter.restore()
            return

        col = index.column()

        # Left recessed slate indicator bar on selected row
        if is_selected and col == COL_FAV:
            painter.fillRect(QRect(rect.left(), rect.top() + 5, 3, rect.height() - 10), QColor("#4A5264"))

        if col == COL_FAV:
            is_fav = bool(index.data(ROLE_IS_FAV))
            pm = svg_pixmap("star_filled" if is_fav else "star_outline", 18)
            x = rect.center().x() - pm.width() // 2
            y = rect.center().y() - pm.height() // 2
            painter.drawPixmap(x, y, pm)

        elif col == COL_NAME:
            pad_x = 10
            top_y = rect.top() + 7
            avail_w = max(40, rect.width() - pad_x * 2)
            is_dl = bool(index.data(ROLE_IS_DOWNLOADED))

            badge_w = 28 if is_dl else 0
            icons_w = 20 + (18 if srv.password else 0) + (badge_w + 6 if is_dl else 0)
            painter.setFont(self._font_title)
            fm_title = QFontMetrics(self._font_title)
            title_text = fm_title.elidedText(srv.name, Qt.TextElideMode.ElideRight, max(30, avail_w - icons_w))
            painter.setPen(QColor("#EAEFF7" if srv.online else "#626A79"))
            title_rect = QRect(rect.left() + pad_x, top_y, avail_w - icons_w, 20)
            painter.drawText(title_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, title_text)

            text_w = fm_title.horizontalAdvance(title_text)
            icon_x = min(rect.left() + pad_x + text_w + 6, rect.right() - icons_w)
            person_pm = svg_pixmap("person", 14)
            painter.drawPixmap(icon_x, top_y + 3, person_pm)
            next_x = icon_x + 17
            if srv.password:
                lock_pm = svg_pixmap("lock", 13)
                painter.drawPixmap(next_x, top_y + 3, lock_pm)
                next_x += 17
            if is_dl:
                badge_rect = QRect(next_x + 2, top_y + 2, badge_w, 16)
                painter.setPen(QPen(QColor("#255641"), 1))
                painter.setBrush(QColor("#0B1512"))
                painter.drawRoundedRect(badge_rect, 4, 4)
                painter.setFont(self._font_badge)
                painter.setPen(QColor("#7CE0AF"))
                painter.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, "DL")

            painter.setFont(self._font_sub)
            fm_sub = QFontMetrics(self._font_sub)
            sub_raw = f"{srv.address} | {srv.mods_summary}"
            sub_text = fm_sub.elidedText(sub_raw, Qt.TextElideMode.ElideRight, avail_w)
            painter.setPen(QColor("#7C8596"))
            sub_rect = QRect(rect.left() + pad_x, top_y + 21, avail_w, 18)
            painter.drawText(sub_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, sub_text)

        elif col == COL_MAP:
            painter.setFont(self._font_cell)
            painter.setPen(QColor("#B8C1CE"))
            fm = QFontMetrics(self._font_cell)
            map_txt = fm.elidedText(srv.map_name or "—", Qt.TextElideMode.ElideRight, max(20, rect.width() - 12))
            painter.drawText(
                rect.adjusted(6, 0, -6, 0),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                map_txt,
            )

        elif col == COL_PLAYERS:
            painter.setFont(self._font_cell)
            if not srv.online:
                color = QColor("#5B6373")
            elif srv.is_full:
                color = QColor("#D96C7C")
            elif srv.max_players > 0 and srv.players / srv.max_players >= 0.8:
                color = QColor("#D4B062")
            elif srv.players > 0:
                color = QColor("#DCE3EE")
            else:
                color = QColor("#6E7788")
            painter.setPen(color)
            txt = f"{srv.players}/{srv.max_players}" if srv.max_players else str(srv.players)
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, txt)

        elif col == COL_TIME:
            painter.setFont(self._font_cell)
            painter.setPen(QColor("#B8C1CE"))
            t_str = srv.time or "--:--"
            is_night = False
            if len(t_str) >= 2 and t_str[:2].isdigit():
                hr = int(t_str[:2])
                is_night = hr < 6 or hr >= 20
            icon_pm = svg_pixmap("moon" if is_night else "sun", 13)
            ix = rect.left() + 8
            iy = rect.center().y() - icon_pm.height() // 2
            painter.drawPixmap(ix, iy, icon_pm)
            painter.drawText(
                rect.adjusted(24, 0, -4, 0),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                t_str,
            )

        elif col == COL_PING:
            # Subtle recessed pill cue ONLY when hovering this ping cell
            if (row, COL_PING) == self._hover_btn:
                pill_r = rect.adjusted(6, 12, -6, -12)
                painter.setPen(QPen(QColor(255, 255, 255, 42), 1))
                painter.setBrush(QColor(10, 13, 19, 195))
                painter.drawRoundedRect(pill_r, 6, 6)

            painter.setFont(self._font_ping)
            if srv.ping == -2:
                painter.setPen(QColor("#B8C3D4"))
                txt = "..."
            elif srv.ping is None:
                painter.setPen(QColor("#6E7788"))
                txt = "↻"
            elif srv.ping < 0:
                painter.setPen(QColor("#626A79"))
                txt = "—"
            else:
                if srv.ping < 80:
                    painter.setPen(QColor("#6CC79E"))
                elif srv.ping < 150:
                    painter.setPen(QColor("#D4B062"))
                else:
                    painter.setPen(QColor("#D96C7C"))
                txt = f"{srv.ping} ms"
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, txt)

        elif col == COL_PLAY:
            play_r = self.action_btn_rect(rect)
            is_btn_hover = (row, COL_PLAY) == self._hover_btn
            is_btn_pressed = (row, COL_PLAY) == self._pressed_btn

            if is_btn_pressed:
                painter.setPen(QPen(QColor("#2B674D"), 1))
                painter.setBrush(QColor(10, 28, 20, 235))
            elif is_btn_hover:
                painter.setPen(QPen(QColor("#38D389"), 1))
                painter.setBrush(QColor(15, 42, 30, 225))
            else:
                painter.setPen(QPen(QColor(255, 255, 255, 26), 1))
                painter.setBrush(QColor(14, 18, 26, 175))
            painter.drawRoundedRect(play_r, 7, 7)

            play_pm = svg_pixmap("play" if (is_btn_hover or is_btn_pressed) else "play_neon", 13)
            painter.drawPixmap(
                play_r.center().x() - play_pm.width() // 2 + 1,
                play_r.center().y() - play_pm.height() // 2,
                play_pm,
            )

        elif col == COL_MANAGE:
            manage_r = self.action_btn_rect(rect)
            is_btn_hover = (row, COL_MANAGE) == self._hover_btn
            is_btn_pressed = (row, COL_MANAGE) == self._pressed_btn

            if is_btn_pressed:
                painter.setPen(QPen(QColor("#4F5D78"), 1))
                painter.setBrush(QColor(12, 16, 24, 235))
            elif is_btn_hover:
                painter.setPen(QPen(QColor("#6B7C9C"), 1))
                painter.setBrush(QColor(28, 35, 50, 225))
            else:
                painter.setPen(QPen(QColor(255, 255, 255, 26), 1))
                painter.setBrush(QColor(14, 18, 26, 175))
            painter.drawRoundedRect(manage_r, 7, 7)

            manage_pm = svg_pixmap("manage", 14)
            painter.drawPixmap(
                manage_r.center().x() - manage_pm.width() // 2,
                manage_r.center().y() - manage_pm.height() // 2,
                manage_pm,
            )

        painter.restore()

    def editorEvent(self, event, model, option, index: QModelIndex) -> bool:
        if event.type() == QEvent.Type.MouseButtonRelease and isinstance(event, QMouseEvent):
            if event.button() == Qt.MouseButton.LeftButton:
                col = index.column()
                pos = event.position().toPoint()
                if col == COL_FAV:
                    self.star_clicked.emit(index)
                    return True
                if col == COL_PING:
                    self.ping_clicked.emit(index)
                    return True
                if col == COL_PLAY:
                    if self.action_btn_rect(option.rect).contains(pos):
                        self.play_clicked.emit(index)
                        return True
                if col == COL_MANAGE:
                    if self.action_btn_rect(option.rect).contains(pos):
                        self.manage_clicked.emit(index)
                        return True
        return super().editorEvent(event, model, option, index)


class ServerTableView(QTableView):
    """Configured QTableView where NAME stretches with window width and Play / Manage are separate columns."""

    DEFAULT_WIDTHS = {
        COL_FAV: 38,
        COL_MAP: 126,
        COL_PLAYERS: 98,
        COL_TIME: 82,
        COL_PING: 82,
        COL_PLAY: 42,
        COL_MANAGE: 42,
    }

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setShowGrid(False)
        self.setAlternatingRowColors(False)
        self.setSortingEnabled(True)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)

        vh = self.verticalHeader()
        vh.setVisible(False)
        vh.setDefaultSectionSize(52)

        hh = self.horizontalHeader()
        hh.setHighlightSections(False)
        hh.setStretchLastSection(False)
        hh.setMinimumSectionSize(38)
        hh.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self._last_sort_col: int = COL_PLAYERS
        self._last_sort_order: Qt.SortOrder = Qt.SortOrder.DescendingOrder
        hh.sectionClicked.connect(self._on_header_section_clicked)

    def _on_header_section_clicked(self, section: int) -> None:
        if section in (COL_PLAY, COL_MANAGE):
            self.sortByColumn(self._last_sort_col, self._last_sort_order)
        else:
            hh = self.horizontalHeader()
            self._last_sort_col = hh.sortIndicatorSection()
            self._last_sort_order = hh.sortIndicatorOrder()

    def _hit_interactive_btn(self, pos) -> tuple[int, tuple[int, int]]:
        idx = self.indexAt(pos)
        if not idx.isValid():
            return -1, (-1, -1)
        row = idx.row()
        col = idx.column()
        if col in (COL_PLAY, COL_MANAGE):
            cell_rect = self.visualRect(idx)
            if ServerRowDelegate.action_btn_rect(cell_rect).contains(pos):
                return row, (row, col)
            return row, (-1, -1)
        if col in (COL_FAV, COL_PING):
            return row, (row, col)
        return row, (-1, -1)

    def _update_delegate_hover(
        self,
        hover_row: int,
        hover_btn: tuple[int, int],
        pressed_btn: Optional[tuple[int, int]] = None,
    ) -> None:
        delegate = self.itemDelegate()
        if not isinstance(delegate, ServerRowDelegate):
            return
        prev_row = delegate._hover_row
        if delegate.set_hover_state(hover_row, hover_btn, pressed_btn):
            if prev_row >= 0:
                self._repaint_row(prev_row)
            if hover_row >= 0 and hover_row != prev_row:
                self._repaint_row(hover_row)
            elif hover_row >= 0:
                self._repaint_row(hover_row)

        if hover_btn != (-1, -1):
            self.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            self.viewport().unsetCursor()

    def _repaint_row(self, row: int) -> None:
        m = self.model()
        if m is None or row < 0 or row >= m.rowCount():
            return
        left_rect = self.visualRect(m.index(row, 0))
        right_rect = self.visualRect(m.index(row, m.columnCount() - 1))
        if left_rect.isValid() and right_rect.isValid():
            self.viewport().update(left_rect.united(right_rect))

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        row, btn = self._hit_interactive_btn(event.position().toPoint())
        self._update_delegate_hover(row, btn)
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            row, btn = self._hit_interactive_btn(event.position().toPoint())
            self._update_delegate_hover(row, btn, pressed_btn=btn)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        row, btn = self._hit_interactive_btn(event.position().toPoint())
        self._update_delegate_hover(row, btn, pressed_btn=(-1, -1))
        super().mouseReleaseEvent(event)

    def leaveEvent(self, event: QEvent) -> None:
        self._update_delegate_hover(-1, (-1, -1), pressed_btn=(-1, -1))
        super().leaveEvent(event)

    def configure_columns(self, saved_widths: Optional[Dict[str, int]] = None) -> None:
        hh = self.horizontalHeader()
        hh.setSectionResizeMode(COL_FAV, QHeaderView.ResizeMode.Fixed)
        # COL_NAME automatically stretches/shrinks with window width so Play & Manage stay pinned right
        hh.setSectionResizeMode(COL_NAME, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(COL_MAP, QHeaderView.ResizeMode.Interactive)
        hh.setSectionResizeMode(COL_PLAYERS, QHeaderView.ResizeMode.Interactive)
        hh.setSectionResizeMode(COL_TIME, QHeaderView.ResizeMode.Interactive)
        hh.setSectionResizeMode(COL_PING, QHeaderView.ResizeMode.Interactive)
        hh.setSectionResizeMode(COL_PLAY, QHeaderView.ResizeMode.Fixed)
        hh.setSectionResizeMode(COL_MANAGE, QHeaderView.ResizeMode.Fixed)

        saved = saved_widths or {}
        for col, default_w in self.DEFAULT_WIDTHS.items():
            if col in (COL_FAV, COL_PLAY, COL_MANAGE):
                self.setColumnWidth(col, default_w)
            else:
                w = saved.get(str(col), default_w)
                self.setColumnWidth(col, max(54, min(420, int(w))))

    def export_column_widths(self) -> Dict[str, int]:
        return {
            str(col): self.columnWidth(col)
            for col in (COL_MAP, COL_PLAYERS, COL_TIME, COL_PING)
        }
