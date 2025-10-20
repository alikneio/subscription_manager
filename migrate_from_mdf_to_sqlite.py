from __future__ import annotations
import os, sqlite3, pyodbc, pandas as pd, shutil, traceback
from pathlib import Path
from datetime import datetime

# ---------- إعدادات ----------
OUT_DB = Path("pos_subs.db").absolute()
TARGET_DATABASE = os.environ.get("MSSQL_DB") or "ImportedDB"
CHUNK_SIZE = 50000
SAFE_OVERWRITE = True

DRIVER_CANDIDATES = [
    "{ODBC Driver 18 for SQL Server}",
    "{ODBC Driver 17 for SQL Server}",
    "{SQL Server}",
]
SERVER_CANDIDATES = [
    os.environ.get("MSSQL_SERVER") or r"localhost\SQLEXPRESS",
    "localhost",
    r"(localdb)\MSSQLLocalDB",
]

def log(msg: str):
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)

def backup_then_remove(path: Path):
    if path.exists():
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        bak = path.with_suffix(f".bak_{ts}")
        shutil.copy2(path, bak)
        path.unlink()
        log(f"Backed up old DB → {bak.name}")

def try_connect_importeddb():
    last = None
    for drv in DRIVER_CANDIDATES:
        for srv in SERVER_CANDIDATES:
            conn = (
                f"DRIVER={drv};SERVER={srv};DATABASE={TARGET_DATABASE};"
                "Trusted_Connection=yes;Encrypt=no;TrustServerCertificate=yes;"
            )
            try:
                log(f"Trying DRIVER={drv}, SERVER={srv} ...")
                c = pyodbc.connect(conn, timeout=5)
                log(f"✓ Connected using DRIVER={drv}, SERVER={srv}, DB={TARGET_DATABASE}")
                return c
            except Exception as e:
                last = e
    raise RuntimeError(f"Cannot connect to SQL Server — last error: {last}")

def safe_read_sql(cnx, query: str) -> pd.DataFrame:
    try:
        return pd.read_sql(query, cnx)   # تحذير pandas بخصوص DBAPI2 عادي
    except Exception as e:
        log(f"! Query failed: {e}\n{query}\n")
        return pd.DataFrame()

def normalize(df: pd.DataFrame) -> pd.DataFrame:
    for c in df.select_dtypes(include=["object"]).columns:
        df[c] = df[c].astype(str).str.strip().replace({"None": ""})
    return df

def to_sql_chunked(df: pd.DataFrame, table: str, cnx_sqlite: sqlite3.Connection):
    """
    إدراج آمن: يملأ الأعمدة الناقصة بقيم None، ويحوّل NaN→None، ويرتّب الأعمدة حسب جدول SQLite.
    """
    if df.empty:
        return
    cur = cnx_sqlite.cursor()
    cur.execute(f"PRAGMA table_info({table})")
    cols = [r[1] for r in cur.fetchall()]  # ترتيب الأعمدة بالجدول

    # أضف أي عمود ناقص في df بقيمة None
    for col in cols:
        if col not in df.columns:
            df[col] = None

    # احتفظ فقط بأعمدة الجدول وبنفس الترتيب
    df = df[cols]
    # استبدل NaN بـ None
    df = df.where(pd.notnull(df), None)

    placeholders = ",".join(["?"] * len(cols))
    sql = f"INSERT INTO {table} ({','.join(cols)}) VALUES ({placeholders})"
    for i in range(0, len(df), CHUNK_SIZE):
        chunk = df.iloc[i:i+CHUNK_SIZE]
        try:
            cur.executemany(sql, chunk.values.tolist())
            cnx_sqlite.commit()
        except sqlite3.IntegrityError as e:
            log(f"! IntegrityError inserting into {table}: {e}")
        except sqlite3.InterfaceError as e:
            log(f"! InterfaceError inserting into {table}: {e}")
        log(f"  … inserted {min(i+CHUNK_SIZE, len(df))}/{len(df)} into {table}")

# ---------- مخطط SQLite ----------
SCHEMA = {
"customers": """
CREATE TABLE IF NOT EXISTS customers(
    id INTEGER PRIMARY KEY,
    name TEXT,
    phone TEXT,
    phone2 TEXT,
    address TEXT
);""",
"products": """
CREATE TABLE IF NOT EXISTS products(
    id INTEGER PRIMARY KEY,
    name TEXT,
    sku TEXT,
    category TEXT,
    price REAL,
    tax_rate REAL,
    track_stock INT,
    stock_qty REAL,
    notes TEXT,
    active INT
);""",
"pos_orders": """
CREATE TABLE IF NOT EXISTS pos_orders(
    id INTEGER PRIMARY KEY,
    counter TEXT,
    customer_id INT,
    customer_name TEXT,
    phone TEXT,
    invoice_date TEXT,
    subtotal REAL,
    discount REAL,
    total REAL,
    status TEXT,
    created_by TEXT,
    created_at TEXT
);""",
"pos_order_items": """
CREATE TABLE IF NOT EXISTS pos_order_items(
    id INTEGER PRIMARY KEY,
    order_id INT,
    product_id INT,
    name TEXT,
    qty REAL,
    unit_price REAL,
    tax_rate REAL,
    line_total REAL
);""",
}

