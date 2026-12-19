# -*- coding: utf-8 -*-
"""通用 UI 组件"""

from __future__ import annotations

from PySide6.QtCore import (
    Property, QEasingCurve, QPropertyAnimation, QRectF, QSize, Qt,
)
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget,
)

from . import theme


BADGE_KINDS = {
    "real": (theme.GREEN, "rgba(123,216,143,0.10)", "rgba(123,216,143,0.24)"),
    "est": (theme.YELLOW, "rgba(247,201,72,0.10)", "rgba(247,201,72,0.24)"),
    "teal": (theme.TEAL, "rgba(79,209,197,0.10)", "rgba(79,209,197,0.24)"),
    "purple": (theme.PURPLE, "rgba(181,123,255,0.10)", "rgba(181,123,255,0.24)"),
    "red": (theme.RED, "rgba(255,107,107,0.10)", "rgba(255,107,107,0.24)"),
    "none": (theme.MUTED, "rgba(255,255,255,0.04)", "rgba(255,255,255,0.07)"),
}

PILL_KINDS = {
    "green": (theme.GREEN, "rgba(123,216,143,0.10)", "rgba(123,216,143,0.22)"),
    "amber": (theme.YELLOW, "rgba(247,201,72,0.10)", "rgba(247,201,72,0.22)"),
    "teal": (theme.TEAL, "rgba(79,209,197,0.10)", "rgba(79,209,197,0.22)"),
    "purple": (theme.PURPLE, "rgba(181,123,255,0.10)", "rgba(181,123,255,0.22)"),
    "red": (theme.RED, "rgba(255,107,107,0.10)", "rgba(255,107,107,0.22)"),
    "gray": (theme.MUTED, "rgba(255,255,255,0.04)", "rgba(255,255,255,0.08)"),
}


