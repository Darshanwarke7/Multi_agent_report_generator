"""
Simple SQLite storage for past report runs (history feature).
"""

import sqlite3
import json
from datetime import datetime

DB_PATH = "history.db"


def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            topic TEXT NOT NULL,
            report_markdown TEXT NOT NULL,
            sources TEXT,
            input_tokens INTEGER,
            output_tokens INTEGER,
            estimated_cost_usd REAL,
            created_at TEXT
        )
    """)
    conn.commit()
    conn.close()


def save_report(result):
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """INSERT INTO reports
           (topic, report_markdown, sources, input_tokens, output_tokens, estimated_cost_usd, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (
            result["topic"],
            result["report_markdown"],
            json.dumps(result["sources"]),
            result["total_input_tokens"],
            result["total_output_tokens"],
            result["estimated_cost_usd"],
            datetime.now().isoformat(timespec="seconds"),
        ),
    )
    conn.commit()
    report_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    conn.close()
    return report_id


def get_all_reports():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT id, topic, estimated_cost_usd, created_at FROM reports ORDER BY id DESC"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_report(report_id):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    row = conn.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
    conn.close()
    return dict(row) if row else None