def ensure_schema_clean(cnx_sqlite: sqlite3.Connection):
    cur = cnx_sqlite.cursor()
    for name, sql in SCHEMA.items():
        cur.execute(sql)
        cur.execute(f"DELETE FROM {name}")  # نبدأ نظيف
    cnx_sqlite.commit()

# ---------- سحب البيانات ----------
def extract_clients(cnx_mssql, cnx_sqlite):
    q = """
        SELECT
            CAST(ID AS INT)                      AS id,
            CAST(CompanyName AS NVARCHAR(4000))  AS name,
            CAST(PhoneNumber1 AS NVARCHAR(255))  AS phone,
            CAST(PhoneNumber2 AS NVARCHAR(255))  AS phone2,
            CAST(Address AS NVARCHAR(4000))      AS address
        FROM dbo.ClientDetails
        ORDER BY ID
    """
    df = safe_read_sql(cnx_mssql, q)
    if df.empty:
        log("- customers: 0 (source empty)")
        return 0
    df = normalize(df)
    # ID لازم رقم صحيح
    df["id"] = pd.to_numeric(df["id"], errors="coerce")
    before = len(df)
    df = df.dropna(subset=["id"])
    df["id"] = df["id"].astype(int)
    dropped = before - len(df)
    if dropped:
        log(f"⚠ dropped {dropped} invalid ID rows from customers")
    to_sql_chunked(df, "customers", cnx_sqlite)
    log(f"✓ customers: {len(df)}")
    return len(df)

def extract_invoices(cnx_mssql, cnx_sqlite):
    # خد الأعمدة الأساسية الموجودة فعلًا (counter/customer_id/status/created_by قد لا تكون موجودة عندك)
    q = """
        SELECT
            CAST(ID AS INT)                       AS id,
            CAST(CustomerName AS NVARCHAR(4000))  AS customer_name,
            CAST(PhoneNumber AS NVARCHAR(255))    AS phone,
            CAST(InvoiceDate AS DATE)             AS invoice_date,
            CAST(Debit AS FLOAT)                  AS subtotal,
            CAST(Discount AS FLOAT)               AS discount,
            CAST(CreateDate AS DATE)              AS created_at
        FROM dbo.OrdinaryInvoices
        ORDER BY ID
    """
    df = safe_read_sql(cnx_mssql, q)
    if df.empty:
        log("- pos_orders: 0 (source empty)")
        return 0
    df = normalize(df)
    df["id"] = pd.to_numeric(df["id"], errors="coerce")
    df = df.dropna(subset=["id"])
    df["id"] = df["id"].astype(int)

    df["subtotal"] = pd.to_numeric(df["subtotal"], errors="coerce").fillna(0.0)
    df["discount"] = pd.to_numeric(df["discount"], errors="coerce").fillna(0.0)
    df["total"] = df["subtotal"] - df["discount"]

    # أعمدة غير موجودة بالمصدر نضيفها افتراضيًا
    for col, default in {
        "counter": None,
        "customer_id": None,
        "status": "open",
        "created_by": None
    }.items():
        if col not in df.columns:
            df[col] = default

    # صياغة التواريخ
    for col in ("invoice_date", "created_at"):
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], errors="coerce").dt.strftime("%Y-%m-%d")

    to_sql_chunked(df, "pos_orders", cnx_sqlite)
    log(f"✓ pos_orders: {len(df)}")
    return len(df)

def derive_customers_from_orders(cnx_sqlite):
    df = pd.read_sql("SELECT DISTINCT customer_name, phone FROM pos_orders", cnx_sqlite)
    if df.empty:
        return 0
    df = normalize(df)
    df["id"] = range(100000, 100000 + len(df))
    df["phone2"] = ""
    df["address"] = ""
    out = df.rename(columns={"customer_name": "name"})[["id","name","phone","phone2","address"]]
    to_sql_chunked(out, "customers", cnx_sqlite)
    log(f"✓ customers (derived from orders): {len(out)}")
    return len(out)

# ---------- main ----------
def main():
    log(f"Output SQLite: {OUT_DB}")
    if SAFE_OVERWRITE and OUT_DB.exists():
        backup_then_remove(OUT_DB)

    cnx_mssql = try_connect_importeddb()
    cnx_sqlite = sqlite3.connect(OUT_DB)
    ensure_schema_clean(cnx_sqlite)

    total = {"customers": 0, "pos_orders": 0}

    try:
        total["customers"] = extract_clients(cnx_mssql, cnx_sqlite)
        total["pos_orders"] = extract_invoices(cnx_mssql, cnx_sqlite)

        if total["customers"] == 0 and total["pos_orders"] > 0:
            total["customers"] = derive_customers_from_orders(cnx_sqlite)

        cnx_sqlite.commit()
    except Exception:
        log("! Error during migration:")
        traceback.print_exc()
    finally:
        cnx_sqlite.close()
        cnx_mssql.close()

    log("=== SUMMARY ===")
    for k, v in total.items():
        log(f"{k}: {v}")
    log("All done → pos_subs.db is ready.")

if __name__ == "__main__":
    main()
