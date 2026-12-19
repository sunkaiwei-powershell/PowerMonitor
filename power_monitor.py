# -*- coding: utf-8 -*-
"""Universal entry point for Power Monitor (Windows / Linux / macOS).

This file is intentionally thin so it can be frozen directly:

    pyinstaller --onefile --windowed power_monitor.py

On Windows the full sensor backend is used. On Linux/macOS the app starts with
the limited psutil / RAPL / sysfs backend.
"""

from main import main


if __name__ == "__main__":
    raise SystemExit(main())
