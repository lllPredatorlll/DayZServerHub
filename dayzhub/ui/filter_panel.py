"""Left sidebar Filters panel matching the DZSA Launcher layout."""

from __future__ import annotations

from typing import List

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from dayzhub.i18n import Translator
from dayzhub.models import FilterState


class FilterPanel(QWidget):
    """Left-side filter sidebar with search, dropdowns, 12 checkboxes, RESET, and REFRESH."""

    filters_changed = Signal(FilterState)
    refresh_requested = Signal()

    PING_VALUES = [0, 50, 100, 150, 200, 300]

    def __init__(self, tr: Translator, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._tr = tr
        self._suppress_emit = False
        self._pending_map: str = ""
        self._pending_version: str = ""
        self.setObjectName("FilterPanel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedWidth(228)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        # Heading
        self.lbl_heading = QLabel(self)
        self.lbl_heading.setObjectName("FiltersHeading")
        layout.addWidget(self.lbl_heading)

        # Search input
        self.search_input = QLineEdit(self)
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self._emit_state)
        layout.addWidget(self.search_input)

        # Dropdown grid (Map, Version, Max ping)
        grid = QGridLayout()
        grid.setContentsMargins(0, 4, 0, 4)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(7)

        self.lbl_map = QLabel(self)
        self.lbl_map.setProperty("class", "FilterFieldLabel")
        self.combo_map = QComboBox(self)
        self.combo_map.currentIndexChanged.connect(self._emit_state)

        self.lbl_version = QLabel(self)
        self.lbl_version.setProperty("class", "FilterFieldLabel")
        self.combo_version = QComboBox(self)
        self.combo_version.currentIndexChanged.connect(self._emit_state)

        self.lbl_max_ping = QLabel(self)
        self.lbl_max_ping.setProperty("class", "FilterFieldLabel")
        self.combo_ping = QComboBox(self)
        self.combo_ping.currentIndexChanged.connect(self._emit_state)

        grid.addWidget(self.lbl_map, 0, 0)
        grid.addWidget(self.combo_map, 0, 1)
        grid.addWidget(self.lbl_version, 1, 0)
        grid.addWidget(self.combo_version, 1, 1)
        grid.addWidget(self.lbl_max_ping, 2, 0)
        grid.addWidget(self.combo_ping, 2, 1)
        grid.setColumnStretch(0, 0)
        grid.setColumnStretch(1, 1)
        layout.addLayout(grid)

        # Scrollable container holding all 12 checkboxes cleanly at any window height
        cb_scroll = QScrollArea(self)
        cb_scroll.setObjectName("FilterCheckContainer")
        cb_scroll.setWidgetResizable(True)
        cb_scroll.setFrameShape(QFrame.Shape.NoFrame)
        cb_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self.cb_box = QWidget()
        self.cb_box.setStyleSheet("background: transparent;")
        cb_layout = QVBoxLayout(self.cb_box)
        cb_layout.setContentsMargins(9, 8, 9, 8)
        cb_layout.setSpacing(6)

        self.cb_favourites = self._make_cb()
        self.cb_downloaded = self._make_cb()
        self.cb_played_on = self._make_cb()
        self.cb_has_players = self._make_cb()
        self.cb_hide_password = self._make_cb()
        self.cb_modded_only = self._make_cb()
        self.cb_vanilla_only = self._make_cb()
        self.cb_online_only = self._make_cb()
        self.cb_first_person = self._make_cb()
        self.cb_third_person = self._make_cb()
        self.cb_not_full = self._make_cb()
        self.cb_same_version = self._make_cb()
        self.cb_show_hidden = self._make_cb()

        # Mutually exclusive helper: modded vs vanilla
        self.cb_modded_only.toggled.connect(self._on_modded_toggled)
        self.cb_vanilla_only.toggled.connect(self._on_vanilla_toggled)

        for cb in (
            self.cb_favourites,
            self.cb_downloaded,
            self.cb_played_on,
            self.cb_has_players,
            self.cb_hide_password,
            self.cb_modded_only,
            self.cb_vanilla_only,
            self.cb_online_only,
            self.cb_first_person,
            self.cb_third_person,
            self.cb_not_full,
            self.cb_same_version,
            self.cb_show_hidden,
        ):
            cb_layout.addWidget(cb)
        cb_layout.addStretch(1)

        cb_scroll.setWidget(self.cb_box)
        layout.addWidget(cb_scroll, 1)

        # Action buttons: RESET and REFRESH
        self.btn_reset = QPushButton(self)
        self.btn_reset.setProperty("class", "FlatOutlineBtn")
        self.btn_reset.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_reset.clicked.connect(self.reset_filters)
        layout.addWidget(self.btn_reset)

        self.btn_refresh = QPushButton(self)
        self.btn_refresh.setProperty("class", "FlatOutlineBtn")
        self.btn_refresh.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_refresh.clicked.connect(self.refresh_requested.emit)
        layout.addWidget(self.btn_refresh)

        self._populate_ping_combo()
        self.set_available_facets([], [])
        self.retranslate(tr)

    def _make_cb(self) -> QCheckBox:
        cb = QCheckBox(self.cb_box)
        cb.setCursor(Qt.CursorShape.PointingHandCursor)
        cb.toggled.connect(self._emit_state)
        return cb

    def _on_modded_toggled(self, checked: bool) -> None:
        if checked and self.cb_vanilla_only.isChecked():
            self._suppress_emit = True
            self.cb_vanilla_only.setChecked(False)
            self._suppress_emit = False

    def _on_vanilla_toggled(self, checked: bool) -> None:
        if checked and self.cb_modded_only.isChecked():
            self._suppress_emit = True
            self.cb_modded_only.setChecked(False)
            self._suppress_emit = False

    def _populate_ping_combo(self) -> None:
        current = self.combo_ping.currentData()
        self._suppress_emit = True
        self.combo_ping.clear()
        for val in self.PING_VALUES:
            label = self._tr.tr("filter_any") if val == 0 else f"≤ {val} ms"
            self.combo_ping.addItem(label, val)
        if current is not None:
            idx = self.combo_ping.findData(current)
            if idx >= 0:
                self.combo_ping.setCurrentIndex(idx)
        self._suppress_emit = False

    def set_available_facets(self, maps: List[str], versions: List[str]) -> None:
        """Update Map and Version dropdowns while preserving current or pending saved selection."""
        cur_map = str(self.combo_map.currentData() or self._pending_map or "")
        cur_ver = str(self.combo_version.currentData() or self._pending_version or "")

        self._suppress_emit = True
        self.combo_map.clear()
        self.combo_map.addItem("", "")
        map_set = sorted(set(m for m in maps if m), key=str.lower)
        if cur_map and cur_map not in map_set:
            map_set.insert(0, cur_map)
        for m in map_set:
            self.combo_map.addItem(m, m)
        idx = self.combo_map.findData(cur_map)
        self.combo_map.setCurrentIndex(max(0, idx))
        if idx > 0:
            self._pending_map = ""

        self.combo_version.clear()
        self.combo_version.addItem("", "")
        ver_set = sorted(set(v for v in versions if v), reverse=True)
        if cur_ver and cur_ver not in ver_set:
            ver_set.insert(0, cur_ver)
        for v in ver_set:
            self.combo_version.addItem(v, v)
        idx_v = self.combo_version.findData(cur_ver)
        self.combo_version.setCurrentIndex(max(0, idx_v))
        if idx_v > 0:
            self._pending_version = ""
        self._suppress_emit = False

    def apply_filter_state(self, state: FilterState) -> None:
        """Restore persisted filter values into all controls without triggering redundant saves."""
        self._suppress_emit = True
        self.search_input.setText(state.search or "")

        self._pending_map = state.map_name or ""
        if self._pending_map:
            idx_m = self.combo_map.findData(self._pending_map)
            if idx_m < 0:
                self.combo_map.addItem(self._pending_map, self._pending_map)
                idx_m = self.combo_map.findData(self._pending_map)
            self.combo_map.setCurrentIndex(max(0, idx_m))
        else:
            self.combo_map.setCurrentIndex(0)

        self._pending_version = state.version or ""
        if self._pending_version:
            idx_v = self.combo_version.findData(self._pending_version)
            if idx_v < 0:
                self.combo_version.addItem(self._pending_version, self._pending_version)
                idx_v = self.combo_version.findData(self._pending_version)
            self.combo_version.setCurrentIndex(max(0, idx_v))
        else:
            self.combo_version.setCurrentIndex(0)

        idx_p = self.combo_ping.findData(int(state.max_ping or 0))
        self.combo_ping.setCurrentIndex(max(0, idx_p))

        self.cb_favourites.setChecked(bool(state.favourites_only))
        self.cb_downloaded.setChecked(bool(state.downloaded_only))
        self.cb_played_on.setChecked(bool(state.played_on))
        self.cb_has_players.setChecked(bool(state.has_players))
        self.cb_hide_password.setChecked(bool(state.hide_password))
        self.cb_modded_only.setChecked(bool(state.modded_only))
        self.cb_vanilla_only.setChecked(bool(state.vanilla_only) and not bool(state.modded_only))
        self.cb_online_only.setChecked(bool(state.online_only))
        self.cb_first_person.setChecked(bool(state.first_person))
        self.cb_third_person.setChecked(bool(state.third_person))
        self.cb_not_full.setChecked(bool(state.not_full))
        self.cb_same_version.setChecked(bool(state.same_version))
        self.cb_show_hidden.setChecked(bool(state.show_hidden))
        self._suppress_emit = False

    def current_state(self) -> FilterState:
        return FilterState(
            search=self.search_input.text().strip(),
            map_name=str(self.combo_map.currentData() or self._pending_map or ""),
            version=str(self.combo_version.currentData() or self._pending_version or ""),
            max_ping=int(self.combo_ping.currentData() or 0),
            favourites_only=self.cb_favourites.isChecked(),
            downloaded_only=self.cb_downloaded.isChecked(),
            played_on=self.cb_played_on.isChecked(),
            has_players=self.cb_has_players.isChecked(),
            hide_password=self.cb_hide_password.isChecked(),
            modded_only=self.cb_modded_only.isChecked(),
            vanilla_only=self.cb_vanilla_only.isChecked(),
            online_only=self.cb_online_only.isChecked(),
            first_person=self.cb_first_person.isChecked(),
            third_person=self.cb_third_person.isChecked(),
            not_full=self.cb_not_full.isChecked(),
            same_version=self.cb_same_version.isChecked(),
            show_hidden=self.cb_show_hidden.isChecked(),
        )

    def reset_filters(self) -> None:
        self._suppress_emit = True
        self._pending_map = ""
        self._pending_version = ""
        self.search_input.clear()
        self.combo_map.setCurrentIndex(0)
        self.combo_version.setCurrentIndex(0)
        self.combo_ping.setCurrentIndex(0)
        for cb in (
            self.cb_favourites,
            self.cb_downloaded,
            self.cb_played_on,
            self.cb_has_players,
            self.cb_hide_password,
            self.cb_modded_only,
            self.cb_vanilla_only,
            self.cb_online_only,
            self.cb_first_person,
            self.cb_third_person,
            self.cb_not_full,
            self.cb_same_version,
            self.cb_show_hidden,
        ):
            cb.setChecked(False)
        self._suppress_emit = False
        self._emit_state()

    def set_refreshing(self, busy: bool) -> None:
        self.btn_refresh.setEnabled(not busy)

    def _emit_state(self) -> None:
        if not self._suppress_emit:
            self.filters_changed.emit(self.current_state())

    def retranslate(self, tr: Translator) -> None:
        self._tr = tr
        self.lbl_heading.setText(tr.tr("filters_title"))
        self.search_input.setPlaceholderText(tr.tr("search_placeholder"))
        self.lbl_map.setText(tr.tr("filter_map"))
        self.lbl_version.setText(tr.tr("filter_version"))
        self.lbl_max_ping.setText(tr.tr("filter_max_ping"))
        self._populate_ping_combo()

        self.cb_favourites.setText(tr.tr("cb_favourites"))
        self.cb_downloaded.setText(tr.tr("filter_downloaded"))
        self.cb_played_on.setText(tr.tr("cb_played_on"))
        self.cb_has_players.setText(tr.tr("cb_has_players"))
        self.cb_hide_password.setText(tr.tr("cb_hide_password"))
        self.cb_modded_only.setText(tr.tr("cb_modded_only"))
        self.cb_vanilla_only.setText(tr.tr("cb_vanilla_only"))
        self.cb_online_only.setText(tr.tr("cb_online_only"))
        self.cb_first_person.setText(tr.tr("cb_first_person"))
        self.cb_third_person.setText(tr.tr("cb_third_person"))
        self.cb_not_full.setText(tr.tr("cb_not_full"))
        self.cb_same_version.setText(tr.tr("cb_same_version"))
        self.cb_show_hidden.setText(tr.tr("cb_show_hidden"))

        self.btn_reset.setText(tr.tr("btn_reset"))
        self.btn_refresh.setText(tr.tr("btn_refresh"))
