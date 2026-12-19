# -*- coding: utf-8 -*-
"""传感器采集层：LibreHardwareMonitor + NVML + Windows WMI + psutil"""

from __future__ import annotations

import ctypes
import glob
import math
import os
import platform
import re
import sys
import threading
import time
import traceback
import warnings
from collections import deque
from dataclasses import dataclass, field
from typing import Optional

import psutil

warnings.filterwarnings("ignore", category=FutureWarning)

IS_WINDOWS = sys.platform.startswith("win")


# ----------------------------------------------------------------------------
# 数据结构
# ----------------------------------------------------------------------------

@dataclass
class HardwareInfo:
    cpu_name: str = "CPU"
    gpu_name: str = "GPU"
    ram_total_gb: float = 0.0
    ram_modules: int = 0
    ram_speed_mts: int = 0
    ram_desc: str = ""
    board_name: str = ""
    disk_name: str = ""


@dataclass
class CpuStats:
    name: str = "CPU"
    power_w: Optional[float] = None
    cores_power_w: Optional[float] = None
    temp_c: Optional[float] = None
    load_pct: Optional[float] = None
    clock_mhz: Optional[float] = None
    voltage_v: Optional[float] = None
    current_a: Optional[float] = None
    source: str = "—"


@dataclass
class GpuStats:
    name: str = "GPU"
    power_w: Optional[float] = None
    temp_c: Optional[float] = None
    hotspot_c: Optional[float] = None
    load_pct: Optional[float] = None
    mem_used_mb: Optional[float] = None
    mem_total_mb: Optional[float] = None
    clock_mhz: Optional[float] = None
    power_limit_w: Optional[float] = None
    igpu_load_pct: Optional[float] = None
    source: str = "—"


@dataclass
class MemoryStats:
    load_pct: Optional[float] = None
    used_gb: Optional[float] = None
    total_gb: Optional[float] = None
    available_gb: Optional[float] = None
    speed_mts: int = 0
    modules: int = 0
    desc: str = ""


@dataclass
class DiskStats:
    name: str = ""
    model: str = ""
    temp_c: Optional[float] = None
    used_pct: Optional[float] = None
    read_mbps: Optional[float] = None
    write_mbps: Optional[float] = None
    free_gb: Optional[float] = None
    total_gb: Optional[float] = None


@dataclass
class BoardStats:
    name: str = ""
    pch_temp_c: Optional[float] = None
    fan_rpm: Optional[float] = None
    platform_other_w: float = 0.0


@dataclass
class BatteryStats:
    present: bool = False
    voltage_v: Optional[float] = None
    current_a: Optional[float] = None
    power_w: Optional[float] = None
    charge_pct: Optional[float] = None
    status: str = "—"
    ac_online: bool = False
    charging: bool = False
    discharging: bool = False
    full_wh: Optional[float] = None
    design_wh: Optional[float] = None
    remaining_wh: Optional[float] = None
    health_pct: Optional[float] = None
    cycles: Optional[int] = None
    temp_c: Optional[float] = None
    remaining_min: Optional[float] = None
    source: str = "—"
    estimated: bool = False


@dataclass
class AdapterStats:
    voltage_v: float = 19.5
    current_a: Optional[float] = None
    power_w: Optional[float] = None
    rated_w: float = 230.0
    utilization_pct: Optional[float] = None
    source: str = "估算"


@dataclass
class Snapshot:
    ts: float = 0.0
    cpu: CpuStats = field(default_factory=CpuStats)
    gpu: GpuStats = field(default_factory=GpuStats)
    memory: MemoryStats = field(default_factory=MemoryStats)
    disk: DiskStats = field(default_factory=DiskStats)
    board: BoardStats = field(default_factory=BoardStats)
    battery: BatteryStats = field(default_factory=BatteryStats)
    adapter: AdapterStats = field(default_factory=AdapterStats)
    total_power_w: float = 0.0
    charge_power_w: float = 0.0
    platform_other_w: float = 0.0
    shares: dict = field(default_factory=dict)
    hardware: HardwareInfo = field(default_factory=HardwareInfo)
    ac_online: bool = False
    admin: bool = False
    demo: bool = False
    errors: list = field(default_factory=list)


@dataclass
class AppConfig:
    adapter_voltage: float = 19.5
    adapter_rated_w: float = 230.0
    interval_s: float = 1.0


@dataclass
class LhmData:
    cpu: CpuStats = field(default_factory=CpuStats)
    gpu: GpuStats = field(default_factory=GpuStats)
    igpu_load_pct: Optional[float] = None
    memory: MemoryStats = field(default_factory=MemoryStats)
    disk: DiskStats = field(default_factory=DiskStats)
    board: BoardStats = field(default_factory=BoardStats)
    battery_raw: dict = field(default_factory=dict)


# ----------------------------------------------------------------------------
# 工具函数
# ----------------------------------------------------------------------------

def _num(value) -> Optional[float]:
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(f):
        return None
    return f


def _u32(value) -> int:
    try:
        n = int(value)
    except (TypeError, ValueError):
        return 0
    if n < 0 or n >= 0xFFFFFFFF:
        return 0
    return n


def _clean_cpu_name(name: str) -> str:
    if not name:
        return "CPU"
    n = name.replace("(R)", "").replace("(TM)", "").replace("  ", " ").strip()
    m = re.search(r"(i[3579]-\d{4,5}[A-Z]*)", n)
    if m:
        return m.group(1)
    m = re.search(r"(Ultra\s+[3579]\s+\d{3}\w*)", n)
    if m:
        return "Core " + m.group(1)
    m = re.search(r"(Ryzen\s+[3579]\s+\d{4}\w*)", n)
    if m:
        return m.group(1)
    m = re.search(r"(Ryzen\s+[3579]\s+\d{3}\w*)", n)
    if m:
        return m.group(1)
    n = (n.replace("Intel Core ", "").replace("Intel ", "")
         .replace("AMD ", "").replace("w/ Radeon", "").strip())
    return n or "CPU"


def _clean_gpu_name(name: str) -> str:
    if not name:
        return "GPU"
    n = (name.replace("NVIDIA GeForce ", "").replace("AMD Radeon ", "")
         .replace("(TM)", "").replace("(R)", ""))
    n = re.sub(r"\s+GPU$", "", n)
    return n.strip() or "GPU"


def is_admin() -> bool:
    if IS_WINDOWS:
        try:
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except Exception:
            return False
    try:
        return os.geteuid() == 0
    except Exception:
        return False


def _sysfs_text(path: str, name: str) -> str:
    try:
        with open(os.path.join(path, name), encoding="utf-8", errors="ignore") as f:
            return f.read().strip()
    except Exception:
        return ""


# ----------------------------------------------------------------------------
# LibreHardwareMonitor
# ----------------------------------------------------------------------------

