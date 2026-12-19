# -*- coding: utf-8 -*-
"""电池诊断 CSV 记录"""

from __future__ import annotations

import csv
import os
from datetime import datetime

from .sensors import Snapshot


HEADER = [
    "timestamp",
    "ac_online",
    "battery_status",
    "charging",
    "discharging",
    "charge_pct",
    "voltage_v",
    "current_a",
    "power_w",
    "remaining_wh",
    "full_wh",
    "design_wh",
    "health_pct",
    "cycles",
    "remaining_min",
    "cpu_power_w",
    "cpu_temp_c",
    "cpu_load_pct",
    "gpu_power_w",
    "gpu_temp_c",
    "gpu_load_pct",
    "total_power_w",
    "adapter_power_w",
    "adapter_current_a",
    "battery_source",
    "estimated",
]


def _v(value, digits: int = 2) -> str:
    if value is None:
        return ""
    try:
        return f"{float(value):.{digits}f}"
    except (TypeError, ValueError):
        return ""


class BatteryCsvLogger:
    def __init__(self):
        self.path: str | None = None
        self._fp = None
        self._writer = None
        self.rows = 0

    @property
    def active(self) -> bool:
        return self._fp is not None

    def start(self, directory: str, prefix: str = "battery") -> str:
        os.makedirs(directory, exist_ok=True)
        name = prefix + "_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".csv"
        self.path = os.path.normpath(os.path.join(directory, name))
        self._fp = open(self.path, "w", newline="", encoding="utf-8-sig")
        self._writer = csv.writer(self._fp)
        self._writer.writerow(HEADER)
        self._fp.flush()
        self.rows = 0
        return self.path

    def write(self, snap: Snapshot):
        if not self.active or self._writer is None:
            return
        b = snap.battery
        c = snap.cpu
        g = snap.gpu
        self._writer.writerow([
            datetime.fromtimestamp(snap.ts).isoformat(timespec="seconds"),
            int(bool(snap.ac_online)),
            b.status,
            int(bool(b.charging)),
            int(bool(b.discharging)),
            _v(b.charge_pct, 1),
            _v(b.voltage_v, 2),
            _v(b.current_a, 3),
            _v(b.power_w, 2),
            _v(b.remaining_wh, 1),
            _v(b.full_wh, 1),
            _v(b.design_wh, 1),
            _v(b.health_pct, 1),
            "" if b.cycles is None else str(b.cycles),
            _v(b.remaining_min, 0),
            _v(c.power_w, 1),
            _v(c.temp_c, 1),
            _v(c.load_pct, 1),
            _v(g.power_w, 1),
            _v(g.temp_c, 1),
            _v(g.load_pct, 1),
            _v(snap.total_power_w, 1),
            _v(snap.adapter.power_w, 1),
            _v(snap.adapter.current_a, 2),
            b.source,
            int(bool(b.estimated)),
        ])
        self.rows += 1
        if self.rows % 5 == 0:
            self._fp.flush()

    def stop(self) -> str | None:
        if self._fp is not None:
            try:
                self._fp.flush()
                self._fp.close()
            except Exception:
                pass
        self._fp = None
        self._writer = None
        return self.path
