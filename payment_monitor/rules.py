"""Run the SQL rules and store new alerts.

Each file in rules/ is one SELECT that returns transaction_id, card_id and
details. Adding a rule means adding a .sql file; no Python changes.
"""

import sqlite3
from dataclasses import asdict, dataclass
from pathlib import Path

RULES_DIR = Path(__file__).with_name("rules")


@dataclass(frozen=True)
class Thresholds:
    high_amount_multiplier: float = 5.0
    min_history: int = 20
    burst_count: int = 3
    burst_window_seconds: int = 600
    velocity_count: int = 5
    velocity_window_seconds: int = 3600
    mismatch_min_amount: float = 100.0
    duplicate_window_seconds: int = 120


@dataclass(frozen=True)
class Alert:
    rule: str
    transaction_id: int
    card_id: int
    details: str


def rule_names() -> list[str]:
    return sorted(p.stem for p in RULES_DIR.glob("*.sql"))


def find(conn: sqlite3.Connection, rule: str, thresholds: Thresholds) -> list[Alert]:
    sql = (RULES_DIR / f"{rule}.sql").read_text(encoding="utf-8")
    params = {k: v for k, v in asdict(thresholds).items() if f":{k}" in sql}
    rows = conn.execute(sql, params).fetchall()
    return [Alert(rule, row["transaction_id"], row["card_id"], row["details"]) for row in rows]


def check(conn: sqlite3.Connection, thresholds: Thresholds = Thresholds()) -> list[Alert]:
    """Run every rule; return only alerts that were not stored before."""
    new_alerts = []
    with conn:
        for rule in rule_names():
            for alert in find(conn, rule, thresholds):
                cursor = conn.execute(
                    "INSERT OR IGNORE INTO alerts (rule, transaction_id, card_id, details) "
                    "VALUES (?, ?, ?, ?)",
                    (alert.rule, alert.transaction_id, alert.card_id, alert.details),
                )
                if cursor.rowcount:
                    new_alerts.append(alert)
    return new_alerts
