# -*- coding: utf-8 -*-
"""配色与全局样式"""

# 基础色
BG = "#080a0f"
BG_SOFT = "#0d1118"
CARD = "#141923"
CARD_HOVER = "#171d28"
BORDER = "rgba(255,255,255,0.065)"
TEXT = "#eef2f8"
TEXT_2 = "#aab4c6"
MUTED = "#6d7688"

# 强调色
TEAL = "#4fd1c5"
BLUE = "#5b8cff"
ORANGE = "#ff9f43"
PURPLE = "#b57bff"
GREEN = "#7bd88f"
RED = "#ff6b6b"
YELLOW = "#f7c948"

APP_QSS = """
* { outline: none; }
QWidget {
    color: #e9eef7;
    font-family: "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI";
    font-size: 12px;
}
QMainWindow, QDialog { background-color: #080a0f; }
QFrame[card="true"] {
    background-color: rgba(20, 25, 35, 0.94);
    border: 1px solid rgba(255,255,255,0.065);
    border-radius: 18px;
}
QFrame[card="true"]:hover {
    border: 1px solid rgba(255,255,255,0.12);
}
QLabel { background: transparent; }
QLabel#appTitle { font-size: 17px; font-weight: 700; color: #f4f7fc; }
QLabel#appSubtitle { font-size: 11px; color: #737d90; }
QLabel#cardTitle { font-size: 12px; font-weight: 600; color: #9aa4b8; }
QLabel#bigValue {
    font-family: "Bahnschrift", "Segoe UI Variable Display", "Microsoft YaHei UI";
    font-size: 31px;
    font-weight: 600;
    color: #f6f9ff;
}
QLabel#unit { font-size: 13px; color: #8b95a8; padding-bottom: 4px; }
QLabel#subText { font-size: 11px; color: #7d879b; }
QLabel#statLabel { font-size: 10px; color: #687287; }
QLabel#statValue { font-size: 12px; font-weight: 600; color: #c8d1e0; }
QLabel#footnote { font-size: 10px; color: #646e82; }
QLabel#muted { font-size: 10px; color: #5f687a; }
QLabel#footer { font-size: 10px; color: #5c6577; }
QPushButton {
    background-color: rgba(255,255,255,0.045);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 9px;
    color: #aab4c6;
    padding: 6px 12px;
    font-size: 11px;
}
QPushButton:hover { background-color: rgba(255,255,255,0.08); color: #eef2f8; }
QPushButton:pressed { background-color: rgba(255,255,255,0.03); }
QPushButton#primary {
    background-color: #2aa79c;
    border: 1px solid #3fc4b7;
    color: #04110f;
    font-weight: 700;
}
QPushButton#primary:hover { background-color: #3fc4b7; }
QPushButton:disabled {
    color: #525c6e;
    background-color: rgba(255,255,255,0.02);
    border: 1px solid rgba(255,255,255,0.04);
}
QPushButton#primary:disabled {
    background-color: rgba(42,167,156,0.16);
    border: 1px solid rgba(63,196,183,0.18);
    color: #5c7a76;
}
QPushButton#ghost { background: transparent; border: 1px solid rgba(255,255,255,0.07); }
QPushButton#ghost:hover { background: rgba(255,255,255,0.05); }
QPushButton#modeOn {
    background-color: rgba(79,209,197,0.14);
    border: 1px solid rgba(79,209,197,0.42);
    color: #7ee8de;
    font-weight: 600;
    padding: 4px 10px;
}
QPushButton#modeOff {
    background: transparent;
    border: 1px solid transparent;
    color: #6d7688;
    padding: 4px 10px;
}
QPushButton#modeOff:hover { color: #c8d1e0; background: rgba(255,255,255,0.04); }
QScrollArea { background: transparent; border: none; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 2px; }
QScrollBar::handle:vertical {
    background: rgba(255,255,255,0.12);
    border-radius: 4px;
    min-height: 30px;
}
QScrollBar::handle:vertical:hover { background: rgba(255,255,255,0.2); }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }
QSpinBox, QDoubleSpinBox, QComboBox {
    background-color: rgba(255,255,255,0.045);
    border: 1px solid rgba(255,255,255,0.09);
    border-radius: 8px;
    padding: 6px 10px;
    color: #e9eef7;
    min-height: 20px;
}
QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {
    border: 1px solid rgba(79,209,197,0.55);
}
QComboBox::drop-down { border: none; width: 24px; }
QComboBox QAbstractItemView {
    background-color: #141a24;
    border: 1px solid rgba(255,255,255,0.1);
    selection-background-color: rgba(79,209,197,0.18);
    color: #e9eef7;
}
QToolTip {
    background-color: #141a24;
    color: #c8d1e0;
    border: 1px solid rgba(255,255,255,0.12);
    padding: 6px 8px;
    border-radius: 6px;
}
QTextBrowser {
    background-color: rgba(255,255,255,0.025);
    border: 1px solid rgba(255,255,255,0.06);
    border-radius: 12px;
    color: #b9c3d4;
    padding: 10px;
}
"""
