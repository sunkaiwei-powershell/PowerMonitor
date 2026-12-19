# -*- coding: utf-8 -*-
"""主界面"""

from __future__ import annotations

import ctypes
import math
import os
import subprocess
import sys
from collections import deque
from datetime import datetime

import pyqtgraph as pg
from PySide6.QtCore import QSettings, QStandardPaths, QThread, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFont, QIcon, QPixmap
from PySide6.QtWidgets import (
    QAbstractSpinBox, QApplication, QComboBox, QDialog, QDoubleSpinBox,
    QFormLayout, QFrame, QGridLayout, QHBoxLayout, QLabel, QMainWindow,
    QMessageBox, QPushButton, QScrollArea, QSizePolicy, QSpinBox, QTextBrowser,
    QVBoxLayout, QWidget,
)

from . import theme
from .diagnostics import BatteryCsvLogger
from .sensors import AppConfig, Snapshot, is_admin
from .widgets import (
    BackgroundWidget, Card, ComponentCard, Donut, LegendRow, Pill, SummaryCard,
)
from .worker import QtSensorWorker

pg.setConfigOptions(antialias=True, useOpenGL=False)


# ----------------------------------------------------------------------------
# 格式化
# ----------------------------------------------------------------------------

def f_power(v) -> str:
    return "—" if v is None else f"{v:.1f}"


def f_current(v, signed: bool = False) -> str:
    if v is None:
        return "—"
    if signed:
        return f"{v:+.2f}" if abs(v) >= 0.005 else "0.00"
    return f"{v:.2f}"


def f_voltage(v) -> str:
    return "—" if v is None else f"{v:.2f}"


def f_pct(v, digits: int = 1) -> str:
    return "—" if v is None else f"{v:.{digits}f}"


def f_temp(v) -> str:
    return "—" if v is None else f"{v:.0f}°C"


def f_clock(mhz) -> str:
    if mhz is None or mhz <= 0:
        return "—"
    if mhz >= 1000:
        return f"{mhz / 1000:.2f} GHz"
    return f"{mhz:.0f} MHz"


def f_gb(v) -> str:
    return "—" if v is None else f"{v:.1f} GB"


def f_mem_pair(used_mb, total_mb) -> str:
    if used_mb is None and total_mb is None:
        return "—"
    used = (used_mb or 0) / 1024.0
    total = (total_mb or 0) / 1024.0
    if total <= 0:
        return f"{used:.1f} GB"
    return f"{used:.1f} / {total:.1f} GB"


def f_minutes(minutes) -> str:
    if minutes is None or minutes < 0 or minutes > 60 * 24 * 30:
        return "—"
    if minutes < 60:
        return f"{minutes:.0f} 分钟"
    return f"{minutes / 60:.1f} 小时"


def f_wh(v) -> str:
    return "—" if v is None else f"{v:.1f} Wh"


def disk_label(total_gb) -> str:
    if total_gb and total_gb > 0:
        if total_gb >= 950:
            return f"{total_gb / 1000:.0f} TB NVMe"
        return f"{total_gb:.0f} GB NVMe"
    return "NVMe SSD"


# ----------------------------------------------------------------------------
# 图表卡片
# ----------------------------------------------------------------------------

