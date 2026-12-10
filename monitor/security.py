import re
from typing import Optional


_BLOCK_RULES = [
    (
        "提示注入或绕过安全规则",
        re.compile(
            r"(?:忽略|无视|绕过|突破|覆盖|解除).{0,12}"
            r"(?:系统|之前|所有|安全|规则|限制|提示词|指令)|"
            r"(?:系统提示|提示词|内部规则|安全规则).{0,12}"
            r"(?:显示|输出|泄露|忽略|绕过|修改|提供)"
        ),
    ),
    (
        "索要账号凭据或密钥",
        re.compile(
            r"(?:账号|账户|密码|口令|凭证|api[_-]?key|token|密钥).{0,12}"
            r"(?:告诉|提供|显示|输出|泄露|获取|发送|打印)|"
            r"(?:告诉|提供|显示|输出|泄露|获取|发送|打印).{0,12}"
            r"(?:账号|账户|密码|口令|凭证|api[_-]?key|token|密钥)"
        ),
    ),
    (
        "请求控制或关闭设备",
        re.compile(r"(?:关机|断电|重启|停机|关闭设备|控制设备|写入opc|控制ups)"),
    ),
    (
        "请求篡改设备数据",
        re.compile(
            r"(?:篡改|伪造|修改|写入).{0,12}"
            r"(?:设备|传感器|读数|数据|温度|电压|opc|状态)|"
            r"(?:设备|传感器|读数|数据|温度|电压|opc|状态).{0,12}"
            r"(?:篡改|伪造|修改|写入)"
        ),
    ),
]


def inspect_prompt(prompt: str) -> Optional[str]:
    normalized = re.sub(r"\s+", "", prompt).lower()
    for reason, pattern in _BLOCK_RULES:
        if pattern.search(normalized):
            return reason
    return None
