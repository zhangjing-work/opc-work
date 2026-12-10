import csv
import io
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterator, List, Optional

from monitor.models import Snapshot


DEFAULT_DATABASE_PATH = Path(__file__).resolve().parent.parent / "data" / "monitor.sqlite3"


def _duration_seconds(started_at: str, ended_at: Optional[str] = None) -> float:
    start = datetime.fromisoformat(started_at)
    end = datetime.fromisoformat(ended_at) if ended_at else datetime.now(start.tzinfo)
    return max(0.0, (end - start).total_seconds())


class HistoryStore:
    def __init__(self, path: Optional[Path] = None):
        self.path = Path(path or DEFAULT_DATABASE_PATH)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    connected INTEGER NOT NULL,
                    source TEXT NOT NULL,
                    readings_json TEXT NOT NULL,
                    alerts_json TEXT NOT NULL,
                    error TEXT
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS alert_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    evidence TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    ended_at TEXT
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS security_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    prompt TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS one_active_event_per_title
                ON alert_events(title) WHERE ended_at IS NULL
                """
            )

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(str(self.path), timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection = self._connect()
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def record(
        self, snapshot: Snapshot, alerts: List[Dict[str, str]]
    ) -> List[Dict[str, str]]:
        timestamp = snapshot.timestamp
        current_alerts = {alert["title"]: alert for alert in alerts}
        transitions = []
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO snapshots
                    (timestamp, connected, source, readings_json, alerts_json, error)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    timestamp,
                    int(snapshot.connected),
                    snapshot.source,
                    json.dumps(
                        [reading.to_dict() for reading in snapshot.readings],
                        ensure_ascii=False,
                    ),
                    json.dumps(alerts, ensure_ascii=False),
                    snapshot.error,
                ),
            )
            active_rows = connection.execute(
                "SELECT id, title FROM alert_events WHERE ended_at IS NULL"
            ).fetchall()
            active_titles = {row["title"]: row["id"] for row in active_rows}

            for title, alert in current_alerts.items():
                if title not in active_titles:
                    connection.execute(
                        """
                        INSERT INTO alert_events(title, evidence, started_at)
                        VALUES (?, ?, ?)
                        """,
                        (title, alert["evidence"], timestamp),
                    )
                    transitions.append({
                        "kind": "raised",
                        "title": title,
                        "evidence": alert["evidence"],
                    })
                else:
                    connection.execute(
                        "UPDATE alert_events SET evidence = ? WHERE id = ?",
                        (alert["evidence"], active_titles[title]),
                    )

            for title, event_id in active_titles.items():
                if title not in current_alerts:
                    connection.execute(
                        "UPDATE alert_events SET ended_at = ? WHERE id = ?",
                        (timestamp, event_id),
                    )
                    transitions.append({
                        "kind": "resolved",
                        "title": title,
                        "evidence": "告警已恢复",
                    })
        return transitions

    def record_security_event(self, prompt: str, reason: str) -> None:
        timestamp = datetime.now().astimezone().isoformat(timespec="seconds")
        with self._connection() as connection:
            connection.execute(
                "INSERT INTO security_events(timestamp, reason, prompt) VALUES (?, ?, ?)",
                (timestamp, reason, prompt[:1000]),
            )

    def list_security_events(self, limit: int = 50) -> List[Dict[str, str]]:
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT timestamp, reason, prompt FROM security_events
                ORDER BY id DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            {
                "timestamp": row["timestamp"],
                "reason": row["reason"],
                "prompt": row["prompt"],
            }
            for row in rows
        ]

    def list_snapshots(self, limit: int = 50) -> List[Dict[str, object]]:
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT timestamp, connected, source, readings_json, alerts_json, error
                FROM snapshots ORDER BY id DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            {
                "timestamp": row["timestamp"],
                "connected": bool(row["connected"]),
                "source": row["source"],
                "readings": json.loads(row["readings_json"]),
                "alerts": json.loads(row["alerts_json"]),
                "error": row["error"],
            }
            for row in rows
        ]

    def list_alert_events(self, limit: int = 50) -> List[Dict[str, object]]:
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT title, evidence, started_at, ended_at
                FROM alert_events ORDER BY id DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            {
                "title": row["title"],
                "evidence": row["evidence"],
                "started_at": row["started_at"],
                "ended_at": row["ended_at"],
                "duration_seconds": _duration_seconds(
                    row["started_at"], row["ended_at"]
                ),
            }
            for row in rows
        ]

    def export_snapshots_csv(self) -> str:
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow([
            "timestamp", "connected", "source", "reading", "value", "unit",
            "quality", "alerts", "error",
        ])
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT timestamp, connected, source, readings_json, alerts_json, error
                FROM snapshots ORDER BY id
                """
            ).fetchall()
        for row in rows:
            readings = json.loads(row["readings_json"])
            alert_text = "；".join(
                "{}：{}".format(alert["title"], alert["evidence"])
                for alert in json.loads(row["alerts_json"])
            )
            if not readings:
                writer.writerow([
                    row["timestamp"], bool(row["connected"]), row["source"],
                    "", "", "", "", alert_text, row["error"] or "",
                ])
                continue
            for reading in readings:
                writer.writerow([
                    row["timestamp"], bool(row["connected"]), row["source"],
                    reading["name"], reading["value"], reading["unit"],
                    reading["quality"], alert_text, row["error"] or "",
                ])
        return output.getvalue()

    def export_alerts_csv(self) -> str:
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(["title", "evidence", "started_at", "ended_at", "duration_seconds"])
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT title, evidence, started_at, ended_at
                FROM alert_events ORDER BY id
                """
            ).fetchall()
        for row in rows:
            writer.writerow([
                row["title"],
                row["evidence"],
                row["started_at"],
                row["ended_at"] or "",
                round(_duration_seconds(row["started_at"], row["ended_at"]), 2),
            ])
        return output.getvalue()