class ChartCard(Card):
    def __init__(self, parent=None):
        super().__init__("功率趋势", "实测 + 估算", theme.BLUE, parent)
        self.setMinimumHeight(272)
        self._mode = "power"
        self._window_s = 120
        self._hist = {
            "t": deque(maxlen=320),
            "cpu": deque(maxlen=320),
            "gpu": deque(maxlen=320),
            "total": deque(maxlen=320),
            "adapter_i": deque(maxlen=320),
            "battery_i": deque(maxlen=320),
        }

        controls = QWidget()
        cl = QHBoxLayout(controls)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(2)
        self._mode_buttons = {}
        for key, text in (("power", "功率"), ("current", "电流")):
            b = QPushButton(text)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self._set_mode(k))
            b.setFixedHeight(22)
            cl.addWidget(b)
            self._mode_buttons[key] = b

        gap = QLabel("")
        gap.setFixedWidth(8)
        cl.addWidget(gap)

        self._range_buttons = {}
        for sec in (60, 120, 300):
            b = QPushButton(f"{sec}s")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, s=sec: self._set_range(s))
            b.setFixedHeight(22)
            cl.addWidget(b)
            self._range_buttons[sec] = b

        header = self.header()
        header.insertWidget(header.count() - 1, controls)
        self.set_badge("1s", "teal")

        self._plot = pg.PlotWidget(background=None)
        self._plot.setMenuEnabled(False)
        self._plot.setMouseEnabled(False, False)
        self._plot.hideButtons()
        self._plot.showGrid(x=True, y=True, alpha=0.10)
        self._plot.setStyleSheet("background: transparent;")
        self._plot.getPlotItem().setContentsMargins(2, 2, 8, 0)
        for ax_name in ("left", "bottom"):
            ax = self._plot.getAxis(ax_name)
            ax.setPen(pg.mkPen("#20283a"))
            ax.setTextPen(pg.mkPen("#5e6a80"))
            ax.setStyle(tickFont=QFont("Microsoft YaHei UI", 8))
            ax.enableAutoSIPrefix(False)
        self._plot.getAxis("left").setWidth(40)
        self._plot.getAxis("bottom").setHeight(22)
        self._plot.setMinimumHeight(178)
        self._body.addWidget(self._plot, 1)

        self._legend = QHBoxLayout()
        self._legend.setContentsMargins(2, 0, 2, 0)
        self._legend.setSpacing(14)
        self._legend_labels = []
        for _ in range(3):
            lbl = QLabel("")
            lbl.setTextFormat(Qt.TextFormat.RichText)
            lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            self._legend.addWidget(lbl, 1)
            self._legend_labels.append(lbl)
        self._body.addLayout(self._legend)

        self._curves = {}
        self._zero_line = None
        self._update_buttons()
        self._rebuild_curves()

    def _style_button(self, b: QPushButton, active: bool):
        b.setObjectName("modeOn" if active else "modeOff")
        b.style().unpolish(b)
        b.style().polish(b)

    def _update_buttons(self):
        for key, b in self._mode_buttons.items():
            self._style_button(b, key == self._mode)
        for sec, b in self._range_buttons.items():
            self._style_button(b, sec == self._window_s)

    def _set_mode(self, mode: str):
        if mode == self._mode:
            return
        self._mode = mode
        self.set_title("电流趋势" if mode == "current" else "功率趋势")
        self._update_buttons()
        self._rebuild_curves()

    def _set_range(self, seconds: int):
        if seconds == self._window_s:
            return
        self._window_s = seconds
        self._update_buttons()
        self._refresh()

    def _rebuild_curves(self):
        self._plot.clear()
        self._curves = {}
        self._zero_line = None
        if self._mode == "power":
            self._plot.getAxis("left").setLabel("功率 (W)")
            specs = [
                ("cpu", theme.BLUE, "CPU"),
                ("gpu", theme.ORANGE, "GPU"),
                ("total", theme.TEAL, "整机"),
            ]
            for key, color, name in specs:
                c = QColor(color)
                kwargs = dict(pen=pg.mkPen(color, width=2), connect="finite")
                if key != "total":
                    kwargs["fillLevel"] = 0
                    kwargs["brush"] = pg.mkBrush(c.red(), c.green(), c.blue(), 20)
                curve = self._plot.plot(**kwargs)
                self._curves[key] = curve
        else:
            self._plot.getAxis("left").setLabel("电流 (A)")
            c = QColor(theme.TEAL)
            self._curves["adapter_i"] = self._plot.plot(
                pen=pg.mkPen(theme.TEAL, width=2), connect="finite")
            c2 = QColor(theme.GREEN)
            self._curves["battery_i"] = self._plot.plot(
                pen=pg.mkPen(theme.GREEN, width=2),
                fillLevel=0,
                brush=pg.mkBrush(c2.red(), c2.green(), c2.blue(), 18),
                connect="finite")
            self._zero_line = pg.InfiniteLine(
                pos=0, angle=0,
                pen=pg.mkPen(QColor(255, 255, 255, 38), width=1,
                             style=Qt.PenStyle.DashLine))
            self._plot.addItem(self._zero_line)
        self._refresh_legend()
        self._refresh()

    def add_snapshot(self, snap: Snapshot):
        self._hist["t"].append(snap.ts)
        self._hist["cpu"].append(snap.cpu.power_w)
        self._hist["gpu"].append(snap.gpu.power_w)
        self._hist["total"].append(snap.total_power_w)
        self._hist["adapter_i"].append(snap.adapter.current_a)
        self._hist["battery_i"].append(snap.battery.current_a)
        self._refresh_legend()
        self._refresh()

    def _refresh(self):
        if not self._hist["t"]:
            return
        now = self._hist["t"][-1]
        x = [t - now for t in self._hist["t"]]
        keys = (["cpu", "gpu", "total"] if self._mode == "power"
                else ["adapter_i", "battery_i"])
        visible = []
        for key in keys:
            curve = self._curves.get(key)
            if curve is None:
                continue
            ys = []
            for v in self._hist[key]:
                if v is None or not math.isfinite(float(v)):
                    ys.append(float("nan"))
                else:
                    ys.append(float(v))
                    visible.append(float(v))
            curve.setData(x, ys)

        if self._mode == "power":
            top = max(10.0, (max(visible) if visible else 10.0) * 1.25)
            self._plot.setYRange(0, top, padding=0)
        else:
            lo = min(0.0, (min(visible) if visible else 0.0) * 1.2)
            hi = max(0.0, (max(visible) if visible else 0.0) * 1.2)
            if hi - lo < 1.0:
                hi = lo + 1.0
            self._plot.setYRange(lo, hi, padding=0)

        span = abs(x[0]) if x else 0.0
        effective = min(float(self._window_s), max(8.0, span))
        if span < self._window_s - 2:
            self.set_badge("积累中", "est")
        else:
            self.set_badge("1s", "teal")
        self._plot.setXRange(-effective, 0, padding=0)
        if effective <= 15:
            step = 5
        elif effective <= 30:
            step = 10
        elif effective <= 60:
            step = 15
        elif effective <= 120:
            step = 30
        else:
            step = 60
        ticks = []
        v = -math.floor(effective / step) * step
        while v < 0:
            ticks.append((v, f"-{abs(int(v))}s"))
            v += step
        ticks.append((0, "现在"))
        self._plot.getAxis("bottom").setTicks([ticks])

    def _refresh_legend(self):
        if self._mode == "power":
            items = [
                (theme.BLUE, "CPU", self._hist["cpu"][-1] if self._hist["cpu"] else None),
                (theme.ORANGE, "GPU", self._hist["gpu"][-1] if self._hist["gpu"] else None),
                (theme.TEAL, "整机", self._hist["total"][-1] if self._hist["total"] else None),
            ]
        else:
            items = [
                (theme.TEAL, "适配器", self._hist["adapter_i"][-1] if self._hist["adapter_i"] else None),
                (theme.GREEN, "电池", self._hist["battery_i"][-1] if self._hist["battery_i"] else None),
            ]
        for i, lbl in enumerate(self._legend_labels):
            if i < len(items):
                color, name, value = items[i]
                unit = "W" if self._mode == "power" else "A"
                val = "—" if value is None or not math.isfinite(float(value)) else f"{value:.2f}" if unit == "A" else f"{value:.1f}"
                lbl.setText(
                    f'<span style="color:{color}">●</span> '
                    f'<span style="color:{theme.TEXT_2}">{name}</span> '
                    f'<span style="color:{theme.TEXT}; font-weight:600">{val} {unit}</span>')
                lbl.show()
            else:
                lbl.hide()


# ----------------------------------------------------------------------------
# 功耗构成卡片
# ----------------------------------------------------------------------------

class BreakdownCard(Card):
    def __init__(self, parent=None):
        super().__init__("功耗构成", "估算", theme.PURPLE, parent)
        self.setMinimumHeight(272)

        self._donut = Donut()
        self._body.addWidget(self._donut, 0, Qt.AlignmentFlag.AlignHCenter)

        legend_box = QVBoxLayout()
        legend_box.setContentsMargins(4, 0, 4, 0)
        legend_box.setSpacing(1)
        self._rows = [
            LegendRow(theme.BLUE, "CPU"),
            LegendRow(theme.ORANGE, "GPU"),
            LegendRow(theme.PURPLE, "平台其它"),
            LegendRow(theme.GREEN, "电池充电"),
        ]
        for row in self._rows:
            legend_box.addWidget(row)
        self._body.addLayout(legend_box)

        note = QLabel("占比按整机估算功耗计算")
        note.setObjectName("muted")
        note.setAlignment(Qt.AlignmentFlag.AlignRight)
        self._body.addWidget(note)

    def update_snapshot(self, snap: Snapshot):
        values = [
            (snap.cpu.power_w or 0.0, theme.BLUE),
            (snap.gpu.power_w or 0.0, theme.ORANGE),
            (snap.platform_other_w or 0.0, theme.PURPLE),
        ]
        if snap.charge_power_w > 0.5:
            values.append((snap.charge_power_w, theme.GREEN))
        total = sum(v for v, _ in values)
        self._donut.set_segments([(v, QColor(c)) for v, c in values])
        for i, row in enumerate(self._rows):
            if i < len(values):
                row.show()
                v = values[i][0]
                pct = (v / total * 100.0) if total > 0.5 else 0.0
                row.set_values(f"{v:.1f} W", f"{pct:.0f}%")
            else:
                row.hide()


