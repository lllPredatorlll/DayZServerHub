"""Modern custom frameless title bar with aligned green indicator pills and rounded window controls."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QPoint, QSize, Qt, Signal
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QWidget

from dayzhub import APP_NAME
from dayzhub.i18n import Translator
from dayzhub.ui.theme import svg_icon, svg_pixmap


class _StatusPill(QFrame):
    """Status pill with a perfectly vertically centered circular indicator dot and label."""

    clicked = Signal()

    def __init__(
        self,
        object_name: str,
        text_object_name: str,
        dot_color: str,
        clickable: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._clickable = clickable
        self.setObjectName(object_name)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedHeight(26)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 0, 11, 0)
        lay.setSpacing(7)
        lay.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        self.dot = QLabel(self)
        self.dot.setFixedSize(8, 8)
        self.set_dot_color(dot_color)
        lay.addWidget(self.dot, 0, Qt.AlignmentFlag.AlignVCenter)

        self.label = QLabel(self)
        self.label.setObjectName(text_object_name)
        self.label.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
        lay.addWidget(self.label, 0, Qt.AlignmentFlag.AlignVCenter)

    def set_dot_color(self, color_hex: str) -> None:
        self.dot.setStyleSheet(
            f"background-color: {color_hex}; border-radius: 4px; border: none;"
        )

    def set_text(self, text: str) -> None:
        self.label.setText(text)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self._clickable and event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            event.accept()
            return
        super().mousePressEvent(event)


class TitleBar(QWidget):
    """Minimal modern header bar with DayZServerHub brand, green status pills, and rounded controls."""

    maximize_toggled = Signal()
    steam_reconnect_requested = Signal()

    DOT_GREEN = "#38D389"
    DOT_AMBER = "#D4A44A"

    def __init__(self, tr: Translator, parent: QWidget) -> None:
        super().__init__(parent)
        self._tr = tr
        self._window = parent
        self._drag_pos: Optional[QPoint] = None
        self._players_online: Optional[int] = None
        self._steam_state: str = "offline"

        self.setObjectName("TitleBar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedHeight(46)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 0, 12, 0)
        layout.setSpacing(10)

        # App logo badge
        self.logo_label = QLabel(self)
        self.logo_label.setPixmap(svg_pixmap("app_logo", 26))
        self.logo_label.setFixedSize(26, 26)
        layout.addWidget(self.logo_label, 0, Qt.AlignmentFlag.AlignVCenter)

        # Brand wordmark
        self.brand_label = QLabel(APP_NAME, self)
        self.brand_label.setObjectName("BrandNameLabel")
        layout.addWidget(self.brand_label, 0, Qt.AlignmentFlag.AlignVCenter)

        # Live DayZ players online pill with centered green lamp
        self.online_pill = _StatusPill(
            object_name="OnlinePill",
            text_object_name="OnlinePillText",
            dot_color=self.DOT_GREEN,
            clickable=False,
            parent=self,
        )
        layout.addWidget(self.online_pill, 0, Qt.AlignmentFlag.AlignVCenter)

        # Steamworks client connection pill with centered status dot
        self.steam_pill = _StatusPill(
            object_name="SteamPill",
            text_object_name="SteamPillText",
            dot_color=self.DOT_AMBER,
            clickable=True,
            parent=self,
        )
        self.steam_pill.setCursor(Qt.CursorShape.PointingHandCursor)
        self.steam_pill.clicked.connect(self._on_steam_pill_clicked)
        layout.addWidget(self.steam_pill, 0, Qt.AlignmentFlag.AlignVCenter)

        layout.addStretch(1)

        # Modern rounded vector window control buttons
        self.btn_min = self._make_win_btn("win_min", self._window.showMinimized)
        self.btn_max = self._make_win_btn("win_max", self.maximize_toggled.emit)
        self.btn_close = self._make_win_btn("win_close", self._window.close)
        self.btn_close.setObjectName("WinCloseBtn")

        layout.addWidget(self.btn_min, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self.btn_max, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self.btn_close, 0, Qt.AlignmentFlag.AlignVCenter)

        self.set_steam_state("offline")
        self.retranslate(tr)

    def _on_steam_pill_clicked(self) -> None:
        if self._steam_state == "offline":
            self.steam_reconnect_requested.emit()

    def _make_win_btn(self, icon_name: str, slot) -> QPushButton:
        btn = QPushButton(self)
        btn.setProperty("class", "WinCtrl")
        btn.setIcon(svg_icon(icon_name, 14))
        btn.setIconSize(QSize(14, 14))
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(slot)
        return btn

    def set_maximized_state(self, is_max: bool) -> None:
        self.btn_max.setIcon(svg_icon("win_restore" if is_max else "win_max", 14))
        self.setProperty("maximized", "true" if is_max else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def set_steam_connected(self, connected: bool) -> None:
        self.set_steam_state("connected" if connected else "offline")

    def set_steam_state(self, state: str) -> None:
        if state not in ("connected", "in_game", "offline"):
            state = "offline"
        self._steam_state = state
        is_positive = state in ("connected", "in_game")
        state_str = "true" if is_positive else "false"
        self.steam_pill.setProperty("connected", state_str)
        self.steam_pill.label.setProperty("connected", state_str)
        self.steam_pill.set_dot_color(self.DOT_GREEN if is_positive else self.DOT_AMBER)
        self.steam_pill.setCursor(
            Qt.CursorShape.ArrowCursor if is_positive else Qt.CursorShape.PointingHandCursor
        )
        for w in (self.steam_pill, self.steam_pill.label):
            w.style().unpolish(w)
            w.style().polish(w)
        self._update_steam_pill()

    def _update_steam_pill(self) -> None:
        if self._steam_state == "connected":
            self.steam_pill.set_text(self._tr.tr("steam_connected"))
            self.steam_pill.setToolTip(self._tr.tr("steam_connected_tip"))
        elif self._steam_state == "in_game":
            self.steam_pill.set_text(self._tr.tr("steam_in_game"))
            self.steam_pill.setToolTip(self._tr.tr("steam_in_game_tip"))
        else:
            self.steam_pill.set_text(self._tr.tr("steam_offline"))
            self.steam_pill.setToolTip(self._tr.tr("steam_offline_tip"))

    def set_players_online(self, count: Optional[int]) -> None:
        self._players_online = count
        self._update_online_pill()

    def _update_online_pill(self) -> None:
        if self._players_online is None:
            text = self._tr.tr("online_loading")
        else:
            formatted = f"{self._players_online:,}".replace(",", " ")
            text = self._tr.tr("online_count", players=formatted)
        self.online_pill.set_text(text)

    def retranslate(self, tr: Translator) -> None:
        self._tr = tr
        self._update_online_pill()
        self._update_steam_pill()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            if event.position().y() > 5:
                wh = self._window.windowHandle()
                if wh is not None and wh.startSystemMove():
                    event.accept()
                    return
                self._drag_pos = event.globalPosition().toPoint() - self._window.frameGeometry().topLeft()
                event.accept()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_pos is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self._window.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._drag_pos = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.maximize_toggled.emit()
        super().mouseDoubleClickEvent(event)
