# Payment Monitor

[![CI](https://github.com/Ethereall-Pluto/payment-monitor/actions/workflows/ci.yml/badge.svg)](https://github.com/Ethereall-Pluto/payment-monitor/actions/workflows/ci.yml)

Flags suspicious card payments with plain SQL rules, sends alerts to Telegram, and builds a daily dashboard. It's a small version of what a payment monitoring or fraud team runs: a stream of transactions, rules that catch patterns, an alert queue, and a daily report.

All data is synthetic. A generator creates a day of normal payments and plants known suspicious cases, so the tests can check that **every planted case is caught and nothing else is**.

![Daily dashboard](docs/dashboard.png)

[Open the dashboard](https://htmlpreview.github.io/?https://github.com/Ethereall-Pluto/payment-monitor/blob/main/docs/report.html) (generated from the demo data)

## Rules

Each rule is one SQL file in [`payment_monitor/rules/`](payment_monitor/rules). Adding a rule means adding a file; the Python code doesn't change.

| Rule | What it catches | SQL used |
|---|---|---|
| [`high_amount`](payment_monitor/rules/high_amount.sql) | Payment ≥ 5× the merchant's usual amount (the payment itself is excluded from the baseline) | CTE, aggregates |
| [`declined_burst`](payment_monitor/rules/declined_burst.sql) | 3 declined attempts on one card within 10 minutes: card testing | window function with a time `RANGE` frame |
| [`velocity`](payment_monitor/rules/velocity.sql) | 5 approved payments on one card within an hour | window `COUNT` and `SUM` over a sliding hour |
| [`country_mismatch`](payment_monitor/rules/country_mismatch.sql) | IP country differs from the card's issuing country, for payments ≥ €100 | join |
| [`duplicate`](payment_monitor/rules/duplicate.sql) | Same card, merchant and amount charged twice within 2 minutes | self-join |

Example, card testing:

```sql
WITH declined AS (
    SELECT id, card_id, ts,
           COUNT(*) OVER (
               PARTITION BY card_id
               ORDER BY unixepoch(ts)
               RANGE BETWEEN :burst_window_seconds PRECEDING AND CURRENT ROW
           ) AS attempts_in_window
    FROM transactions
    WHERE status = 'declined'
)
SELECT id AS transaction_id, card_id, ...
FROM declined
WHERE attempts_in_window = :burst_count;   -- alert once, when the limit is reached
```

Thresholds live in one place (`Thresholds` in `rules.py`) and are passed to the SQL as named parameters.

## How it works

```
generate ──► transactions (SQLite) ──► check: run every rules/*.sql
                                            │
                                            ├─► alerts table (UNIQUE rule + transaction: re-runs never duplicate)
                                            └─► new alerts ──► Telegram (or stdout)
report ──► daily metrics in SQL ──► report.html
```

- **Alerts are idempotent.** The `alerts` table has a unique key on (rule, transaction), so the check can run every few minutes and only new alerts are sent.
- **One alert per incident.** Burst and velocity rules fire on the payment that reaches the limit, not on every payment after it.
- **Timestamps are compared as integer seconds** (`unixepoch`), so window edges are exact: 10:00:00 and 10:10:00 are inside a 10-minute window, 10:10:01 is not. The tests check both sides.

## Run it

Python 3.11+, no dependencies.

```bash
python -m payment_monitor generate --db payments.db   # one synthetic day, ~1,500 payments
python -m payment_monitor check    --db payments.db   # run rules, print or send new alerts
python -m payment_monitor report   --db payments.db --out report.html
```

To get alerts in Telegram, create a bot with [@BotFather](https://t.me/BotFather) and set:

```bash
export TELEGRAM_BOT_TOKEN=123456:ABC...
export TELEGRAM_CHAT_ID=-1001234567890
```

Without them the alerts are printed. Setting only one of the two is an error.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

- On generated days with different seeds, the rules return exactly the planted cases: no misses, no false alerts.
- Each rule is also tested on hand-made data, including window edges and thresholds.
- The report's numbers are checked against direct counts.

CI runs the tests on Python 3.11 and 3.12, then builds the dashboard as an artifact.

## Project structure

```
payment_monitor/
  schema.sql      tables: merchants, cards, transactions, alerts
  rules/*.sql     one file per rule
  rules.py        runs the rules, stores new alerts
  generator.py    synthetic day with planted cases
  notify.py       Telegram alerts
  report.py       daily metrics and the HTML dashboard
tests/            pytest
docs/             dashboard screenshot and demo report
```

---

Built by [Oleksandr Pokryshchuk](https://ethereall-pluto.github.io/) · [LinkedIn](https://www.linkedin.com/in/oleksandr-pokryshchuk-4723ab3b6/)
