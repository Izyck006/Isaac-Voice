"""Transactional durable local records. Bodies and secrets are never logged."""
import json
import sqlite3
from pathlib import Path


class Store:
    def __init__(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, timeout=5)
        self.db.row_factory = sqlite3.Row
        self.db.executescript('''
            PRAGMA journal_mode=WAL;
            PRAGMA foreign_keys=ON;
            CREATE TABLE IF NOT EXISTS records (
                kind TEXT NOT NULL, id TEXT NOT NULL, value TEXT NOT NULL,
                PRIMARY KEY(kind,id));
            PRAGMA user_version=1;
        ''')

    def get(self, kind, key, default=None):
        row = self.db.execute("SELECT value FROM records WHERE kind=? AND id=?", (kind, key)).fetchone()
        return json.loads(row[0]) if row else default

    def put(self, kind, key, value):
        with self.db:
            self.db.execute("INSERT INTO records VALUES (?,?,?) ON CONFLICT(kind,id) DO UPDATE SET value=excluded.value",
                            (kind, key, json.dumps(value, ensure_ascii=False)))

    def all(self, kind):
        return [json.loads(row[0]) for row in self.db.execute("SELECT value FROM records WHERE kind=? ORDER BY id", (kind,))]

    def delete(self, kind, key):
        with self.db:
            self.db.execute("DELETE FROM records WHERE kind=? AND id=?", (kind, key))

    def close(self):
        self.db.close()
