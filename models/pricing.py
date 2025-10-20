# models/pricing.py
from __future__ import annotations
from typing import Optional, Dict, Any
from .base import DBModel

class Pricing(DBModel):
    """Multiple price tiers per product (retail/wholesale/bulk)."""

    def get_item_prices(self, product_id: int) -> Optional[Dict[str, Any]]:
        try:
            row = self._rows("SELECT retail_price, wholesale_price, bulk_price FROM products WHERE id=?", (product_id,))
            if not row:
                return None
            r = row[0]
            return {
                "retail": r["retail_price"] if "retail_price" in r.keys() else None,
                "wholesale": r["wholesale_price"] if "wholesale_price" in r.keys() else None,
                "bulk": r["bulk_price"] if "bulk_price" in r.keys() else None,
            }
        except Exception:
            return None

    def update_price(self, product_id: int, new_prices: Dict[str, Any]) -> bool:
        try:
            with self.connect() as c:
                # أعمدة اختيارية: نحدّث فقط الموجود
                cols, vals = [], []
                for k_map, col in [("retail", "retail_price"), ("wholesale", "wholesale_price"), ("bulk", "bulk_price")]:
                    if k_map in new_prices:
                        cols.append(f"{col}=?")
                        vals.append(new_prices[k_map])
                if not cols:
                    return False
                vals.append(product_id)
                c.execute(f"UPDATE products SET {', '.join(cols)} WHERE id=?", tuple(vals))
                c.commit()
            return True
        except Exception:
            return False
