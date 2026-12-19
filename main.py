# -*- coding: utf-8 -*-
"""Power Monitor 启动入口"""

from __future__ import annotations

import argparse
import ctypes
import os
import sys

from PySide6.QtCore import QCoreApplication, QSettings, QTimer, Qt
from PySide6.QtGui import QFont, QGuiApplication, QIcon
from PySide6.QtWidgets import QApplication

from power_monitor import theme
from power_monitor.sensors import AppConfig
from power_monitor.ui import MainWindow, apply_dark_titlebar


APP_NAME = "Power Monitor"
APP_VERSION = "1.1.0"


def resource_dir() -> str:
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def load_config() -> AppConfig:
    settings = QSettings()
    config = AppConfig()
    try:
        config.adapter_rated_w = float(settings.value("adapter/rated_w", 230.0))
    except (TypeError, ValueError):
        pass
    try:
        config.adapter_voltage = float(settings.value("adapter/voltage", 19.5))
    except (TypeError, ValueError):
        pass
    try:
        config.interval_s = float(settings.value("sampling/interval", 1.0))
    except (TypeError, ValueError):
        pass
    return config


def take_screenshot(win: MainWindow, path: str, app: QApplication):
    try:
        path = os.path.abspath(path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        pix = win.grab()
        if pix.width() > 1700:
            pix = pix.scaledToWidth(
                1700, Qt.TransformationMode.SmoothTransformation)
        pix.save(path)
        print(f"screenshot: {path}")
    finally:
        win.close()
        app.quit()


def parse_args(argv):
    parser = argparse.ArgumentParser(description=APP_NAME)
    parser.add_argument("--demo", action="store_true", help="使用演示数据")
    parser.add_argument("--no-elevate", action="store_true", help="不请求管理员权限")
    parser.add_argument("--screenshot", default="", help="截图保存路径")
    parser.add_argument("--screenshot-delay", type=float, default=6.0,
                        help="截图前等待秒数")
    parser.add_argument("--version", action="store_true", help="显示版本")
    return parser.parse_args(argv)


def main() -> int:
    args = parse_args(sys.argv[1:])
    if args.version:
        print(APP_VERSION)
        return 0

    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    QCoreApplication.setOrganizationName("PowerMonitor")
    QCoreApplication.setApplicationName(APP_NAME)
    QCoreApplication.setApplicationVersion(APP_VERSION)

    if sys.platform.startswith("win"):
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "PowerMonitor.1")
        except Exception:
            pass

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setFont(QFont("Microsoft YaHei UI", 9))
    app.setStyleSheet(theme.APP_QSS)

    base_dir = resource_dir()
    icon_path = os.path.join(base_dir, "assets", "icon.png")
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))

    config = load_config()
    win = MainWindow(base_dir, config, demo=args.demo)
    win.show()
    apply_dark_titlebar(win)

    if args.screenshot:
        delay = max(1.0, float(args.screenshot_delay))
        QTimer.singleShot(
            int(delay * 1000),
            lambda: take_screenshot(win, args.screenshot, app))

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
