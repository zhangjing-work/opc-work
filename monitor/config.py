import json
import os
from pathlib import Path
from typing import Any, Dict


DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent.parent / "config.json"


def load_config() -> Dict[str, Any]:
    path = Path(os.environ.get("MONITOR_CONFIG", str(DEFAULT_CONFIG_PATH)))
    try:
        with path.open("r", encoding="utf-8") as config_file:
            config = json.load(config_file)
    except OSError as exc:
        raise RuntimeError("无法读取配置文件 {}：{}".format(path, exc)) from exc
    except json.JSONDecodeError as exc:
        raise RuntimeError("配置文件 {} 不是有效 JSON：{}".format(path, exc)) from exc

    if not isinstance(config, dict):
        raise ValueError("配置文件顶层必须是 JSON 对象。")
    mode = os.environ.get("MONITOR_MODE", config.get("mode", "generated")).strip().lower()
    if mode not in ("generated", "opcua"):
        raise ValueError("mode 必须是 generated 或 opcua。")
    config["mode"] = mode

    opcua = config.setdefault("opcua", {})
    if not isinstance(opcua, dict):
        raise ValueError("opcua 配置必须是 JSON 对象。")
    if os.environ.get("OPC_ENDPOINT"):
        opcua["endpoint"] = os.environ["OPC_ENDPOINT"].strip()
    if os.environ.get("OPC_NODES_JSON"):
        try:
            opcua["nodes"] = json.loads(os.environ["OPC_NODES_JSON"])
        except json.JSONDecodeError as exc:
            raise ValueError("OPC_NODES_JSON 不是有效 JSON：{}".format(exc)) from exc

    if mode == "opcua":
        if not opcua.get("endpoint"):
            raise ValueError("opcua 模式必须在 config.json 中设置 opcua.endpoint。")
        nodes = opcua.get("nodes")
        if not isinstance(nodes, dict) or not nodes:
            raise ValueError("opcua 模式必须在 config.json 中配置至少一个 opcua.nodes 节点。")
        for name, node in nodes.items():
            if not isinstance(node, dict):
                raise ValueError("OPC UA 节点 {!r} 配置必须是对象。".format(name))
            node_id = node.get("node_id")
            if not isinstance(node_id, str) or not node_id.strip():
                raise ValueError(
                    "OPC UA 节点 {!r} 缺少 node_id；请从 Prosys 的地址空间复制实际 NodeId。".format(
                        name
                    )
                )

    thresholds = config.get("thresholds", {})
    if not isinstance(thresholds, dict):
        raise ValueError("thresholds 配置必须是 JSON 对象。")
    for name, limits in thresholds.items():
        if not isinstance(limits, dict):
            raise ValueError("阈值 {!r} 配置必须是 JSON 对象。".format(name))
    config["thresholds"] = thresholds
    return config
