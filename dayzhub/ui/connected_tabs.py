"""Connected folder-style tab bar where the active tab flows smoothly into the content panel below."""

from __future__ import annotations

from typing import Dict, List, Optional

from PySide6.QtCore import QEasingCurve, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QWidget


class ConnectedTabBar(QWidget):
    """Tab bar whose active selection flows seamlessly with concave curves into #TabContentFrame."""

    tab_selected = Signal(str)

    TAB_BG = QColor(10, 13, 20, 172)
    TAB_BG_TOP = QColor(20, 25, 36, 185)
    BORDER_COLOR = QColor(255, 255, 255, 30)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(49)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(0, 3, 0, 9)
        self._layout.setSpacing(6)

        self._tabs: Dict[str, QPushButton] = {}
        self._tab_order: List[str] = []
        self._active_key: str = ""

        # Smooth sliding animation between tabs
        self._anim_x1: Optional[float] = None
        self._anim_x2: Optional[float] = None
        self._start_x1: float = 0.0
        self._start_x2: float = 0.0
        self._target_x1: float = 0.0
        self._target_x2: float = 0.0

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(170)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.valueChanged.connect(self._on_anim_tick)
        self._anim.finished.connect(self._on_anim_finished)

    def add_tab(self, key: str, label: str = "") -> QPushButton:
        btn = QPushButton(label, self)
        btn.setProperty("class", "MainTab")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setFixedHeight(37)
        btn.clicked.connect(lambda _=False, k=key: self.tab_selected.emit(k))

        self._tabs[key] = btn
        self._tab_order.append(key)
        self._layout.addWidget(btn)
        return btn

    def finalize_tabs(self) -> None:
        self._layout.addStretch(1)

    def set_tab_text(self, key: str, text: str) -> None:
        btn = self._tabs.get(key)
        if btn is not None:
            btn.setText(text)
            btn.adjustSize()
            self.update()

    def set_active_tab(self, key: str, animate: bool = True) -> None:
        if key not in self._tabs:
            return
        prev_key = self._active_key
        self._active_key = key

        for k, btn in self._tabs.items():
            btn.setProperty("active", "true" if k == key else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

        target = self._tabs[key]
        if animate and prev_key and prev_key != key and self.isVisible() and target.width() > 0:
            prev_btn = self._tabs[prev_key]
            cur_x1 = self._anim_x1 if self._anim_x1 is not None else float(prev_btn.x())
            cur_x2 = (
                self._anim_x2
                if self._anim_x2 is not None
                else float(prev_btn.x() + prev_btn.width())
            )
            self._start_x1 = cur_x1
            self._start_x2 = cur_x2
            self._target_x1 = float(target.x())
            self._target_x2 = float(target.x() + target.width())
            self._anim.stop()
            self._anim.start()
        else:
            self._anim.stop()
            self._anim_x1 = None
            self._anim_x2 = None
            self.update()

    def _on_anim_tick(self, value: object) -> None:
        t = float(value)
        self._anim_x1 = self._start_x1 + (self._target_x1 - self._start_x1) * t
        self._anim_x2 = self._start_x2 + (self._target_x2 - self._start_x2) * t
        self.update()

    def _on_anim_finished(self) -> None:
        self._anim_x1 = None
        self._anim_x2 = None
        self.update()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._anim.stop()
        self._anim_x1 = None
        self._anim_x2 = None
        self.update()

    def _active_span(self) -> Optional[tuple[float, float]]:
        if self._anim_x1 is not None and self._anim_x2 is not None:
            return self._anim_x1, self._anim_x2
        btn = self._tabs.get(self._active_key)
        if btn is None or btn.width() <= 0:
            return None
        return float(btn.x()), float(btn.x() + btn.width())

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        span = self._active_span()
        if span is None:
            return

        w = float(self.width())
        h = float(self.height())
        if w < 40 or h < 24:
            return

        left_x = 0.5
        right_x = w - 0.5
        ty = 2.5
        base_y = 39.5
        r_top = 10.0
        r_bot = 10.0
        r_corner = min(9.5, h - base_y)

        tx1 = max(left_x, span[0] + 0.5)
        tx2 = min(right_x - r_corner - r_bot, span[1] - 0.5)
        if tx2 - tx1 < r_top * 2 + 4:
            tx2 = tx1 + r_top * 2 + 4

        stroke_path = QPainterPath()

        # Left side: flush with left border when first tab is active, else smooth rounded corner + concave fillet
        left_gap = tx1 - left_x
        if left_gap <= 2.0:
            tx1 = left_x
            stroke_path.moveTo(left_x, h)
            stroke_path.lineTo(left_x, ty + r_top)
            stroke_path.arcTo(QRectF(tx1, ty, r_top * 2, r_top * 2), 180.0, -90.0)
        else:
            r_lc = min(r_corner, left_gap * 0.5)
            r_lb = min(r_bot, left_gap * 0.5)
            stroke_path.moveTo(left_x, h)
            stroke_path.lineTo(left_x, base_y + r_lc)
            stroke_path.arcTo(QRectF(left_x, base_y, r_lc * 2, r_lc * 2), 180.0, -90.0)
            stroke_path.lineTo(tx1 - r_lb, base_y)
            stroke_path.arcTo(
                QRectF(tx1 - r_lb * 2, base_y - r_lb * 2, r_lb * 2, r_lb * 2),
                270.0,
                90.0,
            )
            stroke_path.lineTo(tx1, ty + r_top)
            stroke_path.arcTo(QRectF(tx1, ty, r_top * 2, r_top * 2), 180.0, -90.0)

        # Top edge of active tab -> top-right convex corner -> down right side -> concave fillet onto baseline
        stroke_path.lineTo(tx2 - r_top, ty)
        stroke_path.arcTo(QRectF(tx2 - r_top * 2, ty, r_top * 2, r_top * 2), 90.0, -90.0)
        stroke_path.lineTo(tx2, base_y - r_bot)
        stroke_path.arcTo(
            QRectF(tx2, base_y - r_bot * 2, r_bot * 2, r_bot * 2),
            180.0,
            90.0,
        )

        # Baseline to top-right outer corner of content panel -> down right wall
        stroke_path.lineTo(right_x - r_corner, base_y)
        stroke_path.arcTo(
            QRectF(right_x - r_corner * 2, base_y, r_corner * 2, r_corner * 2),
            90.0,
            -90.0,
        )
        stroke_path.lineTo(right_x, h)

        # Closed fill path extends slightly past bottom so zero 1px gap appears at the join
        fill_path = QPainterPath(stroke_path)
        fill_path.lineTo(right_x, h + 2.0)
        fill_path.lineTo(left_x, h + 2.0)
        fill_path.closeSubpath()

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        grad = QLinearGradient(0.0, ty, 0.0, h)
        grad.setColorAt(0.0, self.TAB_BG_TOP)
        grad.setColorAt(0.75, self.TAB_BG)
        grad.setColorAt(1.0, self.TAB_BG)
        painter.fillPath(fill_path, grad)

        pen = QPen(self.BORDER_COLOR, 1.0)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.drawPath(stroke_path)
        painter.end()