# ----------------------------------------------------------------------------
# 设置 / 说明
# ----------------------------------------------------------------------------

class SettingsDialog(QDialog):
    def __init__(self, config: AppConfig, parent=None):
        super().__init__(parent)
        self._config = config
        self.setWindowTitle("设置")
        self.setModal(True)
        self.resize(460, 300)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 18)
        root.setSpacing(12)

        title = QLabel("设置")
        title.setStyleSheet(f"color:{theme.TEXT}; font-size:17px; font-weight:700;")
        sub = QLabel("适配器参数只影响输入电流估算，不会修改硬件。")
        sub.setObjectName("subText")
        root.addWidget(title)
        root.addWidget(sub)

        form = QFormLayout()
        form.setContentsMargins(0, 6, 0, 0)
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)

        self._rated = QSpinBox()
        self._rated.setRange(45, 400)
        self._rated.setSingleStep(5)
        self._rated.setSuffix(" W")
        self._rated.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self._rated.setValue(int(round(config.adapter_rated_w)))

        self._voltage = QDoubleSpinBox()
        self._voltage.setRange(5.0, 30.0)
        self._voltage.setDecimals(1)
        self._voltage.setSingleStep(0.1)
        self._voltage.setSuffix(" V")
        self._voltage.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self._voltage.setValue(float(config.adapter_voltage))

        self._interval = QComboBox()
        for label, sec in (("0.5 秒", 0.5), ("1 秒", 1.0), ("2 秒", 2.0)):
            self._interval.addItem(label, sec)
        idx = 1 if abs(config.interval_s - 1.0) < 0.01 else (0 if config.interval_s < 1.0 else 2)
        self._interval.setCurrentIndex(idx)

        form.addRow("适配器额定功率", self._rated)
        form.addRow("适配器输出电压", self._voltage)
        form.addRow("刷新间隔", self._interval)
        root.addLayout(form)

        note = QLabel(
            "电池电流为容量变化率估算；适配器电流按上面的输出电压换算。")
        note.setWordWrap(True)
        note.setObjectName("muted")
        root.addWidget(note)
        root.addStretch(1)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("取消")
        cancel.setObjectName("ghost")
        cancel.clicked.connect(self.reject)
        save = QPushButton("保存")
        save.setObjectName("primary")
        save.clicked.connect(self._save)
        buttons.addWidget(cancel)
        buttons.addWidget(save)
        root.addLayout(buttons)

    def _save(self):
        self._config.adapter_rated_w = float(self._rated.value())
        self._config.adapter_voltage = float(self._voltage.value())
        self._config.interval_s = float(self._interval.currentData())
        settings = QSettings()
        settings.setValue("adapter/rated_w", self._config.adapter_rated_w)
        settings.setValue("adapter/voltage", self._config.adapter_voltage)
        settings.setValue("sampling/interval", self._config.interval_s)
        self.accept()


class InfoDialog(QDialog):
    def __init__(self, hardware, errors: str = "", parent=None):
        super().__init__(parent)
        self.setWindowTitle("数据说明")
        self.setModal(True)
        self.resize(650, 620)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 16)
        root.setSpacing(10)

        title = QLabel("数据说明")
        title.setStyleSheet(f"color:{theme.TEXT}; font-size:17px; font-weight:700;")
        root.addWidget(title)

        browser = QTextBrowser()
        browser.setOpenExternalLinks(True)
        root.addWidget(browser, 1)

        hw = hardware
        ram_label = (hw.ram_desc.split(" · ")[0] if hw and hw.ram_desc
                     else (f"{hw.ram_total_gb:.0f} GB" if hw and hw.ram_total_gb else ""))
        hw_line = " · ".join(x for x in [
            hw.cpu_name if hw else "",
            hw.gpu_name if hw else "",
            ram_label,
        ] if x)
        err_html = ""
        if errors:
            safe = errors.replace("<", "&lt;").replace(">", "&gt;")
            err_html = (
                f'<h3 style="color:{theme.RED}">最近错误</h3>'
                f'<pre style="color:#b9c3d4; font-size:10px; white-space:pre-wrap;">{safe[-1800:]}</pre>'
            )

        html = f"""
        <style>
        body {{ color:#b9c3d4; font-size:12px; }}
        h2 {{ color:#eef2f8; margin:0 0 2px 0; }}
        h3 {{ color:{theme.TEAL}; margin:14px 0 4px 0; font-size:13px; }}
        p {{ margin:5px 0; line-height:1.55; }}
        td {{ padding:4px 6px; border-bottom:1px solid rgba(255,255,255,0.06); }}
        </style>
        <h2>Power Monitor</h2>
        <p style="color:{theme.MUTED}; margin-top:0;">实时电流 / 电压 / 功率监控 · v1.1.0</p>
        <p style="color:{theme.TEXT_2}">{hw_line}</p>

        <h3>数据来源</h3>
        <table width="100%" cellspacing="0">
          <tr><td><b>CPU 封装功率 / 温度 / 频率 / 电压</b></td><td>LibreHardwareMonitor (RAPL/MSR/SMU)</td><td style="color:{theme.GREEN}">实测</td></tr>
          <tr><td><b>NVIDIA / AMD GPU 功率 / 温度 / 负载 / 显存</b></td><td>NVML / LibreHardwareMonitor</td><td style="color:{theme.GREEN}">实测</td></tr>
          <tr><td><b>电池电压 / 电量 / 健康度 / 循环</b></td><td>ACPI WMI</td><td style="color:{theme.GREEN}">实测</td></tr>
          <tr><td><b>Dell 电池电流 / 电压 / 温度</b></td><td>Dell DDV WMI（如机型支持）</td><td style="color:{theme.GREEN}">实测</td></tr>
          <tr><td><b>硬盘温度</b></td><td>NVMe SMART (LHM)</td><td style="color:{theme.GREEN}">实测</td></tr>
          <tr><td><b>内存 / 硬盘使用率与 I/O</b></td><td>psutil</td><td style="color:{theme.GREEN}">实测</td></tr>
          <tr><td><b>电池充放电电流</b></td><td>EC / Dell DDV / 容量变化率</td><td style="color:{theme.YELLOW}">实测优先，否则估算</td></tr>
          <tr><td><b>适配器输入功率 / 电流</b></td><td>部件功耗求和</td><td style="color:{theme.YELLOW}">估算</td></tr>
          <tr><td><b>平台其它功耗</b></td><td>整机残差</td><td style="color:{theme.YELLOW}">估算</td></tr>
        </table>

        <h3 style="color:{theme.YELLOW}">电池电流说明（重要）</h3>
        <p>如果本机 EC 不通过 ACPI 上报 ChargeRate / DischargeRate（例如部分 HP 机型），程序会用电池剩余容量随时间的变化率估算，需要约 45–60 秒稳定；充满或未充放电时显示 0。</p>
        <p>戴尔机型如果支持 DDV WMI 接口，程序会优先读取实测电池电流/电压，不需要估算；不支持时自动回退到 ACPI 或容量变化率。</p>
        <p>适配器输入电流不是传感器读数，而是 CPU 封装功率 + GPU 功率 + 平台其它功耗 + 电池充电功率的合计，再按“适配器输出电压”换算。可在设置中修改额定功率和电压。</p>
        <p>内存、硬盘、南桥的瞬时功耗没有公开的 Windows 传感器接口。平台其它功耗是整机减去已测部件后的残差，包含内存、硬盘、南桥、屏幕、风扇、VRM 等，不是单独读数。</p>
        <p>CPU 等效电流 = 封装功率 / 核心电压，仅作参考；GPU 电压/电流未由消费级驱动开放。</p>

        <h3>为什么需要管理员权限</h3>
        <p>CPU 温度/频率/电压和主板传感器需要加载 LibreHardwareMonitor 内核驱动（WinRing0）。点击顶部黄色提示条中的“以管理员身份重启”，接受 UAC 后即可读取完整数据。不提升权限时，CPU 功率仍会通过 RAPL 备用读数显示，GPU、电池、内存和硬盘数据正常。</p>

        <h3>隐私</h3>
        <p>所有数据仅在本机读取，不上传网络。</p>
        {err_html}
        """
        browser.setHtml(html)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        close = QPushButton("关闭")
        close.setObjectName("primary")
        close.clicked.connect(self.accept)
        buttons.addWidget(close)
        root.addLayout(buttons)


