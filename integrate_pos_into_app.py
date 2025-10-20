# integrate_pos_into_app.py
from __future__ import annotations
import sqlite3, shutil
from pathlib import Path
from datetime import datetime

APP_DB = Path("C:/subscription_manager/subs.db")        # قاعدة برنامجك الحالية
POS_DB = Path("C:/subscription_manager/pos_subs.db")    # قاعدة POS الناتجة
SAFE_BACKUP = True

SCHEMA_POS = {
"customers": """
CREATE TABLE IF NOT EXISTS customers(
  id INTEGER PRIMARY KEY,
  name TEXT,
  phone TEXT,
  phone2 TEXT,
  address TEXT
);
""",
"products": """
CREATE TABLE IF NOT EXISTS products(
  id INTEGER PRIMARY KEY,
  name TEXT,
  sku TEXT,
  category TEXT,
  price REAL,
  tax_rate REAL DEFAULT 0.0,
  track_stock INTEGER DEFAULT 0,
  stock_qty REAL DEFAULT 0,
  notes TEXT,
  active INTEGER DEFAULT 1
);
""",
"pos_orders": """
CREATE TABLE IF NOT EXISTS pos_orders(
  id INTEGER PRIMARY KEY,
  counter TEXT,
  customer_id INTEGER,
  customer_name TEXT,
  phone TEXT,
  invoice_date TEXT,
  subtotal REAL,
  discount REAL,
  total REAL,
  status TEXT,
  created_by TEXT,
  created_at TEXT
);
""",
"pos_order_items": """
CREATE TABLE IF NOT EXISTS pos_order_items(
  id INTEGER PRIMARY KEY,
  order_id INTEGER,
  product_id INTEGER,
  name TEXT,
  qty REAL,
  unit_price REAL,
  tax_rate REAL,
  line_total REAL
);
""",
}

VIEWS = {
"v_pos_sales_by_day": """
CREATE VIEW IF NOT EXISTS v_pos_sales_by_day AS
SELECT invoice_date AS day,
       ROUND(SUM(COALESCE(total,0)), 2) AS total
FROM pos_orders
WHERE invoice_date IS NOT NULL
GROUP BY invoice_date
ORDER BY invoice_date;
""",
"v_pos_top_customers": """
CREATE VIEW IF NOT EXISTS v_pos_top_customers AS
SELECT COALESCE(customer_name,'') AS customer_name,
       COALESCE(phone,'') AS phone,
       ROUND(SUM(COALESCE(total,0)), 2) AS total_spent,
       COUNT(*) AS invoices
FROM pos_orders
GROUP BY COALESCE(customer_name,''), COALESCE(phone,'')
ORDER BY total_spent DESC;
""",
}

INDEXES = [
"CREATE INDEX IF NOT EXISTS idx_pos_orders_date ON pos_orders(invoice_date);",
"CREATE INDEX IF NOT EXISTS idx_pos_orders_cust ON pos_orders(customer_name, phone);",
"CREATE INDEX IF NOT EXISTS idx_pos_items_order ON pos_order_items(order_id);",
"CREATE INDEX IF NOT EXISTS idx_products_name ON products(name);",
"CREATE INDEX IF NOT EXISTS idx_customers_phone ON customers(phone);",
]

def log(msg): print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)

def backup_db(path: Path):
    if SAFE_BACKUP and path.exists():
        bak = path.with_suffix(path.suffix + f".bak_{datetime.now():%Y%m%d_%H%M%S}")
        shutil.copy2(path, bak)
        log(f"Backup created → {bak}")

def ensure_schema(con: sqlite3.Connection):
    cur = con.cursor()
    for name, sql in SCHEMA_POS.items():
        cur.execute(sql)
    for idx in INDEXES:
        cur.execute(idx)
    for vname, vsql in VIEWS.items():
        cur.execute(vsql)
    con.commit()

