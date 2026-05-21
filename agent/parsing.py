from __future__ import annotations

import re
from datetime import date


def extract_expense_phrases(text: str) -> list[dict]:
    pattern = re.compile(r"(\d+(?:\.\d+)?)\s*(?:on|for)?\s*([a-zA-Z]+)")
    matches = pattern.findall(text)
    items = []
    for amount, category in matches:
        try:
            value = float(amount)
            if value <= 0:
                continue
            items.append({"amount": value, "category": category.lower(), "date": date.today().isoformat()})
        except ValueError:
            continue
    return items