class LhmReader:
    def __init__(self, base_dir: str):
        self.base_dir = base_dir
        self.computer = None
        self.error = ""
        self._load()

    def _load(self):
        if not IS_WINDOWS:
            raise RuntimeError("LibreHardwareMonitor is only available on Windows")
        dll = os.path.join(self.base_dir, "lib", "LibreHardwareMonitorLib.dll")
        if not os.path.exists(dll):
            raise FileNotFoundError(f"找不到传感器组件：{dll}")
        dll_dir = os.path.dirname(dll)
        if dll_dir not in sys.path:
            sys.path.insert(0, dll_dir)
        import clr  # type: ignore
        clr.AddReference(dll)
        from LibreHardwareMonitor.Hardware import Computer  # type: ignore

        c = Computer()
        c.IsCpuEnabled = True
        c.IsGpuEnabled = True
        c.IsMemoryEnabled = True
        c.IsMotherboardEnabled = True
        c.IsStorageEnabled = True
        c.IsBatteryEnabled = True
        c.IsControllerEnabled = True
        c.IsNetworkEnabled = False
        c.Open()
        self.computer = c

    @staticmethod
    def _type_name(hw) -> str:
        try:
            return hw.HardwareType.ToString()
        except Exception:
            return str(hw.HardwareType)

    @staticmethod
    def _flatten(hw):
        yield hw
        try:
            subs = list(hw.SubHardware)
        except Exception:
            subs = []
        for sub in subs:
            yield from LhmReader._flatten(sub)

    @staticmethod
    def _sensor(hw, stype: str, name: Optional[str] = None,
                contains: Optional[str] = None) -> Optional[float]:
        for s in hw.Sensors:
            try:
                if s.SensorType.ToString() != stype:
                    continue
            except Exception:
                continue
            if name is not None and s.Name != name:
                continue
            if contains is not None and contains not in s.Name:
                continue
            v = _num(s.Value)
            if v is not None:
                return v
        return None

    @staticmethod
    def _sensor_any(hw, stype: str, names) -> Optional[float]:
        for name in names:
            v = LhmReader._sensor(hw, stype, name=name)
            if v is not None:
                return v
        return None

    def _update_all(self):
        def walk(hw):
            try:
                hw.Update()
            except Exception:
                pass
            try:
                subs = list(hw.SubHardware)
            except Exception:
                subs = []
            for sub in subs:
                walk(sub)
        for hw in self.computer.Hardware:
            walk(hw)

    def read(self) -> LhmData:
        data = LhmData()
        if self.computer is None:
            return data
        self._update_all()
        for root in self.computer.Hardware:
            for hw in self._flatten(root):
                t = self._type_name(hw)
                try:
                    if t == "Cpu":
                        self._read_cpu(hw, data.cpu)
                    elif t == "GpuNvidia":
                        self._read_nvidia(hw, data.gpu)
                    elif t == "GpuAmd":
                        self._read_amd(hw, data.gpu)
                    elif t == "GpuIntel":
                        v = self._sensor(hw, "Load", "D3D 3D")
                        if v is not None:
                            data.igpu_load_pct = v
                    elif t == "Memory":
                        self._read_memory(hw, data.memory)
                    elif t == "Storage":
                        self._read_storage(hw, data.disk)
                    elif t == "Motherboard":
                        self._read_board(hw, data.board)
                    elif t == "Battery":
                        self._read_battery(hw, data.battery_raw)
                except Exception:
                    continue
        return data

    def _read_cpu(self, hw, cpu: CpuStats):
        cpu.name = hw.Name or "CPU"
        cpu.power_w = self._sensor_any(
            hw, "Power", ["CPU Package", "Package", "CPU Power", "CPU Cores"])
        cpu.cores_power_w = self._sensor_any(
            hw, "Power", ["CPU Cores", "Core Power", "Cores"])
        cpu.temp_c = self._sensor_any(
            hw, "Temperature",
            ["CPU Package", "Core (Tctl/Tdie)", "Core Max", "Core Average",
             "CPU Core", "Tdie", "Tctl"])
        cpu.load_pct = self._sensor(hw, "Load", "CPU Total")
        cpu.voltage_v = self._sensor_any(
            hw, "Voltage",
            ["CPU Core", "CPU Core Voltage", "Core Voltage", "CPU VDDCR_VDD"])
        clocks = []
        for s in hw.Sensors:
            try:
                if s.SensorType.ToString() != "Clock":
                    continue
                name = s.Name or ""
                if not (name.startswith("CPU Core #") or name.startswith("Core #")
                        or name.startswith("Cores")):
                    continue
                v = _num(s.Value)
                if v and v > 100:
                    clocks.append(v)
            except Exception:
                continue
        cpu.clock_mhz = sum(clocks) / len(clocks) if clocks else None
        if cpu.power_w is not None and cpu.voltage_v and cpu.voltage_v > 0.1:
            cpu.current_a = cpu.power_w / cpu.voltage_v
        if cpu.power_w is not None:
            cpu.source = "LHM 实测"
        elif cpu.load_pct is not None:
            cpu.source = "部分可用"

    def _read_nvidia(self, hw, gpu: GpuStats):
        gpu.name = hw.Name or "GPU"
        gpu.power_w = self._sensor(hw, "Power", "GPU Package")
        gpu.temp_c = self._sensor(hw, "Temperature", "GPU Core")
        gpu.hotspot_c = self._sensor(hw, "Temperature", "GPU Hot Spot")
        gpu.load_pct = self._sensor(hw, "Load", "GPU Core")
        gpu.mem_used_mb = self._sensor(hw, "SmallData", "GPU Memory Used")
        gpu.mem_total_mb = self._sensor(hw, "SmallData", "GPU Memory Total")
        gpu.clock_mhz = self._sensor(hw, "Clock", "GPU Core")
        if gpu.power_w is not None:
            gpu.source = "LHM 实测"

    def _read_amd(self, hw, gpu: GpuStats):
        gpu.name = hw.Name or "GPU"
        gpu.power_w = self._sensor_any(
            hw, "Power", ["GPU Package", "GPU Power", "GPU Core Power",
                          "GPU Total Power"])
        gpu.temp_c = self._sensor_any(
            hw, "Temperature", ["GPU Core", "GPU Temperature"])
        gpu.hotspot_c = self._sensor_any(
            hw, "Temperature", ["GPU Hot Spot", "GPU VR SoC", "GPU VR Mem"])
        gpu.load_pct = self._sensor(hw, "Load", "GPU Core")
        gpu.mem_used_mb = self._sensor_any(
            hw, "SmallData", ["GPU Memory Used", "D3D Dedicated Memory Used"])
        gpu.mem_total_mb = self._sensor(hw, "SmallData", "GPU Memory Total")
        gpu.clock_mhz = self._sensor(hw, "Clock", "GPU Core")
        if gpu.power_w is not None:
            gpu.source = "LHM 实测"

    def _read_memory(self, hw, mem: MemoryStats):
        mem.load_pct = self._sensor(hw, "Load", "Memory")
        mem.used_gb = self._sensor(hw, "Data", "Memory Used")
        mem.available_gb = self._sensor(hw, "Data", "Memory Available")
        if mem.used_gb is not None and mem.available_gb is not None:
            mem.total_gb = mem.used_gb + mem.available_gb

    def _read_storage(self, hw, disk: DiskStats):
        name = hw.Name or ""
        # 优先系统内置盘，避免外接 USB 硬盘覆盖温度/型号
        if "USB" in name.upper():
            return
        if not disk.name:
            disk.name = name or "NVMe SSD"
        temp = self._sensor(hw, "Temperature", "Temperature")
        if temp is None:
            temp = self._sensor(hw, "Temperature", "Temperature 1")
        if temp is not None:
            disk.temp_c = temp
        used = self._sensor(hw, "Load", "Used Space")
        if used is not None:
            disk.used_pct = used

    def _read_board(self, hw, board: BoardStats):
        if not board.name:
            board.name = hw.Name or ""
        for s in hw.Sensors:
            try:
                if s.SensorType.ToString() == "Temperature":
                    v = _num(s.Value)
                    if v is not None and board.pch_temp_c is None:
                        board.pch_temp_c = v
                elif s.SensorType.ToString() == "Fan":
                    v = _num(s.Value)
                    if v is not None and board.fan_rpm is None:
                        board.fan_rpm = v
            except Exception:
                continue

    def _read_battery(self, hw, raw: dict):
        voltage = self._sensor(hw, "Voltage", "Voltage")
        current = self._sensor(hw, "Current", "Charge/Discharge Current")
        power = self._sensor(hw, "Power", "Charge/Discharge Rate")
        level = self._sensor(hw, "Level", "Charge Level")
        full = self._sensor(hw, "Energy", "Full Charged Capacity")
        design = self._sensor(hw, "Energy", "Designed Capacity")
        remaining = self._sensor(hw, "Energy", "Remaining Capacity")
        raw.update({
            "Voltage": (voltage or 0) * 1000,
            "Current": current,
            "Power": power,
            "Level": level,
            "FullChargedCapacity": (full or 0) * 1000,
            "DesignedCapacity": (design or 0) * 1000,
            "RemainingCapacity": (remaining or 0) * 1000,
            "PowerOnline": None,
            "Charging": None,
            "Discharging": None,
        })

    def hardware_info(self) -> HardwareInfo:
        info = HardwareInfo()
        if self.computer is None:
            return info
        for root in self.computer.Hardware:
            for hw in self._flatten(root):
                t = self._type_name(hw)
                if t == "Cpu" and info.cpu_name == "CPU":
                    info.cpu_name = _clean_cpu_name(hw.Name)
                elif t in ("GpuNvidia", "GpuAmd") and info.gpu_name == "GPU":
                    info.gpu_name = _clean_gpu_name(hw.Name)
                elif t == "Motherboard" and not info.board_name:
                    info.board_name = hw.Name or ""
                elif t == "Storage" and not info.disk_name:
                    if "USB" not in (hw.Name or "").upper():
                        info.disk_name = hw.Name or ""
        return info

    def close(self):
        try:
            if self.computer is not None:
                self.computer.Close()
        except Exception:
            pass
        self.computer = None


