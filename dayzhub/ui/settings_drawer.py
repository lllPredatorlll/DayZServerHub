"""Standalone Settings tab page for DayZServerHub with two-column dark cards and EN/RU switch."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from dayzhub import APP_NAME, APP_VERSION
from dayzhub.i18n import AVAILABLE_LANGUAGES, Translator
from dayzhub.models import LauncherSettings


class SettingsView(QWidget):
    """Standalone Settings tab page integrated inside the main QStackedWidget."""

    settings_changed = Signal(LauncherSettings)
    language_changed = Signal(str)
    verify_mods_requested = Signal()
    unsubscribe_mods_requested = Signal()

    def __init__(self, settings: LauncherSettings, tr: Translator, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._settings = settings
        self._tr = tr
        self._loading = False

        self.setObjectName("SettingsPage")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")

        container = QWidget()
        container.setStyleSheet("background: transparent;")
        outer_lay = QVBoxLayout(container)
        outer_lay.setContentsMargins(14, 10, 14, 14)
        outer_lay.setSpacing(12)

        # Two balanced dark cards side-by-side
        cards_row = QHBoxLayout()
        cards_row.setSpacing(14)

        # ===== Left Card: General & Game Launch =====
        left_card = QFrame(container)
        left_card.setProperty("class", "SettingsCard")
        left_lay = QVBoxLayout(left_card)
        left_lay.setContentsMargins(18, 16, 18, 16)
        left_lay.setSpacing(8)

        self.lbl_card_general = QLabel(left_card)
        self.lbl_card_general.setProperty("class", "SettingsCardTitle")
        left_lay.addWidget(self.lbl_card_general)

        # Language switcher (EN / RU)
        lang_row = QHBoxLayout()
        lang_row.setSpacing(10)
        self.lbl_language = QLabel(left_card)
        self.lbl_language.setProperty("class", "SettingsSectionLabel")
        self.combo_language = QComboBox(left_card)
        for code, label in AVAILABLE_LANGUAGES:
            self.combo_language.addItem(label, code)
        self.combo_language.setFixedWidth(165)
        self.combo_language.currentIndexChanged.connect(self._on_language_selected)
        lang_row.addWidget(self.lbl_language)
        lang_row.addStretch(1)
        lang_row.addWidget(self.combo_language)
        left_lay.addLayout(lang_row)

        # DayZ Standalone Path + BROWSE
        self.lbl_dayz_path = QLabel(left_card)
        self.lbl_dayz_path.setProperty("class", "SettingsSectionLabel")
        left_lay.addWidget(self.lbl_dayz_path)

        path_row = QHBoxLayout()
        path_row.setSpacing(8)
        self.edit_dayz_path = QLineEdit(left_card)
        self.edit_dayz_path.textChanged.connect(self._on_field_changed)
        self.btn_browse = QPushButton(left_card)
        self.btn_browse.setProperty("class", "FlatOutlineBtn")
        self.btn_browse.setFixedWidth(96)
        self.btn_browse.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_browse.clicked.connect(self._browse_dayz_path)
        path_row.addWidget(self.edit_dayz_path, 1)
        path_row.addWidget(self.btn_browse)
        left_lay.addLayout(path_row)

        # In-game Name
        self.lbl_ingame_name = QLabel(left_card)
        self.lbl_ingame_name.setProperty("class", "SettingsSectionLabel")
        self.edit_ingame_name = QLineEdit(left_card)
        self.edit_ingame_name.textChanged.connect(self._on_field_changed)
        left_lay.addWidget(self.lbl_ingame_name)
        left_lay.addWidget(self.edit_ingame_name)

        div_left = QFrame(left_card)
        div_left.setProperty("class", "SettingsDivider")
        left_lay.addSpacing(4)
        left_lay.addWidget(div_left)
        left_lay.addSpacing(2)

        # Launch flags 2-column grid
        flags_grid = QGridLayout()
        flags_grid.setContentsMargins(0, 2, 0, 2)
        flags_grid.setHorizontalSpacing(16)
        flags_grid.setVerticalSpacing(8)

        self.cb_no_splash = self._make_cb(left_card)
        self.cb_no_benchmark = self._make_cb(left_card)
        self.cb_no_pause = self._make_cb(left_card)
        self.cb_script_debug = self._make_cb(left_card)
        self.cb_window_mode = self._make_cb(left_card)

        flags_grid.addWidget(self.cb_no_splash, 0, 0)
        flags_grid.addWidget(self.cb_no_benchmark, 0, 1)
        flags_grid.addWidget(self.cb_no_pause, 1, 0)
        flags_grid.addWidget(self.cb_script_debug, 1, 1)
        flags_grid.addWidget(self.cb_window_mode, 2, 0)
        left_lay.addLayout(flags_grid)

        # Additional Launch Options
        self.lbl_add_launch = QLabel(left_card)
        self.lbl_add_launch.setProperty("class", "SettingsSectionLabel")
        left_lay.addSpacing(4)
        left_lay.addWidget(self.lbl_add_launch)

        launch_row = QHBoxLayout()
        launch_row.setSpacing(16)
        self.cb_skip_be = self._make_cb(left_card)
        self.cb_run_admin = self._make_cb(left_card)
        launch_row.addWidget(self.cb_skip_be, 1)
        launch_row.addWidget(self.cb_run_admin, 1)
        left_lay.addLayout(launch_row)

        left_lay.addStretch(1)
        cards_row.addWidget(left_card, 1)

        # ===== Right Card: Parameters, Mods & Advanced =====
        right_card = QFrame(container)
        right_card.setProperty("class", "SettingsCard")
        right_lay = QVBoxLayout(right_card)
        right_lay.setContentsMargins(18, 16, 18, 16)
        right_lay.setSpacing(8)

        self.lbl_card_advanced = QLabel(right_card)
        self.lbl_card_advanced.setProperty("class", "SettingsCardTitle")
        right_lay.addWidget(self.lbl_card_advanced)

        # Additional Parameters
        self.lbl_add_params = QLabel(right_card)
        self.lbl_add_params.setProperty("class", "SettingsSectionLabel")
        self.edit_add_params = QLineEdit(right_card)
        self.edit_add_params.textChanged.connect(self._on_field_changed)
        right_lay.addWidget(self.lbl_add_params)
        right_lay.addWidget(self.edit_add_params)

        # Additional Mods
        self.lbl_add_mods = QLabel(right_card)
        self.lbl_add_mods.setProperty("class", "SettingsSectionLabel")
        self.edit_add_mods = QLineEdit(right_card)
        self.edit_add_mods.textChanged.connect(self._on_field_changed)
        right_lay.addWidget(self.lbl_add_mods)
        right_lay.addWidget(self.edit_add_mods)

        div_right = QFrame(right_card)
        div_right.setProperty("class", "SettingsDivider")
        right_lay.addSpacing(4)
        right_lay.addWidget(div_right)
        right_lay.addSpacing(2)

        # Advanced Options
        self.lbl_advanced = QLabel(right_card)
        self.lbl_advanced.setProperty("class", "SettingsSectionLabel")
        right_lay.addWidget(self.lbl_advanced)

        self.cb_discord_rpc = self._make_cb(right_card)
        right_lay.addWidget(self.cb_discord_rpc)

        threads_row = QHBoxLayout()
        threads_row.setSpacing(10)
        self.lbl_query_threads = QLabel(right_card)
        self.lbl_query_threads.setProperty("class", "SettingsSectionLabel")
        self.spin_query_threads = QSpinBox(right_card)
        self.spin_query_threads.setRange(1, 64)
        self.spin_query_threads.setFixedWidth(90)
        self.spin_query_threads.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.spin_query_threads.valueChanged.connect(self._on_field_changed)
        threads_row.addWidget(self.lbl_query_threads)
        threads_row.addStretch(1)
        threads_row.addWidget(self.spin_query_threads)
        right_lay.addLayout(threads_row)

        div_ws = QFrame(right_card)
        div_ws.setProperty("class", "SettingsDivider")
        right_lay.addSpacing(4)
        right_lay.addWidget(div_ws)
        right_lay.addSpacing(6)

        # Workshop action buttons
        self.btn_verify_mods = QPushButton(right_card)
        self.btn_verify_mods.setProperty("class", "FlatOutlineBtn")
        self.btn_verify_mods.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_verify_mods.clicked.connect(self.verify_mods_requested.emit)
        right_lay.addWidget(self.btn_verify_mods)

        self.btn_unsub_mods = QPushButton(right_card)
        self.btn_unsub_mods.setProperty("class", "DangerOutlineBtn")
        self.btn_unsub_mods.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_unsub_mods.clicked.connect(self.unsubscribe_mods_requested.emit)
        right_lay.addWidget(self.btn_unsub_mods)

        right_lay.addStretch(1)

        footer = QHBoxLayout()
        footer.addStretch(1)
        self.lbl_version = QLabel(right_card)
        self.lbl_version.setObjectName("VersionFooterLabel")
        footer.addWidget(self.lbl_version)
        right_lay.addLayout(footer)

        cards_row.addWidget(right_card, 1)

        outer_lay.addLayout(cards_row, 1)

        scroll.setWidget(container)
        root.addWidget(scroll, 1)

        self.load_from_settings(settings)
        self.retranslate(tr)

    def _make_cb(self, parent: QWidget) -> QCheckBox:
        cb = QCheckBox(parent)
        cb.setCursor(Qt.CursorShape.PointingHandCursor)
        cb.toggled.connect(self._on_field_changed)
        return cb

    def load_from_settings(self, s: LauncherSettings) -> None:
        self._loading = True
        self._settings = s
        idx = self.combo_language.findData(s.language)
        self.combo_language.setCurrentIndex(max(0, idx))
        self.edit_dayz_path.setText(s.dayz_path)
        self.cb_no_splash.setChecked(s.no_splash)
        self.cb_no_benchmark.setChecked(s.no_benchmark)
        self.cb_no_pause.setChecked(s.no_pause)
        self.cb_script_debug.setChecked(s.script_debug)
        self.cb_window_mode.setChecked(s.window_mode)
        self.edit_add_params.setText(s.additional_parameters)
        self.edit_add_mods.setText(s.additional_mods)
        self.edit_ingame_name.setText(s.ingame_name)
        self.cb_skip_be.setChecked(s.skip_battleye)
        self.cb_run_admin.setChecked(s.run_as_admin)
        self.cb_discord_rpc.setChecked(s.discord_presence)
        self.spin_query_threads.setValue(s.query_threads)
        self._loading = False

    def _on_language_selected(self) -> None:
        if self._loading:
            return
        lang = str(self.combo_language.currentData() or "en")
        self._settings.language = lang
        self.language_changed.emit(lang)
        self.settings_changed.emit(self._settings)

    def _on_field_changed(self) -> None:
        if self._loading:
            return
        self._settings.dayz_path = self.edit_dayz_path.text().strip()
        self._settings.no_splash = self.cb_no_splash.isChecked()
        self._settings.no_benchmark = self.cb_no_benchmark.isChecked()
        self._settings.no_pause = self.cb_no_pause.isChecked()
        self._settings.script_debug = self.cb_script_debug.isChecked()
        self._settings.window_mode = self.cb_window_mode.isChecked()
        self._settings.additional_parameters = self.edit_add_params.text()
        self._settings.additional_mods = self.edit_add_mods.text()
        self._settings.ingame_name = self.edit_ingame_name.text()
        self._settings.skip_battleye = self.cb_skip_be.isChecked()
        self._settings.run_as_admin = self.cb_run_admin.isChecked()
        self._settings.discord_presence = self.cb_discord_rpc.isChecked()
        self._settings.query_threads = self.spin_query_threads.value()
        self.settings_changed.emit(self._settings)

    def _browse_dayz_path(self) -> None:
        start = self.edit_dayz_path.text().strip() or "C:\\"
        selected = QFileDialog.getExistingDirectory(
            self,
            self._tr.tr("dlg_select_dayz_dir"),
            start,
        )
        if selected:
            self.edit_dayz_path.setText(selected)

    def retranslate(self, tr: Translator) -> None:
        self._tr = tr
        self.lbl_card_general.setText(tr.tr("settings_card_general"))
        self.lbl_card_advanced.setText(tr.tr("settings_card_advanced"))
        self.lbl_language.setText(tr.tr("settings_language"))
        self.lbl_dayz_path.setText(tr.tr("settings_dayz_path"))
        self.btn_browse.setText(tr.tr("btn_browse"))
        self.cb_no_splash.setText(tr.tr("cb_no_splash"))
        self.cb_no_benchmark.setText(tr.tr("cb_no_benchmark"))
        self.cb_no_pause.setText(tr.tr("cb_no_pause"))
        self.cb_script_debug.setText(tr.tr("cb_script_debug"))
        self.cb_window_mode.setText(tr.tr("cb_window_mode"))
        self.lbl_add_params.setText(tr.tr("settings_add_params"))
        self.lbl_add_mods.setText(tr.tr("settings_add_mods"))
        self.lbl_ingame_name.setText(tr.tr("settings_ingame_name"))
        self.lbl_add_launch.setText(tr.tr("settings_add_launch"))
        self.cb_skip_be.setText(tr.tr("cb_skip_be"))
        self.cb_run_admin.setText(tr.tr("cb_run_admin"))
        self.lbl_advanced.setText(tr.tr("settings_advanced"))
        self.cb_discord_rpc.setText(tr.tr("cb_discord_rpc"))
        self.lbl_query_threads.setText(tr.tr("settings_query_threads"))
        self.btn_verify_mods.setText(tr.tr("btn_verify_mods"))
        self.btn_unsub_mods.setText(tr.tr("btn_unsub_mods"))
        self.lbl_version.setText(f"{APP_NAME} • {tr.tr('version_label', version=APP_VERSION)}")


# Backward-compatible alias
SettingsDrawer = SettingsView
