# Packaging / 多平台打包

`power_monitor.py` is the universal entry point. It can be frozen directly with PyInstaller on Windows, Linux, or macOS.

## Windows exe

Requirements: Windows 10/11, Python 3.10+, .NET Framework 4.8.

```powershell
pip install -r requirements.txt
pip install -r requirements-dev.txt
python build.py --no-uac
```

Output: `dist/PowerMonitor.exe`.

Use `python build.py` (without `--no-uac`) if you want the exe to request administrator privileges on launch. Full CPU sensors require administrator privileges; without the manifest, use the in-app "以管理员身份重启" button.

## Linux .deb (Debian / Ubuntu / WSL)

Install build prerequisites once:

```bash
sudo apt-get update
sudo apt-get install -y \
  python3-venv python3-pip dpkg-dev \
  libgl1 libegl1 libxkbcommon-x11-0 libdbus-1-3 \
  libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 \
  libxcb-render-util0 libxcb-shape0 libxcb-xinerama0 libxcb-xkb1 \
  libxkbcommon0 libfontconfig1
```

Build:

```bash
bash build_deb.sh
```

Output: `dist/power-monitor_<version>_<arch>.deb` (for example `power-monitor_1.1.0_amd64.deb`).

Install and run:

```bash
sudo apt install ./dist/power-monitor_1.1.0_amd64.deb
power-monitor
```

Notes:

- The script uses `python3` by default. If the default Python has no PySide6 wheel, install Python 3.12/3.13 and run `PYTHON_BIN=python3.12 bash build_deb.sh`.
- In WSL, building from `/mnt/c` works but is slower. Copy the repository to `/tmp` or `~` for a faster build.
- The package is built for the current `dpkg` architecture. Build on arm64 for an arm64 `.deb`.
- Linux support is a limited backend: psutil, RAPL, sysfs battery/AC, and NVML when an NVIDIA GPU is present.

## macOS .app / .dmg

Run on macOS only:

```bash
bash build_macos.sh
```

Output:

- `dist/PowerMonitor_<version>_macOS.dmg` (or `.zip` if `hdiutil` is unavailable)
- `build/macos/dist/PowerMonitor.app`

Notes:

- macOS support is a limited backend: psutil for CPU/memory/disk/battery and NVML when an NVIDIA eGPU is available. CPU package power and full sensor data are Windows-only.
- The script builds for the host architecture (Intel or Apple Silicon).
- If `python3` has no PySide6 wheel, set `PYTHON_BIN` to a supported Python (for example `PYTHON_BIN=python3.12 bash build_macos.sh`).

## Limitations

- The complete sensor backend (LibreHardwareMonitor, ACPI/WMI, Dell DDV) is Windows-only.
- Adapter input power/current is always an estimate.
- Battery percentage can drift on some models; use voltage/current and the system battery report together.
- Linux/macOS packages are intended for monitoring and diagnostics; they do not load the Windows sensor driver.
