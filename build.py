# -*- coding: utf-8 -*-
"""打包为单文件 EXE（需要管理员权限）"""

import argparse
import os
import sys

import PyInstaller.__main__
import pythonnet

BASE = os.path.dirname(os.path.abspath(__file__))
HOOK_DIR = os.path.join(os.path.dirname(pythonnet.__file__), "_pyinstaller")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-uac", action="store_true")
    parser.add_argument("--name", default="PowerMonitor")
    opts = parser.parse_args()

    os.chdir(BASE)
    args = [
        os.path.join(BASE, "power_monitor.py"),
        "--name=" + opts.name,
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--icon=" + os.path.join(BASE, "assets", "icon.ico"),
        "--add-data=" + os.path.join(BASE, "assets") + ";assets",
        "--add-data=" + os.path.join(BASE, "lib", "LibreHardwareMonitorLib.dll") + ";lib",
        "--add-data=" + os.path.join(BASE, "lib", "HidSharp.dll") + ";lib",
        "--additional-hooks-dir=" + HOOK_DIR,
        "--collect-all=pythonnet",
        "--hidden-import=clr",
        "--hidden-import=clr_loader",
        "--hidden-import=pythoncom",
        "--hidden-import=pywintypes",
        "--hidden-import=win32com",
        "--hidden-import=win32com.client",
        "--hidden-import=win32pdh",
        "--hidden-import=win32timezone",
        "--hidden-import=pynvml",
        "--exclude-module=PyQt5",
        "--exclude-module=PyQt6",
        "--exclude-module=PySide2",
        "--exclude-module=matplotlib",
        "--exclude-module=IPython",
        "--exclude-module=pytest",
        "--exclude-module=scipy",
        "--exclude-module=tkinter",
        "--exclude-module=pygame",
        "--distpath=" + os.path.join(BASE, "dist"),
        "--workpath=" + os.path.join(BASE, "build"),
        "--specpath=" + os.path.join(BASE, "build"),
    ]
    if not opts.no_uac:
        args.append("--uac-admin")
    PyInstaller.__main__.run(args)


if __name__ == "__main__":
    main()
