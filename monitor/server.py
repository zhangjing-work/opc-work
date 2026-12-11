import json
import logging
import os
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from monitor.service import MonitorService


LOGGER = logging.getLogger(__name__)
STATIC_DIR = Path(__file__).parent / "static"


class Handler(BaseHTTPRequestHandler):
    service = None

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/":
            self._send_file(STATIC_DIR / "index.html", "text/html; charset=utf-8")
        elif path == "/api/status":
            self._send_json(self.service.status())
        elif path == "/api/history":
            self._send_history()
        elif path == "/api/security-events":
            self._send_security_events()
        elif path == "/api/history.csv":
            self._send_history_csv(alerts_only=False)
        elif path == "/api/alerts.csv":
            self._send_history_csv(alerts_only=True)
        else:
            self._send_json({"error": "Not found"}, status=404)

    def _send_history(self):
        try:
            query = parse_qs(urlparse(self.path).query)
            limit_value = query.get("limit", ["50"])[0]
            limit = int(limit_value)
            if limit < 1 or limit > 500:
                raise ValueError("limit 必须在 1 到 500 之间")
            self._send_json({
                "snapshots": self.service.history.list_snapshots(limit),
                "alert_events": self.service.history.list_alert_events(limit),
            })
        except ValueError as exc:
            self._send_json({"error": str(exc)}, status=400)
        except (OSError, sqlite3.Error) as exc:
            LOGGER.exception("Failed to read monitor history")
            self._send_json({"error": "读取历史数据失败：{}".format(exc)}, status=500)

    def _send_security_events(self):
        try:
            query = parse_qs(urlparse(self.path).query)
            limit = int(query.get("limit", ["50"])[0])
            if limit < 1 or limit > 500:
                raise ValueError("limit 必须在 1 到 500 之间")
            self._send_json({
                "events": self.service.history.list_security_events(limit),
            })
        except ValueError as exc:
            self._send_json({"error": str(exc)}, status=400)
        except (OSError, sqlite3.Error) as exc:
            LOGGER.exception("Failed to read security event log")
            self._send_json({"error": "读取拦截日志失败：{}".format(exc)}, status=500)

    def _send_history_csv(self, alerts_only):
        try:
            if alerts_only:
                content = self.service.history.export_alerts_csv()
                filename = "alert-events.csv"
            else:
                content = self.service.history.export_snapshots_csv()
                filename = "monitor-history.csv"
            self._send_csv(content, filename)
        except (OSError, sqlite3.Error) as exc:
            LOGGER.exception("Failed to export monitor history")
            self._send_json({"error": "导出历史数据失败：{}".format(exc)}, status=500)

    def _send_csv(self, content, filename):
        data = content.encode("utf-8-sig")
        self.send_response(200)
        self.send_header("Content-Type", "text/csv; charset=utf-8")
        self.send_header(
            "Content-Disposition", 'attachment; filename="{}"'.format(filename)
        )
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        path = urlparse(self.path).path
        if path not in ("/api/analyze", "/api/chat", "/api/simulate"):
            self._send_json({"error": "Not found"}, status=404)
            return
        if path == "/api/analyze":
            self._send_json(self.service.analyze())
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 1 or length > 8192:
                raise ValueError("请求正文长度无效或超过限制。")
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(body, dict):
                raise ValueError("请求正文必须是 JSON 对象。")
            if path == "/api/simulate":
                self._send_json(self.service.set_simulated_fault(body.get("fault")))
                return
            self._send_json(self.service.chat(body.get("message")))
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            self._send_json({"error": str(exc)}, status=400)

    def _send_file(self, path, content_type):
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _send_json(self, payload, status=200):
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format_string, *args):
        LOGGER.info("%s - %s", self.address_string(), format_string % args)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    service = MonitorService()
    Handler.service = service
    server = None
    port = int(os.environ.get("MONITOR_PORT", "8765"))
    try:
        server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        print("监控 AI 助手已启动：http://127.0.0.1:{}/".format(port))
        print("当前模式：{}".format(service.mode))
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n正在退出……")
    finally:
        service.close()
        if server is not None:
            server.server_close()


if __name__ == "__main__":
    main()
