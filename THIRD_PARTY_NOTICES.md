# Third-Party Notices

This repository bundles the following .NET assemblies in `lib/`:

## LibreHardwareMonitorLib 0.9.3

- License: Mozilla Public License 2.0 (MPL-2.0)
- Project: https://github.com/LibreHardwareMonitor/LibreHardwareMonitor
- License text: https://licenses.nuget.org/MPL-2.0
- Copyright: LibreHardwareMonitor contributors
- The bundled DLL is an unmodified copy from the NuGet package.

## HidSharp 2.1.0

- License: Apache License 2.0
- Project: http://www.zer7.com/software/hidsharp
- License text: http://www.apache.org/licenses/LICENSE-2.0
- Copyright: Copyright 2010-2019 James Bellinger
- The bundled DLL is an unmodified copy from the NuGet package.

## Runtime Python dependencies

These are installed separately via `requirements.txt` and are not vendored in this repository:

- PySide6 — LGPL-3.0 — https://www.qt.io/qt-6/lgpl/
- pyqtgraph — MIT — https://github.com/pyqtgraph/pyqtgraph
- psutil — BSD-3-Clause — https://github.com/giampaolo/psutil
- pywin32 — PSF — https://github.com/mhammond/pywin32
- nvidia-ml-py — BSD-3-Clause — https://pypi.org/project/nvidia-ml-py/
- pythonnet — MIT — https://github.com/pythonnet/pythonnet

If you distribute a packaged `PowerMonitor.exe`, review the license requirements of the bundled runtime dependencies, especially PySide6 (LGPL-3.0).

## Disclaimer

This project is not affiliated with HP, Dell, NVIDIA, Microsoft, or LibreHardwareMonitor. Product names and trademarks belong to their respective owners.
