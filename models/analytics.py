# models/analytics.py
from __future__ import annotations
from typing import List
from .base import DBModel

class Analytics(DBModel):
    """Profit analytics helpers (safe if 'profit' or items table missing)."""

    def profit_by_day(self, d1: str, d2: str):
        try:
            return self._rows("""
                SELECT invoice_date AS day, ROUND(COALESCE(SUM(profit),0),2) AS profit
                FROM pos_orders
                WHERE invoice_date BETWEEN ? AND ?
                GROUP BY invoice_date
                ORDER BY invoice_date
            """, (d1, d2))
        except Exception:
            # fallback: 0 profit if column not present
            return [{"day": r["day"], "profit": 0.0} for r in self._rows("""
                SELECT invoice_date AS day, 0 AS profit
                FROM pos_orders
                WHERE invoice_date BETWEEN ? AND ?
                GROUP BY invoice_date
                ORDER BY invoice_date
            """, (d1, d2))]

    def profit_by_product(self, d1: str, d2: str, limit: int = 100):
        """
        Requires pos_order_items + product/price info (flexible columns).
        Falls back to 0 profit if not available.
        """
        try:
            # try to compute from items if columns exist (qty, unit_price, cost or cost_price)
            sql = f"""
                SELECT
                    COALESCE(i.product_name, i.item_name, i.name, 'Item') AS product,
                    ROUND(SUM(COALESCE(i.qty,1) * COALESCE(i.unit_price,i.price,0)),2) AS sales,
                    ROUND(SUM(COALESCE(i.qty,1) * COALESCE(i.cost, i.cost_price, 0)),2) AS cost,
                    ROUND(SUM(COALESCE(i.qty,1) * COALESCE(i.unit_price,i.price,0) - COALESCE(i.qty,1) * COALESCE(i.cost, i.cost_price,0)),2) AS profit
                FROM pos_order_items i
                JOIN pos_orders o ON o.id = i.order_id
                WHERE o.invoice_date BETWEEN ? AND ?
                GROUP BY product
                ORDER BY profit DESC
                LIMIT {int(limit)}
            """
            rows = self._rows(sql, (d1,d2))
            if rows:
                return rows
        except Exception:
            pass
        # fallback using order-level profit only (no per-product breakdown possible)
        return []

    def profit_by_customer(self, d1: str, d2: str, limit: int = 100):
        try:
            return self._rows(f"""
                SELECT COALESCE(customer_name,'(Unknown)') AS customer, COALESCE(phone,'') AS phone,
                       ROUND(COALESCE(SUM(profit),0),2) AS profit,
                       ROUND(COALESCE(SUM(total),0),2)  AS sales
                FROM pos_orders
                WHERE invoice_date BETWEEN ? AND ?
                GROUP BY customer, phone
                ORDER BY profit DESC
                LIMIT {int(limit)}
            """, (d1,d2))
        except Exception:
            # fallback to sales only if profit missing
            return self._rows(f"""
                SELECT COALESCE(customer_name,'(Unknown)') AS customer, COALESCE(phone,'') AS phone,
                       0 AS profit,
                       ROUND(COALESCE(SUM(total),0),2)  AS sales
                FROM pos_orders
                WHERE invoice_date BETWEEN ? AND ?
                GROUP BY customer, phone
                ORDER BY sales DESC
                LIMIT {int(limit)}
            """, (d1,d2))
