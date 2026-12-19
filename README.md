# Power Monitor

**请选择语言并跳转：**

**简体中文** | [English](README.en.md) | [日本語](README.ja.md) | [한국어](README.ko.md) | [Español](README.es.md)

为 **HP OMEN** 笔记本开发的 Windows 实时功耗 / 电池监控工具。

[下载预编译版本（Releases）](https://github.com/sunkaiwei-powershell/PowerMonitor/releases)

## 项目背景

本项目最初为 **HP OMEN 16-am0xxx（i9-14900HX + RTX 5060）** 开发，用来观察适配器输入、电池充放电、CPU/GPU/内存/硬盘/平台功耗。后续做了通用化，其他品牌也可运行，但传感器可用性取决于机型和驱动。

OMEN 是 HP 的商标，本项目与 HP 无隶属关系。

## 功能

- 适配器 → 主板：输入功率/电流估算、整机功耗、占额定功率比例
- 电池：电压、电流、功率、电量、健康度、循环次数、预计续航/充满时间
- CPU：封装功率、温度、频率、电压、负载、等效电流
- GPU：NVIDIA 功率/温度/负载/显存/频率；AMD/Intel 通过 LHM 可用传感器
- 内存/硬盘：使用率、频率、温度、读写速度、可用空间
- 平台其它：内存/硬盘/南桥/屏幕/风扇等残差功耗
- 实时功率/电流图表，60/120/300 秒窗口
- 电池 CSV 诊断日志
- 支持 Dell DDV WMI 电池电流（机型支持时）
- 演示模式：`python main.py --demo`

## 重要说明

1. **适配器输入功率/电流不是硬件传感器读数**，而是由 CPU + GPU + 平台其它 + 电池充电功率估算，再按适配器电压换算；界面标注“估算”。
2. **电池电流**优先使用 EC/ACPI 的 ChargeRate/DischargeRate，或 Dell DDV WMI；没有时按电池剩余容量变化率估算，约 45–60 秒稳定。部分机型（如部分 HP）的 EC 不上报电流，估算值在充满/未充放电时可能显示 0。
3. **电量计会漂移**：百分比跳变（例如 100%→92%）不一定代表实际掉了 8% 电量。请结合电压、电流、功率和系统电池报告判断。
4. **CPU 温度/频率/电压等完整传感器通常需要管理员权限**；受限模式只能读取部分数据。
5. 内存、硬盘、南桥没有公开的瞬时功耗接口；程序显示使用率/温度，并把它们汇总到“平台其它”功耗。
6. 消费级 NVIDIA 驱动不开放 GPU 电压/电流；GPU 功耗来自 NVML。
7. 适配器额定功率/电压可在设置中修改；默认 230W / 19.5V，仅用于估算。

## 环境要求

- Windows 10/11
- Python 3.10+
- .NET Framework 4.8（LibreHardwareMonitorLib 需要）
- 建议以管理员身份运行，以读取完整 CPU 传感器

## 安装与运行

```powershell
pip install -r requirements.txt
python main.py
```

演示模式：

```powershell
python main.py --demo
```

## 下载 / Releases

预编译 EXE 在 [Releases](https://github.com/sunkaiwei-powershell/PowerMonitor/releases) 页面。  
如果暂时没有可用文件，可以按上面的源码方式运行，或自行打包。

## 打包

```powershell
pip install -r requirements-dev.txt
python build.py --no-uac
# 或 python build.py（生成要求管理员权限的 exe）
```

输出在 `dist/PowerMonitor.exe`。

## 跨平台打包

- Windows：`python build.py --no-uac`（或 `python build.py` 请求管理员权限）
- Linux：`bash build_deb.sh`（WSL / Debian / Ubuntu）
- macOS：`bash build_macos.sh`

Linux/macOS 使用 psutil / RAPL / sysfs / NVML 的受限后端，Windows 提供完整传感器支持。详见 [PACKAGING.md](PACKAGING.md)。

## 诊断日志

应用内点“诊断”→“开始记录”，日志写入：

`%USERPROFILE%\Documents\PowerMonitorLogs`

无界面记录器：

```powershell
python live_monitor.py --duration 1800
```

CSV 包含 AC 状态、电池电压/电流/功率、CPU/GPU 功率、整机/适配器估算功率等，便于排查“插着适配器仍掉电”之类的问题。

## 目录结构

```text
main.py                 启动入口
build.py                PyInstaller 打包
live_monitor.py         无界面诊断记录器
power_monitor/
  sensors.py            硬件/电池/功耗采集
  ui.py                 主界面
  widgets.py            自定义控件
  theme.py              主题
  diagnostics.py        CSV 日志
  worker.py             Qt 采集线程
assets/                 图标
lib/                    LibreHardwareMonitorLib / HidSharp
tools/make_icon.py      图标生成（开发辅助）
```

## 第三方组件

- LibreHardwareMonitorLib 0.9.3 — MPL-2.0
- HidSharp 2.1.0 — Apache-2.0
- PySide6 — LGPL-3.0
- pyqtgraph — MIT
- psutil — BSD-3-Clause
- pywin32 — PSF
- nvidia-ml-py — BSD-3-Clause
- pythonnet — MIT

详见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

## 隐私

程序不联网、不上传数据；所有日志和截图都保存在本机。

## 问题反馈

有问题请发邮件到 **2409172545@qq.com**（QQ 邮箱）。