# ----------------------------------------------------------------------------
# NVML (NVIDIA GPU)
# ----------------------------------------------------------------------------

class NvmlReader:
    def __init__(self):
        self.ok = False
        self.name = ""
        self.error = ""
        self._nvml = None
        self._handle = None
        try:
            import pynvml  # type: ignore
            pynvml.nvmlInit()
            self._nvml = pynvml
            self._handle = pynvml.nvmlDeviceGetHandleByIndex(0)
            name = pynvml.nvmlDeviceGetName(self._handle)
            if isinstance(name, bytes):
                name = name.decode("utf-8", "ignore")
            self.name = _clean_gpu_name(str(name))
            self.ok = True
        except Exception as e:
            self.error = str(e)

    def read(self) -> Optional[GpuStats]:
        if not self.ok:
            return None
        n = self._nvml
        h = self._handle
        g = GpuStats(name=self.name, source="NVML 实测")
        try:
            g.power_w = n.nvmlDeviceGetPowerUsage(h) / 1000.0
        except Exception:
            pass
        try:
            g.temp_c = float(n.nvmlDeviceGetTemperature(h, n.NVML_TEMPERATURE_GPU))
        except Exception:
            pass
        try:
            g.load_pct = float(n.nvmlDeviceGetUtilizationRates(h).gpu)
        except Exception:
            pass
        try:
            mem = n.nvmlDeviceGetMemoryInfo(h)
            g.mem_used_mb = mem.used / 1024 / 1024
            g.mem_total_mb = mem.total / 1024 / 1024
        except Exception:
            pass
        try:
            g.clock_mhz = float(n.nvmlDeviceGetClockInfo(h, n.NVML_CLOCK_GRAPHICS))
        except Exception:
            pass
        try:
            g.power_limit_w = n.nvmlDeviceGetPowerManagementLimit(h) / 1000.0
        except Exception:
            pass
        return g

    def close(self):
        try:
            if self.ok:
                self._nvml.nvmlShutdown()
        except Exception:
            pass
        self.ok = False


# ----------------------------------------------------------------------------
# Intel RAPL（CPU 功耗备用来源，不需要管理员）
# ----------------------------------------------------------------------------

class RaplReader:
    def __init__(self):
        self.ok = False
        self.error = ""
        self._pdh = None
        self._query = None
        self._counter = None
        try:
            import win32pdh  # type: ignore
            self._pdh = win32pdh
            self._query = win32pdh.OpenQuery()
            self._counter = win32pdh.AddCounter(
                self._query, r"\Energy Meter(rapl_package0_pkg)\Power")
            win32pdh.CollectQueryData(self._query)
            self.ok = True
        except Exception as e:
            self.error = str(e)

    def read(self) -> Optional[float]:
        if not self.ok:
            return None
        try:
            self._pdh.CollectQueryData(self._query)
            _, value = self._pdh.GetFormattedCounterValue(
                self._counter, self._pdh.PDH_FMT_DOUBLE)
            value = float(value) / 1000.0
            if 0.05 <= value <= 600:
                return value
        except Exception:
            pass
        return None

    def close(self):
        try:
            if self._query is not None:
                self._pdh.CloseQuery(self._query)
        except Exception:
            pass


class LinuxRaplReader:
    """Linux RAPL energy counter reader (best effort, usually no root needed)."""

    def __init__(self):
        self.ok = False
        self.error = ""
        self.path = ""
        self._last_uj = None
        self._last_t = None
        try:
            candidates = sorted(glob.glob("/sys/class/powercap/*/energy_uj"))
            preferred = []
            for path in candidates:
                name = _sysfs_text(os.path.dirname(path), "name")
                if "package" in name or "rapl" in name:
                    preferred.append(path)
            self.path = (preferred or candidates)[0] if (preferred or candidates) else ""
            if self.path:
                self._last_uj = self._read_uj()
                self._last_t = time.monotonic()
                self.ok = self._last_uj is not None
                if not self.ok:
                    self.error = "energy_uj is not readable"
            else:
                self.error = "no RAPL counter found"
        except Exception as e:
            self.error = str(e)

    def _read_uj(self):
        try:
            with open(self.path, encoding="ascii", errors="ignore") as f:
                return int(f.read().strip())
        except Exception:
            return None

    def read(self):
        if not self.ok:
            return None
        now = time.monotonic()
        uj = self._read_uj()
        if uj is None or self._last_uj is None:
            self._last_uj = uj
            self._last_t = now
            return None
        dt = now - (self._last_t or now)
        delta = uj - self._last_uj
        self._last_uj = uj
        self._last_t = now
        if dt <= 0 or delta < 0:
            return None
        power = (delta / 1_000_000.0) / dt
        if 0.1 <= power <= 600.0:
            return power
        return None

    def close(self):
        pass


# ----------------------------------------------------------------------------
# Dell DDV WMI：部分 2020 年后戴尔笔记本可直接读电池电流
# ----------------------------------------------------------------------------

class DellDdvReader:
    """Dell DDV WMI 电池接口（root\\wmi:DDVWmiMethodFunction）。

    该接口由 Dell Data Vault 使用，部分戴尔机型支持；不支持时静默回退。
    BatteryCurrent 返回 mA，负值表示放电。
    """

    def __init__(self, service):
        self.service = service
        self.ok = False
        self.error = ""
        self.instance = None
        self._last_cycles = (0.0, None)
        try:
            items = list(service.ExecQuery("SELECT * FROM DDVWmiMethodFunction"))
            for item in items:
                try:
                    active = item.Active
                except Exception:
                    active = True
                if active:
                    self.instance = item
                    self.ok = True
                    break
            if self.instance is None and items:
                self.instance = items[0]
                self.ok = True
        except Exception as e:
            self.error = str(e)

    @staticmethod
    def _scalar(value):
        if isinstance(value, (tuple, list)):
            return value[0] if value else None
        return value

    def _call(self, method_name: str, arg: int = 1):
        if not self.ok or self.instance is None:
            return None
        try:
            method = self.instance.Methods_(method_name)
            in_params = method.InParameters.SpawnInstance_()
            try:
                in_params.Properties_.Item("arg2").Value = int(arg)
            except Exception:
                in_params.arg2 = int(arg)
            out = self.service.ExecMethod_(
                self.instance.Path_.Path, method_name, in_params)
            if out is None:
                return None
            try:
                return self._scalar(out.Properties_.Item("argr").Value)
            except Exception:
                try:
                    return self._scalar(out.argr)
                except Exception:
                    pass
                for prop in out.Properties_:
                    if str(prop.Name).lower() == "argr":
                        return self._scalar(prop.Value)
        except Exception:
            return None
        return None

    @staticmethod
    def _s16(value):
        try:
            n = int(value) & 0xFFFF
        except (TypeError, ValueError):
            return None
        if n >= 0x8000:
            n -= 0x10000
        return n

    def read(self) -> dict:
        if not self.ok:
            return {}
        out = {}
        current_ma = self._s16(self._call("BatteryCurrent"))
        if current_ma is not None:
            out["DDV_Current_mA"] = current_ma

        voltage_mv = self._call("BatteryVoltage")
        try:
            voltage_mv = int(voltage_mv)
            if 1000 <= voltage_mv <= 30000:
                out["DDV_Voltage_mV"] = voltage_mv
        except (TypeError, ValueError):
            pass

        soc = self._call("BatteryRelativeStateOfCharge")
        try:
            soc = int(soc)
            if 0 <= soc <= 100:
                out["DDV_SoC"] = soc
        except (TypeError, ValueError):
            pass

        temp = self._call("BatteryTemperature")
        try:
            temp = int(temp)
            if 2000 <= temp <= 4000:
                out["DDV_Temp_tenthsK"] = temp
        except (TypeError, ValueError):
            pass

        now = time.monotonic()
        if now - self._last_cycles[0] > 60:
            cycles = self._call("BatteryCycleCount")
            try:
                self._last_cycles = (now, int(cycles))
            except (TypeError, ValueError):
                pass
        if self._last_cycles[1] is not None:
            out["DDV_Cycles"] = self._last_cycles[1]
        return out


