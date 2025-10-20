# models/sales.py
from __future__ import annotations
from .base import DBModel

class Sales(DBModel):
    """Aggregations for sales & KPIs."""

    def kpi_today(self, today: str) -> float:
        return float(self._scalar("SELECT SUM(total) FROM pos_orders WHERE invoice_date=?", (today,)))

    def kpi_month(self, month_start: str, month_end: str) -> float:
        return float(self._scalar("SELECT SUM(total) FROM pos_orders WHERE invoice_date BETWEEN ? AND ?", (month_start, month_end)))

    def kpi_profit_month(self, month_start: str, month_end: str) -> float:
        try:
            return float(self._scalar("SELECT SUM(profit) FROM pos_orders WHERE invoice_date BETWEEN ? AND ?", (month_start, month_end)))
        except Exception:
            return 0.0
