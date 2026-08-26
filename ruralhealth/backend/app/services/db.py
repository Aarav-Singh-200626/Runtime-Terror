"""
Minimal SQLite persistence for completed-request history / analytics so the
demo has a durable record across restarts, while hot simulation state stays
in memory for speed (see state.py docstring). Swapping to PostgreSQL later
only requires changing the connection string + a couple of dialect-specific
statements (e.g. AUTOINCREMENT -> SERIAL) - the table shapes are portable.
"""

import sqlite3
import os
import json

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "healthcare.db")


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_conn()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS completed_requests (
            id TEXT PRIMARY KEY,
            village_node TEXT,
            urgency TEXT,
            specialty_required TEXT,
            assigned_hospital TEXT,
            assigned_ambulance TEXT,
            eta_minutes REAL,
            wait_minutes REAL,
            sla_minutes INTEGER,
            sla_violated INTEGER,
            completed_at TEXT
        )
    """)
    conn.commit()
    conn.close()


def persist_completed_request(record: dict):
    conn = get_conn()
    conn.execute("""
        INSERT OR REPLACE INTO completed_requests
        (id, village_node, urgency, specialty_required, assigned_hospital,
         assigned_ambulance, eta_minutes, wait_minutes, sla_minutes,
         sla_violated, completed_at)
        VALUES (:id, :village_node, :urgency, :specialty_required, :assigned_hospital,
                :assigned_ambulance, :eta_minutes, :wait_minutes, :sla_minutes,
                :sla_violated, :completed_at)
    """, record)
    conn.commit()
    conn.close()


def fetch_history(limit=200):
    conn = get_conn()
    rows = conn.execute("SELECT * FROM completed_requests ORDER BY completed_at DESC LIMIT ?",
                         (limit,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]
