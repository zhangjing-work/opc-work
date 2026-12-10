from typing import Any, Dict, List

from monitor.models import Reading


THRESHOLDS = {
    "temperature": {"high": 80.0, "unit": "°C"},
    "pressure": {"low": 0.5, "high": 1.5, "unit": "bar"},
}

DISPLAY_NAMES = {
    "temperature": "机房温度",
    "humidity": "机房湿度",
    "ups_voltage": "UPS 电压",
    "server_1_online": "服务器 1",
    "server_2_online": "服务器 2",
    "server_3_online": "服务器 3",
    "server_4_online": "服务器 4",
}


def evaluate(
    readings: List[Reading],
    thresholds: Dict[str, Dict[str, Any]] = THRESHOLDS,
) -> List[Dict[str, str]]:
    alerts = []
    for reading in readings:
        display_name = DISPLAY_NAMES.get(reading.name, reading.name)
        if reading.quality != "good":
            alerts.append({
                "level": "warning",
                "title": "{}通讯中断".format(display_name),
                "evidence": "当前数据质量为 {}，请检查传感器连接".format(
                    reading.quality
                ),
            })
            continue

        limits = thresholds.get(reading.name)
        if limits is None:
            continue
        offline_values = limits.get("offline_values", [])
        normalized_value = (
            reading.value.strip().lower()
            if isinstance(reading.value, str)
            else reading.value
        )
        normalized_offline_values = [
            item.strip().lower() if isinstance(item, str) else item
            for item in offline_values
        ]
        if normalized_value in normalized_offline_values:
            alerts.append({
                "level": "warning",
                "title": "{}离线".format(display_name),
                "evidence": "当前状态为 {}".format(reading.value),
            })
            continue
        if isinstance(reading.value, bool) or not isinstance(reading.value, (int, float)):
            continue
        if "high" in limits and reading.value > limits["high"]:
            alerts.append({
                "level": "warning",
                "title": "{}偏高".format(display_name),
                "evidence": "{:.2f} {}，超过上限 {:.2f} {}".format(
                    reading.value, reading.unit, limits["high"], reading.unit
                ),
            })
        elif "low" in limits and reading.value < limits["low"]:
            alerts.append({
                "level": "warning",
                "title": "{}偏低".format(display_name),
                "evidence": "{:.2f} {}，低于下限 {:.2f} {}".format(
                    reading.value, reading.unit, limits["low"], reading.unit
                ),
            })
    return alerts


def rule_summary(readings: List[Reading], alerts: List[Dict[str, str]]) -> str:
    if not readings:
        return "当前没有可用监控数据，无法判断设备状态。请检查连接和节点配置。"
    if not alerts:
        return "当前监控数据在已配置阈值范围内。请继续观察，阈值应由实验室人员确认。"
    details = "；".join(
        "{}（{}）".format(alert["title"], alert["evidence"]) for alert in alerts
    )
    return "发现 {} 项需要关注：{}。建议按实验室流程核实现场状态；本助手不控制设备。".format(
        len(alerts), details
    )
