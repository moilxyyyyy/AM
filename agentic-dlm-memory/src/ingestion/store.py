"""Append-only JSONL event log plus a versioned SQLite memory store."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any


class MemoryStore:
    def __init__(self, sqlite_path: str | Path, jsonl_path: str | Path) -> None:
        self.sqlite_path = Path(sqlite_path)
        self.jsonl_path = Path(jsonl_path)
        self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
        self.jsonl_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.sqlite_path)
        self.conn.row_factory = sqlite3.Row
        self._init_db()
        self._seen_events = {
            row["event_id"] for row in self.conn.execute("SELECT event_id FROM events")
        }

    def _init_db(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS events (
                event_id TEXT PRIMARY KEY,
                trajectory_id TEXT,
                timestamp TEXT,
                actor TEXT,
                action TEXT,
                observation TEXT,
                result TEXT,
                task_id TEXT,
                text TEXT
            );
            CREATE TABLE IF NOT EXISTS memories (
                memory_id TEXT,
                version INTEGER,
                status TEXT,
                type TEXT,
                subject TEXT,
                relation TEXT,
                object TEXT,
                valid_from TEXT,
                valid_to TEXT,
                confidence REAL,
                source_event_ids TEXT,
                links TEXT,
                PRIMARY KEY (memory_id, version)
            );
            """
        )
        self.conn.commit()

    def add_events(self, events: list[dict[str, Any]]) -> int:
        wrote = 0
        with self.jsonl_path.open("a", encoding="utf-8") as handle:
            for event in events:
                event_id = event["event_id"]
                if event_id in self._seen_events:
                    continue
                self.conn.execute(
                    """
                    INSERT INTO events (
                        event_id, trajectory_id, timestamp, actor, action,
                        observation, result, task_id, text
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        event_id,
                        event.get("trajectory_id"),
                        event.get("timestamp"),
                        event.get("actor"),
                        event.get("action"),
                        json.dumps(event.get("observation"), ensure_ascii=False),
                        event.get("result"),
                        event.get("task_id"),
                        event.get("text"),
                    ),
                )
                handle.write(json.dumps(event, ensure_ascii=False, sort_keys=True) + "\n")
                self._seen_events.add(event_id)
                wrote += 1
        self.conn.commit()
        return wrote

    def add_memories(self, memories: list[dict[str, Any]]) -> int:
        wrote = 0
        for memory in memories:
            self.conn.execute(
                """
                INSERT OR REPLACE INTO memories (
                    memory_id, version, status, type, subject, relation, object,
                    valid_from, valid_to, confidence, source_event_ids, links
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    memory["memory_id"],
                    int(memory["version"]),
                    memory["status"],
                    memory["type"],
                    memory["subject"],
                    memory["relation"],
                    memory["object"],
                    memory["valid_from"],
                    memory["valid_to"],
                    float(memory["confidence"]),
                    json.dumps(memory["source_event_ids"], ensure_ascii=False),
                    json.dumps(memory["links"], ensure_ascii=False),
                ),
            )
            wrote += 1
        self.conn.commit()
        return wrote

    def event_ids(self) -> set[str]:
        return set(self._seen_events)

    def active_memories(self) -> list[sqlite3.Row]:
        return list(self.conn.execute("SELECT * FROM memories WHERE status = 'active'"))

    def close(self) -> None:
        self.conn.close()