# ----------------------------------------------------------------------------
# WMI：电池 + 静态硬件信息
# ----------------------------------------------------------------------------

class WmiSession:
    def __init__(self):
        self.ok = False
        self.error = ""
        self._pythoncom = None
        self._wmi = None
        self._cimv2 = None
        self._static_info: Optional[dict] = None
        self._battery_static: Optional[dict] = None
        self._slow_battery: dict = {}
        self._last_slow = 0.0
        self.ddv = None
        if not IS_WINDOWS:
            self.error = "WMI is only available on Windows"
            return
        try:
            import pythoncom  # type: ignore
            import win32com.client  # type: ignore
            pythoncom.CoInitialize()
            self._pythoncom = pythoncom
            locator = win32com.client.Dispatch("WbemScripting.SWbemLocator")
            self._wmi = locator.ConnectServer(".", r"root\wmi")
            self._cimv2 = locator.ConnectServer(".", r"root\cimv2")
            self.ok = True
            try:
                self.ddv = DellDdvReader(self._wmi)
            except Exception:
                self.ddv = None
        except Exception as e:
            self.error = str(e)

    def _first(self, service, query: str) -> dict:
        try:
            for item in service.ExecQuery(query):
                return {p.Name: p.Value for p in item.Properties_}
        except Exception:
            pass
        return {}

    def _all(self, service, query: str) -> list:
        out = []
        try:
            for item in service.ExecQuery(query):
                out.append({p.Name: p.Value for p in item.Properties_})
        except Exception:
            pass
        return out

    def static_info(self) -> dict:
        if self._static_info is not None:
            return self._static_info
        info = {
            "cpu_name": "",
            "ram_total_gb": 0.0,
            "ram_modules": 0,
            "ram_speed_mts": 0,
            "ram_desc": "",
            "board_name": "",
            "disk_model": "",
        }
        if not self.ok:
            self._static_info = info
            return info
        cpu = self._first(self._cimv2, "SELECT * FROM Win32_Processor")
        info["cpu_name"] = _clean_cpu_name(str(cpu.get("Name") or ""))

        modules = self._all(
            self._cimv2,
            "SELECT Capacity, Speed, ConfiguredClockSpeed, Manufacturer, PartNumber "
            "FROM Win32_PhysicalMemory")
        capacities = []
        speeds = []
        for m in modules:
            cap = _num(m.get("Capacity"))
            if cap:
                capacities.append(cap)
            spd = _num(m.get("ConfiguredClockSpeed")) or _num(m.get("Speed"))
            if spd:
                speeds.append(int(spd))
        if capacities:
            info["ram_modules"] = len(capacities)
            info["ram_total_gb"] = sum(capacities) / (1024 ** 3)
            if speeds:
                info["ram_speed_mts"] = max(speeds)
            per = capacities[0] / (1024 ** 3)
            spd = info["ram_speed_mts"]
            mem_type = "DDR5" if spd >= 4800 else ("DDR4" if spd >= 2133 else "内存")
            info["ram_desc"] = (
                f"{len(capacities)}×{per:.0f} GB {mem_type} · "
                f"{spd or '—'} MT/s")

        board = self._first(self._cimv2, "SELECT * FROM Win32_BaseBoard")
        manufacturer = str(board.get("Manufacturer") or "").strip()
        product = str(board.get("Product") or "").strip()
        info["board_name"] = " ".join(x for x in (manufacturer, product) if x)

        disks = self._all(self._cimv2, "SELECT Model FROM Win32_DiskDrive")
        fallback_disk = ""
        for d in disks:
            model = str(d.get("Model") or "").strip()
            if not model:
                continue
            if not fallback_disk:
                fallback_disk = model
            if "USB" not in model.upper():
                info["disk_model"] = model
                break
        if not info["disk_model"]:
            info["disk_model"] = fallback_disk

        self._static_info = info
        return info

    def _load_battery_static(self):
        if self._battery_static is not None:
            return
        st = self._first(self._wmi, "SELECT * FROM BatteryStaticData")
        fc = self._first(self._wmi, "SELECT * FROM BatteryFullChargedCapacity")
        self._battery_static = {
            "DesignedCapacity": _u32(st.get("DesignedCapacity")),
            "FullChargedCapacity": _u32(fc.get("FullChargedCapacity")),
        }

    def read_battery(self) -> Optional[dict]:
        if not self.ok:
            return None
        raw = self._first(self._wmi, "SELECT * FROM BatteryStatus")
        ddv = {}
        if self.ddv is not None and self.ddv.ok:
            try:
                ddv = self.ddv.read()
            except Exception:
                ddv = {}
        if not raw and not ddv:
            return None
        self._load_battery_static()
        now = time.monotonic()
        if now - self._last_slow > 10.0:
            runtime = self._first(self._wmi, "SELECT * FROM BatteryRuntime")
            temp = self._first(self._wmi, "SELECT * FROM BatteryTemperature")
            cycles = self._first(self._wmi, "SELECT * FROM BatteryCycleCount")
            wb = self._first(self._cimv2, "SELECT * FROM Win32_Battery")
            self._slow_battery = {
                "EstimatedRuntime": runtime.get("EstimatedRuntime"),
                "Temperature": temp.get("Temperature"),
                "CycleCount": cycles.get("CycleCount"),
                "Win32BatteryStatus": wb.get("BatteryStatus"),
                "Win32ChargeRemaining": wb.get("EstimatedChargeRemaining"),
                "Win32DesignVoltage": wb.get("DesignVoltage"),
            }
            self._last_slow = now
        out = dict(raw)
        out.update(ddv)
        out.update(self._slow_battery)
        out.update(self._battery_static or {})
        return out

    def close(self):
        self._wmi = None
        self._cimv2 = None
        self._static_info = None
        self._battery_static = None
        self._slow_battery = {}
        try:
            import gc
            gc.collect()
            if self._pythoncom is not None:
                self._pythoncom.CoUninitialize()
        except Exception:
            pass
        self._pythoncom = None


# ----------------------------------------------------------------------------
# 电池容量变化率估算
# ----------------------------------------------------------------------------

class BatteryEstimator:
    def __init__(self):
        self.history = deque(maxlen=300)
        self.last_power: Optional[float] = None

    def update(self, now: float, capacity_mwh: Optional[float],
               charging: bool, discharging: bool) -> Optional[float]:
        if capacity_mwh and capacity_mwh > 100:
            self.history.append((now, float(capacity_mwh)))
        while self.history and now - self.history[0][0] > 240:
            self.history.popleft()
        if len(self.history) < 20:
            return None
        span = self.history[-1][0] - self.history[0][0]
        if span < 45:
            return None

        n = len(self.history)
        sum_t = sum(p[0] for p in self.history)
        sum_c = sum(p[1] for p in self.history)
        sum_tt = sum(p[0] * p[0] for p in self.history)
        sum_tc = sum(p[0] * p[1] for p in self.history)
        denom = n * sum_tt - sum_t * sum_t
        if abs(denom) < 1e-9:
            return None
        slope_mwh_per_s = (n * sum_tc - sum_t * sum_c) / denom
        power_w = slope_mwh_per_s * 3.6
        if abs(power_w) < 1.0:
            power_w = 0.0
        if charging and power_w < 0:
            power_w = 0.0
        if discharging and power_w > 0:
            power_w = 0.0
        if self.last_power is not None:
            power_w = 0.35 * power_w + 0.65 * self.last_power
        self.last_power = power_w
        return power_w


