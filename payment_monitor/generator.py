"""Synthetic payment traffic for one day, with known suspicious cases mixed in.

Normal traffic is shaped so that it never trips a rule (payments on a card are
at least 16 minutes apart, amounts stay within 0.6–1.5x of the merchant's
usual ticket, the IP country matches the card). Each injected scenario marks
the one transaction that must raise an alert, so tests can check precision
and recall exactly.
"""

import random
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta

MERCHANTS = [  # name, category, typical ticket in EUR
    ("Kava Corner", "cafe", 6),
    ("Pixel Games", "gaming", 25),
    ("Northwind Electronics", "electronics", 320),
    ("Green Basket", "grocery", 45),
    ("CloudBox Hosting", "saas", 15),
    ("Velo Rent", "transport", 12),
    ("Atlas Travel", "travel", 480),
    ("Shelf Books", "books", 22),
]
HOME_COUNTRIES = ["UA"] * 6 + ["PL", "DE", "CZ", "LT"]
MIN_GAP_MINUTES = 16


@dataclass(frozen=True)
class Expected:
    rule: str
    transaction_id: int


def _ts(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%d %H:%M:%S")


def _card_number(rng: random.Random, n: int) -> str:
    return f"{rng.choice(['4149', '5375', '4441', '5168'])} **** **** {n:04d}"


def generate(conn: sqlite3.Connection, day: str = "2026-11-27", seed: int = 42,
             normal_cards: int = 60) -> list[Expected]:
    rng = random.Random(seed)
    start = datetime.fromisoformat(day)
    end = start + timedelta(days=1)

    with conn:
        conn.executemany("INSERT INTO merchants (name, category) VALUES (?, ?)",
                         [(name, cat) for name, cat, _ in MERCHANTS])
        merchant_ids = {row["name"]: row["id"] for row in conn.execute("SELECT id, name FROM merchants")}
        typical = {merchant_ids[name]: ticket for name, _, ticket in MERCHANTS}

        def add_card(n: int, country: str) -> int:
            return conn.execute("INSERT INTO cards (masked_pan, country) VALUES (?, ?)",
                                (_card_number(rng, n), country)).lastrowid

        txs = []  # (moment, card_id, merchant_id, amount, status, ip_country, expected_rule)

        # Normal traffic
        for n in range(1, normal_cards + 1):
            country = rng.choice(HOME_COUNTRIES)
            card = add_card(n, country)
            favourite = rng.sample(list(typical), 3)
            moment = start + timedelta(minutes=rng.randint(0, 180))
            while moment < end:
                merchant = rng.choice(favourite)
                amount = round(typical[merchant] * rng.uniform(0.6, 1.5), 2)
                status = "declined" if rng.random() < 0.04 else "approved"
                txs.append((moment, card, merchant, amount, status, country, None))
                moment += timedelta(minutes=rng.randint(MIN_GAP_MINUTES, 90), seconds=rng.randint(0, 59))

        # Injected cases, each on its own card
        def at(hour: int, minute: int, second: int = 0) -> datetime:
            return start + timedelta(hours=hour, minutes=minute, seconds=second)

        electronics = merchant_ids["Northwind Electronics"]
        games = merchant_ids["Pixel Games"]
        travel = merchant_ids["Atlas Travel"]
        hosting = merchant_ids["CloudBox Hosting"]

        card = add_card(901, "UA")  # huge ticket for this merchant
        txs.append((at(11, 20), card, games, 640.00, "approved", "UA", "high_amount"))

        card = add_card(902, "UA")  # card testing: 4 declines in 6 minutes, alert on the 3rd
        for i, minute in enumerate([0, 2, 4, 6]):
            txs.append((at(3, 10 + minute), card, games, 1.00, "declined", "UA",
                        "declined_burst" if i == 2 else None))

        card = add_card(903, "PL")  # 6 approved payments in 50 minutes, alert on the 5th
        for i in range(6):
            txs.append((at(15, i * 10), card, electronics, round(280 + i * 7.5, 2), "approved", "PL",
                        "velocity" if i == 4 else None))

        card = add_card(904, "UA")  # Ukrainian card, IP in Nigeria
        txs.append((at(22, 5), card, travel, 520.00, "approved", "NG", "country_mismatch"))

        card = add_card(905, "DE")  # double charge 40 seconds apart
        txs.append((at(9, 30), card, hosting, 14.99, "approved", "DE", None))
        txs.append((at(9, 30, 40), card, hosting, 14.99, "approved", "DE", "duplicate"))

        txs = [t for t in txs if t[0] < end]
        txs.sort(key=lambda t: t[0])
        expected = []
        for moment, card, merchant, amount, status, ip_country, rule in txs:
            tx_id = conn.execute(
                "INSERT INTO transactions (ts, card_id, merchant_id, amount, currency, status, ip_country) "
                "VALUES (?, ?, ?, ?, 'EUR', ?, ?)",
                (_ts(moment), card, merchant, amount, status, ip_country),
            ).lastrowid
            if rule:
                expected.append(Expected(rule, tx_id))
    return expected
