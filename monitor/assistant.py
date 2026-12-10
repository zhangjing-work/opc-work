import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from typing import Dict, List

from monitor.models import Reading
from monitor.rules import rule_summary


def explain(readings: List[Reading], alerts: List[Dict[str, str]]) -> Dict[str, str]:
    base_url = os.environ.get("AI_BASE_URL", "").strip()
    model = os.environ.get("AI_MODEL", "").strip()
    if not base_url or not model:
        return {
            "mode": "rules",
            "text": rule_summary(readings, alerts),
            "error": "未配置 AI 模型服务；当前显示的是规则生成说明。",
        }

    endpoint = base_url.rstrip("/")
    if not endpoint.endswith("/chat/completions"):
        endpoint += "/chat/completions" if endpoint.endswith("/v1") else "/v1/chat/completions"

    evidence = {
        "readings": [reading.to_dict() for reading in readings],
        "rule_alerts": alerts,
    }
    payload = {
        "model": model,
        "temperature": 0.2,
        "messages": [
            {
                "role": "system",
                "content": (
                    "你是只读工业监控助手。只能依据给定测量值和规则告警说明情况，"
                    "不得编造原因、修改阈值或给出设备控制指令。中文回答，简短并明确不确定性。"
                ),
            },
            {"role": "user", "content": json.dumps(evidence, ensure_ascii=False)},
        ],
    }
    headers = {"Content-Type": "application/json"}
    api_key = os.environ.get("AI_API_KEY", "").strip()
    if api_key:
        headers["Authorization"] = "Bearer {}".format(api_key)

    request = Request(
        endpoint,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urlopen(request, timeout=12) as response:
            result = json.loads(response.read().decode("utf-8"))
        text = result["choices"][0]["message"]["content"]
        if not isinstance(text, str) or not text.strip():
            raise ValueError("模型返回了空内容")
        return {"mode": "ai", "text": text.strip(), "error": ""}
    except (
        HTTPError,
        URLError,
        TimeoutError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
    ) as exc:
        return {
            "mode": "rules",
            "text": rule_summary(readings, alerts),
            "error": "AI 请求失败，已显示规则说明：{}".format(exc),
        }
