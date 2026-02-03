import os
import sqlite3
import threading
from typing import Dict, List, Optional


class ChatStorage:
    def __init__(self, db_path: str):
        self._db_path = db_path
        self._lock = threading.Lock()
        folder = os.path.dirname(db_path)
        if folder:
            os.makedirs(folder, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._db_path, check_same_thread=False)

    def _init_db(self) -> None:
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS messages (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        ts TEXT NOT NULL,
                        sender TEXT NOT NULL,
                        recipient TEXT NOT NULL,
                        message TEXT NOT NULL
                    );
                    """
                )
                conn.execute("CREATE INDEX IF NOT EXISTS idx_messages_id ON messages(id);")
                conn.commit()
            finally:
                conn.close()

    def save_message(self, ts: str, sender: str, recipient: str, message: str) -> None:
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    "INSERT INTO messages (ts, sender, recipient, message) VALUES (?, ?, ?, ?)",
                    (ts, sender, recipient, message),
                )
                conn.commit()
            finally:
                conn.close()

    def history_global(self, limit: int) -> List[Dict[str, str]]:
        limit = max(1, min(int(limit), 200))
        with self._lock:
            conn = self._connect()
            conn.row_factory = sqlite3.Row
            try:
                rows = conn.execute(
                    """
                    SELECT ts, sender, recipient, message
                    FROM messages
                    ORDER BY id DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
                items = [dict(r) for r in rows]
                items.reverse()
                return items
            finally:
                conn.close()

    def history_between(self, a: str, b: str, limit: int) -> List[Dict[str, str]]:
        limit = max(1, min(int(limit), 200))
        with self._lock:
            conn = self._connect()
            conn.row_factory = sqlite3.Row
            try:
                rows = conn.execute(
                    """
                    SELECT ts, sender, recipient, message
                    FROM messages
                    WHERE
                        (sender = ? AND recipient = ?) OR
                        (sender = ? AND recipient = ?)
                    ORDER BY id DESC
                    LIMIT ?
                    """,
                    (a, b, b, a, limit),
                ).fetchall()
                items = [dict(r) for r in rows]
                items.reverse()
                return items
            finally:
                conn.close()

    def history(self, me: str, other: Optional[str], limit: int) -> List[Dict[str, str]]:
        if other and other != "*":
            return self.history_between(me, other, limit)
        return self.history_global(limit)
