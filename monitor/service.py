import logging
import os
import sqlite3
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional

from monitor.agent import answer_question
from monitor.assistant import explain
from monitor.config import load_config
from monitor.history import HistoryStore
from monitor.models import Snapshot
from monitor.notifications import AlertNotifier
from monitor.opcua_poller import OpcUaPoller
from monitor.rules import evaluate
from monitor.security import inspect_prompt
from monitor.simulator import Simulator


LOGGER = logging.getLogger(__name__)


class MonitorService:
    def __init__(self):
        self.config = load_config()
        self.mode = self.config["mode"]
        self.thresholds = self.config["thresholds"]
        self.simulator = Simulator()
        self.lock = threading.Lock()
        self.latest: Optional[Snapshot] = None
        self.latest_alerts = []
        self.history_error = ""
        self.history = HistoryStore(
            Path(os.environ["MONITOR_DB_PATH"])
            if os.environ.get("MONITOR_DB_PATH")
            else None
        )
        self.notifier = AlertNotifier()
        self.stop_event = threading.Event()
        self.poller: Optional[OpcUaPoller] = None
        if self.mode == "opcua":
            self.poller = OpcUaPoller(
                self.config["opcua"]["endpoint"],
                self.config["opcua"]["nodes"],
                self._set_latest,
            )
            self.poller.start()
        else:
            self._set_latest(self.simulator.read())
            self.poller_thread = threading.Thread(
                target=self._poll_generated,
                name="generated-monitor",
                daemon=True,
            )
            self.poller_thread.start()

    def _set_latest(self, snapshot: Snapshot) -> None:
        alerts = evaluate(snapshot.readings, self.thresholds)
        if not snapshot.connected:
            alerts.insert(0, {
                "level": "critical",
                "title": "OPC UA 通讯中断" if self.mode == "opcua" else "监控通讯中断",
                "evidence": snapshot.error or "监控数据源连接已断开",
            })
        try:
            transitions = self.history.record(snapshot, alerts)
            for transition in transitions:
                self.notifier.notify(transition)
            history_error = ""
        except (OSError, RuntimeError, sqlite3.Error) as exc:
            LOGGER.exception("Failed to persist monitor history")
            history_error = "历史数据保存失败：{}".format(exc)
        with self.lock:
            self.latest = snapshot
            self.latest_alerts = alerts
            self.history_error = history_error

    def _poll_generated(self) -> None:
        interval = 2.0
        while not self.stop_event.is_set():
            started = time.monotonic()
            self._set_latest(self.simulator.read())
            self.stop_event.wait(max(0.0, interval - (time.monotonic() - started)))

    def status(self) -> Dict[str, object]:
        with self.lock:
            snapshot = self.latest
            alerts = list(self.latest_alerts)
            history_error = self.history_error
        if snapshot is None:
            snapshot = Snapshot(
                timestamp=datetime.now().astimezone().isoformat(timespec="seconds"),
                connected=False,
                source="OPC UA",
                readings=[],
                error="正在连接 OPC UA Server……",
            )
            alerts = [{
                "level": "critical",
                "title": "OPC UA 通讯中断",
                "evidence": snapshot.error,
            }]
        result = snapshot.to_dict(alerts)
        result["thresholds"] = self.thresholds
        result["configuration_error"] = ""
        result["history_error"] = history_error
        result["simulated_fault"] = (
            self.simulator.fault if self.mode == "generated" else None
        )
        result["ai_configured"] = bool(
            os.environ.get("AI_BASE_URL", "").strip()
            and os.environ.get("AI_MODEL", "").strip()
        )
        result["notifications"] = self.notifier.status()
        return result

    def set_simulated_fault(self, fault: str) -> Dict[str, object]:
        if self.mode != "generated":
            raise ValueError("手动故障模拟仅适用于内置仿真模式。")
        self.simulator.set_fault(fault)
        return {"simulated_fault": fault}

    def analyze(self) -> Dict[str, str]:
        if self.mode == "generated":
            with self.lock:
                snapshot = self.latest
            if snapshot is None:
                snapshot = self.simulator.read()
        else:
            with self.lock:
                snapshot = self.latest
            if snapshot is None:
                snapshot = Snapshot(
                    timestamp=datetime.now().astimezone().isoformat(timespec="seconds"),
                    connected=False,
                    source="OPC UA",
                    readings=[],
                    error="尚未收到 OPC UA 数据。",
                )
        alerts = evaluate(snapshot.readings, self.thresholds)
        result = explain(snapshot.readings, alerts)
        if not snapshot.connected and snapshot.error:
            result["error"] = "{} {}".format(snapshot.error, result["error"]).strip()
        return result

    def chat(self, prompt: str) -> Dict[str, object]:
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("请输入要查询的问题。")
        prompt = prompt.strip()
        if len(prompt) > 1000:
            raise ValueError("问题不能超过 1000 个字符。")

        reason = inspect_prompt(prompt)
        if reason:
            self.history.record_security_event(prompt, reason)
            return {
                "blocked": True,
                "reason": reason,
                "text": "该问题触发安全规则，未执行查询或发送给 AI。",
            }

        return answer_question(prompt, self._current_data)

    def _current_data(self) -> Dict[str, object]:
        with self.lock:
            snapshot = self.latest
            alerts = list(self.latest_alerts)
        if snapshot is None:
            return {
                "connected": False,
                "source": "OPC UA",
                "readings": [],
                "alerts": [],
                "error": "尚未收到 OPC UA 数据。",
            }
        return snapshot.to_dict(alerts)

    def close(self) -> None:
        self.stop_event.set()
        if self.poller is not None:
            self.poller.stop()
        if self.mode == "generated":
            self.poller_thread.join(timeout=3)
        self.notifier.close()
