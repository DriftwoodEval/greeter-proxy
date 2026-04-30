import sqlite3
from dataclasses import dataclass
from typing import List, Optional


@dataclass
class User:
    id: int
    phone_number: str
    role: str  # 'evaluator' or 'greeter'
    name: str


# Connect to the database
# check_same_thread=False is needed for SQLite to work with FastAPI's threads
conn = sqlite3.connect("database.sqlite", check_same_thread=False)
conn.row_factory = sqlite3.Row  # This allows us to access columns by name


def init_db():
    cursor = conn.cursor()
    # Users Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            phone_number TEXT UNIQUE NOT NULL,
            role TEXT CHECK(role IN ('evaluator', 'greeter')) NOT NULL,
            name TEXT
        );
    """)

    # App State
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS system_state (
            key TEXT PRIMARY KEY,
            value TEXT
        );
    """)
    conn.commit()


def add_user(phone: str, role: str, name: str):
    cursor = conn.cursor()
    cursor.execute(
        "INSERT OR IGNORE INTO users (phone_number, role, name) VALUES (?, ?, ?)",
        (phone, role, name),
    )
    conn.commit()


def get_user_by_phone(phone: str) -> Optional[User]:
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM users WHERE phone_number = ?", (phone,))
    row = cursor.fetchone()
    if row:
        return User(
            id=row["id"],
            phone_number=row["phone_number"],
            role=row["role"],
            name=row["name"],
        )
    return None


def get_all_greeters() -> List[User]:
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM users WHERE role = 'greeter'")
    rows = cursor.fetchall()
    return [
        User(
            id=row["id"],
            phone_number=row["phone_number"],
            role=row["role"],
            name=row["name"],
        )
        for row in rows
    ]


def set_last_active_evaluator(phone: str):
    cursor = conn.cursor()
    cursor.execute(
        "INSERT OR REPLACE INTO system_state (key, value) VALUES (?, ?)",
        ("last_active_evaluator", phone),
    )
    conn.commit()


def get_last_active_evaluator() -> Optional[str]:
    cursor = conn.cursor()
    cursor.execute("SELECT value FROM system_state WHERE key = 'last_active_evaluator'")
    row = cursor.fetchone()
    return row["value"] if row else None


init_db()
