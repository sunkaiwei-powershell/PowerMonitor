# Power Monitor

**Please select a language and jump:**

[简体中文](README.md) | **English** | [日本語](README.ja.md) | [한국어](README.ko.md) | [Español](README.es.md)

A Windows real-time power / battery monitor built for **HP OMEN** laptops.

[Download prebuilt releases](https://github.com/sunkaiwei-powershell/PowerMonitor/releases)

## Background

This project was originally developed for an **HP OMEN 16-am0xxx (i9-14900HX + RTX 5060)** to observe adapter input, battery charging/discharging, and CPU/GPU/memory/storage/platform power. It has since been generalized; other brands may work, but sensor availability depends on the model and drivers.

OMEN is a trademark of HP. This project is not affiliated with HP.

## Features

- Adapter → motherboard: estimated input power/current, total system power, and percentage of the rated adapter power
- Battery: voltage, current, power, charge level, health, cycle count, remaining/full-charge time
- CPU: package power, temperature, frequency, voltage, load, equivalent current
- GPU: NVIDIA power/temperature/load/VRAM/frequency; AMD/Intel sensors via LHM when available
- Memory/storage: usage, frequency, temperature, read/write speed, free space
- Platform other: residual power for memory/storage/PCH/display/fans, etc.
- Real-time power/current charts with 60/120/300-second windows
- Battery CSV diagnostic logging
- Dell DDV WMI battery current support (on supported models)
- Demo mode: `python main.py --demo`

## Important notes

1. **Adapter input power/current is not a hardware sensor reading.** It is estimated from CPU + GPU + platform other + battery charging power, then converted using the adapter voltage. The UI labels it as an estimate.
2. **Battery current** prefers EC/ACPI ChargeRate/DischargeRate or Dell DDV WMI. If unavailable, it is estimated from the battery remaining-capacity slope and needs about 45–60 seconds to settle. Some models (e.g., some HP laptops) do not report current through the EC; the estimate may show 0 when full or not charging/discharging.
3. **The fuel gauge can drift.** A jump such as 100% → 92% does not necessarily mean 8% of energy was actually lost. Judge together with voltage, current, power, and the system battery report.
4. **Full CPU sensors (temperature/frequency/voltage) usually require administrator privileges.** Limited mode only exposes part of the data.
5. Memory, storage, and PCH have no public instantaneous power interface. The app shows usage/temperature and folds their power into "platform other".
6. Consumer NVIDIA drivers do not expose GPU voltage/current; GPU power comes from NVML.
7. The rated adapter power/voltage can be changed in Settings. Defaults are 230 W / 19.5 V and are used for estimation only.

## Requirements

- Windows 10/11
- Python 3.10+
- .NET Framework 4.8 (required by LibreHardwareMonitorLib)
- Administrator privileges are recommended for full CPU sensors

## Install and run

```powershell
pip install -r requirements.txt
python main.py
```

Demo mode:

```powershell
python main.py --demo
```

## Download / Releases

Prebuilt EXEs are available on the [Releases](https://github.com/sunkaiwei-powershell/PowerMonitor/releases) page.  
If no build is available yet, run from source or build it yourself.

## Build

```powershell
pip install -r requirements-dev.txt
python build.py --no-uac
# or: python build.py (generates an exe that requires administrator privileges)
```

The output is `dist/PowerMonitor.exe`.

## Cross-platform builds

- Windows: `python build.py --no-uac` (or `python build.py` to request administrator privileges)
- Linux: `bash build_deb.sh` (WSL / Debian / Ubuntu)
- macOS: `bash build_macos.sh`

Linux/macOS use the limited psutil / RAPL / sysfs / NVML backend; Windows provides the full sensor backend. See [PACKAGING.md](PACKAGING.md) for details.

## Diagnostic logging

In the app, click "Diagnostics" → "Start logging". Logs are written to:

`%USERPROFILE%\Documents\PowerMonitorLogs`

Headless logger:

```powershell
python live_monitor.py --duration 1800
```

The CSV contains AC state, battery voltage/current/power, CPU/GPU power, total/adapter estimated power, and more. It is useful for investigating issues such as "the battery still drains while the adapter is plugged in".

## Project layout

```text
main.py                 Entry point
build.py                PyInstaller build script
live_monitor.py         Headless diagnostic logger
power_monitor/
  sensors.py            Hardware/battery/power collection
  ui.py                 Main window
  widgets.py            Custom widgets
  theme.py              Theme
  diagnostics.py        CSV logging
  worker.py             Qt collection thread
assets/                 Icons
lib/                    LibreHardwareMonitorLib / HidSharp
tools/make_icon.py      Icon generator (dev helper)
```

## Third-party components

- LibreHardwareMonitorLib 0.9.3 — MPL-2.0
- HidSharp 2.1.0 — Apache-2.0
- PySide6 — LGPL-3.0
- pyqtgraph — MIT
- psutil — BSD-3-Clause
- pywin32 — PSF
- nvidia-ml-py — BSD-3-Clause
- pythonnet — MIT

See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for details.

## Privacy

The app does not connect to the network or upload data. All logs and screenshots stay on the local machine.

## Feedback

For issues or questions, email **2409172545@qq.com** (QQ Mail).
