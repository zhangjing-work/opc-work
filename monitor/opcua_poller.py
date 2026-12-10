import asyncio
import logging
import math
import threading
from datetime import datetime
from typing import Callable, Dict

from monitor.models import Reading, Snapshot


LOGGER = logging.getLogger(__name__)


class OpcUaPoller:
    def __init__(
        self,
        endpoint: str,
        nodes: Dict[str, Dict[str, str]],
        on_update: Callable[[Snapshot], None],
        interval: float = 2.0,
    ):
        self.endpoint = endpoint
        self.nodes = nodes
        self.on_update = on_update
        self.interval = interval
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self._run, name="opcua-poller", daemon=True)

    def start(self) -> None:
        self.thread.start()

    def stop(self) -> None:
        self.stop_event.set()
        self.thread.join(timeout=3)

    def _run(self) -> None:
        try:
            asyncio.run(self._poll())
        except Exception as exc:
            LOGGER.exception("OPC UA polling stopped")
            self.on_update(Snapshot(
                timestamp=datetime.now().astimezone().isoformat(timespec="seconds"),
                connected=False,
                source="OPC UA",
                readings=[],
                error="OPC UA 客户端启动失败：{}".format(exc),
            ))

    async def _poll(self) -> None:
        try:
            from asyncua import Client
        except ImportError as exc:
            raise RuntimeError(
                "未安装 asyncua。请先运行 python -m pip install -r requirements.txt"
            ) from exc

        while not self.stop_event.is_set():
            try:
                async with Client(url=self.endpoint) as client:
                    nodes = {
                        name: (client.get_node(config["node_id"]), config.get("unit", ""))
                        for name, config in self.nodes.items()
                    }
                    while not self.stop_event.is_set():
                        readings = []
                        for name, (node, unit) in nodes.items():
                            try:
                                value = await node.read_value()
                            except Exception as exc:
                                LOGGER.warning("OPC UA node %s read failed: %s", name, exc)
                                readings.append(Reading(name, None, unit, quality="bad"))
                                continue
                            if isinstance(value, bool):
                                pass
                            elif isinstance(value, (int, float)) and math.isfinite(value):
                                value = float(value)
                            elif isinstance(value, str) and value.strip():
                                value = value.strip()
                            else:
                                LOGGER.warning("OPC UA node %s returned invalid data", name)
                                readings.append(Reading(name, value, unit, quality="bad"))
                                continue
                            readings.append(Reading(name, value, unit))
                        self.on_update(Snapshot(
                            timestamp=datetime.now().astimezone().isoformat(timespec="seconds"),
                            connected=True,
                            source="OPC UA",
                            readings=readings,
                        ))
                        await asyncio.sleep(self.interval)
            except Exception as exc:
                if self.stop_event.is_set():
                    break
                LOGGER.warning("OPC UA connection/read failed: %s", exc)
                self.on_update(Snapshot(
                    timestamp=datetime.now().astimezone().isoformat(timespec="seconds"),
                    connected=False,
                    source="OPC UA",
                    readings=[],
                    error="OPC UA 连接或读取失败：{}".format(exc),
                ))
                await asyncio.sleep(3.0)
