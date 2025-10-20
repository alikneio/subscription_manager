# models/products.py
from __future__ import annotations
from typing import List, Dict, Any
from .base import DBModel

class Products(DBModel):
    """
    Safe product price manager supporting optional columns:
    - name/title/description
    - retail_price, wholesale_price, bulk_price (if any)
    - cost or cost_price (optional)
    """

    def _name_expr(self) -> str:
        # prefer 'name', fallback to common alternatives
        return "COALESCE(name, title, description, '(Unnamed)')"

    def ensure_price_columns(self):
        # add columns if table exists but columns missing (non-destructive)
        try:
            with self.connect() as c:
                cols = [r[1].lower() for r in c.execute("PRAGMA table_info('products')")]
                q = []
                if "retail_price"   not in cols:    q.append("ALTER TABLE products ADD COLUMN retail_price REAL")
                if "wholesale_price" not in cols:   q.append("ALTER TABLE products ADD COLUMN wholesale_price REAL")
                if "bulk_price"      not in cols:   q.append("ALTER TABLE products ADD COLUMN bulk_price REAL")
                for stmt in q: c.execute(stmt)
                if q: c.commit()
        except Exception:
            pass

    def list_with_prices(self, limit: int = 500, search: str = ""):
        self.ensure_price_columns()
        where, params = "", []
        if search:
            where = f"WHERE {self._name_expr()} LIKE ?"
            params = [f"%{search}%"]
        sql = f"""
            SELECT id,
                   {self._name_expr()} AS name,
                   COALESCE(retail_price, 0)   AS retail_price,
                   COALESCE(wholesale_price,0) AS wholesale_price,
                   COALESCE(bulk_price,0)      AS bulk_price,
                   COALESCE(cost, cost_price, 0) AS cost
            FROM products
            {where}
            ORDER BY name
            LIMIT {int(limit)}
        """
        return self._rows(sql, params)

    def update_prices(self, product_id: int, retail=None, wholesale=None, bulk=None, cost=None) -> bool:
        self.ensure_price_columns()
        sets, vals = [], []
        if retail is not None:    sets.append("retail_price=?");     vals.append(retail)
        if wholesale is not None: sets.append("wholesale_price=?");  vals.append(wholesale)
        if bulk is not None:      sets.append("bulk_price=?");       vals.append(bulk)
        if cost is not None:      sets.append("cost=?");             vals.append(cost)
        if not sets: return False
        vals.append(product_id)
        try:
            with self.connect() as c:
                c.execute(f"UPDATE products SET {', '.join(sets)} WHERE id=?", tuple(vals))
                c.commit()
            return True
        except Exception:
            return False
