"""About tab page for DayZServerHub showcasing technologies, developer MoDiE, MoDiE Software & Discord button."""

from __future__ import annotations

import webbrowser
from typing import List, Tuple

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from dayzhub import APP_NAME, APP_VERSION
from dayzhub.i18n import Translator
from dayzhub.ui.theme import ASSETS_DIR, svg_icon, svg_pixmap

# Discord community server link (Server ID: 1578883127013679204)
DISCORD_INVITE_URL = "https://discord.com/channels/1578883127013679204"
COMPANY_LOGO_FILENAME = "modie_software_logo.png"


def _load_company_logo_pixmap(size: int = 108, radius: int = 12) -> QPixmap:
    """Load the MoDiE Software company logo as a crisp HiDPI rounded QPixmap."""
    logo_path = ASSETS_DIR / COMPANY_LOGO_FILENAME
    src = QPixmap(str(logo_path)) if logo_path.is_file() else QPixmap()
    if src.isNull():
        return QPixmap()

    dpr = 2
    px_size = size * dpr
    scaled = src.scaled(
        px_size,
        px_size,
        Qt.AspectRatioMode.KeepAspectRatioByExpanding,
        Qt.TransformationMode.SmoothTransformation,
    )

    out = QPixmap(px_size, px_size)
    out.fill(Qt.GlobalColor.transparent)

    painter = QPainter(out)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    clip_path = QPainterPath()
    clip_path.addRoundedRect(QRectF(0, 0, px_size, px_size), radius * dpr, radius * dpr)
    painter.setClipPath(clip_path)

    offset_x = (px_size - scaled.width()) // 2
    offset_y = (px_size - scaled.height()) // 2
    painter.drawPixmap(offset_x, offset_y, scaled)

    painter.setClipping(False)
    pen = QPen(QColor("#2A303D"), 1.0 * dpr)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    half = 0.5 * dpr
    painter.drawRoundedRect(
        QRectF(half, half, px_size - dpr, px_size - dpr),
        radius * dpr,
        radius * dpr,
    )
    painter.end()

    out.setDevicePixelRatio(dpr)
    return out