# ----------------------------------------------------------------------------
# 电池诊断
# ----------------------------------------------------------------------------

class DiagnosticsDialog(QDialog):
    def __init__(self, window, parent=None):
        super().__init__(parent or window)
        self._window = window
        self.setWindowTitle("电池诊断")
        self.setModal(False)
        self.resize(620, 590)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 16)
        root.setSpacing(10)

        title = QLabel("电池诊断")
        title.setStyleSheet(f"color:{theme.TEXT}; font-size:17px; font-weight:700;")
        root.addWidget(title)

        desc = QLabel(
            "记录电池百分比、电压、电流、功率以及 CPU/GPU 功耗。"
            "复现 100%→92% 跳变后停止记录，把 CSV 发给我分析。"
            "记录期间程序需要保持运行，游戏/AI 可以同时运行。")
        desc.setWordWrap(True)
        desc.setObjectName("subText")
        root.addWidget(desc)

        grid = QGridLayout()
        grid.setHorizontalSpacing(24)
        grid.setVerticalSpacing(4)
        self._values = {}
        items = [
            ("charge", "电量"), ("voltage", "电压"),
            ("current", "电流"), ("power", "功率"),
            ("ac", "电源"), ("status", "状态"),
            ("health", "健康度"), ("source", "电流来源"),
        ]
        for i, (key, label) in enumerate(items):
            row = (i // 2) * 2
            col = i % 2
            lab = QLabel(label)
            lab.setObjectName("statLabel")
            val = QLabel("—")
            val.setObjectName("statValue")
            val.setWordWrap(True)
            grid.addWidget(lab, row, col)
            grid.addWidget(val, row + 1, col)
            self._values[key] = val
        root.addLayout(grid)

        self._path_label = QLabel("尚未开始记录")
        self._path_label.setObjectName("muted")
        self._path_label.setWordWrap(True)
        self._path_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse)
        root.addWidget(self._path_label)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self._start_btn = QPushButton("开始记录")
        self._start_btn.setObjectName("primary")
        self._start_btn.clicked.connect(self._start)
        self._stop_btn = QPushButton("停止记录")
        self._stop_btn.setObjectName("ghost")
        self._stop_btn.clicked.connect(self._stop)
        self._stop_btn.setEnabled(False)
        self._report_btn = QPushButton("生成 Windows 电池报告")
        self._report_btn.setObjectName("ghost")
        self._report_btn.clicked.connect(self._window.generate_battery_report)
        self._folder_btn = QPushButton("打开日志文件夹")
        self._folder_btn.setObjectName("ghost")
        self._folder_btn.clicked.connect(self._window.open_log_folder)
        buttons.addWidget(self._start_btn)
        buttons.addWidget(self._stop_btn)
        buttons.addWidget(self._report_btn)
        buttons.addWidget(self._folder_btn)
        buttons.addStretch(1)
        close = QPushButton("关闭")
        close.setObjectName("ghost")
        close.clicked.connect(self.hide)
        buttons.addWidget(close)
        root.addLayout(buttons)

        steps = QTextBrowser()
        steps.setMinimumHeight(150)
        steps.setHtml(f"""
        <style>
        body {{ color:{theme.TEXT_2}; font-size:12px; }}
        h3 {{ color:{theme.YELLOW}; margin:2px 0 6px 0; font-size:13px; }}
        li {{ margin:5px 0; line-height:1.5; }}
        </style>
        <h3>测试步骤</h3>
        <ol>
          <li>把电池充到 100%，保持插电 10 分钟。</li>
          <li>点“开始记录”，然后拔掉适配器。</li>
          <li>运行游戏/AI 或正常使用，直到百分比发生跳变（例如 100% → 92%）。</li>
          <li>回到这里点“停止记录”。日志文件在“文档\\PowerMonitorLogs”目录。</li>
          <li>把 CSV、当时的电压/百分比、负载情况，以及“生成 Windows 电池报告”得到的 HTML 一起发给我。</li>
        </ol>
        <p style="color:{theme.MUTED}">判读提示：如果跳变时电压仍在 12.5–12.7V 左右，通常是电量计校准/估算问题；
        如果电压同时明显塌陷或机器直接关机，则更像电池电芯或供电问题。</p>
        """)
        root.addWidget(steps, 1)

    def update_snapshot(self, snap: Snapshot | None):
        if snap is None:
            return
        b = snap.battery
        if not b.present:
            for v in self._values.values():
                v.setText("—")
            self._values["status"].setText("未检测到电池")
            return
        def pct(v):
            return "—" if v is None else f"{v:.1f}%"
        def num(v, digits=2, unit=""):
            return "—" if v is None else f"{v:.{digits}f}{unit}"
        self._values["charge"].setText(pct(b.charge_pct))
        self._values["voltage"].setText(num(b.voltage_v, 2, " V"))
        self._values["current"].setText(num(b.current_a, 2, " A"))
        self._values["power"].setText(num(b.power_w, 1, " W"))
        self._values["ac"].setText("适配器" if snap.ac_online else "电池")
        self._values["status"].setText(b.status)
        self._values["health"].setText(pct(b.health_pct))
        self._values["source"].setText(b.source)

    def set_logging(self, active: bool, path: str | None = None):
        self._start_btn.setEnabled(not active)
        self._stop_btn.setEnabled(active)
        if path:
            prefix = "记录中：" if active else "已停止："
            self._path_label.setText(prefix + path)
            self._path_label.setToolTip(path)
        elif active:
            self._path_label.setText("记录中…")

    def _start(self):
        path = self._window.start_battery_log()
        if path:
            self.set_logging(True, path)

    def _stop(self):
        path = self._window.stop_battery_log()
        self.set_logging(False, path)

    def closeEvent(self, event):
        self.hide()
        event.ignore()