def copy_table(con: sqlite3.Connection, src_db_alias: str, table: str):
    cur = con.cursor()
    # حاول أخذ نفس الأعمدة (قد تختلف)
    cols = [r[1] for r in cur.execute(f"PRAGMA {src_db_alias}.table_info({table})")]
    if not cols:
        log(f"- skip {table}: not found in {src_db_alias}")
        return 0
    # تأكد أن الوجهة موجودة
    dcols = [r[1] for r in cur.execute(f"PRAGMA table_info({table})")]
    common = [c for c in cols if c in dcols]
    if not common:
        log(f"- skip {table}: no common columns")
        return 0
    col_list = ",".join(common)
    # أدخل فقط السجلات غير الموجودة (حسب id إذا موجود)
    if "id" in common:
        sql = f"""
        INSERT OR IGNORE INTO {table} ({col_list})
        SELECT {col_list} FROM {src_db_alias}.{table};
        """
    else:
        # fallback: إدراج مباشر
        sql = f"""
        INSERT INTO {table} ({col_list})
        SELECT {col_list} FROM {src_db_alias}.{table};
        """
    cur.execute("BEGIN")
    cur.execute(sql)
    con.commit()
    inserted = cur.rowcount if cur.rowcount != -1 else 0
    log(f"✓ copied {table} (common cols: {len(common)})")
    return inserted

def upsert_customers_by_name_phone(con: sqlite3.Connection, src_db_alias: str):
    """
    دمج العملاء بدون تكرار باستخدام مفتاح طبيعي (name+phone).
    - إذا وُجد name+phone نفسه في الوجهة → لا تضيف صف جديد.
    - إذا غير موجود → INSERT.
    """
    cur = con.cursor()
    # تأكد من وجود UNIQUE على (name, phone) بشكل اختياري (إن لم يسبب مشاكل)
    cur.execute("""
        PRAGMA foreign_keys=OFF;
    """)
    # أضف قيود فريدة إن لم تكن موجودة عبر إنشاء index unique (لا يكسر الصفوف الحالية)
    cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_customers_name_phone ON customers(name, phone);")
    con.commit()

    cols_src = [r[1] for r in cur.execute(f"PRAGMA {src_db_alias}.table_info(customers)")]
    want = ["name","phone","phone2","address"]
    available = [c for c in want if c in cols_src]
    if "name" not in available or "phone" not in available:
        log("- skip upsert customers: missing name/phone in source")
        return 0

    sel_cols = ",".join(available)
    placeholders = ",".join(["?"] * len(available))

    # اجلب العملاء من المصدر
    rows = cur.execute(f"SELECT {sel_cols} FROM {src_db_alias}.customers").fetchall()
    inserted = 0
    cur.execute("BEGIN")
    for row in rows:
        # INSERT OR IGNORE بناءً على الـ unique index (name, phone)
        cur.execute(f"INSERT OR IGNORE INTO customers ({sel_cols}) VALUES ({placeholders})", row)
        inserted += cur.rowcount if cur.rowcount != -1 else 0
    con.commit()
    log(f"✓ upsert customers by (name,phone): +{inserted} inserted (duplicates auto-ignored)")
    return inserted

def main():
    if not APP_DB.exists():
        raise SystemExit(f"subs.db not found at {APP_DB}")
    if not POS_DB.exists():
        raise SystemExit(f"pos_subs.db not found at {POS_DB}")
    backup_db(APP_DB)
    con = sqlite3.connect(APP_DB)
    try:
        ensure_schema(con)
        con.execute(f"ATTACH DATABASE '{POS_DB.as_posix()}' AS posdb")
        # 1) دمج العملاء بدون تكرار
        upsert_customers_by_name_phone(con, "posdb")
        # 2) نسخ باقي الجداول (products, pos_orders, pos_order_items)
        for t in ("products","pos_orders","pos_order_items"):
            copy_table(con, "posdb", t)
        con.execute("DETACH DATABASE posdb")
        ensure_schema(con)  # لإعادة إنشاء Views/Indexes إذا لزم
    finally:
        con.close()
    log("All merged into subs.db successfully.")

if __name__ == "__main__":
    main()
