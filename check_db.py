import sqlite3, os

db = "subs.db"
print("DB:", os.path.abspath(db))

cn = sqlite3.connect(db)
cur = cn.cursor()

for t in ("pos_orders", "pos_order_items", "products", "customers"):
    try:
        c = cur.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        print(f"{t}: {c}")
    except Exception as e:
        print(f"{t}: MISSING ({e})")

cn.close()
