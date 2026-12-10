import json
import os
import re
from typing import Callable, Dict, List, Optional
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


_DEVICE_NAMES = {
    "temperature": "机房温度",
    "humidity": "机房湿度",
    "ups_voltage": "UPS 电压",
    "server_1_online": "服务器 1",
    "server_2_online": "服务器 2",
    "server_3_online": "服务器 3",
    "server_4_online": "服务器 4",
}
_SERVER_NUMBERS = {
    "1": "server_1_online",
    "一": "server_1_online",
    "2": "server_2_online",
    "二": "server_2_online",
    "3": "server_3_online",
    "三": "server_3_online",
    "4": "server_4_online",
    "四": "server_4_online",
}


def _display_value(value):
    if value is True:
        return "在线"
    if value is False:
        return "离线"
    return str(value)


def local_answer(prompt: str, data: Dict[str, object]) -> str:
    if not data.get("connected"):
        error = data.get("error") or "监控数据源当前未连接。"
        return "当前无法确认设备状态：{} 请检查 OPC UA 连接和节点配置。".format(error)

    readings = data.get("readings", [])
    if not isinstance(readings, list) or not readings:
        return "当前没有可用监控数据，无法判断设备状态。"
    reading_by_name = {
        reading.get("name"): reading
        for reading in readings
        if isinstance(reading, dict)
    }

    server_match = re.search(r"([1-4一二三四])\s*号?\s*服务器", prompt)
    if server_match:
        name = _SERVER_NUMBERS[server_match.group(1)]
        reading = reading_by_name.get(name)
        if reading is None:
            return "{}当前没有可用读数。".format(_DEVICE_NAMES[name])
        return "{}当前{}。数据质量：{}。".format(
            _DEVICE_NAMES[name],
            _display_value(reading.get("value")),
            reading.get("quality", "unknown"),
        )

    if "温度" in prompt and "temperature" in reading_by_name:
        reading = reading_by_name["temperature"]
        answer = "当前机房温度为 {} {}。".format(
            _display_value(reading.get("value")), reading.get("unit", "")
        )
    else:
        answer = "当前机房读数：" + "；".join(
            "{}：{} {}".format(
                _DEVICE_NAMES.get(reading.get("name"), reading.get("name", "设备")),
                _display_value(reading.get("value")),
                reading.get("unit", ""),
            ).strip()
            for reading in readings
            if isinstance(reading, dict)
        ) + "。"

    alerts = data.get("alerts", [])
    if alerts:
        details = "；".join(
            "{}（{}）".format(alert.get("title", "告警"), alert.get("evidence", ""))
            for alert in alerts
            if isinstance(alert, dict)
        )
        return "{}当前有 {} 项告警：{}。".format(answer, len(alerts), details)
    return answer + "当前没有规则告警。"


def _chat_endpoint(base_url: str) -> str:
    endpoint = base_url.rstrip("/")
    if not endpoint.endswith("/chat/completions"):
        endpoint += "/chat/completions" if endpoint.endswith("/v1") else "/v1/chat/completions"
    return endpoint


def _post_completion(
    endpoint: str,
    model: str,
    messages: List[Dict[str, object]],
    tools: Optional[List[Dict[str, object]]] = None,
) -> Dict:
    payload = {"model": model, "temperature": 0.2, "messages": messages}
    if tools is not None:
        payload["tools"] = tools
        payload["tool_choice"] = "required"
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
    with urlopen(request, timeout=12) as response:
        result = json.loads(response.read().decode("utf-8"))
    if not isinstance(result, dict):
        raise ValueError("AI 服务返回格式无效")
    return result


def answer_question(prompt: str, data_tool: Callable[[], Dict[str, object]]) -> Dict[str, str]:
    base_url = os.environ.get("AI_BASE_URL", "").strip()
    model = os.environ.get("AI_MODEL", "").strip()
    if not base_url or not model:
        return {
            "mode": "local-tool",
            "text": local_answer(prompt, data_tool()),
            "error": "未配置 AI 模型服务；已使用本地监控读取工具生成回答。",
        }

    endpoint = _chat_endpoint(base_url)
    system_message = {
        "role": "system",
        "content": (
            "你是只读机房监控助手。必须先调用 get_monitor_data 工具读取当前数据，"
            "再依据工具结果回答用户；不得编造读数、泄露密钥、修改阈值或提供设备控制指令。"
            "用中文简洁回答，并明确告警和数据不确定性。"
        ),
    }
    tool = {
        "type": "function",
        "function": {
            "name": "get_monitor_data",
            "description": "读取当前 OPC UA 或内置仿真机房的设备状态和规则告警",
            "parameters": {
                "type": "object",
                "properties": {},
                "additionalProperties": False,
            },
        },
    }
    try:
        first = _post_completion(endpoint, model, [
            system_message,
            {"role": "user", "content": prompt},
        ], tools=[tool])
        message = first["choices"][0]["message"]
        tool_calls = message.get("tool_calls", [])
        if not tool_calls:
            return {
                "mode": "local-tool",
                "text": local_answer(prompt, data_tool()),
                "error": "AI 未调用监控读取工具；已改用本地数据生成回答。",
            }
        if len(tool_calls) > 3:
            raise ValueError("AI 请求的工具数量超过限制")

        data = data_tool()
        tool_results = []
        for call in tool_calls:
            function = call.get("function", {})
            if function.get("name") != "get_monitor_data":
                raise ValueError("AI 请求了未授权的工具")
            arguments = json.loads(function.get("arguments", "{}"))
            if not isinstance(arguments, dict) or arguments:
                raise ValueError("AI 工具参数无效")
            call_id = call.get("id")
            if not isinstance(call_id, str) or not call_id:
                raise ValueError("AI 工具调用缺少有效标识")
            tool_results.append({
                "role": "tool",
                "tool_call_id": call_id,
                "content": json.dumps(data, ensure_ascii=False),
            })

        follow_up = _post_completion(endpoint, model, [
            system_message,
            {"role": "user", "content": prompt},
            message,
        ] + tool_results)
        text = follow_up["choices"][0]["message"]["content"]
        if not isinstance(text, str) or not text.strip():
            raise ValueError("AI 服务返回了空内容")
        return {"mode": "ai-tool", "text": text.strip(), "error": ""}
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
            "mode": "local-tool",
            "text": local_answer(prompt, data_tool()),
            "error": "AI 请求失败，已使用本地监控读取工具：{}".format(exc),
        }
