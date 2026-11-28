"""Daily metrics in SQL, rendered as a self-contained HTML dashboard."""

import html
import sqlite3
from dataclasses import dataclass

from .notify import TITLES


@dataclass(frozen=True)
class DailyReport:
    day: str
    payments: int
    approved: int
    approval_rate: float
    volume: float
    alerts: int
    flagged_cards: int
    hourly: list[tuple[int, int, float]]        # hour, payments, approved volume
    alerts_by_rule: list[tuple[str, int]]
    alert_rows: list[sqlite3.Row]


def build(conn: sqlite3.Connection, day: str) -> DailyReport:
    params = {"day": day}
    totals = conn.execute(
        """
        SELECT COUNT(*)                                             AS payments,
               SUM(status = 'approved')                             AS approved,
               ROUND(COALESCE(SUM(CASE WHEN status = 'approved' THEN amount END), 0), 2) AS volume
        FROM transactions
        WHERE date(ts) = :day
        """, params).fetchone()

    hourly = conn.execute(
        """
        WITH RECURSIVE hours(h) AS (SELECT 0 UNION ALL SELECT h + 1 FROM hours WHERE h < 23)
        SELECT h,
               COUNT(t.id) AS payments,
               ROUND(COALESCE(SUM(CASE WHEN t.status = 'approved' THEN t.amount END), 0), 2) AS volume
        FROM hours
        LEFT JOIN transactions t
               ON date(t.ts) = :day AND CAST(strftime('%H', t.ts) AS INTEGER) = h
        GROUP BY h
        ORDER BY h
        """, params).fetchall()

    alert_rows = conn.execute(
        """
        SELECT a.rule, a.details, t.id AS transaction_id, t.ts, t.amount, t.currency,
               c.masked_pan, m.name AS merchant
        FROM alerts a
        JOIN transactions t ON t.id = a.transaction_id
        JOIN cards c        ON c.id = a.card_id
        JOIN merchants m    ON m.id = t.merchant_id
        WHERE date(t.ts) = :day
        ORDER BY t.ts
        """, params).fetchall()

    by_rule = conn.execute(
        """
        SELECT a.rule, COUNT(*) AS n
        FROM alerts a JOIN transactions t ON t.id = a.transaction_id
        WHERE date(t.ts) = :day
        GROUP BY a.rule
        ORDER BY n DESC, a.rule
        """, params).fetchall()

    payments = totals["payments"]
    approved = totals["approved"] or 0
    return DailyReport(
        day=day,
        payments=payments,
        approved=approved,
        approval_rate=round(100 * approved / payments, 1) if payments else 0.0,
        volume=totals["volume"],
        alerts=len(alert_rows),
        flagged_cards=len({row["masked_pan"] for row in alert_rows}),
        hourly=[(r["h"], r["payments"], r["volume"]) for r in hourly],
        alerts_by_rule=[(r["rule"], r["n"]) for r in by_rule],
        alert_rows=alert_rows,
    )


def _bars(hourly: list[tuple[int, int, float]]) -> str:
    width, height, pad = 720, 200, 24
    peak = max((p for _, p, _ in hourly), default=0) or 1
    step = (width - pad) / 24
    bars = []
    for hour, payments, volume in hourly:
        h = (height - pad) * payments / peak
        x = pad + hour * step + 2
        y = height - pad - h
        bars.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{step - 4:.1f}" height="{h:.1f}" rx="2" class="bar">'
            f'<title>{hour:02d}:00 · {payments} payments · {volume:,.2f} EUR</title></rect>'
        )
        if hour % 3 == 0:
            bars.append(f'<text x="{x + (step - 4) / 2:.1f}" y="{height - 6}" class="axis">{hour:02d}</text>')
    return (f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="Payments per hour">'
            f'<text x="0" y="12" class="axis-max">max {peak}/h</text>{"".join(bars)}</svg>')


