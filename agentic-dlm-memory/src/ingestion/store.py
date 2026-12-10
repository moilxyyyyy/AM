"""Append-only JSONL event log plus a versioned SQLite memory store."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from memory.patch_applier import PatchApplyError, apply_edit_patch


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

    def _memory_from_row(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "memory_id": row["memory_id"],
            "version": int(row["version"]),
            "status": row["status"],
            "type": row["type"],
            "subject": row["subject"],
            "relation": row["relation"],
            "object": row["object"],
            "valid_from": row["valid_from"],
            "valid_to": row["valid_to"],
            "confidence": row["confidence"],
            "source_event_ids": json.loads(row["source_event_ids"]),
            "links": json.loads(row["links"]),
        }

    def all_memories(self) -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT * FROM memories ORDER BY memory_id, version")
        return [self._memory_from_row(row) for row in rows]

    def _write_memory(self, memory: dict[str, Any], *, replace: bool) -> None:
        confidence = memory.get("confidence")
        if confidence is not None:
            confidence = float(confidence)
        sql = (
            """
            INSERT OR REPLACE INTO memories (
                memory_id, version, status, type, subject, relation, object,
                valid_from, valid_to, confidence, source_event_ids, links
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """
            if replace
            else """
            INSERT INTO memories (
                memory_id, version, status, type, subject, relation, object,
                valid_from, valid_to, confidence, source_event_ids, links
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """
        )
        self.conn.execute(
            sql,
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
                confidence,
                json.dumps(memory["source_event_ids"], ensure_ascii=False),
                json.dumps(memory["links"], ensure_ascii=False),
            ),
        )

    def apply_patch(self, payload: dict[str, Any], new_events: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Apply a V2 patch in one transaction. The previous rows stay in place."""
        old = self.all_memories()
        new = apply_edit_patch(old, payload, new_events)
        old_by_key = {(memory["memory_id"], memory["version"]): memory for memory in old}
        inserts: list[dict[str, Any]] = []
        updates: list[dict[str, Any]] = []
        for memory in new:
            key = (memory["memory_id"], memory["version"])
            previous = old_by_key.get(key)
            if previous is None:
                inserts.append(memory)
                continue
            if _version_core(previous) != _version_core(memory):
                raise PatchApplyError(f"refusing to rewrite stored version {key}")
            if previous["status"] != memory["status"] or previous["valid_to"] != memory["valid_to"]:
                updates.append(memory)
        if not inserts and not updates:
            return new
        try:
            with self.conn:
                for memory in updates:
                    cursor = self.conn.execute(
                        """
                        UPDATE memories
                        SET status = ?, valid_to = ?
                        WHERE memory_id = ? AND version = ? AND status = 'active'
                        """,
                        (memory["status"], memory["valid_to"], memory["memory_id"], int(memory["version"])),
                    )
                    if cursor.rowcount != 1:
                        raise PatchApplyError(
                            f"version conflict updating {memory['memory_id']} v{memory['version']}"
                        )
                for memory in inserts:
                    self._write_memory(memory, replace=False)
        except PatchApplyError:
            raise
        except sqlite3.Error as exc:
            raise PatchApplyError(f"memory store rejected the patch: {exc}") from exc
        return new

    def close(self) -> None:
        self.conn.close()


def _version_core(memory: dict[str, Any]) -> tuple[Any, ...]:
    return (
        memory["memory_id"],
        int(memory["version"]),
        memory["type"],
        memory["subject"],
        memory["relation"],
        memory["object"],
        memory["valid_from"],
        memory["confidence"],
        tuple(memory["source_event_ids"]),
        json.dumps(memory["links"], ensure_ascii=False, sort_keys=True),
    )
