import os, sqlite3, shutil, datetime as dt
import pyodbc, pandas as pd

# ---------------- Conn to SQL Server (ImportedDB) ----------------
DRIVERS = ["{ODBC Driver 18 for SQL Server}", "{ODBC Driver 17 for SQL Server}", "{SQL Server}"]
SERVERS = [r"localhost\SQLEXPRESS", r"localhost", r"(localdb)\MSSQLLocalDB"]
DBNAME  = "ImportedDB"

# ---------------- Our db files ----------------
POS_DB = "pos_subs.db"   # staging
APP_DB = "subs.db"       # app db

HEADER_TABLE = "OrdinaryInvoices"
ITEMS_TABLE  = "Items"
LINES_TABLE  = "InvoicesItems"   # ← مصدر البنود المؤكد

REQ_POS_ITEMS_COLS = [
    "id", "order_id", "product_id", "product_sku", "product_name",
    "qty", "unit_price", "line_total"
]

def log(*a): print(f"[{dt.datetime.now():%H:%M:%S}]", *a)

def connect_mssql():
    last = None
    for d in DRIVERS:
        for s in SERVERS:
            try:
                cn = pyodbc.connect(
                    f"DRIVER={d};SERVER={s};DATABASE={DBNAME};Trusted_Connection=yes;Encrypt=no",
                    timeout=6,
                )
                log(f"Connected MSSQL via {d} @ {s}")
                return cn
            except Exception as e:
                last = e
    raise RuntimeError(f"Cannot connect to {DBNAME}. Last: {last}")

def table_exists(cn, name):
    cur = cn.cursor()
    r = cur.execute(
        "SELECT 1 FROM sys.objects WHERE object_id = OBJECT_ID(?) AND type='U'",
        f"dbo.{name}"
    ).fetchone()
    return bool(r)

def mssql_cols(cn, table):
    cur = cn.cursor()
    rows = cur.execute("""
        SELECT c.name FROM sys.columns c
        WHERE c.object_id = OBJECT_ID(?)
        ORDER BY column_id
    """, f"dbo.{table}").fetchall()
    return [r[0] for r in rows]

def pick(colnames, candidates):
    L = [c.lower() for c in colnames]
    for key in candidates:
        for i, name in enumerate(L):
            if key in name:
                return colnames[i]
    return None

# ---------------- ensure schemas ----------------
def ensure_pos_schema(db=POS_DB):
    with sqlite3.connect(db) as cn:
        cn.execute("""
        CREATE TABLE IF NOT EXISTS pos_order_items(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            product_id INTEGER,
            product_sku TEXT,
            product_name TEXT,
            qty REAL,
            unit_price REAL,
            line_total REAL
        );
        """)

