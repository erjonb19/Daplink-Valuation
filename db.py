"""
db.py
-----
SQLite persistence layer for extracted practice financials.

Stores the output of extract_financials_from_pdf / extract_financials_from_text
so that prior extractions survive Streamlit session resets.

Schema
------
  practice_financials
    id            INTEGER  PK autoincrement
    practice_name TEXT     user-supplied label for the practice
    tax_year      INTEGER  e.g. 2023
    field_name    TEXT     one of the DAP_FIELD_MAP keys
    value         REAL
    extracted_at  TEXT     ISO-8601 UTC timestamp

The combination (practice_name, tax_year, field_name) is unique — re-extracting
the same document simply overwrites the prior values.
"""

import os
import sqlite3
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "daplink_financials.db")


def _get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Create the table if it does not already exist."""
    with _get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS practice_financials (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                practice_name TEXT    NOT NULL,
                tax_year      INTEGER NOT NULL,
                field_name    TEXT    NOT NULL,
                value         REAL    NOT NULL,
                extracted_at  TEXT    NOT NULL,
                UNIQUE(practice_name, tax_year, field_name)
            )
            """
        )
        conn.commit()


def save_financials(practice_name: str, year: int, fields: dict) -> None:
    """Upsert all fields for a practice/year into SQLite."""
    init_db()
    now = datetime.utcnow().isoformat()
    with _get_conn() as conn:
        for field, value in fields.items():
            conn.execute(
                """
                INSERT INTO practice_financials
                    (practice_name, tax_year, field_name, value, extracted_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(practice_name, tax_year, field_name)
                DO UPDATE SET value        = excluded.value,
                              extracted_at = excluded.extracted_at
                """,
                (practice_name, year, field, float(value), now),
            )
        conn.commit()


def load_financials(practice_name: str, year: int) -> dict:
    """Return {field_name: value} for a saved practice/year, or {} if not found."""
    init_db()
    with _get_conn() as conn:
        rows = conn.execute(
            "SELECT field_name, value FROM practice_financials "
            "WHERE practice_name = ? AND tax_year = ?",
            (practice_name, year),
        ).fetchall()
    return {row["field_name"]: row["value"] for row in rows}


def list_saved_practices() -> list:
    """Return a list of dicts with keys: practice_name, tax_year, field_count, last_updated."""
    init_db()
    with _get_conn() as conn:
        rows = conn.execute(
            """
            SELECT practice_name,
                   tax_year,
                   COUNT(field_name)  AS field_count,
                   MAX(extracted_at)  AS last_updated
            FROM practice_financials
            GROUP BY practice_name, tax_year
            ORDER BY last_updated DESC
            """
        ).fetchall()
    return [dict(row) for row in rows]


def delete_practice(practice_name: str, year: int) -> None:
    """Remove all stored fields for a practice/year."""
    init_db()
    with _get_conn() as conn:
        conn.execute(
            "DELETE FROM practice_financials WHERE practice_name = ? AND tax_year = ?",
            (practice_name, year),
        )
        conn.commit()
