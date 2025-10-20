# scripts/fix_pos_schema.py
import sqlite3, os

DB = os.path.join(os.path.dirname(__file__), "..", "subs.db")
DB = os.path.abspath(DB)

DDL = [
    # فهارس للطلبات
    "CREATE INDEX IF NOT EXISTS ix_pos_orders_date ON pos_orders(invoice_date);",
    "CREATE INDEX IF NOT EXISTS ix_pos_orders_cust ON pos_orders(customer_name);",
    "CREATE INDEX IF NOT EXISTS ix_pos_orders_total ON pos_orders(total);",

    # فهارس لبنود الطلبات
    "CREATE INDEX IF NOT EXISTS ix_pos_items_order ON pos_order_items(order_id);",
    "CREATE INDEX IF NOT EXISTS ix_pos_items_prod ON pos_order_items(product_id);",

    # فهرس للمنتجات إن وُجدت
    "CREATE INDEX IF NOT EXISTS ix_products_name ON products(name);",

    # أعمدة اختيارية (لا تضر لو موجودة)
    "ALTER TABLE pos_orders ADD COLUMN counter TEXT NULL;",
    "ALTER TABLE pos_order_items ADD COLUMN product_sku TEXT NULL;",
]

def run():
    print("[fix_pos_schema] DB:", DB)
    cn = sqlite3.connect(DB)
    cur = cn.cursor()

    for sql in DDL:
        try:
            cur.execute(sql)
            cn.commit()
        except sqlite3.OperationalError:
            # موجودة مسبقًا — تجاهل
            pass

    # تنظيف قيم total المفقودة عبر تجميع البنود
    cur.execute("""
        UPDATE pos_orders
        SET total = COALESCE((
            SELECT ROUND(SUM(line_total),2)
            FROM pos_order_items i
            WHERE i.order_id = pos_orders.id
        ), total)
        WHERE total IS NULL OR total = 0
    """)
    cn.commit()
    print("[fix_pos_schema] ✓ indexes created & totals normalized")
    cn.close()

if __name__ == "__main__":
    run()
