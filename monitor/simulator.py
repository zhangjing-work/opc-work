import math
import threading
import time
from datetime import datetime

from monitor.models import Reading, Snapshot


class Simulator:
    FAULTS = (
        "normal",
        "high_temperature",
        "ups_low",
        "server_1_offline",
        "server_2_offline",
        "server_3_offline",
        "server_4_offline",
    )

    def __init__(self):
        self.started_at = time.monotonic()
        self.lock = threading.Lock()
        self.fault = "normal"

    def set_fault(self, fault: str) -> None:
        if fault not in self.FAULTS:
            raise ValueError("未知仿真故障类型。")
        with self.lock:
            self.fault = fault

    def read(self) -> Snapshot:
        elapsed = time.monotonic() - self.started_at
        temperature = 70.0 + 14.0 * math.sin(elapsed / 12.0)
        humidity = 48.0 + 18.0 * math.sin(elapsed / 16.0)
        ups_voltage = 225.0 + 3.0 * math.sin(elapsed / 20.0)
        with self.lock:
            fault = self.fault
        if fault == "high_temperature":
            temperature = 85.0
        elif fault == "ups_low":
            ups_voltage = 195.0
        server_online = {
            "server_{}".format(number): fault != "server_{}_offline".format(number)
            for number in range(1, 5)
        }
        return Snapshot(
            timestamp=datetime.now().astimezone().isoformat(timespec="seconds"),
            connected=True,
            source="内置仿真数据",
            readings=[
                Reading("temperature", round(temperature, 2), "°C"),
                Reading("humidity", round(humidity, 2), "%"),
                Reading("ups_voltage", round(ups_voltage, 2), "V"),
                Reading("server_1_online", server_online["server_1"], ""),
                Reading("server_2_online", server_online["server_2"], ""),
                Reading("server_3_online", server_online["server_3"], ""),
                Reading("server_4_online", server_online["server_4"], ""),
            ],
        )