def render_html(report: DailyReport) -> str:
    e = html.escape
    tiles = [
        ("Payments", f"{report.payments:,}"),
        ("Approval rate", f"{report.approval_rate}%"),
        ("Approved volume", f"€{report.volume:,.0f}"),
        ("Alerts", str(report.alerts)),
        ("Flagged cards", str(report.flagged_cards)),
    ]
    tiles_html = "".join(f'<div class="tile"><div class="label">{e(k)}</div><div class="value">{e(v)}</div></div>'
                         for k, v in tiles)
    rules_html = "".join(f"<li><span>{e(TITLES.get(rule, rule))}</span><b>{n}</b></li>"
                         for rule, n in report.alerts_by_rule) or "<li>No alerts</li>"
    rows_html = "".join(
        f"<tr><td>{e(r['ts'][11:16])}</td><td>{e(TITLES.get(r['rule'], r['rule']))}</td>"
        f"<td class='mono'>{e(r['masked_pan'])}</td><td>{e(r['merchant'])}</td>"
        f"<td class='num'>{r['amount']:,.2f} {e(r['currency'])}</td><td>{e(r['details'])}</td></tr>"
        for r in report.alert_rows)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Payment Monitor · {e(report.day)}</title>
<style>
:root {{ --bg:#f6f7f9; --card:#fff; --ink:#1b1f24; --muted:#5d6670; --line:#e3e6ea; --accent:#2f6fde; --warn:#c2410c; }}
@media (prefers-color-scheme: dark) {{ :root {{ --bg:#111418; --card:#1a1f25; --ink:#e8eaed; --muted:#9aa3ad; --line:#2a3038; --accent:#6b9ef5; --warn:#fb923c; }} }}
* {{ box-sizing:border-box }}
body {{ margin:0; background:var(--bg); color:var(--ink); font:15px/1.45 system-ui, -apple-system, "Segoe UI", sans-serif; }}
main {{ max-width:1080px; margin:0 auto; padding:28px 16px 48px; }}
h1 {{ font-size:22px; margin:0 0 4px }} .sub {{ color:var(--muted); margin:0 0 20px }}
.tiles {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(170px, 1fr)); gap:12px; margin-bottom:16px }}
.tile, .panel {{ background:var(--card); border:1px solid var(--line); border-radius:10px; padding:14px 16px }}
.label {{ color:var(--muted); font-size:13px }} .value {{ font-size:26px; font-weight:650; margin-top:2px; font-variant-numeric:tabular-nums }}
.grid {{ display:grid; grid-template-columns:2fr 1fr; gap:12px; margin-bottom:16px }}
@media (max-width:760px) {{ .grid {{ grid-template-columns:1fr }} }}
h2 {{ font-size:15px; margin:0 0 10px }}
svg {{ width:100%; height:auto; display:block }} .bar {{ fill:var(--accent) }} .axis {{ fill:var(--muted); font-size:11px; text-anchor:middle }} .axis-max {{ fill:var(--muted); font-size:11px }}
ul {{ list-style:none; margin:0; padding:0 }} li {{ display:flex; justify-content:space-between; padding:7px 0; border-bottom:1px solid var(--line) }}
li b {{ color:var(--warn) }}
.table-wrap {{ overflow-x:auto }} table {{ width:100%; border-collapse:collapse; font-size:14px }}
th, td {{ text-align:left; padding:8px 10px; border-bottom:1px solid var(--line); vertical-align:top }}
th {{ color:var(--muted); font-weight:500 }} .num {{ text-align:right; white-space:nowrap; font-variant-numeric:tabular-nums }}
.mono {{ font-family:ui-monospace, Menlo, Consolas, monospace; white-space:nowrap }}
</style></head><body><main>
<h1>Payment Monitor</h1><p class="sub">Daily report · {e(report.day)} · synthetic data</p>
<section class="tiles">{tiles_html}</section>
<section class="grid">
  <div class="panel"><h2>Payments per hour</h2>{_bars(report.hourly)}</div>
  <div class="panel"><h2>Alerts by rule</h2><ul>{rules_html}</ul></div>
</section>
<section class="panel"><h2>Alerts</h2><div class="table-wrap"><table>
<thead><tr><th>Time</th><th>Rule</th><th>Card</th><th>Merchant</th><th class="num">Amount</th><th>Details</th></tr></thead>
<tbody>{rows_html}</tbody></table></div></section>
</main></body></html>
"""
