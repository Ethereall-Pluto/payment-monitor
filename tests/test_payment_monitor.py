import pytest

from payment_monitor import db, generator, notify, report, rules
from payment_monitor.rules import Alert, Thresholds


@pytest.fixture
def conn():
    connection = db.connect(":memory:")
    yield connection
    connection.close()


@pytest.fixture
def day(conn):
    """A generated day of payments and the alerts that must be found in it."""
    expected = generator.generate(conn, seed=42)
    return {(e.rule, e.transaction_id) for e in expected}


def add_payment(conn, ts, card, amount=10.0, status="approved", merchant=1, ip="UA"):
    return conn.execute(
        "INSERT INTO transactions (ts, card_id, merchant_id, amount, currency, status, ip_country) "
        "VALUES (?, ?, ?, ?, 'EUR', ?, ?)", (ts, card, merchant, amount, status, ip)).lastrowid


@pytest.fixture
def small(conn):
    conn.execute("INSERT INTO merchants (id, name, category) VALUES (1, 'Shop', 'retail')")
    conn.execute("INSERT INTO cards (id, masked_pan, country) VALUES (1, '4149 **** **** 0001', 'UA')")
    return conn


# --- the generated day: every planted case is found, nothing else is ---------

def test_finds_exactly_the_planted_cases(conn, day):
    found = {(a.rule, a.transaction_id) for a in rules.check(conn)}
    assert found == day
    assert {rule for rule, _ in day} == set(rules.rule_names())


@pytest.mark.parametrize("seed", [1, 7, 2026])
def test_normal_traffic_raises_no_false_alerts(conn, seed):
    expected = generator.generate(conn, seed=seed)
    found = {(a.rule, a.transaction_id) for a in rules.check(conn)}
    assert found == {(e.rule, e.transaction_id) for e in expected}


def test_rerunning_checks_does_not_duplicate_alerts(conn, day):
    assert len(rules.check(conn)) == len(day)
    assert rules.check(conn) == []
    assert conn.execute("SELECT COUNT(*) FROM alerts").fetchone()[0] == len(day)


def test_thresholds_change_what_is_flagged(conn, day):
    strict = Thresholds(velocity_count=4)
    velocity = rules.find(conn, "velocity", strict)
    assert len(velocity) > 1  # the planted card now trips at its 4th payment, normal cards too


# --- single rules on hand-made data, including window edges -------------------

def test_declined_burst_counts_inside_the_window_only(small):
    for minute in (0, 4, 10):  # 0 and 10 are exactly 10 minutes apart: all three inside
        add_payment(small, f"2026-11-27 12:{minute:02d}:00", 1, status="declined")
    assert len(rules.find(small, "declined_burst", Thresholds())) == 1


def test_declined_burst_ignores_attempts_just_outside_the_window(small):
    for ts in ("12:00:00", "12:04:00", "12:10:01"):
        add_payment(small, f"2026-11-27 {ts}", 1, status="declined")
    assert rules.find(small, "declined_burst", Thresholds()) == []


def test_duplicate_needs_same_amount_and_short_gap(small):
    add_payment(small, "2026-11-27 09:00:00", 1, amount=19.99)
    second = add_payment(small, "2026-11-27 09:01:30", 1, amount=19.99)
    add_payment(small, "2026-11-27 09:01:40", 1, amount=20.00)        # different amount
    add_payment(small, "2026-11-27 09:30:00", 1, amount=19.99)        # too late
    found = rules.find(small, "duplicate", Thresholds())
    assert [a.transaction_id for a in found] == [second]


def test_country_mismatch_skips_small_payments(small):
    add_payment(small, "2026-11-27 10:00:00", 1, amount=30, ip="NG")
    big = add_payment(small, "2026-11-27 11:00:00", 1, amount=300, ip="NG")
    assert [a.transaction_id for a in rules.find(small, "country_mismatch", Thresholds())] == [big]


def test_high_amount_needs_enough_history(small):
    for minute in range(10):
        add_payment(small, f"2026-11-27 08:{minute:02d}:00", 1, amount=10)
    add_payment(small, "2026-11-27 09:00:00", 1, amount=500)
    assert rules.find(small, "high_amount", Thresholds()) == []           # 11 payments < history
    assert len(rules.find(small, "high_amount", Thresholds(min_history=5))) == 1


# --- notifications --------------------------------------------------------------

def test_alerts_are_printed_without_telegram(capsys, monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    sent = notify.send([Alert("duplicate", 7, 3, "same 9.99 EUR charge")])
    assert sent == 1
    out = capsys.readouterr().out
    assert "Possible double charge" in out and "#7" in out


def test_half_configured_telegram_fails_fast(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:abc")
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    with pytest.raises(ValueError, match="both"):
        notify.send([Alert("velocity", 1, 1, "x")])


# --- daily report -----------------------------------------------------------------

def test_report_numbers_match_the_data(conn, day):
    rules.check(conn)
    daily = report.build(conn, "2026-11-27")
    payments, approved = conn.execute(
        "SELECT COUNT(*), SUM(status = 'approved') FROM transactions").fetchone()
    assert daily.payments == payments
    assert daily.approved == approved
    assert sum(p for _, p, _ in daily.hourly) == payments
    assert len(daily.hourly) == 24
    assert daily.alerts == len(day)
    assert sum(n for _, n in daily.alerts_by_rule) == len(day)


def test_report_html_escapes_and_contains_alerts(conn, day):
    rules.check(conn)
    page = report.render_html(report.build(conn, "2026-11-27"))
    assert page.startswith("<!doctype html>")
    assert "Possible double charge" in page and "Payments per hour" in page


def test_empty_day_renders(conn):
    page = report.render_html(report.build(conn, "2026-01-01"))
    assert "No alerts" in page
