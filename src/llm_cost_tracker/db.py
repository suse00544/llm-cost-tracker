"""
SQLite database operations for storing and querying LLM API call records.
"""

import sqlite3
import os
from datetime import datetime, date, timezone
from pathlib import Path
from typing import Optional

DEFAULT_DB_DIR = Path.home() / ".llm-costs"
DEFAULT_DB_PATH = DEFAULT_DB_DIR / "costs.db"

_CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS calls (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    input_tokens INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL,
    cost_usd REAL,
    metadata TEXT,
    session_id TEXT
);
"""

_CREATE_INDEX_SQL = """
CREATE INDEX IF NOT EXISTS idx_calls_timestamp ON calls(timestamp);
CREATE INDEX IF NOT EXISTS idx_calls_model ON calls(model);
CREATE INDEX IF NOT EXISTS idx_calls_provider ON calls(provider);
"""

_CREATE_BUDGET_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS budget (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    monthly_limit_usd REAL,
    alert_threshold REAL DEFAULT 0.8
);
"""


def get_db_path() -> Path:
    """Get the database path, respecting LLM_COST_DB env var."""
    env_path = os.environ.get("LLM_COST_DB")
    if env_path:
        return Path(env_path)
    return DEFAULT_DB_PATH


def get_connection(db_path: Optional[Path] = None) -> sqlite3.Connection:
    """Get a database connection, creating the DB and tables if needed."""
    if db_path is None:
        db_path = get_db_path()

    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(_CREATE_TABLE_SQL + _CREATE_INDEX_SQL + _CREATE_BUDGET_TABLE_SQL)
    return conn


def insert_call(
    conn: sqlite3.Connection,
    provider: str,
    model: str,
    input_tokens: int,
    output_tokens: int,
    cost_usd: Optional[float] = None,
    metadata: Optional[str] = None,
    session_id: Optional[str] = None,
    timestamp: Optional[str] = None,
) -> int:
    """Insert a new API call record. Returns the row ID."""
    if timestamp is None:
        timestamp = datetime.now(timezone.utc).isoformat()

    cursor = conn.execute(
        """
        INSERT INTO calls (timestamp, provider, model, input_tokens, output_tokens, cost_usd, metadata, session_id)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (timestamp, provider, model, input_tokens, output_tokens, cost_usd, metadata, session_id),
    )
    conn.commit()
    return cursor.lastrowid


def query_calls(
    conn: sqlite3.Connection,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    provider: Optional[str] = None,
    model: Optional[str] = None,
) -> list[sqlite3.Row]:
    """Query call records with optional filters."""
    conditions = []
    params = []

    if start_date:
        conditions.append("timestamp >= ?")
        params.append(start_date)
    if end_date:
        conditions.append("timestamp < ?")
        params.append(end_date)
    if provider:
        conditions.append("provider = ?")
        params.append(provider)
    if model:
        conditions.append("model = ?")
        params.append(model)

    where_clause = " WHERE " + " AND ".join(conditions) if conditions else ""
    query = f"SELECT * FROM calls{where_clause} ORDER BY timestamp DESC"

    return conn.execute(query, params).fetchall()


def aggregate_costs(
    conn: sqlite3.Connection,
    group_by: str = "date",
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> list[dict]:
    """
    Aggregate costs grouped by date, model, or provider.

    group_by: "date", "model", "provider"
    """
    if group_by == "date":
        group_expr = "DATE(timestamp)"
        select_label = "DATE(timestamp) as label"
    elif group_by == "model":
        group_expr = "model"
        select_label = "model as label"
    elif group_by == "provider":
        group_expr = "provider"
        select_label = "provider as label"
    else:
        raise ValueError(f"Invalid group_by: {group_by}")

    conditions = []
    params = []
    if start_date:
        conditions.append("timestamp >= ?")
        params.append(start_date)
    if end_date:
        conditions.append("timestamp < ?")
        params.append(end_date)

    where_clause = " WHERE " + " AND ".join(conditions) if conditions else ""

    query = f"""
        SELECT {select_label},
               COUNT(*) as call_count,
               SUM(input_tokens) as total_input_tokens,
               SUM(output_tokens) as total_output_tokens,
               SUM(cost_usd) as total_cost
        FROM calls{where_clause}
        GROUP BY {group_expr}
        ORDER BY {group_expr}
    """

    rows = conn.execute(query, params).fetchall()
    return [dict(row) for row in rows]


def get_total_cost_this_month(conn: sqlite3.Connection) -> float:
    """Get total cost for the current month."""
    now = datetime.now(timezone.utc)
    start = f"{now.year}-{now.month:02d}-01"
    row = conn.execute(
        "SELECT COALESCE(SUM(cost_usd), 0) as total FROM calls WHERE timestamp >= ?",
        (start,),
    ).fetchone()
    return row["total"]


def get_budget(conn: sqlite3.Connection) -> Optional[dict]:
    """Get the budget configuration."""
    row = conn.execute("SELECT * FROM budget WHERE id = 1").fetchone()
    if row:
        return dict(row)
    return None


def set_budget(conn: sqlite3.Connection, monthly_limit: float, alert_threshold: float = 0.8) -> None:
    """Set or update the monthly budget."""
    conn.execute(
        """
        INSERT INTO budget (id, monthly_limit_usd, alert_threshold)
        VALUES (1, ?, ?)
        ON CONFLICT(id) DO UPDATE SET monthly_limit_usd = ?, alert_threshold = ?
        """,
        (monthly_limit, alert_threshold, monthly_limit, alert_threshold),
    )
    conn.commit()


def reset_db(conn: sqlite3.Connection) -> None:
    """Drop and recreate all tables. Use with caution."""
    conn.executescript("""
        DROP TABLE IF EXISTS calls;
        DROP TABLE IF EXISTS budget;
    """)
    conn.executescript(_CREATE_TABLE_SQL + _CREATE_INDEX_SQL + _CREATE_BUDGET_TABLE_SQL)
    conn.commit()
