"""Payment monitor CLI.

  python -m payment_monitor generate --db payments.db      # synthetic day of payments
  python -m payment_monitor check    --db payments.db      # run rules, send new alerts
  python -m payment_monitor report   --db payments.db --day 2026-11-27 --out report.html
"""

import argparse
import sys
from pathlib import Path

from . import db, generator, notify, report, rules


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="payment_monitor", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    gen = sub.add_parser("generate", help="fill the database with a synthetic day of payments")
    gen.add_argument("--day", default="2026-11-27")
    gen.add_argument("--seed", type=int, default=42)

    sub.add_parser("check", help="run the rules and send alerts that are new")

    rep = sub.add_parser("report", help="write the daily HTML dashboard")
    rep.add_argument("--day", default="2026-11-27")
    rep.add_argument("--out", type=Path, default=Path("report.html"))

    for p in (gen, sub.choices["check"], rep):
        p.add_argument("--db", type=Path, default=Path("payments.db"))

    args = parser.parse_args(argv)
    conn = db.connect(args.db)

    if args.command == "generate":
        if conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]:
            parser.error(f"{args.db} already has transactions; use a new file")
        expected = generator.generate(conn, day=args.day, seed=args.seed)
        count = conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
        print(f"Generated {count} payments for {args.day} ({len(expected)} planted suspicious cases)")
    elif args.command == "check":
        new_alerts = rules.check(conn)
        notify.send(new_alerts)
        print(f"{len(new_alerts)} new alerts")
    else:
        daily = report.build(conn, args.day)
        args.out.write_text(report.render_html(daily), encoding="utf-8")
        print(f"{daily.payments} payments, {daily.alerts} alerts -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
