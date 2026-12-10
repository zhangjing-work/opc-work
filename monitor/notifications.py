import json
import logging
import os
import queue
import threading
import time
from datetime import datetime
from typing import Dict
from urllib.request import Request, urlopen


LOGGER = logging.getLogger(__name__)


class AlertNotifier:
    def __init__(self):
        self.webhooks = {
            "企业微信": os.environ.get("WECHAT_WORK_WEBHOOK_URL", "").strip(),
            "钉钉": os.environ.get("DINGTALK_WEBHOOK_URL", "").strip(),
        }
        self.pending = queue.Queue()
        self.lock = threading.Lock()
        self.last_delivery: Dict[str, str] = {
            "status": "not_configured" if not any(self.webhooks.values()) else "ready",
            "timestamp": "",
            "message": "",
        }
        self.worker = threading.Thread(
            target=self._run, name="alert-notifier", daemon=True
        )
        self.worker.start()

    def notify(self, transition: Dict[str, str]) -> None:
        if any(self.webhooks.values()):
            self.pending.put(dict(transition))

    def status(self) -> Dict[str, object]:
        with self.lock:
            last_delivery = dict(self.last_delivery)
        return {
            "configured_channels": [
                name for name, webhook in self.webhooks.items() if webhook
            ],
            "last_delivery": last_delivery,
        }

    def close(self) -> None:
        self.pending.put(None)
        self.worker.join(timeout=2)

    def _run(self) -> None:
        while True:
            transition = self.pending.get()
            try:
                if transition is None:
                    return
                failures = []
                delivered = []
                for name, webhook in self.webhooks.items():
                    if not webhook:
                        continue
                    for attempt in range(3):
                        try:
                            self._send(name, webhook, transition)
                            delivered.append(name)
                            break
                        except Exception as exc:
                            if attempt == 2:
                                LOGGER.error(
                                    "%s alert delivery failed after retries: %s",
                                    name,
                                    exc,
                                )
                                failures.append("{}：{}".format(name, exc))
                            else:
                                time.sleep(attempt + 1)
                if failures:
                    status = "failed" if not delivered else "partial"
                    message = "；".join(failures)
                else:
                    status = "sent"
                    message = "已推送至：{}".format("、".join(delivered))
                with self.lock:
                    self.last_delivery = {
                        "status": status,
                        "timestamp": datetime.now().astimezone().isoformat(
                            timespec="seconds"
                        ),
                        "message": message,
                    }
            finally:
                self.pending.task_done()

    @staticmethod
    def _send(name: str, webhook: str, transition: Dict[str, str]) -> None:
        verb = "告警恢复" if transition["kind"] == "resolved" else "告警触发"
        text = "{}：{}\n{}".format(
            verb, transition["title"], transition["evidence"]
        )
        if name == "企业微信":
            payload = {"msgtype": "markdown", "markdown": {"content": text}}
        else:
            payload = {
                "msgtype": "markdown",
                "markdown": {"title": text.splitlines()[0], "text": text},
            }
        request = Request(
            webhook,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=5) as response:
            result = json.loads(response.read().decode("utf-8"))
        error_code = result.get("errcode", result.get("errorcode", 0))
        if error_code not in (0, "0"):
            raise RuntimeError("webhook 返回错误码 {}".format(error_code))
