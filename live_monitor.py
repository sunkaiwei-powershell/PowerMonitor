# -*- coding: utf-8 -*-
"""后台实时功耗/电池记录器（供诊断使用）"""

import argparse
import os
import threading
import time
from datetime import datetime

from power_monitor.diagnostics import BatteryCsvLogger
from power_monitor.sensors import AppConfig, SensorWorker

BASE = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(os.path.expanduser("~"), "Documents", "PowerMonitorLogs")
CONSOLE_LOG = os.path.join(BASE, "live_monitor_console.log")
STOP_FILE = os.path.join(BASE, "stop_live_monitor.flag")


def log(msg: str):
    line = f"{datetime.now().strftime('%H:%M:%S')} {msg}"
    try:
        with open(CONSOLE_LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--duration", type=float, default=1800.0)
    args = parser.parse_args()

    if os.path.exists(STOP_FILE):
        os.remove(STOP_FILE)
    if os.path.exists(CONSOLE_LOG):
        os.remove(CONSOLE_LOG)

    os.makedirs(LOG_DIR, exist_ok=True)
    logger = BatteryCsvLogger()
    path = logger.start(LOG_DIR, prefix="live")
    log(f"START {path}")

    stop = threading.Event()
    stats = {
        "rows": 0,
        "last_ac": None,
        "ac_off_count": 0,
        "ac_off_samples": 0,
        "max_total": 0.0,
        "max_cpu": 0.0,
        "max_gpu": 0.0,
        "max_batt_discharge": 0.0,
        "min_charge": None,
        "max_charge": None,
    }
    started = time.time()

    def on_snap(s):
        logger.write(s)
        stats["rows"] += 1
        if stats["last_ac"] is not None and stats["last_ac"] and not s.ac_online:
            stats["ac_off_count"] += 1
            log("AC OFF")
        if stats["last_ac"] is not None and not stats["last_ac"] and s.ac_online:
            log("AC ON")
        stats["last_ac"] = s.ac_online
        if not s.ac_online:
            stats["ac_off_samples"] += 1
        stats["max_total"] = max(stats["max_total"], s.total_power_w or 0.0)
        stats["max_cpu"] = max(stats["max_cpu"], s.cpu.power_w or 0.0)
        stats["max_gpu"] = max(stats["max_gpu"], s.gpu.power_w or 0.0)
        if s.battery.power_w is not None and s.battery.power_w < 0:
            stats["max_batt_discharge"] = max(
                stats["max_batt_discharge"], -s.battery.power_w)
        if s.battery.charge_pct is not None:
            if stats["min_charge"] is None or s.battery.charge_pct < stats["min_charge"]:
                stats["min_charge"] = s.battery.charge_pct
            if stats["max_charge"] is None or s.battery.charge_pct > stats["max_charge"]:
                stats["max_charge"] = s.battery.charge_pct
        if stats["rows"] % 30 == 0:
            b = s.battery
            log(
                f"rows={stats['rows']} ac={int(s.ac_online)} "
                f"batt={b.charge_pct if b.charge_pct is not None else '—'}% "
                f"{b.power_w if b.power_w is not None else 0:+.1f}W "
                f"cpu={s.cpu.power_w or 0:.1f}W gpu={s.gpu.power_w or 0:.1f}W "
                f"total={s.total_power_w:.1f}W src={b.source}")

    def on_status(msg):
        log("STATUS " + str(msg))

    def on_error(msg):
        log("ERROR " + str(msg).replace("\n", " | ")[-1000:])

    worker = SensorWorker(
        base_dir=BASE,
        config=AppConfig(),
        demo=False,
        emit=on_snap,
        emit_status=on_status,
        emit_error=on_error,
    )
    thread = threading.Thread(target=worker.run, daemon=True)
    thread.start()

    while time.time() - started < args.duration:
        if os.path.exists(STOP_FILE):
            log("STOP FILE")
            break
        time.sleep(1)

    worker.stop()
    thread.join(timeout=6)
    logger.stop()

    summary = (
        f"rows={stats['rows']} ac_off_count={stats['ac_off_count']} "
        f"ac_off_seconds={stats['ac_off_samples']} "
        f"max_cpu={stats['max_cpu']:.1f} max_gpu={stats['max_gpu']:.1f} "
        f"max_total={stats['max_total']:.1f} "
        f"max_batt_discharge={stats['max_batt_discharge']:.1f} "
        f"charge_range={stats['min_charge']}..{stats['max_charge']}"
    )
    log("SUMMARY " + summary)
    try:
        with open(path + ".summary.txt", "w", encoding="utf-8") as f:
            f.write(summary + "\n")
    except Exception:
        pass
    print(summary)


if __name__ == "__main__":
    main()
