import json
import unittest
from unittest.mock import MagicMock, patch

from monitor.notifications import AlertNotifier


class NotificationTests(unittest.TestCase):
    def test_dingtalk_alert_uses_markdown_webhook_payload(self):
        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = b'{"errcode": 0}'
        transition = {
            "kind": "raised",
            "title": "机房温度偏高",
            "evidence": "82 °C",
        }

        with patch("monitor.notifications.urlopen", return_value=response) as send:
            AlertNotifier._send("钉钉", "https://example.invalid/webhook", transition)

        request = send.call_args.args[0]
        payload = json.loads(request.data.decode("utf-8"))
        self.assertEqual(payload["msgtype"], "markdown")
        self.assertIn("告警触发", payload["markdown"]["text"])
        self.assertIn("82 °C", payload["markdown"]["text"])

    def test_webhook_error_response_is_not_reported_as_success(self):
        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = b'{"errcode": 310000, "errmsg": "invalid"}'

        with patch("monitor.notifications.urlopen", return_value=response):
            with self.assertRaisesRegex(RuntimeError, "310000"):
                AlertNotifier._send(
                    "钉钉",
                    "https://example.invalid/webhook",
                    {"kind": "raised", "title": "告警", "evidence": "证据"},
                )


if __name__ == "__main__":
    unittest.main()