class Badge(QLabel):
    def __init__(self, text: str = "", kind: str = "none", parent=None):
        super().__init__(text, parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.set_kind(kind, text)

    def set_kind(self, kind: str, text: str | None = None):
        if text is not None:
            self.setText(text)
        fg, bg, border = BADGE_KINDS.get(kind, BADGE_KINDS["none"])
        self.setStyleSheet(
            f"QLabel {{ color:{fg}; background:{bg}; border:1px solid {border};"
            f" border-radius:7px; padding:1px 7px; font-size:10px; font-weight:600; }}")


class Pill(QLabel):
    def __init__(self, text: str = "", kind: str = "gray", parent=None):
        super().__init__(text, parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.set_kind(kind, text)

    def set_kind(self, kind: str, text: str | None = None):
        if text is not None:
            self.setText(text)
        fg, bg, border = PILL_KINDS.get(kind, PILL_KINDS["gray"])
        self.setStyleSheet(
            f"QLabel {{ color:{fg}; background:{bg}; border:1px solid {border};"
            f" border-radius:11px; padding:3px 10px; font-size:10px; font-weight:600; }}")


class Stat(QWidget):
    def __init__(self, label: str = "", value: str = "—", parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(1)
        self._label = QLabel(label)
        self._label.setObjectName("statLabel")
        self._value = QLabel(value)
        self._value.setObjectName("statValue")
        self._value.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        layout.addWidget(self._label)
        layout.addWidget(self._value)
        self.setMinimumWidth(52)

    def set(self, label: str, value: str):
        self._label.setText(label)
        self._value.setText(value)
        self._value.setToolTip(value)


class Bar(QWidget):
    def __init__(self, color: str = theme.TEAL, parent=None):
        super().__init__(parent)
        self.setFixedHeight(5)
        self._value = 0.0
        self._color = QColor(color)
        self._anim = QPropertyAnimation(self, b"value", self)
        self._anim.setDuration(420)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def set_color(self, color: str):
        self._color = QColor(color)
        self.update()

    def get_value(self) -> float:
        return self._value

    def set_value(self, value: float):
        self._value = max(0.0, min(100.0, float(value)))
        self.update()

    value = Property(float, get_value, set_value)

    def animate_to(self, value: float):
        value = max(0.0, min(100.0, float(value)))
        if abs(value - self._value) < 0.05:
            return
        self._anim.stop()
        self._anim.setStartValue(self._value)
        self._anim.setEndValue(value)
        self._anim.start()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(0, 0, self.width(), self.height())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 14))
        p.drawRoundedRect(r, 2.5, 2.5)
        if self._value > 0.2:
            w = max(4.0, r.width() * self._value / 100.0)
            fill = QRectF(0, 0, w, r.height())
            g = QLinearGradient(fill.topLeft(), fill.topRight())
            c = QColor(self._color)
            c2 = QColor(self._color)
            c2.setAlpha(210)
            g.setColorAt(0.0, c2)
            g.setColorAt(1.0, c)
            p.setBrush(g)
            p.drawRoundedRect(fill, 2.5, 2.5)


class Donut(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(118, 118)
        self.setMaximumSize(150, 150)
        self._segments: list[tuple[float, QColor]] = []
        self._total = 0.0

    def sizeHint(self) -> QSize:
        return QSize(132, 132)

    def set_segments(self, segments: list[tuple[float, QColor]]):
        self._segments = [(max(0.0, v), c) for v, c in segments if v > 0.001]
        self._total = sum(v for v, _ in self._segments)
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        side = min(self.width(), self.height()) - 8
        rect = QRectF((self.width() - side) / 2, (self.height() - side) / 2, side, side)
        rect = rect.adjusted(6, 6, -6, -6)
        p.setPen(QPen(QColor(255, 255, 255, 16), 11,
                      Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
        p.drawArc(rect, 0, 360 * 16)

        if self._total > 0:
            start = 90 * 16
            for value, color in self._segments:
                span = -value / self._total * 360 * 16
                gap = int(2.4 * 16) if abs(span) > 10 * 16 else 0
                pen = QPen(QColor(color), 11, Qt.PenStyle.SolidLine,
                           Qt.PenCapStyle.FlatCap)
                p.setPen(pen)
                p.drawArc(rect, int(start - gap / 2), int(span + gap))
                start += span

        cx = self.width() / 2
        cy = self.height() / 2
        p.setPen(QColor(theme.TEXT))
        p.setFont(QFont("Bahnschrift", 18, QFont.Weight.DemiBold))
        p.drawText(QRectF(0, cy - 24, self.width(), 30),
                   Qt.AlignmentFlag.AlignCenter, f"{self._total:.0f}")
        p.setPen(QColor(theme.MUTED))
        p.setFont(QFont("Microsoft YaHei UI", 8))
        p.drawText(QRectF(0, cy + 6, self.width(), 20),
                   Qt.AlignmentFlag.AlignCenter, "W · 整机功耗")


class LegendRow(QWidget):
    def __init__(self, color: str, name: str, parent=None):
        super().__init__(parent)
        self.setFixedHeight(21)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(7)
        dot = QLabel()
        dot.setFixedSize(8, 8)
        dot.setStyleSheet(f"background:{color}; border-radius:4px;")
        self._name = QLabel(name)
        self._name.setStyleSheet(f"color:{theme.TEXT_2}; font-size:11px;")
        self._value = QLabel("—")
        self._value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._value.setStyleSheet(f"color:{theme.TEXT}; font-size:11px; font-weight:600;")
        self._pct = QLabel("—")
        self._pct.setFixedWidth(42)
        self._pct.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._pct.setStyleSheet(f"color:{theme.MUTED}; font-size:10px;")
        layout.addWidget(dot)
        layout.addWidget(self._name)
        layout.addStretch(1)
        layout.addWidget(self._value)
        layout.addWidget(self._pct)

    def set_values(self, value: str, pct: str):
        self._value.setText(value)
        self._pct.setText(pct)


class Card(QFrame):
    def __init__(self, title: str = "", badge_text: str = "",
                 accent: str = theme.TEAL, parent=None):
        super().__init__(parent)
        self.setProperty("card", "true")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._body = QVBoxLayout(self)
        self._body.setContentsMargins(15, 12, 15, 12)
        self._body.setSpacing(6)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(7)
        self._header = header
        self._dot = QLabel()
        self._dot.setFixedSize(7, 7)
        self._dot.setStyleSheet(f"background:{accent}; border-radius:3px;")
        self._title = QLabel(title)
        self._title.setObjectName("cardTitle")
        self._badge = Badge(badge_text, "none")
        header.addWidget(self._dot)
        header.addWidget(self._title)
        header.addStretch(1)
        header.addWidget(self._badge)
        self._body.addLayout(header)

    @property
    def body(self) -> QVBoxLayout:
        return self._body

    def header(self) -> QHBoxLayout:
        return self._header

    def set_title(self, text: str):
        self._title.setText(text)

    def set_badge(self, text: str, kind: str):
        self._badge.set_kind(kind, text)

    def set_accent(self, color: str):
        self._dot.setStyleSheet(f"background:{color}; border-radius:3px;")


class SummaryCard(Card):
    def __init__(self, title: str, accent: str, badge_text: str = "", parent=None):
        super().__init__(title, badge_text, accent, parent)
        self.setMinimumHeight(104)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(5)
        self._big = QLabel("—")
        self._big.setObjectName("bigValue")
        self._unit = QLabel("")
        self._unit.setObjectName("unit")
        self._unit.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom)
        row.addWidget(self._big)
        row.addWidget(self._unit)
        row.addStretch(1)
        self._body.addLayout(row)

        self._sub = QLabel("等待数据")
        self._sub.setObjectName("subText")
        self._body.addWidget(self._sub)

    def set_value(self, value: str, unit: str, sub: str):
        self._big.setText(value)
        self._unit.setText(unit)
        self._sub.setText(sub)


class ComponentCard(Card):
    def __init__(self, title: str, accent: str, badge_text: str = "", parent=None):
        super().__init__(title, badge_text, accent, parent)
        self.setMinimumHeight(166)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(5)
        self._big = QLabel("—")
        self._big.setObjectName("bigValue")
        self._unit = QLabel("")
        self._unit.setObjectName("unit")
        self._unit.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom)
        row.addWidget(self._big)
        row.addWidget(self._unit)
        row.addStretch(1)
        self._body.addLayout(row)

        self._stats_row = QHBoxLayout()
        self._stats_row.setContentsMargins(0, 0, 0, 0)
        self._stats_row.setSpacing(10)
        self._stats: list[Stat] = []
        for _ in range(4):
            s = Stat("", "—")
            self._stats.append(s)
            self._stats_row.addWidget(s, 1)
        self._body.addLayout(self._stats_row)

        self._footnote = QLabel("")
        self._footnote.setObjectName("footnote")
        self._body.addWidget(self._footnote)

        self._bar = Bar(accent)
        self._bar.hide()
        self._body.addWidget(self._bar)

    def set_metric(self, value: str, unit: str, footnote: str = ""):
        self._big.setText(value)
        self._unit.setText(unit)
        self._footnote.setText(footnote)

    def set_stats(self, items: list[tuple[str, str]]):
        for i, s in enumerate(self._stats):
            if i < len(items):
                s.set(*items[i])
                s.show()
            else:
                s.hide()

    def set_bar(self, value: float | None, color: str | None = None):
        if value is None:
            self._bar.hide()
            return
        if color:
            self._bar.set_color(color)
        self._bar.show()
        self._bar.animate_to(value)


class BackgroundWidget(QWidget):
    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        g = QLinearGradient(0, 0, 0, self.height())
        g.setColorAt(0.0, QColor("#0c1119"))
        g.setColorAt(0.45, QColor("#080a0f"))
        g.setColorAt(1.0, QColor("#0a0d13"))
        p.fillRect(self.rect(), g)

        from PySide6.QtGui import QRadialGradient
        glow = QRadialGradient(self.width() * 0.15, -40, self.width() * 0.65)
        glow.setColorAt(0.0, QColor(79, 209, 197, 24))
        glow.setColorAt(1.0, QColor(79, 209, 197, 0))
        p.fillRect(self.rect(), glow)

        glow2 = QRadialGradient(self.width() * 0.95, self.height() * 0.15,
                                self.width() * 0.45)
        glow2.setColorAt(0.0, QColor(91, 140, 255, 20))
        glow2.setColorAt(1.0, QColor(91, 140, 255, 0))
        p.fillRect(self.rect(), glow2)
