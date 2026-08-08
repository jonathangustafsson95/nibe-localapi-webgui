import json
import os
import time

import aiosqlite

SCHEMA = """
CREATE TABLE IF NOT EXISTS device_status (
    ts REAL NOT NULL,
    reachable INTEGER NOT NULL,
    aid_mode TEXT,
    smart_mode TEXT,
    error TEXT
);

CREATE TABLE IF NOT EXISTS point_history (
    ts REAL NOT NULL,
    variable_id INTEGER NOT NULL,
    title TEXT,
    value TEXT,
    unit TEXT,
    is_ok INTEGER
);
CREATE INDEX IF NOT EXISTS idx_point_history_var_ts ON point_history(variable_id, ts);

CREATE TABLE IF NOT EXISTS notifications_log (
    ts REAL NOT NULL,
    notification_key TEXT NOT NULL,
    payload TEXT NOT NULL,
    active INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS alert_state (
    key TEXT PRIMARY KEY,
    value TEXT
);
"""


class Store:
    def __init__(self, db_path: str):
        self._db_path = db_path
        self._conn: aiosqlite.Connection | None = None

    async def connect(self) -> None:
        directory = os.path.dirname(self._db_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        self._conn = await aiosqlite.connect(self._db_path)
        await self._conn.executescript(SCHEMA)
        await self._conn.commit()

    async def close(self) -> None:
        if self._conn:
            await self._conn.close()

    async def record_device_status(
        self, reachable: bool, aid_mode: str | None = None, smart_mode: str | None = None, error: str | None = None
    ) -> None:
        await self._conn.execute(
            "INSERT INTO device_status (ts, reachable, aid_mode, smart_mode, error) VALUES (?, ?, ?, ?, ?)",
            (time.time(), int(reachable), aid_mode, smart_mode, error),
        )
        await self._conn.commit()

    async def record_points(self, points: dict) -> None:
        ts = time.time()
        rows = []
        for variable_id, point in points.items():
            datavalue = point.get("datavalue") or {}
            value = datavalue.get("integerValue")
            if value is None:
                value = datavalue.get("stringValue")
            rows.append(
                (
                    ts,
                    int(variable_id),
                    point.get("title"),
                    json.dumps(value),
                    (point.get("metadata") or {}).get("unit"),
                    int(bool(datavalue.get("isOk", True))),
                )
            )
        if rows:
            await self._conn.executemany(
                "INSERT INTO point_history (ts, variable_id, title, value, unit, is_ok) VALUES (?, ?, ?, ?, ?, ?)",
                rows,
            )
            await self._conn.commit()

    async def record_notifications(self, active: dict[str, dict]) -> None:
        ts = time.time()
        rows = [(ts, key, json.dumps(payload), 1) for key, payload in active.items()]
        if rows:
            await self._conn.executemany(
                "INSERT INTO notifications_log (ts, notification_key, payload, active) VALUES (?, ?, ?, ?)",
                rows,
            )
            await self._conn.commit()

    async def get_state(self, key: str) -> str | None:
        cursor = await self._conn.execute("SELECT value FROM alert_state WHERE key = ?", (key,))
        row = await cursor.fetchone()
        return row[0] if row else None

    async def set_state(self, key: str, value: str) -> None:
        await self._conn.execute(
            "INSERT INTO alert_state (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )
        await self._conn.commit()

    async def active_notification_keys(self) -> set[str]:
        state = await self.get_state("active_notifications")
        return set(json.loads(state)) if state else set()

    async def set_active_notification_keys(self, keys: set[str]) -> None:
        await self.set_state("active_notifications", json.dumps(sorted(keys)))

    async def latest_points(self) -> dict:
        cursor = await self._conn.execute(
            "SELECT variable_id, title, value, unit, is_ok, MAX(ts) FROM point_history GROUP BY variable_id"
        )
        rows = await cursor.fetchall()
        return {
            row[0]: {
                "title": row[1],
                "value": json.loads(row[2]) if row[2] else None,
                "unit": row[3],
                "is_ok": bool(row[4]),
                "ts": row[5],
            }
            for row in rows
        }

    async def history(self, variable_id: int, since_ts: float) -> list[dict]:
        cursor = await self._conn.execute(
            "SELECT ts, value FROM point_history WHERE variable_id = ? AND ts >= ? ORDER BY ts",
            (variable_id, since_ts),
        )
        rows = await cursor.fetchall()
        return [{"ts": row[0], "value": json.loads(row[1]) if row[1] else None} for row in rows]

    async def latest_device_status(self) -> dict | None:
        cursor = await self._conn.execute(
            "SELECT ts, reachable, aid_mode, smart_mode, error FROM device_status ORDER BY ts DESC LIMIT 1"
        )
        row = await cursor.fetchone()
        if not row:
            return None
        return {"ts": row[0], "reachable": bool(row[1]), "aid_mode": row[2], "smart_mode": row[3], "error": row[4]}
