from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, List

from core.decision_engine import DecisionResult


class HistoryStore:
    """SQLite-backed storage for scan history."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        return connection

    def _init_db(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS scans (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    verdict TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    source TEXT NOT NULL,
                    report_json TEXT NOT NULL
                )
                """
            )

    def add_scan(
        self,
        timestamp: str,
        file_path: str,
        decision: DecisionResult,
        report_payload: Dict[str, Any],
    ) -> None:
        """Insert one scan record."""
        serialized = json.dumps(report_payload, ensure_ascii=False)

        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO scans (timestamp, file_path, verdict, confidence, source, report_json)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    timestamp,
                    file_path,
                    decision.verdict,
                    decision.confidence,
                    decision.source,
                    serialized,
                ),
            )

    def list_scans(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Return recent scan records."""
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT id, timestamp, file_path, verdict, confidence, source
                FROM scans
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()

        return [dict(row) for row in rows]

    def export_snapshot(self) -> Dict[str, Any]:
        """Return a compact history snapshot."""
        scans = self.list_scans(limit=100)
        return {"count": len(scans), "items": scans}