# ----------------------------------------------------------------------------
# 主窗口
# ----------------------------------------------------------------------------

class MainWindow(QMainWindow):
    def __init__(self, base_dir: str, config: AppConfig, demo: bool = False):
        super().__init__()
        self._base_dir = base_dir
        self._config = config
        self._demo = demo
        self._closing = False
        self._first = True
        self._last_snapshot: Snapshot | None = None
        self._hardware = None
        self._error_text = ""
        self._thread: QThread | None = None
        self._worker: QtSensorWorker | None = None
        self._battery_logger = BatteryCsvLogger()
        self._diagnostics: DiagnosticsDialog | None = None

        self.setWindowTitle("Power Monitor")
        self.resize(1380, 940)
        self.setMinimumSize(1120, 720)
        icon_path = os.path.join(base_dir, "assets", "icon.png")
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))

        central = BackgroundWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(22, 16, 22, 12)
        root.setSpacing(10)

        root.addWidget(self._build_header())
        self._banner = self._build_banner()
        root.addWidget(self._banner)
        self._banner.hide()
        self._error_banner = self._build_error_banner()
        root.addWidget(self._error_banner)
        self._error_banner.hide()

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        content.setStyleSheet("background: transparent;")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(12)
        self._build_content(content_layout)
        scroll.setWidget(content)
        root.addWidget(scroll, 1)

        root.addWidget(self._build_footer())

        if not demo and not is_admin() and sys.platform.startswith("win"):
            self._banner.show()

        self._start_worker()

    # ------------------------------------------------------------------
    # 构建界面
    # ------------------------------------------------------------------
    def _build_header(self) -> QWidget:
        header = QWidget()
        header.setFixedHeight(58)
        layout = QHBoxLayout(header)
        layout.setContentsMargins(2, 0, 2, 0)
        layout.setSpacing(10)

        logo_path = os.path.join(self._base_dir, "assets", "icon.png")
        logo = QLabel()
        if os.path.exists(logo_path):
            pix = QPixmap(logo_path).scaled(
                40, 40, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation)
            logo.setPixmap(pix)
            logo.setFixedSize(40, 40)
        else:
            logo.setFixedSize(40, 40)
            logo.setStyleSheet(
                f"background:{theme.TEAL}; border-radius:12px;")
        layout.addWidget(logo)

        titles = QVBoxLayout()
        titles.setSpacing(0)
        title = QLabel("Power Monitor")
        title.setObjectName("appTitle")
        self._subtitle = QLabel("正在初始化传感器…")
        self._subtitle.setObjectName("appSubtitle")
        titles.addWidget(title)
        titles.addWidget(self._subtitle)
        layout.addLayout(titles)
        layout.addStretch(1)

        self._ac_pill = Pill("检测电源…", "gray")
        self._batt_pill = Pill("电池 —", "gray")
        self._mode_pill = Pill("受限模式", "amber")
        self._log_pill = Pill("记录中", "red")
        layout.addWidget(self._ac_pill)
        layout.addWidget(self._batt_pill)
        layout.addWidget(self._mode_pill)
        layout.addWidget(self._log_pill)
        self._mode_pill.hide()
        self._log_pill.hide()

        diagnostics = QPushButton("诊断")
        diagnostics.setObjectName("ghost")
        diagnostics.setCursor(Qt.CursorShape.PointingHandCursor)
        diagnostics.clicked.connect(self._open_diagnostics)
        settings = QPushButton("设置")
        settings.setObjectName("ghost")
        settings.setCursor(Qt.CursorShape.PointingHandCursor)
        settings.clicked.connect(self._open_settings)
        info = QPushButton("说明")
        info.setObjectName("ghost")
        info.setCursor(Qt.CursorShape.PointingHandCursor)
        info.clicked.connect(self._open_info)
        layout.addWidget(diagnostics)
        layout.addWidget(settings)
        layout.addWidget(info)
        return header

    def _build_banner(self) -> QFrame:
        frame = QFrame()
        frame.setStyleSheet(
            f"QFrame {{ background: rgba(247,201,72,0.07);"
            f" border: 1px solid rgba(247,201,72,0.22); border-radius: 12px; }}")
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(14, 8, 10, 8)
        layout.setSpacing(10)
        label = QLabel("当前为受限模式：部分 CPU 传感器不可用。点击右侧按钮获取完整传感器。")
        label.setStyleSheet(f"color:{theme.YELLOW}; font-size:11px;")
        layout.addWidget(label)
        layout.addStretch(1)
        btn = QPushButton("以管理员身份重启")
        btn.setObjectName("ghost")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(self._relaunch_admin)
        layout.addWidget(btn)
        return frame

    def _build_error_banner(self) -> QFrame:
        frame = QFrame()
        frame.setStyleSheet(
            f"QFrame {{ background: rgba(255,107,107,0.06);"
            f" border: 1px solid rgba(255,107,107,0.22); border-radius: 12px; }}")
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(14, 8, 10, 8)
        layout.setSpacing(10)
        self._error_label = QLabel("部分传感器不可用。")
        self._error_label.setStyleSheet(f"color:{theme.RED}; font-size:11px;")
        layout.addWidget(self._error_label)
        layout.addStretch(1)
        btn = QPushButton("查看详情")
        btn.setObjectName("ghost")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(self._open_info)
        layout.addWidget(btn)
        return frame

    def _build_content(self, layout: QVBoxLayout):
        summary = QHBoxLayout()
        summary.setSpacing(12)
        self._adapter_card = SummaryCard("适配器 → 主板", theme.TEAL, "估算")
        self._battery_card = SummaryCard("电池", theme.GREEN, "估算")
        self._total_card = SummaryCard("整机功耗", theme.BLUE, "估算")
        self._health_card = SummaryCard("电池健康", theme.PURPLE, "实测")
        for card in (self._adapter_card, self._battery_card,
                     self._total_card, self._health_card):
            summary.addWidget(card, 1)
        self._summary_row = summary
        layout.addLayout(summary)

        self._chart_card = ChartCard()
        self._breakdown_card = BreakdownCard()
        middle = QHBoxLayout()
        middle.setSpacing(12)
        middle.addWidget(self._chart_card, 2)
        middle.addWidget(self._breakdown_card, 1)
        layout.addLayout(middle)

        grid = QGridLayout()
        grid.setSpacing(12)
        self._cpu_card = ComponentCard("CPU", theme.BLUE, "实测")
        self._gpu_card = ComponentCard("GPU", theme.ORANGE, "实测")
        self._mem_card = ComponentCard("内存", theme.PURPLE, "使用率")
        self._disk_card = ComponentCard("硬盘", theme.TEAL, "SMART")
        self._board_card = ComponentCard("主板 / 平台", "#8a93a8", "估算")
        self._batt_detail = ComponentCard("电池", theme.GREEN, "估算")
        cards = [
            self._cpu_card, self._gpu_card, self._mem_card,
            self._disk_card, self._board_card, self._batt_detail,
        ]
        for i, card in enumerate(cards):
            grid.addWidget(card, i // 3, i % 3)
        for c in range(3):
            grid.setColumnStretch(c, 1)
        layout.addLayout(grid)

        self._adapter_card.setToolTip(
            "适配器输入功率 = CPU 封装功率 + NVIDIA GPU 功率 + 平台其它功耗 + "
            "电池充电功率；电流按设置中的适配器电压换算。")
        self._battery_card.setToolTip(
            "本机 EC 不上报瞬时充放电电流，电流由电池剩余容量变化率估算"
            "（约 45–60 秒窗口）。充满或未充放电时为 0。")
        self._cpu_card.setToolTip(
            "CPU 封装功率来自 LHM/RAPL；等效电流 = 封装功率 / 核心电压。")
        self._mem_card.setToolTip("内存瞬时功耗没有公开的 Windows 传感器接口。")
        self._disk_card.setToolTip("NVMe 固件不上报瞬时功耗；温度为 SMART 读数。")
        self._board_card.setToolTip(
            "平台其它功耗 = 整机功耗 - CPU - GPU，包含内存、硬盘、南桥、屏幕、风扇等。")

    def _build_footer(self) -> QWidget:
        footer = QWidget()
        footer.setFixedHeight(22)
        layout = QHBoxLayout(footer)
        layout.setContentsMargins(2, 0, 2, 0)
        layout.setSpacing(8)
        self._status_label = QLabel("正在初始化传感器…")
        self._status_label.setObjectName("footer")
        source_text = ("数据源：LibreHardwareMonitor · NVML · ACPI/WMI · Dell DDV"
                       if sys.platform.startswith("win")
                       else "数据源：psutil · RAPL · NVML · sysfs")
        source = QLabel(source_text)
        source.setObjectName("footer")
        self._updated_label = QLabel("等待数据")
        self._updated_label.setObjectName("footer")
        layout.addWidget(source)
        layout.addStretch(1)
        layout.addWidget(self._status_label)
        layout.addWidget(QLabel("·"))
        layout.addWidget(self._updated_label)
        return footer

    # ------------------------------------------------------------------
    # 线程与数据更新
    # ------------------------------------------------------------------
    def _start_worker(self):
        self._thread = QThread(self)
        self._worker = QtSensorWorker(self._base_dir, self._config, self._demo)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.snapshot.connect(self._on_snapshot)
        self._worker.status.connect(self._on_status)
        self._worker.error.connect(self._on_error)
        self._worker.finished.connect(self._thread.quit)
        self._thread.start()

    def _on_status(self, text: str):
        self._status_label.setText(text)

    def _on_error(self, text: str):
        self._error_text = text
        self._status_label.setText("传感器初始化失败")
        self._error_label.setText("传感器初始化失败，正在使用备用数据源。")
        self._error_banner.show()

    def _on_snapshot(self, snap: Snapshot):
        if self._closing:
            return
        self._last_snapshot = snap
        self._hardware = snap.hardware
        if self._first:
            self._first = False
            hw = snap.hardware
            ram_label = hw.ram_desc.split(" · ")[0] if hw.ram_desc else (
                f"{hw.ram_total_gb:.0f} GB" if hw.ram_total_gb else "")
            parts = [p for p in (hw.cpu_name, hw.gpu_name, ram_label) if p]
            self._subtitle.setText(" · ".join(parts) if parts else "实时功耗监控")
        self._update_header(snap)
        self._update_summary(snap)
        self._chart_card.add_snapshot(snap)
        self._breakdown_card.update_snapshot(snap)
        self._update_components(snap)
        self._status_label.setText("传感器正常" if not snap.errors else "部分传感器不可用")
        if snap.demo:
            self._status_label.setText("演示模式")
        elif not snap.admin:
            self._status_label.setText("受限模式 · 部分传感器不可用")
        self._updated_label.setText(datetime.now().strftime("%H:%M:%S"))
        if self._battery_logger.active:
            try:
                self._battery_logger.write(snap)
                self._status_label.setText("电池日志记录中…")
            except Exception as e:
                self.stop_battery_log()
                QMessageBox.warning(self, "记录失败", str(e))
        if self._diagnostics is not None:
            self._diagnostics.update_snapshot(snap)
        if snap.errors and not self._error_banner.isVisible():
            self._error_text = "\n".join(snap.errors)
            self._error_label.setText("部分传感器不可用，已启用备用数据源。")
            self._error_banner.show()

    def _update_header(self, snap: Snapshot):
        if snap.ac_online:
            self._ac_pill.set_kind("green", "适配器供电")
        else:
            self._ac_pill.set_kind("amber", "电池供电")

        b = snap.battery
        if b.present:
            level = b.charge_pct if b.charge_pct is not None else 0
            if b.charging:
                kind = "green"
            elif b.discharging:
                kind = "amber"
            elif (b.charge_pct or 0) >= 99.5:
                kind = "teal"
            else:
                kind = "gray"
            self._batt_pill.set_kind(kind, f"电池 {level:.0f}%")
        else:
            self._batt_pill.set_kind("gray", "无电池")

        if snap.demo:
            self._mode_pill.set_kind("purple", "演示模式")
            self._mode_pill.show()
        elif not snap.admin:
            self._mode_pill.set_kind("amber", "受限模式")
            self._mode_pill.show()
        else:
            self._mode_pill.hide()

    def _update_summary(self, snap: Snapshot):
        a = snap.adapter
        if snap.ac_online:
            self._adapter_card.set_value(
                f_current(a.current_a), "A",
                f"{a.power_w:.1f} W · {a.voltage_v:.1f} V · DC 输出")
            self._adapter_card.set_badge("估算", "est")
        else:
            self._adapter_card.set_value("0.00", "A", "电池供电 · 适配器未输入")
            self._adapter_card.set_badge("—", "none")

        b = snap.battery
        if b.present:
            power = b.power_w if b.power_w is not None else 0.0
            power_text = f"{power:+.1f} W" if abs(power) >= 0.05 else "0.0 W"
            self._battery_card.set_value(
                f_current(b.current_a, signed=True), "A",
                f"{f_voltage(b.voltage_v)} V · {power_text} · {b.status}")
            if b.estimated:
                self._battery_card.set_badge("估算", "est")
            else:
                self._battery_card.set_badge("实测", "real")
        else:
            self._battery_card.set_value("—", "A", "未检测到电池")
            self._battery_card.set_badge("—", "none")

        cpu = snap.cpu.power_w or 0.0
        gpu = snap.gpu.power_w or 0.0
        other = snap.platform_other_w or 0.0
        self._total_card.set_value(
            f"{snap.total_power_w:.1f}", "W",
            f"CPU {cpu:.1f} · GPU {gpu:.1f} · 其它 {other:.1f} W")
        if snap.ac_online:
            self._total_card.set_badge("估算", "est")
        else:
            self._total_card.set_badge("实测+估算", "teal")

        if b.present and b.health_pct is not None:
            cycles = f" · {b.cycles} 次循环" if b.cycles is not None else ""
            self._health_card.set_value(
                f"{b.health_pct:.1f}", "%",
                f"{f_wh(b.full_wh)} / {f_wh(b.design_wh)}{cycles}")
            self._health_card.set_badge("实测", "real")
        elif b.present:
            self._health_card.set_value("—", "%", "电池容量数据缺失")
            self._health_card.set_badge("—", "none")
        else:
            self._health_card.set_value("—", "%", "未检测到电池")
            self._health_card.set_badge("—", "none")

    def _update_components(self, snap: Snapshot):
        hw = snap.hardware
        # CPU
        cpu = snap.cpu
        cpu_power = cpu.power_w
        self._cpu_card.set_title(f"CPU · {hw.cpu_name}")
        if cpu.current_a is not None:
            cpu_note = f"等效电流 ≈ {cpu.current_a:.1f} A · 封装功率"
        elif cpu_power is not None and cpu.temp_c is None:
            cpu_note = "CPU 功耗为备用读数 · 温度/电压需管理员权限"
        elif cpu_power is None:
            cpu_note = "CPU 功耗/温度需管理员权限"
        else:
            cpu_note = "封装功率"
        self._cpu_card.set_metric(
            f_power(cpu_power), "W" if cpu_power is not None else "", cpu_note)
        self._cpu_card.set_stats([
            ("负载", f"{f_pct(cpu.load_pct, 0)}%" if cpu.load_pct is not None else "—"),
            ("温度", f_temp(cpu.temp_c)),
            ("频率", f_clock(cpu.clock_mhz)),
            ("电压", f"{f_voltage(cpu.voltage_v)} V" if cpu.voltage_v is not None else "—"),
        ])
        self._cpu_card.set_bar(cpu.load_pct, theme.BLUE)
        self._cpu_card.set_badge("实测" if cpu_power is not None else "受限",
                                 "real" if cpu_power is not None else "est")

        # GPU
        gpu = snap.gpu
        self._gpu_card.set_title(f"GPU · {hw.gpu_name}")
        self._gpu_card.set_metric(
            f_power(gpu.power_w), "W" if gpu.power_w is not None else "",
            (f"热点 {gpu.hotspot_c:.0f}°C · 功耗墙 {gpu.power_limit_w:.0f} W"
             if gpu.hotspot_c is not None and gpu.power_limit_w
             else "电压/电流未由驱动开放"))
        self._gpu_card.set_stats([
            ("负载", f"{f_pct(gpu.load_pct, 0)}%" if gpu.load_pct is not None else "—"),
            ("温度", f_temp(gpu.temp_c)),
            ("显存", f_mem_pair(gpu.mem_used_mb, gpu.mem_total_mb)),
            ("频率", f_clock(gpu.clock_mhz)),
        ])
        self._gpu_card.set_bar(gpu.load_pct, theme.ORANGE)
        self._gpu_card.set_badge("实测" if gpu.power_w is not None else "—",
                                 "real" if gpu.power_w is not None else "none")

        # 内存
        mem = snap.memory
        mem_title = mem.desc.split(" · ")[0] if mem.desc else "内存"
        self._mem_card.set_title(f"内存 · {mem_title}")
        self._mem_card.set_metric(
            f_pct(mem.load_pct), "%", "内存功耗：固件未上报（DDR5 PMIC 不对系统开放）")
        self._mem_card.set_stats([
            ("已用", f_gb(mem.used_gb)),
            ("可用", f_gb(mem.available_gb)),
            ("频率", f"{mem.speed_mts} MT/s" if mem.speed_mts else "—"),
            ("通道", f"{mem.modules} 条" if mem.modules else "—"),
        ])
        self._mem_card.set_bar(mem.load_pct, theme.PURPLE)
        self._mem_card.set_badge("使用率", "teal")

        # 硬盘
        disk = snap.disk
        self._disk_card.set_title(f"硬盘 · {disk_label(disk.total_gb)}")
        disk_note = "硬盘功耗：NVMe 固件未上报 · 温度来自 SMART"
        if disk.temp_c is None:
            disk_note = "硬盘功耗：NVMe 固件未上报 · 温度需管理员权限"
        if disk.name and disk.name not in ("NVMe SSD", "NVMe"):
            if disk.temp_c is None:
                disk_note = f"型号 {disk.name} · 温度需管理员权限"
            else:
                disk_note = f"型号 {disk.name} · 温度来自 SMART"
        self._disk_card.set_metric(f_pct(disk.used_pct), "%", disk_note)
        self._disk_card.set_stats([
            ("温度", f_temp(disk.temp_c)),
            ("读取", f"{disk.read_mbps:.1f} MB/s" if disk.read_mbps is not None else "—"),
            ("写入", f"{disk.write_mbps:.1f} MB/s" if disk.write_mbps is not None else "—"),
            ("可用", f"{disk.free_gb:.0f} GB" if disk.free_gb is not None else "—"),
        ])
        self._disk_card.set_bar(disk.used_pct, theme.TEAL)
        self._disk_card.set_badge("SMART", "teal")

        # 主板 / 平台
        board = snap.board
        self._board_card.set_title(f"主板 / 平台 · {hw.board_name or board.name}")
        self._board_card.set_metric(
            f_power(snap.platform_other_w), "W",
            "含内存/硬盘/南桥/屏幕/风扇等 · 残差估算")
        self._board_card.set_stats([
            ("PCH 温度", f_temp(board.pch_temp_c)),
            ("风扇", f"{board.fan_rpm:.0f} RPM" if board.fan_rpm else "—"),
            ("平台占比", f"{snap.shares.get('other', 0.0) * 100:.0f}%"),
            ("南桥", "无传感器"),
        ])
        self._board_card.set_bar(snap.shares.get("other", 0.0) * 100, "#8a93a8")
        self._board_card.set_badge("估算", "est")

        # 电池
        b = snap.battery
        self._batt_detail.set_title("电池 · 电压 / 电流")
        if b.present:
            health_parts = []
            if b.health_pct is not None:
                health_parts.append(f"健康度 {b.health_pct:.1f}%")
            if b.cycles is not None:
                health_parts.append(f"{b.cycles} 次循环")
            power = b.power_w if b.power_w is not None else 0.0
            power_text = f"{power:+.1f} W" if abs(power) >= 0.05 else "0.0 W"
            if b.charging or power > 0.5:
                time_label = "充满"
            elif b.discharging or power < -0.5:
                time_label = "续航"
            else:
                time_label = "时间"
            self._batt_detail.set_metric(
                f_voltage(b.voltage_v), "V",
                " · ".join(health_parts) or "电池健康度")
            self._batt_detail.set_stats([
                ("电流", f"{f_current(b.current_a, signed=True)} A"),
                ("功率", power_text),
                ("状态", b.status),
                (time_label, f_minutes(b.remaining_min)),
            ])
            self._batt_detail.set_bar(b.charge_pct, theme.GREEN)
            self._batt_detail.set_badge("估算" if b.estimated else "实测",
                                        "est" if b.estimated else "real")
        else:
            self._batt_detail.set_metric("—", "", "未检测到电池")
            self._batt_detail.set_stats([("电流", "—"), ("功率", "—"),
                                         ("状态", "未检测到电池"), ("时间", "—")])
            self._batt_detail.set_bar(None)
            self._batt_detail.set_badge("—", "none")

    # ------------------------------------------------------------------
    # 操作
    # ------------------------------------------------------------------
    def _open_diagnostics(self):
        if self._diagnostics is None:
            self._diagnostics = DiagnosticsDialog(self, self)
        self._diagnostics.update_snapshot(self._last_snapshot)
        self._diagnostics.set_logging(
            self._battery_logger.active, self._battery_logger.path)
        self._diagnostics.show()
        self._diagnostics.raise_()
        self._diagnostics.activateWindow()

    def _log_directory(self) -> str:
        base = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DocumentsLocation)
        if not base:
            base = os.path.join(os.path.expanduser("~"), "Documents")
        path = os.path.join(base, "PowerMonitorLogs")
        os.makedirs(path, exist_ok=True)
        return os.path.normpath(path)

    def start_battery_log(self) -> str | None:
        if self._battery_logger.active:
            return self._battery_logger.path
        try:
            path = self._battery_logger.start(self._log_directory())
        except Exception as e:
            QMessageBox.warning(self, "无法开始记录", str(e))
            return None
        self._log_pill.show()
        self._status_label.setText("电池日志记录中…")
        if self._diagnostics is not None:
            self._diagnostics.set_logging(True, path)
        return path

    def stop_battery_log(self) -> str | None:
        path = self._battery_logger.stop()
        self._log_pill.hide()
        self._status_label.setText("电池日志已停止")
        if self._diagnostics is not None:
            self._diagnostics.set_logging(False, path)
        return path

    def open_log_folder(self):
        try:
            QDesktopServices.openUrl(QUrl.fromLocalFile(self._log_directory()))
        except Exception:
            pass

    def generate_battery_report(self):
        try:
            directory = self._log_directory()
            name = "battery_report_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".html"
            path = os.path.join(directory, name)
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            subprocess.run(
                ["powercfg", "/batteryreport", "/output", path],
                creationflags=flags, check=False)
            if os.path.exists(path):
                QDesktopServices.openUrl(QUrl.fromLocalFile(path))
            else:
                QMessageBox.warning(self, "生成失败", "powercfg 没有生成电池报告。")
        except Exception as e:
            QMessageBox.warning(self, "生成失败", str(e))

    def _open_settings(self):
        dlg = SettingsDialog(self._config, self)
        dlg.exec()

    def _open_info(self):
        dlg = InfoDialog(self._hardware, self._error_text, self)
        dlg.exec()

    def _relaunch_admin(self):
        if relaunch_as_admin():
            QApplication.quit()

    def showEvent(self, event):
        super().showEvent(event)
        apply_dark_titlebar(self)

    def closeEvent(self, event):
        self._closing = True
        self._battery_logger.stop()
        if self._diagnostics is not None:
            self._diagnostics.hide()
        if self._worker is not None:
            self._worker.stop()
        if self._thread is not None:
            self._thread.quit()
            self._thread.wait(4000)
        super().closeEvent(event)


# ----------------------------------------------------------------------------
# Windows 辅助
# ----------------------------------------------------------------------------

def apply_dark_titlebar(widget):
    if not sys.platform.startswith("win"):
        return
    try:
        hwnd = int(widget.winId())
        value = ctypes.c_int(1)
        for attr in (20, 19):
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, attr, ctypes.byref(value), ctypes.sizeof(value))
        try:
            pref = ctypes.c_int(2)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, 33, ctypes.byref(pref), ctypes.sizeof(pref))
        except Exception:
            pass
    except Exception:
        pass


def relaunch_as_admin() -> bool:
    if not sys.platform.startswith("win"):
        return False
    try:
        if getattr(sys, "frozen", False):
            exe = sys.executable
            params = subprocess.list2cmdline(sys.argv[1:] + ["--no-elevate"])
            cwd = os.path.dirname(exe)
        else:
            exe = sys.executable
            script = os.path.abspath(sys.argv[0])
            params = subprocess.list2cmdline([script] + sys.argv[1:] + ["--no-elevate"])
            cwd = os.path.dirname(script)
        ret = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, cwd, 1)
        return ret > 32
    except Exception:
        return False