def ensure_app_pos_items_schema(db=APP_DB):
    with sqlite3.connect(db) as cn:
        cur = cn.cursor()
        # هل الجدول موجود؟
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='pos_order_items'")
        exists = cur.fetchone() is not None

        if not exists:
            cur.execute("""
                CREATE TABLE pos_order_items(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    order_id INTEGER NOT NULL,
                    product_id INTEGER,
                    product_sku TEXT,
                    product_name TEXT,
                    qty REAL,
                    unit_price REAL,
                    line_total REAL
                );
            """)
            cn.commit()
            return

        # موجود → تأكد من الأعمدة
        cols = [r[1] for r in cur.execute("PRAGMA table_info(pos_order_items)").fetchall()]
        need = set(REQ_POS_ITEMS_COLS) - set(cols)
        if need:
            # إعادة بناء الجدول بدون خسارة ممكنة (ننسخ الأعمدة المشتركة)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS pos_order_items_new(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    order_id INTEGER NOT NULL,
                    product_id INTEGER,
                    product_sku TEXT,
                    product_name TEXT,
                    qty REAL,
                    unit_price REAL,
                    line_total REAL
                );
            """)
            common = [c for c in cols if c in REQ_POS_ITEMS_COLS and c != "id"]
            if common:
                cur.execute(f"""
                    INSERT INTO pos_order_items_new({",".join(common)})
                    SELECT {",".join(common)} FROM pos_order_items
                """)
            cur.execute("DROP TABLE pos_order_items")
            cur.execute("ALTER TABLE pos_order_items_new RENAME TO pos_order_items")
            cn.commit()

# ---------------- extraction ----------------
def extract_items(cn_mssql):
    for t in (HEADER_TABLE, ITEMS_TABLE, LINES_TABLE):
        if not table_exists(cn_mssql, t):
            raise RuntimeError(f"Missing table in MSSQL: {t}")

    item_cols = mssql_cols(cn_mssql, ITEMS_TABLE)
    col_name  = pick(item_cols, ["name", "itemname", "arabic", "desc"]) or "ID"
    col_sku   = pick(item_cols, ["sku", "barcode", "code", "itemnumber"])

    select_parts = [
        "CAST(ii.InvoiceID AS INT) AS order_id",
        "CAST(ii.ItemID AS INT)    AS product_id",
        "CAST(ii.Quantity AS FLOAT) AS qty",
        "CAST(ii.SellingPrice AS FLOAT) AS unit_price",
        "CAST(ii.Quantity AS FLOAT) * CAST(ii.SellingPrice AS FLOAT) AS line_total",
        f"CAST(COALESCE(it.[{col_name}], '') AS NVARCHAR(4000)) AS product_name",
        (f"CAST(COALESCE(it.[{col_sku}], '') AS NVARCHAR(255)) AS product_sku" if col_sku
         else "CAST('' AS NVARCHAR(255)) AS product_sku"),
    ]
    sql = f"""
        SELECT {", ".join(select_parts)}
        FROM dbo.{LINES_TABLE} ii
        LEFT JOIN dbo.{ITEMS_TABLE} it ON it.ID = ii.ItemID
    """

    log("Reading items from InvoicesItems …")
    df = pd.read_sql(sql, cn_mssql)   # تحذير pandas عن DBAPI2 طبيعي
    log(f"  rows fetched: {len(df)}")
    if df.empty:
        return 0

    ensure_pos_schema(POS_DB)
    with sqlite3.connect(POS_DB) as pos:
        df.to_sql("pos_order_items", pos, if_exists="replace", index=False)
    return len(df)

# ---------------- merge & totals ----------------
def merge_into_app_and_fix_totals():
    if not os.path.exists(APP_DB):
        raise SystemExit("subs.db not found in current folder.")
    # نسخة احتياطية
    shutil.copy2(APP_DB, APP_DB + ".bak_items_merge")

    ensure_app_pos_items_schema(APP_DB)

    with sqlite3.connect(APP_DB) as dst, sqlite3.connect(POS_DB) as src:
        dcur, scur = dst.cursor(), src.cursor()

        # نظّف القديمة ثم انسخ
        dcur.execute("DELETE FROM pos_order_items")
        rows = scur.execute("""
            SELECT order_id, product_id, product_sku, product_name, qty, unit_price, line_total
            FROM pos_order_items
        """).fetchall()
        dcur.executemany("""
            INSERT INTO pos_order_items(order_id, product_id, product_sku, product_name, qty, unit_price, line_total)
            VALUES(?,?,?,?,?,?,?)
        """, rows)
        log(f"Inserted {len(rows)} item rows into subs.db")

        # إعادة حساب إجماليات الفواتير الناقصة/الصفر
        dcur.execute("""
            UPDATE pos_orders
            SET total = (
                SELECT ROUND(COALESCE(SUM(line_total),0),2)
                FROM pos_order_items i
                WHERE i.order_id = pos_orders.id
            )
            WHERE total IS NULL OR total = 0
        """)
        dst.commit()
        log("Recomputed pos_orders.total from item lines where needed.")

def main():
    cn = connect_mssql()
    try:
        n = extract_items(cn)
        if n == 0:
            log("No item rows extracted from MSSQL.")
            return
        merge_into_app_and_fix_totals()
        log("All done. Open app → Reports → double-click any order.")
    finally:
        cn.close()

if __name__ == "__main__":
    main()
