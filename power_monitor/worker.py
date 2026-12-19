# -*- coding: utf-8 -*-
"""Qt 线程封装"""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal, Slot

from .sensors import AppConfig, SensorWorker


class QtSensorWorker(QObject):
    snapshot = Signal(object)
    status = Signal(str)
    error = Signal(str)
    finished = Signal()

    def __init__(self, base_dir: str, config: AppConfig, demo: bool = False):
        super().__init__()
        self._impl = SensorWorker(
            base_dir=base_dir,
            config=config,
            demo=demo,
            emit=self.snapshot.emit,
            emit_status=self.status.emit,
            emit_error=self.error.emit,
        )

    @Slot()
    def run(self):
        try:
            self._impl.run()
        finally:
            self.finished.emit()

    def stop(self):
        self._impl.stop()