class AboutView(QWidget):
    """Standalone About tab page inside the main QStackedWidget."""

    check_updates_requested = Signal()

    def __init__(self, tr: Translator, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._tr = tr

        self.setObjectName("AboutPage")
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
        outer = QVBoxLayout(container)
        outer.setContentsMargins(14, 10, 14, 14)
        outer.setSpacing(14)

        cards_row = QHBoxLayout()
        cards_row.setSpacing(14)

        # ===== Left Card: App Info, Developer & Discord =====
        left_card = QFrame(container)
        left_card.setProperty("class", "SettingsCard")
        left_lay = QVBoxLayout(left_card)
        left_lay.setContentsMargins(22, 20, 22, 20)
        left_lay.setSpacing(14)

        # Brand hero header
        hero_row = QHBoxLayout()
        hero_row.setSpacing(14)

        logo = QLabel(left_card)
        logo.setPixmap(svg_pixmap("app_logo", 56))
        logo.setFixedSize(56, 56)
        hero_row.addWidget(logo, 0, Qt.AlignmentFlag.AlignTop)

        title_col = QVBoxLayout()
        title_col.setSpacing(4)

        title_lbl = QLabel(APP_NAME, left_card)
        title_lbl.setStyleSheet("font-size: 22px; font-weight: 700; color: #F2F6FC; letter-spacing: 0.4px;")
        title_col.addWidget(title_lbl)

        self.lbl_tagline = QLabel(left_card)
        self.lbl_tagline.setWordWrap(True)
        self.lbl_tagline.setStyleSheet("color: #939DAC; font-size: 12.5px; line-height: 1.35;")
        title_col.addWidget(self.lbl_tagline)

        hero_row.addLayout(title_col, 1)
        left_lay.addLayout(hero_row)

        div = QFrame(left_card)
        div.setProperty("class", "SettingsDivider")
        left_lay.addWidget(div)

        # Developer / Company / Version recessed block with company logo
        meta_box = QFrame(left_card)
        meta_box.setStyleSheet(
            "QFrame { background-color: rgba(10, 13, 20, 155); border: 1px solid rgba(255, 255, 255, 0.08); border-radius: 10px; }"
        )
        meta_row = QHBoxLayout(meta_box)
        meta_row.setContentsMargins(16, 14, 16, 14)
        meta_row.setSpacing(16)

        self.lbl_company_logo = QLabel(meta_box)
        self.lbl_company_logo.setStyleSheet("border: none; background: transparent;")
        self.lbl_company_logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        company_pm = _load_company_logo_pixmap(104, radius=12)
        if not company_pm.isNull():
            self.lbl_company_logo.setPixmap(company_pm)
            self.lbl_company_logo.setFixedSize(104, 104)
            self.lbl_company_logo.setToolTip("MoDiE Software")
            meta_row.addWidget(self.lbl_company_logo, 0, Qt.AlignmentFlag.AlignVCenter)
        else:
            self.lbl_company_logo.setVisible(False)

        meta_grid = QGridLayout()
        meta_grid.setContentsMargins(0, 0, 0, 0)
        meta_grid.setHorizontalSpacing(14)
        meta_grid.setVerticalSpacing(10)

        self.lbl_dev_key = QLabel(meta_box)
        self.lbl_dev_key.setStyleSheet("color: #848E9F; font-size: 12.5px; border: none; background: transparent;")
        self.lbl_dev_val = QLabel("MoDiE", meta_box)
        self.lbl_dev_val.setStyleSheet(
            "color: #F2F6FC; font-size: 13.5px; font-weight: 700; border: none; background: transparent;"
        )

        self.lbl_comp_key = QLabel(meta_box)
        self.lbl_comp_key.setStyleSheet("color: #848E9F; font-size: 12.5px; border: none; background: transparent;")
        self.lbl_comp_val = QLabel("MoDiE Software", meta_box)
        self.lbl_comp_val.setStyleSheet(
            "color: #F2F6FC; font-size: 13.5px; font-weight: 700; border: none; background: transparent;"
        )

        self.lbl_ver_key = QLabel(meta_box)
        self.lbl_ver_key.setStyleSheet("color: #848E9F; font-size: 12.5px; border: none; background: transparent;")
        self.lbl_ver_val = QLabel(f"v{APP_VERSION}", meta_box)
        self.lbl_ver_val.setStyleSheet(
            "color: #C6D0DF; font-size: 13px; font-weight: 600; border: none; background: transparent;"
        )

        meta_grid.addWidget(self.lbl_dev_key, 0, 0)
        meta_grid.addWidget(self.lbl_dev_val, 0, 1)
        meta_grid.addWidget(self.lbl_comp_key, 1, 0)
        meta_grid.addWidget(self.lbl_comp_val, 1, 1)
        meta_grid.addWidget(self.lbl_ver_key, 2, 0)
        meta_grid.addWidget(self.lbl_ver_val, 2, 1)
        meta_grid.setColumnStretch(1, 1)

        meta_grid_wrap = QVBoxLayout()
        meta_grid_wrap.setContentsMargins(0, 0, 0, 0)
        meta_grid_wrap.addStretch(1)
        meta_grid_wrap.addLayout(meta_grid)
        meta_grid_wrap.addStretch(1)
        meta_row.addLayout(meta_grid_wrap, 1)
        left_lay.addWidget(meta_box)

        # Discord Community button
        self.btn_discord = QPushButton(left_card)
        self.btn_discord.setProperty("class", "CrimsonBtn")
        self.btn_discord.setIcon(svg_icon("discord", 18))
        self.btn_discord.setIconSize(QSize(18, 18))
        self.btn_discord.setMinimumHeight(40)
        self.btn_discord.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_discord.clicked.connect(self._on_discord_clicked)
        left_lay.addWidget(self.btn_discord)

        # Manual Check for Updates button
        self.btn_check_updates = QPushButton(left_card)
        self.btn_check_updates.setProperty("class", "FlatOutlineBtn")
        self.btn_check_updates.setMinimumHeight(36)
        self.btn_check_updates.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_check_updates.clicked.connect(self.check_updates_requested.emit)
        left_lay.addWidget(self.btn_check_updates)

        self.lbl_discord_notice = QLabel("", left_card)
        self.lbl_discord_notice.setWordWrap(True)
        self.lbl_discord_notice.setStyleSheet("color: #8892A4; font-size: 12px;")
        self.lbl_discord_notice.setVisible(False)
        left_lay.addWidget(self.lbl_discord_notice)

        left_lay.addStretch(1)

        copyright_lbl = QLabel(f"© 2026 MoDiE Software • {APP_NAME}", left_card)
        copyright_lbl.setStyleSheet("color: #5E6676; font-size: 11.5px;")
        left_lay.addWidget(copyright_lbl)

        cards_row.addWidget(left_card, 5)

        # ===== Right Card: Technologies Used =====
        right_card = QFrame(container)
        right_card.setProperty("class", "SettingsCard")
        right_lay = QVBoxLayout(right_card)
        right_lay.setContentsMargins(22, 20, 22, 20)
        right_lay.setSpacing(10)

        self.lbl_tech_title = QLabel(right_card)
        self.lbl_tech_title.setProperty("class", "SettingsCardTitle")
        right_lay.addWidget(self.lbl_tech_title)

        tech_specs: List[Tuple[str, str]] = [
            ("Python 3.13", "about_tech_python"),
            ("PySide6 (Qt 6)", "about_tech_pyside"),
            ("Steamworks SDK (ISteamUGC)", "about_tech_steamworks"),
            ("Valve A2S & ICMP Protocol", "about_tech_a2s"),
            ("DZSA & Steam Web API", "about_tech_webapi"),
            ("PyInstaller", "about_tech_pyinstaller"),
        ]
        self._tech_desc_labels: List[Tuple[QLabel, str]] = []

        for tech_name, desc_key in tech_specs:
            item = QFrame(right_card)
            item.setStyleSheet(
                "QFrame { background-color: rgba(10, 13, 20, 150); border: 1px solid rgba(255, 255, 255, 0.07); border-radius: 9px; }"
            )
            item_lay = QVBoxLayout(item)
            item_lay.setContentsMargins(14, 9, 14, 9)
            item_lay.setSpacing(3)

            name_lbl = QLabel(tech_name, item)
            name_lbl.setStyleSheet(
                "color: #EDF1F7; font-size: 13px; font-weight: 700; border: none; background: transparent;"
            )
            desc_lbl = QLabel("", item)
            desc_lbl.setWordWrap(True)
            desc_lbl.setStyleSheet(
                "color: #8E98A9; font-size: 12px; border: none; background: transparent;"
            )
            item_lay.addWidget(name_lbl)
            item_lay.addWidget(desc_lbl)
            right_lay.addWidget(item)
            self._tech_desc_labels.append((desc_lbl, desc_key))

        right_lay.addStretch(1)
        cards_row.addWidget(right_card, 6)

        outer.addLayout(cards_row, 1)
        scroll.setWidget(container)
        root.addWidget(scroll, 1)

        self.retranslate(tr)

    def _on_discord_clicked(self) -> None:
        if DISCORD_INVITE_URL:
            webbrowser.open(DISCORD_INVITE_URL)
        else:
            self.lbl_discord_notice.setText(self._tr.tr("about_discord_soon"))
            self.lbl_discord_notice.setVisible(True)

    def retranslate(self, tr: Translator) -> None:
        self._tr = tr
        self.lbl_tagline.setText(tr.tr("about_tagline"))
        self.lbl_dev_key.setText(f"{tr.tr('about_developer_label')}:")
        self.lbl_comp_key.setText(f"{tr.tr('about_company_label')}:")
        self.lbl_ver_key.setText(f"{tr.tr('about_version_label')}:")
        self.btn_discord.setText(f"  {tr.tr('about_btn_discord')}")
        self.btn_discord.setToolTip(DISCORD_INVITE_URL or tr.tr("about_discord_soon"))
        self.btn_check_updates.setText(tr.tr("update_btn_check"))
        if self.lbl_discord_notice.isVisible():
            self.lbl_discord_notice.setText(tr.tr("about_discord_soon"))
        self.lbl_tech_title.setText(tr.tr("about_tech_title"))
        for desc_lbl, key in self._tech_desc_labels:
            desc_lbl.setText(tr.tr(key))
