"""Send alerts to a Telegram chat. Without a bot token, print them instead."""

import json
import os
import urllib.parse
import urllib.request

from .rules import Alert

TITLES = {
    "high_amount": "Unusually large payment",
    "declined_burst": "Burst of declined attempts",
    "velocity": "Too many payments in an hour",
    "country_mismatch": "IP country differs from card country",
    "duplicate": "Possible double charge",
}


def format_alert(alert: Alert) -> str:
    title = TITLES.get(alert.rule, alert.rule)
    return f"⚠️ {title}\nTransaction #{alert.transaction_id}, card #{alert.card_id}\n{alert.details}"


def send(alerts: list[Alert], token: str | None = None, chat_id: str | None = None) -> int:
    token = token or os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_id = chat_id or os.environ.get("TELEGRAM_CHAT_ID")
    if bool(token) != bool(chat_id):
        raise ValueError("Set both TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID, or neither")

    for alert in alerts:
        text = format_alert(alert)
        if token:
            _post(token, chat_id, text)
        else:
            print(text, end="\n\n")
    return len(alerts)


def _post(token: str, chat_id: str, text: str) -> None:
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    data = urllib.parse.urlencode({"chat_id": chat_id, "text": text}).encode()
    with urllib.request.urlopen(url, data=data, timeout=15) as response:
        body = json.load(response)
    if not body.get("ok"):
        raise RuntimeError(f"Telegram refused the message: {body}")
