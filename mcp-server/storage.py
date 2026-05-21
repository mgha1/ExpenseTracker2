from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date
from threading import Lock
from typing import Dict, List, Optional


@dataclass
class Expense:
    id: int
    amount: float
    category: str
    description: str
    date: str


class ExpenseStore:
    def __init__(self) -> None:
        self._items: List[Expense] = []
        self._lock = Lock()
        self._next_id = 1
        self.seed_demo_expenses()

    def add_expense(
        self,
        amount: float,
        category: str,
        description: str,
        expense_date: Optional[str] = None,
    ) -> Dict:
        with self._lock:
            item = Expense(
                id=self._next_id,
                amount=round(float(amount), 2),
                category=category.strip().lower(),
                description=description.strip(),
                date=expense_date or date.today().isoformat(),
            )
            self._next_id += 1
            self._items.append(item)
            return asdict(item)

    def list_expenses(self) -> List[Dict]:
        with self._lock:
            return [asdict(x) for x in sorted(self._items, key=lambda e: e.date, reverse=True)]

    def delete_expense(self, expense_id: int) -> Optional[Dict]:
        with self._lock:
            for index, item in enumerate(self._items):
                if item.id == expense_id:
                    deleted = self._items.pop(index)
                    return asdict(deleted)
        return None

    def get_summary(self) -> Dict:
        with self._lock:
            by_category: Dict[str, float] = {}
            total = 0.0
            for item in self._items:
                total += item.amount
                by_category[item.category] = by_category.get(item.category, 0.0) + item.amount
            return {
                "count": len(self._items),
                "total": round(total, 2),
                "by_category": {k: round(v, 2) for k, v in sorted(by_category.items())},
            }

    def seed_demo_expenses(self) -> None:
        categories = [
            ("food", "Lunch and snacks"),
            ("transport", "Metro and cab"),
            ("shopping", "Essentials and clothes"),
            ("bills", "Internet and utilities"),
            ("entertainment", "Movies and subscriptions"),
            ("education", "Courses and books"),
        ]

        amounts = [180, 250, 320, 420, 560, 130, 780, 210, 940, 370, 460, 290]

        for idx in range(30):
            month_offset = idx % 12
            day = (idx % 27) + 1
            expense_date = self._date_months_ago(month_offset, day)
            category, description = categories[idx % len(categories)]
            amount = amounts[idx % len(amounts)] + (idx % 5) * 23
            self.add_expense(
                amount=amount,
                category=category,
                description=f"Demo: {description}",
                expense_date=expense_date,
            )

    @staticmethod
    def _date_months_ago(months_ago: int, day: int) -> str:
        today = date.today()
        month = today.month - months_ago
        year = today.year

        while month <= 0:
            month += 12
            year -= 1

        clamped_day = min(day, 28)
        return date(year, month, clamped_day).isoformat()


STORE = ExpenseStore()