class PlatformEstimator:
    """平台其它功耗（内存/硬盘/南桥/屏幕/风扇等）的基线估计。"""

    def __init__(self):
        self.baseline_w = 8.0
        self.learned = False

    def update(self, ac_online: bool, battery_power_w: Optional[float],
               cpu_w: Optional[float], gpu_w: Optional[float]) -> float:
        if not ac_online and battery_power_w is not None and battery_power_w < -2.0:
            observed = -battery_power_w - (cpu_w or 0.0) - (gpu_w or 0.0)
            if 2.0 <= observed <= 40.0:
                if self.learned:
                    self.baseline_w = 0.9 * self.baseline_w + 0.1 * observed
                else:
                    self.baseline_w = observed
                    self.learned = True
                self.baseline_w = max(3.0, min(25.0, self.baseline_w))
        return self.baseline_w


# ----------------------------------------------------------------------------
# 采集线程
# ----------------------------------------------------------------------------

class SensorWorker:
    """纯 Python 采集器；由 Qt 线程驱动，通过回调推送 Snapshot。"""

    def __init__(self, base_dir: str, config: AppConfig, demo: bool = False,
                 emit=None, emit_status=None, emit_error=None):
        self.base_dir = base_dir
        self.config = config
        self.demo = demo
        self._emit = emit or (lambda s: None)
        self._status = emit_status or (lambda s: None)
        self._error = emit_error or (lambda s: None)
        self._stop = threading.Event()
        self.wmi: Optional[WmiSession] = None
        self.lhm: Optional[LhmReader] = None
        self.nvml: Optional[NvmlReader] = None
        self.rapl: Optional[RaplReader] = None
        self.hardware = HardwareInfo()
        self.battery_est = BatteryEstimator()
        self.platform_est = PlatformEstimator()
        self._last_io = None
        self._last_io_t = None
        self._errors = []

    def stop(self):
        self._stop.set()

    def run(self):
        try:
            if self.demo:
                self._run_demo()
                return
            self._init_real()
            while not self._stop.is_set():
                started = time.perf_counter()
                try:
                    snap = self.collect()
                    self._emit(snap)
                except Exception:
                    self._errors.append(traceback.format_exc())
                    if len(self._errors) > 20:
                        self._errors = self._errors[-10:]
                remaining = self.config.interval_s - (time.perf_counter() - started)
                self._stop.wait(max(0.15, remaining))
        except Exception:
            self._error(traceback.format_exc())
        finally:
            self._close()

    def _init_real(self):
        self._status("正在初始化传感器…")
        if not IS_WINDOWS:
            self._init_posix()
            return
        try:
            self.wmi = WmiSession()
        except Exception as e:
            self._errors.append(f"WMI: {e}")
        static = {}
        if self.wmi and self.wmi.ok:
            static = self.wmi.static_info()

        try:
            self.lhm = LhmReader(self.base_dir)
        except Exception as e:
            self._errors.append(f"LHM: {e}")
            self._status("CPU 传感器驱动不可用，已启用备用数据源")

        try:
            self.nvml = NvmlReader()
        except Exception as e:
            self._errors.append(f"NVML: {e}")

        try:
            self.rapl = RaplReader()
        except Exception as e:
            self._errors.append(f"RAPL: {e}")

        self.hardware = self._build_hardware_info(static)
        if self.lhm is not None:
            self._status("传感器已就绪")
        else:
            self._status("部分传感器可用")

    def _build_hardware_info(self, static: dict) -> HardwareInfo:
        info = HardwareInfo()
        info.cpu_name = static.get("cpu_name") or "CPU"
        info.ram_total_gb = static.get("ram_total_gb") or 0.0
        info.ram_modules = static.get("ram_modules") or 0
        info.ram_speed_mts = static.get("ram_speed_mts") or 0
        info.ram_desc = static.get("ram_desc") or ""
        info.board_name = static.get("board_name") or ""
        if self.lhm is not None:
            try:
                lhm_info = self.lhm.hardware_info()
                if lhm_info.cpu_name:
                    info.cpu_name = lhm_info.cpu_name
                if lhm_info.gpu_name and info.gpu_name == "GPU":
                    info.gpu_name = lhm_info.gpu_name
                if lhm_info.board_name:
                    info.board_name = lhm_info.board_name
                if lhm_info.disk_name:
                    info.disk_name = lhm_info.disk_name
            except Exception:
                pass
        if self.nvml is not None and self.nvml.ok and self.nvml.name:
            info.gpu_name = self.nvml.name
        if not info.ram_total_gb:
            try:
                info.ram_total_gb = psutil.virtual_memory().total / (1024 ** 3)
                info.ram_modules = 2 if info.ram_total_gb > 20 else 1
                info.ram_desc = f"{info.ram_total_gb:.0f} GB"
            except Exception:
                pass
        if not info.disk_name:
            info.disk_name = static.get("disk_model") or "NVMe SSD"
        return info

    def collect(self) -> Snapshot:
        if not IS_WINDOWS:
            return self._collect_posix()
        errors = list(self._errors[-5:])
        lhm_data = LhmData()
        if self.lhm is not None:
            try:
                lhm_data = self.lhm.read()
            except Exception as e:
                errors.append(f"LHM read: {e}")

        cpu = lhm_data.cpu
        if cpu.power_w is None and self.rapl is not None:
            v = self.rapl.read()
            if v is not None:
                cpu.power_w = v
                cpu.source = "RAPL 实测"
                if cpu.voltage_v and cpu.voltage_v > 0.1:
                    cpu.current_a = cpu.power_w / cpu.voltage_v

        gpu = lhm_data.gpu
        if self.nvml is not None:
            try:
                nv = self.nvml.read()
                if nv is not None:
                    if nv.power_w is not None:
                        gpu.power_w = nv.power_w
                    if nv.temp_c is not None:
                        gpu.temp_c = nv.temp_c
                    if nv.load_pct is not None:
                        gpu.load_pct = nv.load_pct
                    if nv.mem_used_mb is not None:
                        gpu.mem_used_mb = nv.mem_used_mb
                    if nv.mem_total_mb is not None:
                        gpu.mem_total_mb = nv.mem_total_mb
                    if nv.clock_mhz is not None:
                        gpu.clock_mhz = nv.clock_mhz
                    if nv.power_limit_w is not None:
                        gpu.power_limit_w = nv.power_limit_w
                    gpu.name = nv.name or gpu.name
                    gpu.source = "NVML 实测"
            except Exception as e:
                errors.append(f"NVML read: {e}")
        gpu.igpu_load_pct = lhm_data.igpu_load_pct

        mem = self._read_memory(lhm_data.memory)
        disk = self._read_disk(lhm_data.disk)
        board = lhm_data.board
        board.name = board.name or self.hardware.board_name or "主板"

        battery = self._read_battery(lhm_data.battery_raw)
        ac_online = battery.ac_online

        cpu_w = cpu.power_w or 0.0
        gpu_w = gpu.power_w or 0.0
        baseline = self.platform_est.update(
            ac_online, battery.power_w, cpu_w, gpu_w)
        charge_w = 0.0
        if ac_online and battery.power_w is not None and battery.power_w > 0.3:
            charge_w = battery.power_w

        if ac_online:
            total = cpu_w + gpu_w + baseline + charge_w
            platform_other = baseline
            adapter_power = total
        else:
            total = cpu_w + gpu_w + baseline + charge_w
            if battery.power_w is not None and battery.power_w < -1.0:
                total = max(total, -battery.power_w)
            platform_other = max(0.0, total - cpu_w - gpu_w - charge_w)
            adapter_power = 0.0

        voltage = max(0.1, float(self.config.adapter_voltage or 19.5))
        adapter = AdapterStats(
            voltage_v=voltage,
            power_w=adapter_power,
            current_a=adapter_power / voltage if adapter_power > 0 else 0.0,
            rated_w=float(self.config.adapter_rated_w or 230.0),
            source="估算",
        )
        if adapter.rated_w > 0:
            adapter.utilization_pct = min(999.0, adapter_power / adapter.rated_w * 100.0)

        board.platform_other_w = platform_other
        if total > 0.5:
            shares = {
                "cpu": cpu_w / total,
                "gpu": gpu_w / total,
                "other": platform_other / total,
                "charge": charge_w / total,
            }
        else:
            shares = {"cpu": 0.0, "gpu": 0.0, "other": 0.0, "charge": 0.0}

        return Snapshot(
            ts=time.time(),
            cpu=cpu,
            gpu=gpu,
            memory=mem,
            disk=disk,
            board=board,
            battery=battery,
            adapter=adapter,
            total_power_w=total,
            charge_power_w=charge_w,
            platform_other_w=platform_other,
            shares=shares,
            hardware=self.hardware,
            ac_online=ac_online,
            admin=is_admin(),
            demo=False,
            errors=errors,
        )

    # ------------------------------------------------------------------
    # Linux / macOS 受限后端
    # ------------------------------------------------------------------

    def _init_posix(self):
        self._status("正在初始化 Linux/macOS 传感器…")
        try:
            self.nvml = NvmlReader()
        except Exception as e:
            self._errors.append(f"NVML: {e}")
        self.rapl = None
        if sys.platform.startswith("linux"):
            try:
                self.rapl = LinuxRaplReader()
            except Exception as e:
                self._errors.append(f"RAPL: {e}")

        info = HardwareInfo()
        info.cpu_name = _clean_cpu_name(self._posix_cpu_name())
        if self.nvml is not None and self.nvml.ok and self.nvml.name:
            info.gpu_name = self.nvml.name
        else:
            info.gpu_name = "GPU"
        try:
            vm = psutil.virtual_memory()
            info.ram_total_gb = vm.total / (1024 ** 3)
            info.ram_desc = f"{info.ram_total_gb:.0f} GB"
        except Exception:
            pass
        info.board_name = platform.node() or sys.platform
        info.disk_name = self._posix_disk_name()
        self.hardware = info
        self._status("部分传感器可用（Linux/macOS 受限后端）")

    @staticmethod
    def _posix_cpu_name() -> str:
        if sys.platform.startswith("linux"):
            try:
                with open("/proc/cpuinfo", encoding="utf-8", errors="ignore") as f:
                    for line in f:
                        if line.lower().startswith("model name"):
                            return line.split(":", 1)[1].strip()
            except Exception:
                pass
        return platform.processor() or platform.machine() or "CPU"

    @staticmethod
    def _posix_disk_name() -> str:
        try:
            for block in sorted(glob.glob("/sys/block/*")):
                name = os.path.basename(block)
                if name.startswith(("loop", "ram", "zram", "sr")):
                    continue
                model = _sysfs_text(block, "device/model")
                if model:
                    return model.strip()
        except Exception:
            pass
        return "Disk"

    def _collect_posix(self) -> Snapshot:
        errors = list(self._errors[-5:])
        cpu = CpuStats(name=self.hardware.cpu_name or "CPU")
        try:
            cpu.load_pct = psutil.cpu_percent(interval=None)
        except Exception:
            pass
        try:
            freq = psutil.cpu_freq()
            if freq is not None and freq.current:
                cpu.clock_mhz = float(freq.current)
        except Exception:
            pass
        try:
            temps = psutil.sensors_temperatures() or {}
            values = [t.current for entries in temps.values() for t in entries
                      if t.current is not None]
            if values:
                cpu.temp_c = max(values)
        except Exception:
            pass
        if self.rapl is not None:
            try:
                power = self.rapl.read()
                if power is not None:
                    cpu.power_w = power
                    cpu.source = "RAPL 实测"
            except Exception as e:
                errors.append(f"RAPL read: {e}")

        gpu = GpuStats(name=self.hardware.gpu_name or "GPU")
        if self.nvml is not None:
            try:
                nv = self.nvml.read()
                if nv is not None:
                    gpu = nv
            except Exception as e:
                errors.append(f"NVML read: {e}")

        mem = self._read_memory(MemoryStats())
        disk = self._read_disk_posix()
        battery = self._read_battery_posix()
        ac_online = battery.ac_online

        cpu_w = cpu.power_w or 0.0
        gpu_w = gpu.power_w or 0.0
        baseline = self.platform_est.update(
            ac_online, battery.power_w, cpu_w, gpu_w)
        charge_w = 0.0
        if ac_online and battery.power_w is not None and battery.power_w > 0.3:
            charge_w = battery.power_w

        total = cpu_w + gpu_w + baseline + charge_w
        if not ac_online and battery.power_w is not None and battery.power_w < -1.0:
            total = max(total, -battery.power_w)
        platform_other = (baseline if ac_online
                          else max(0.0, total - cpu_w - gpu_w - charge_w))

        voltage = max(0.1, float(self.config.adapter_voltage or 19.5))
        adapter = AdapterStats(
            voltage_v=voltage,
            power_w=total if ac_online else 0.0,
            current_a=(total / voltage) if ac_online and total > 0 else 0.0,
            rated_w=float(self.config.adapter_rated_w or 230.0),
            source="估算",
        )
        if adapter.rated_w > 0:
            adapter.utilization_pct = min(
                999.0, adapter.power_w / adapter.rated_w * 100.0)

        board = BoardStats(
            name=self.hardware.board_name or "Platform",
            platform_other_w=platform_other,
        )
        if total > 0.5:
            shares = {
                "cpu": cpu_w / total,
                "gpu": gpu_w / total,
                "other": platform_other / total,
                "charge": charge_w / total,
            }
        else:
            shares = {"cpu": 0.0, "gpu": 0.0, "other": 0.0, "charge": 0.0}

        return Snapshot(
            ts=time.time(),
            cpu=cpu,
            gpu=gpu,
            memory=mem,
            disk=disk,
            board=board,
            battery=battery,
            adapter=adapter,
            total_power_w=total,
            charge_power_w=charge_w,
            platform_other_w=platform_other,
            shares=shares,
            hardware=self.hardware,
            ac_online=ac_online,
            admin=is_admin(),
            demo=False,
            errors=errors,
        )

    def _read_disk_posix(self) -> DiskStats:
        disk = DiskStats(name=self.hardware.disk_name or "Disk", model="")
        try:
            usage = psutil.disk_usage("/")
            disk.used_pct = usage.percent
            disk.free_gb = usage.free / (1024 ** 3)
            disk.total_gb = usage.total / (1024 ** 3)
        except Exception:
            pass
        try:
            io = psutil.disk_io_counters()
            now = time.perf_counter()
            if io is not None and self._last_io is not None:
                dt = max(0.05, now - self._last_io_t)
                rd = (io.read_bytes - self._last_io.read_bytes) / dt / (1024 ** 2)
                wr = (io.write_bytes - self._last_io.write_bytes) / dt / (1024 ** 2)
                disk.read_mbps = max(0.0, rd)
                disk.write_mbps = max(0.0, wr)
            if io is not None:
                self._last_io = io
                self._last_io_t = now
        except Exception:
            pass
        return disk

    def _read_battery_posix(self) -> BatteryStats:
        b = BatteryStats()
        if not sys.platform.startswith("linux"):
            try:
                sb = psutil.sensors_battery()
            except Exception:
                sb = None
            if sb is None:
                b.status = "未检测到电池"
                return b
            b.present = True
            b.charge_pct = float(sb.percent)
            b.ac_online = bool(sb.power_plugged)
            b.charging = bool(sb.power_plugged and sb.percent < 99.5)
            b.discharging = not sb.power_plugged
            if b.charging:
                b.status = "充电中"
            elif b.ac_online:
                b.status = "已充满"
            else:
                b.status = "放电中"
            unlimited = getattr(psutil, "POWER_TIME_UNLIMITED", -2)
            unknown = getattr(psutil, "POWER_TIME_UNKNOWN", -1)
            if sb.secsleft is not None and sb.secsleft not in (unlimited, unknown):
                b.remaining_min = sb.secsleft / 60.0
            b.source = "psutil"
            b.estimated = True
            return b

        base = "/sys/class/power_supply"
        entries = []
        try:
            for name in os.listdir(base):
                path = os.path.join(base, name)
                entries.append((_sysfs_text(path, "type").lower(), path))
        except Exception:
            entries = []

        bat_path = next((p for t, p in entries if t == "battery"), None)
        ac_online = any(
            _sysfs_text(p, "online") == "1"
            for t, p in entries
            if t in ("mains", "ac", "adp", "usb", "usb-c"))
        if bat_path is None:
            b.ac_online = ac_online
            b.status = "未检测到电池"
            return b

        b.present = True
        status = _sysfs_text(bat_path, "status").lower()
        b.charge_pct = _num(_sysfs_text(bat_path, "capacity"))
        voltage_uv = _num(_sysfs_text(bat_path, "voltage_now"))
        if voltage_uv is not None and voltage_uv > 0:
            b.voltage_v = voltage_uv / 1_000_000.0
        current_ua = _num(_sysfs_text(bat_path, "current_now"))
        power_uw = _num(_sysfs_text(bat_path, "power_now"))
        b.charging = "charging" in status and "discharging" not in status
        b.discharging = "discharging" in status
        b.ac_online = ac_online or b.charging

        if current_ua is not None:
            b.current_a = current_ua / 1_000_000.0
        if power_uw is not None:
            b.power_w = power_uw / 1_000_000.0
        elif b.voltage_v is not None and b.current_a is not None:
            b.power_w = b.voltage_v * b.current_a

        if b.discharging:
            if b.current_a is not None and b.current_a > 0:
                b.current_a = -b.current_a
            if b.power_w is not None and b.power_w > 0:
                b.power_w = -b.power_w
        elif b.charging:
            if b.current_a is not None and b.current_a < 0:
                b.current_a = -b.current_a
            if b.power_w is not None and b.power_w < 0:
                b.power_w = -b.power_w

        energy_now = _num(_sysfs_text(bat_path, "energy_now"))
        energy_full = _num(_sysfs_text(bat_path, "energy_full"))
        energy_design = _num(_sysfs_text(bat_path, "energy_full_design"))
        if energy_now is None:
            charge_now = _num(_sysfs_text(bat_path, "charge_now"))
            charge_full = _num(_sysfs_text(bat_path, "charge_full"))
            charge_design = _num(_sysfs_text(bat_path, "charge_full_design"))
            if b.voltage_v:
                if charge_now is not None:
                    energy_now = charge_now * b.voltage_v
                if charge_full is not None:
                    energy_full = charge_full * b.voltage_v
                if charge_design is not None:
                    energy_design = charge_design * b.voltage_v
        if energy_now is not None:
            b.remaining_wh = energy_now / 1_000_000.0
        if energy_full is not None:
            b.full_wh = energy_full / 1_000_000.0
        if energy_design is not None:
            b.design_wh = energy_design / 1_000_000.0
        if b.full_wh and b.design_wh:
            b.health_pct = b.full_wh / b.design_wh * 100.0
        if b.charge_pct is None and b.remaining_wh and b.full_wh:
            b.charge_pct = b.remaining_wh / b.full_wh * 100.0

        cycles = _num(_sysfs_text(bat_path, "cycle_count"))
        if cycles is not None:
            b.cycles = int(cycles)
        temp = _num(_sysfs_text(bat_path, "temp"))
        if temp is not None:
            b.temp_c = temp / 10.0

        if b.power_w is not None and b.remaining_wh is not None:
            if b.power_w < -0.5:
                b.remaining_min = b.remaining_wh / (-b.power_w) * 60.0
            elif b.power_w > 0.5 and b.full_wh:
                b.remaining_min = max(
                    0.0, (b.full_wh - b.remaining_wh) / b.power_w * 60.0)

        if b.charging:
            b.status = "充电中"
        elif b.discharging:
            b.status = "放电中"
        elif b.ac_online and (b.charge_pct or 0) >= 99.5:
            b.status = "已充满"
        elif b.ac_online:
            b.status = "已接通电源"
        else:
            b.status = "电池供电"
        b.source = "sysfs 实测"
        b.estimated = False
        return b

    def _read_memory(self, lhm_mem: MemoryStats) -> MemoryStats:
        mem = MemoryStats()
        try:
            vm = psutil.virtual_memory()
            mem.load_pct = vm.percent
            mem.used_gb = vm.used / (1024 ** 3)
            mem.total_gb = vm.total / (1024 ** 3)
            mem.available_gb = vm.available / (1024 ** 3)
        except Exception:
            mem.load_pct = lhm_mem.load_pct
            mem.used_gb = lhm_mem.used_gb
            mem.total_gb = lhm_mem.total_gb
            mem.available_gb = lhm_mem.available_gb
        mem.speed_mts = self.hardware.ram_speed_mts
        mem.modules = self.hardware.ram_modules
        mem.desc = self.hardware.ram_desc
        return mem

    def _read_disk(self, lhm_disk: DiskStats) -> DiskStats:
        disk = DiskStats(
            name=self.hardware.disk_name or lhm_disk.name or "NVMe SSD",
            model="",
            temp_c=lhm_disk.temp_c,
            used_pct=lhm_disk.used_pct,
        )
        try:
            usage = psutil.disk_usage(os.environ.get("SystemDrive", "C:") + "\\")
            disk.used_pct = usage.percent
            disk.free_gb = usage.free / (1024 ** 3)
            disk.total_gb = usage.total / (1024 ** 3)
        except Exception:
            pass
        try:
            io = psutil.disk_io_counters()
            now = time.perf_counter()
            if io is not None and self._last_io is not None:
                dt = max(0.05, now - self._last_io_t)
                rd = (io.read_bytes - self._last_io.read_bytes) / dt / (1024 ** 2)
                wr = (io.write_bytes - self._last_io.write_bytes) / dt / (1024 ** 2)
                disk.read_mbps = max(0.0, rd)
                disk.write_mbps = max(0.0, wr)
            if io is not None:
                self._last_io = io
                self._last_io_t = now
        except Exception:
            pass
        return disk

    def _read_battery(self, lhm_raw: dict) -> BatteryStats:
        b = BatteryStats()
        raw = None
        if self.wmi is not None and self.wmi.ok:
            try:
                raw = self.wmi.read_battery()
            except Exception:
                raw = None

        if raw:
            b.present = True
            b.ac_online = bool(raw.get("PowerOnline"))
            b.charging = bool(raw.get("Charging"))
            b.discharging = bool(raw.get("Discharging"))
            voltage_mv = _u32(raw.get("Voltage"))
            ddv_voltage_mv = _u32(raw.get("DDV_Voltage_mV"))
            if ddv_voltage_mv > 0:
                b.voltage_v = ddv_voltage_mv / 1000.0
            elif voltage_mv > 0:
                b.voltage_v = voltage_mv / 1000.0
            remaining_mwh = _u32(raw.get("RemainingCapacity"))
            full_mwh = _u32(raw.get("FullChargedCapacity"))
            design_mwh = _u32(raw.get("DesignedCapacity"))
            if remaining_mwh > 0:
                b.remaining_wh = remaining_mwh / 1000.0
            if full_mwh > 0:
                b.full_wh = full_mwh / 1000.0
            if design_mwh > 0:
                b.design_wh = design_mwh / 1000.0
            level = _num(raw.get("Win32ChargeRemaining"))
            ddv_soc = _num(raw.get("DDV_SoC"))
            if ddv_soc is not None and (ddv_soc > 0 or (level or 0) <= 5):
                b.charge_pct = ddv_soc
            elif level is not None:
                b.charge_pct = level
            elif b.remaining_wh and b.full_wh:
                b.charge_pct = b.remaining_wh / b.full_wh * 100.0
            if b.full_wh and b.design_wh:
                b.health_pct = b.full_wh / b.design_wh * 100.0
            cycles = raw.get("DDV_Cycles", raw.get("CycleCount"))
            if cycles is not None:
                try:
                    b.cycles = int(cycles)
                except Exception:
                    pass
            temp = _num(raw.get("DDV_Temp_tenthsK"))
            if temp is not None:
                b.temp_c = temp / 10.0 - 273.15
            else:
                temp = _num(raw.get("Temperature"))
                if temp is not None:
                    if temp > 200:  # 0.1 K
                        b.temp_c = temp / 10.0 - 273.15
                    elif -40 <= temp <= 120:
                        b.temp_c = temp

            ddv_current = None
            ddv_current_ma = raw.get("DDV_Current_mA")
            if ddv_current_ma is not None:
                try:
                    ddv_current = float(ddv_current_ma) / 1000.0
                except (TypeError, ValueError):
                    ddv_current = None

            if ddv_current is not None:
                b.current_a = ddv_current
                if b.voltage_v and b.voltage_v > 0.1:
                    b.power_w = ddv_current * b.voltage_v
                b.source = "Dell DDV 实测"
                b.estimated = False
                if ddv_current > 0.05:
                    b.charging = True
                    b.discharging = False
                    b.ac_online = True
                elif ddv_current < -0.05:
                    b.charging = False
                    b.discharging = True
                    b.ac_online = False
                else:
                    b.charging = False
                    b.discharging = False
            else:
                charge_rate = _u32(raw.get("ChargeRate")) / 1000.0
                discharge_rate = _u32(raw.get("DischargeRate")) / 1000.0
                if charge_rate > 0.05:
                    b.power_w = charge_rate
                    b.source = "EC 实测"
                    b.estimated = False
                elif discharge_rate > 0.05:
                    b.power_w = -discharge_rate
                    b.source = "EC 实测"
                    b.estimated = False
                else:
                    est = self.battery_est.update(
                        time.monotonic(), remaining_mwh or None,
                        b.charging, b.discharging)
                    if est is not None:
                        b.power_w = est
                        b.source = "容量变化估算"
                        b.estimated = True
                    elif b.ac_online and (b.charge_pct or 0) >= 99.5 and not b.charging:
                        b.power_w = 0.0
                        b.source = "已充满"
                        b.estimated = False
                    else:
                        b.power_w = 0.0
                        b.source = "估算中"
                        b.estimated = True

            if b.voltage_v and b.voltage_v > 0.1 and b.power_w is not None:
                b.current_a = b.power_w / b.voltage_v

            runtime = _u32(raw.get("EstimatedRuntime"))
            if b.power_w is not None and b.power_w < -0.5 and b.remaining_wh:
                b.remaining_min = b.remaining_wh / (-b.power_w) * 60.0
            elif b.power_w is not None and b.power_w > 0.5 and b.full_wh and b.remaining_wh:
                b.remaining_min = max(0.0, (b.full_wh - b.remaining_wh) / b.power_w * 60.0)
            elif 0 < runtime < 86400:
                b.remaining_min = runtime / 60.0

            if b.charging:
                b.status = "充电中"
            elif b.discharging:
                b.status = "放电中"
            elif b.ac_online and (b.charge_pct or 0) >= 99.5:
                b.status = "已充满"
            elif b.power_w is not None and b.power_w > 1.0:
                b.status = "充电中（估算）"
            elif b.power_w is not None and b.power_w < -1.0:
                b.status = "放电中（估算）"
            elif b.ac_online:
                b.status = "已接通电源"
            else:
                b.status = "电池供电"
        elif lhm_raw and lhm_raw.get("Voltage"):
            b.present = True
            v = _num(lhm_raw.get("Voltage"))
            if v and v > 1000:
                b.voltage_v = v / 1000.0
            full = _num(lhm_raw.get("FullChargedCapacity"))
            design = _num(lhm_raw.get("DesignedCapacity"))
            remaining = _num(lhm_raw.get("RemainingCapacity"))
            if full:
                b.full_wh = full / 1000.0
            if design:
                b.design_wh = design / 1000.0
            if remaining:
                b.remaining_wh = remaining / 1000.0
            if b.full_wh and b.design_wh:
                b.health_pct = b.full_wh / b.design_wh * 100.0
            if b.full_wh and b.remaining_wh:
                b.charge_pct = b.remaining_wh / b.full_wh * 100.0
            b.power_w = 0.0
            b.current_a = 0.0
            b.status = "电池"
            b.source = "LHM"
        else:
            b.present = False
            b.status = "未检测到电池"
        return b

    def _close(self):
        for obj in (self.lhm, self.nvml, self.rapl, self.wmi):
            try:
                if obj is not None:
                    obj.close()
            except Exception:
                pass

    # ------------------------------------------------------------------
    # 演示模式
    # ------------------------------------------------------------------
    def _run_demo(self):
        self.hardware = HardwareInfo(
            cpu_name="Demo CPU",
            gpu_name="Demo GPU",
            ram_total_gb=32.0,
            ram_modules=2,
            ram_speed_mts=5600,
            ram_desc="2×16 GB DDR5 · 5600 MT/s",
            board_name="Demo Board",
            disk_name="NVMe SSD",
        )
        start = time.time() - 60.0
        for i in range(60):
            if self._stop.is_set():
                return
            self._emit(self._demo_snapshot(start + i))
            time.sleep(0.02)
        while not self._stop.is_set():
            self._emit(self._demo_snapshot(time.time()))
            self._stop.wait(self.config.interval_s)

    def _demo_snapshot(self, ts: float) -> Snapshot:
        t = ts - (time.time() - 60.0)
        cpu_power = 34.0 + 12.0 * math.sin(t / 6.0) + 2.0 * math.sin(t / 1.7)
        gpu_power = 42.0 + 18.0 * math.sin(t / 8.0 + 1.2)
        cpu_load = 28.0 + 18.0 * math.sin(t / 5.0 + 0.4)
        gpu_load = 38.0 + 22.0 * math.sin(t / 7.0 + 1.0)
        charge_w = 26.0
        baseline = 8.5
        total = cpu_power + gpu_power + baseline + charge_w
        cpu = CpuStats(
            name="Demo CPU", power_w=cpu_power, cores_power_w=cpu_power * 0.78,
            temp_c=66.0 + 5.0 * math.sin(t / 9.0), load_pct=max(2.0, min(100.0, cpu_load)),
            clock_mhz=3600.0 + 900.0 * math.sin(t / 4.0),
            voltage_v=0.92, current_a=cpu_power / 0.92, source="演示",
        )
        gpu = GpuStats(
            name="Demo GPU", power_w=gpu_power, temp_c=58.0 + 4.0 * math.sin(t / 10.0),
            hotspot_c=60.0, load_pct=max(0.0, min(100.0, gpu_load)),
            mem_used_mb=3450.0, mem_total_mb=8151.0,
            clock_mhz=2100.0, power_limit_w=95.0, igpu_load_pct=6.0, source="演示",
        )
        memory = MemoryStats(
            load_pct=56.0 + 3.0 * math.sin(t / 11.0), used_gb=18.1, total_gb=32.0,
            available_gb=13.9, speed_mts=5600, modules=2,
            desc="2×16 GB DDR5 · 5600 MT/s",
        )
        disk = DiskStats(
            name="NVMe SSD", model="", temp_c=43.0, used_pct=76.5,
            read_mbps=18.0 + 12.0 * abs(math.sin(t / 3.0)),
            write_mbps=7.0 + 5.0 * abs(math.sin(t / 5.0)),
        )
        board = BoardStats(
            name="Demo Board", pch_temp_c=None, fan_rpm=None,
            platform_other_w=baseline,
        )
        battery = BatteryStats(
            present=True, voltage_v=15.62, current_a=charge_w / 15.62,
            power_w=charge_w, charge_pct=64.0, status="充电中", ac_online=True,
            charging=True, discharging=False, full_wh=72.7, design_wh=83.0,
            remaining_wh=46.5, health_pct=87.6, cycles=38, temp_c=31.0,
            remaining_min=(72.7 - 46.5) / charge_w * 60.0,
            source="容量变化估算", estimated=True,
        )
        adapter = AdapterStats(
            voltage_v=self.config.adapter_voltage, current_a=total / self.config.adapter_voltage,
            power_w=total, rated_w=self.config.adapter_rated_w,
            utilization_pct=total / self.config.adapter_rated_w * 100.0,
            source="估算",
        )
        shares = {
            "cpu": cpu_power / total,
            "gpu": gpu_power / total,
            "other": baseline / total,
            "charge": charge_w / total,
        }
        return Snapshot(
            ts=ts, cpu=cpu, gpu=gpu, memory=memory, disk=disk, board=board,
            battery=battery, adapter=adapter, total_power_w=total,
            charge_power_w=charge_w, platform_other_w=baseline, shares=shares,
            hardware=self.hardware, ac_online=True, admin=False, demo=True,
            errors=[],
        )
