# utils.py
from __future__ import annotations

import os, json, csv, shutil, sqlite3, urllib.parse, webbrowser
from datetime import datetime, timedelta, date
from collections import defaultdict
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

# ---------------- Basics / Paths ----------------
APP_DIR_NAME = "SubscriptionManager"
DATE_FMT = "%Y-%m-%d"

def app_data_dir() -> str:
    """
    App data directory. On Windows uses %LOCALAPPDATA% if available, else ~ (home).
    Creates subfolders: backups, invoices.
    """
    base = os.getenv("LOCALAPPDATA") or os.path.expanduser("~")
    d = os.path.join(base, APP_DIR_NAME)
    os.makedirs(d, exist_ok=True)
    os.makedirs(os.path.join(d, "backups"), exist_ok=True)
    os.makedirs(os.path.join(d, "invoices"), exist_ok=True)
    return d

DB_FILE        = os.path.join(app_data_dir(), "subs.db")
SETTINGS_JSON  = os.path.join(app_data_dir(), "settings.json")
PRESETS_FILE   = os.path.join(app_data_dir(), "service_presets.json")

# ---------------- Defaults / Settings ----------------
PRESETS_DEFAULT = {
    "Netflix":{"plan":"Standard","days":30,"price":6.99},
    "Shahid":{"plan":"VIP","days":30,"price":5.99},
    "OSN":{"plan":"Premium","days":30,"price":9.99},
    "Disney+":{"plan":"Monthly","days":30,"price":8.99},
    "BeIN":{"plan":"Monthly","days":30,"price":12.99},
    "Prime Video":{"plan":"Monthly","days":30,"price":5.99},
    "Apple TV+":{"plan":"Monthly","days":30,"price":6.99}
}

def load_json_or_default(path: str, default_obj):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        # deep copy-like fallback
        return json.loads(json.dumps(default_obj))

def save_json(path: str, obj) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)

def load_settings() -> dict:
    """
    Settings with sane defaults.
    """
    return load_json_or_default(SETTINGS_JSON, {
        "currency": "USD",
        "theme": "dark",
        "app_name": "Subscription Manager",
        "default_country_code": "+961",
        "saved_search": "",
        "saved_service": "All",
        "saved_status": "All",
        "saved_paid": "Any",
        "saved_show_archived": False,
        "saved_days": 7,
        "reminder_schedule": [7, 3, 1, 0]
    })

def save_settings(s: dict) -> None:
    save_json(SETTINGS_JSON, s)

def load_presets() -> dict:
    return load_json_or_default(PRESETS_FILE, PRESETS_DEFAULT)

def save_presets(p: dict) -> None:
    save_json(PRESETS_FILE, p)

# --- ضع هذا التعريف بدل الدالة القديمة في utils.py ---
def load_stylesheet(theme: str = "light") -> str:
    """
    theme:
      - "light": نرجّع QSS مضيء مع كروت داكنة وحدود ناعمة.
      - "dark":  إن وُجد assets/aurora_dark.qss نقرأه، وإلا fallback بسيط.
    """
    theme = str(theme or "light").lower()
    if theme != "dark":
        # ===== Light QSS (خلفية بيضاء، نص أسود، كروت داكنة) =====
        return """
* { font-family: 'Segoe UI','Inter','Cairo',sans-serif; font-size: 12.5px; }
QMainWindow, QWidget { background: #fafbff; color: #101418; }
QLabel[heading="true"] { font-weight: 800; font-size: 18px; color: #12161c; }
#Card {
  background: #111827;           /* كروت داكنة أنيقة */
  color: #f8fafc;
  border: 1px solid rgba(17,24,39,0.25);
  border-radius: 12px;
}
#TopBar, #SideRail { background: transparent; }

QLineEdit, QSpinBox, QDoubleSpinBox, QDateEdit, QTimeEdit, QDateTimeEdit,
QComboBox, QTextEdit, QPlainTextEdit {
  background: #ffffff;
  color: #0b1220;
  border: 1px solid #d9e0ea;
  border-radius: 10px;
  padding: 6px 9px;
  selection-background-color: #3b82f6;
  selection-color: #ffffff;
}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QDateEdit:focus,
QTimeEdit:focus, QDateTimeEdit:focus, QComboBox:focus, QTextEdit:focus,
QPlainTextEdit:focus { border: 1px solid #3b82f6; }

QPushButton {
  background: #111827; color: #f8fafc;
  border: 1px solid rgba(17,24,39,0.25);
  border-radius: 10px; padding: 8px 12px;
}
QPushButton:hover   { background: #0f172a; }
QPushButton:pressed { background: #0b1220; }
QPushButton#Primary { background: #2563eb; border: none; color: #ffffff; }
QPushButton#Primary:hover { background: #1d4ed8; }

QToolButton {
  background: #ffffff; color: #0b1220;
  border: 1px solid #d9e0ea; border-radius: 12px; padding: 10px 12px;
}
QToolButton:hover   { background: #f2f5fb; }
QToolButton:checked { background: #e8eefc; border-color: #2563eb; color: #0b1220; }

QTableView {
  background: #ffffff; color: #0b1220;
  gridline-color: #e5eaf2; border: 1px solid #dfe6f0; border-radius: 10px;
  alternate-background-color: #f7f9fd;
}
QHeaderView::section {
  background: #ffffff; color: #3a4657; border: 1px solid #dfe6f0; padding: 7px 8px;
}
QTableCornerButton::section { background: #ffffff; border: 1px solid #dfe6f0; }
QTableView::item:selected   { background: #dbe7ff; color: #0b1220; }

QMenu { background: #ffffff; color: #0b1220; border: 1px solid #dfe6f0; padding: 6px; }
QMenu::item:selected { background: #e8eefc; }
QToolTip { background: #111827; color: #f8fafc; border: 1px solid rgba(255,255,255,0.12); border-radius: 6px; padding: 6px 8px; }
"""
    # --- dark fallback ---
    try:
        base_dir = os.path.dirname(os.path.abspath(__file__))
        qss_path = os.path.join(os.path.dirname(base_dir), "assets", "aurora_dark.qss")
        with open(qss_path, "r", encoding="utf-8") as f:
            return f.read()
    except Exception:
        return ""  # في حال غاب الملف


# ---------------- Dates helpers ----------------
def parse_date(s: str) -> date:
    return datetime.strptime(s, DATE_FMT).date()

def fmt_date(d: date) -> str:
    return d.strftime(DATE_FMT)

def compute_status(days_left: int) -> str:
    if days_left < 0:
        return "Expired"
    if days_left <= 7:
        return "Soon"
    return "Active"

# ---------------- DB: Safe schema migrations ----------------
def _table_has_column(cur: sqlite3.Cursor, table: str, col: str) -> bool:
    cur.execute(f"PRAGMA table_info({table})")
    return any(row[1] == col for row in cur.fetchall())

def _init_alerts_db(cur: sqlite3.Cursor) -> None:
    cur.execute("""
        CREATE TABLE IF NOT EXISTS alerts(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          type TEXT,
          level TEXT,
          title TEXT,
          message TEXT,
          created_at TEXT,
          due_date TEXT,
          subscription_id INTEGER,
          customer_name TEXT,
          phone TEXT,
          status TEXT DEFAULT 'new',
          snooze_until TEXT
        );
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_alerts_status ON alerts(status)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_alerts_created ON alerts(created_at)")

def ensure_all_migrations() -> None:
    """
    Ensure required tables/columns exist (idempotent).
    Will not delete or damage existing data.
    """
    con = sqlite3.connect(DB_FILE)
    cur = con.cursor()

    # Create minimal subscriptions if missing
    cur.execute("""
        CREATE TABLE IF NOT EXISTS subscriptions(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          customer_name TEXT NOT NULL,
          phone TEXT,
          service TEXT NOT NULL,
          plan TEXT,
          start_date TEXT NOT NULL,
          end_date TEXT NOT NULL
        );
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS pos_orders(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          invoice_date TEXT NOT NULL,
          counter TEXT,
          customer_name TEXT,
          phone TEXT,
          total REAL DEFAULT 0,
          total_cost REAL DEFAULT 0,
          profit REAL DEFAULT 0
        );
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS pos_order_items(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          order_id INTEGER NOT NULL REFERENCES pos_orders(id) ON DELETE CASCADE,
          item_name TEXT NOT NULL,
          qty REAL NOT NULL DEFAULT 1,
          unit_price REAL NOT NULL DEFAULT 0,
          wholesale_price REAL DEFAULT 0,
          cost REAL DEFAULT 0,
          line_total REAL DEFAULT 0,
          line_cost REAL DEFAULT 0,
          line_profit REAL DEFAULT 0
        );
    """)
    try: cur.execute("CREATE INDEX IF NOT EXISTS idx_pos_date ON pos_orders(invoice_date)")
    except Exception: pass

    # Add missing columns (safe)
    cols_to_add = [
        ("price",           "REAL",    "NULL"),
        ("notes",           "TEXT",    "''"),
        ("payment_status",  "TEXT",    "'Unpaid'"),
        ("payment_date",    "TEXT",    "NULL"),
        ("payment_method",  "TEXT",    "NULL"),
        ("archived",        "INTEGER", "0"),
        ("tags",            "TEXT",    "''"),
        ("auto_renew_days", "INTEGER", "0"),
        ("last_reminded",   "TEXT",    "NULL"),
        ("next_reminder",   "TEXT",    "NULL"),
    ]
    for name, typ, default in cols_to_add:
        if not _table_has_column(cur, "subscriptions", name):
            cur.execute(f"ALTER TABLE subscriptions ADD COLUMN {name} {typ} DEFAULT {default}")

    # Useful indices
    try: cur.execute("CREATE INDEX IF NOT EXISTS idx_end   ON subscriptions(end_date)")
    except Exception: pass
    try: cur.execute("CREATE INDEX IF NOT EXISTS idx_arch  ON subscriptions(archived)")
    except Exception: pass
    try: cur.execute("CREATE INDEX IF NOT EXISTS idx_paid  ON subscriptions(payment_status)")
    except Exception: pass

    # Alerts table
    _init_alerts_db(cur)

    con.commit()
    con.close()

def init_db() -> None:
    """
    Initialize DB (first-run friendly) then run migrations.
    """
    con = sqlite3.connect(DB_FILE)
    cur = con.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS subscriptions(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          customer_name TEXT NOT NULL,
          phone TEXT,
          service TEXT NOT NULL,
          plan TEXT,
          start_date TEXT NOT NULL,
          end_date TEXT NOT NULL
        );
    """)
    con.commit()
    con.close()
    ensure_all_migrations()

def init_all_db() -> None:
    """
    Backward-compatible alias.
    """
    ensure_all_migrations()

    # =============== POS SCHEMA & HELPERS ===============
def ensure_pos_schema() -> None:
    """
    يضمن وجود جداول POS ويجري ترقية آمنة لجدول products إن كان قديماً.
    - products: يضيف الأعمدة الناقصة (sku, price_retail, price_wholesale, price_special, stock, notes)
    - pos_orders / pos_order_items: تُنشأ إن لم تكن موجودة
    """
    con = sqlite3.connect(DB_FILE)
    cur = con.cursor()

    # جدول المنتجات (حدّ أدنى ثم ترقية آمنة)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS products(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          name TEXT NOT NULL
        );
    """)

    # أعمدة مطلوبة مع النوع والـ DEFAULT
    required_cols = [
        ("sku",            "TEXT",  "NULL"),
        ("price_retail",   "REAL",  "0"),
        ("price_wholesale","REAL",  "0"),
        ("price_special",  "REAL",  "NULL"),
        ("stock",          "REAL",  "0"),
        ("notes",          "TEXT",  "NULL"),
    ]
    for col, typ, default in required_cols:
        try:
            if not _table_has_column(cur, "products", col):
                cur.execute(f"ALTER TABLE products ADD COLUMN {col} {typ} DEFAULT {default}")
        except Exception:
            # لو كان SQLite قديم جداً أو حصل أي تعارض، نتجاهل (الجدول سيبقى يعمل)
            pass

    # فهارس مساعدة
    try: cur.execute("CREATE INDEX IF NOT EXISTS idx_products_name ON products(name)")
    except Exception: pass
    try: cur.execute("CREATE INDEX IF NOT EXISTS idx_products_sku  ON products(sku)")
    except Exception: pass

    # جدول الفواتير
    cur.execute("""
    CREATE TABLE IF NOT EXISTS pos_orders(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      invoice_date TEXT NOT NULL,
      counter TEXT,
      customer_name TEXT,
      phone TEXT,
      total REAL DEFAULT 0
    );
    """)

    # جدول بنود الفاتورة
    cur.execute("""
    CREATE TABLE IF NOT EXISTS pos_order_items(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      order_id INTEGER NOT NULL,
      product_id INTEGER,
      product_name TEXT NOT NULL,
      qty REAL NOT NULL,
      unit_price REAL NOT NULL,
      line_total REAL NOT NULL,
      FOREIGN KEY(order_id) REFERENCES pos_orders(id) ON DELETE CASCADE
    );
    """)

    con.commit()
    con.close()



def products_search(q: str, limit: int = 50) -> list[dict]:
    """
    بحث سريع بالاسم/الـSKU.
    """
    ensure_pos_schema()
    con = sqlite3.connect(DB_FILE)
    cur = con.cursor()
    like = f"%{q.strip()}%" if q else "%"
    cur.execute("""
        SELECT id, name, IFNULL(sku,''), IFNULL(price_retail,0), IFNULL(price_wholesale,0),
               IFNULL(price_special,''), IFNULL(stock,0)
        FROM products
        WHERE name LIKE ? OR IFNULL(sku,'') LIKE ?
        ORDER BY name LIMIT ?
    """, (like, like, int(limit)))
    rows = cur.fetchall()
    con.close()
    out = []
    for r in rows:
        out.append({
            "id": r[0],
            "name": r[1],
            "sku": r[2],
            "price_retail": float(r[3] or 0),
            "price_wholesale": float(r[4] or 0),
            "price_special": (None if r[5] in (None, "", " ") else float(r[5])),
            "stock": float(r[6] or 0),
        })
    return out


def product_get(pid: int) -> dict | None:
    ensure_pos_schema()
    con = sqlite3.connect(DB_FILE)
    cur = con.cursor()
    cur.execute("""SELECT id, name, IFNULL(sku,''), IFNULL(price_retail,0), IFNULL(price_wholesale,0),
                          IFNULL(price_special,''), IFNULL(stock,0), IFNULL(notes,'')
                   FROM products WHERE id=?""", (pid,))
    r = cur.fetchone()
    con.close()
    if not r:
        return None
    return {
        "id": r[0], "name": r[1], "sku": r[2],
        "price_retail": float(r[3] or 0),
        "price_wholesale": float(r[4] or 0),
        "price_special": (None if r[5] in (None,""," ") else float(r[5])),
        "stock": float(r[6] or 0),
        "notes": r[7]
    }


def product_adjust_stock(pid: int, delta: float) -> None:
    """
    ينقص/يزيد المخزون بقيمة delta (سالب للبيع).
    """
    ensure_pos_schema()
    con = sqlite3.connect(DB_FILE)
    cur = con.cursor()
    cur.execute("UPDATE products SET stock = IFNULL(stock,0) + ? WHERE id=?", (float(delta), pid))
    con.commit()
    con.close()


def pos_save_invoice(invoice_date: str, counter: str | None, customer: str | None,
                     phone: str | None, items: list[dict]) -> int:
    """
    يحفظ الفاتورة وبنودها ويرجع رقم الفاتورة.
    items: قائمة قواميس مثل:
      {"product_id": 12, "product_name":"...", "qty":2, "unit_price":15000}
    """
    ensure_pos_schema()
    total = 0.0
    for it in items:
        qty = float(it.get("qty", 0) or 0)
        price = float(it.get("unit_price", 0) or 0)
        total += qty * price

    con = sqlite3.connect(DB_FILE)
    cur = con.cursor()
    cur.execute("""INSERT INTO pos_orders(invoice_date,counter,customer_name,phone,total)
                   VALUES(?,?,?,?,?)""",
                (invoice_date, counter or None, customer or None, phone or None, total))
    order_id = cur.lastrowid

    for it in items:
        name = it.get("product_name") or ""
        pid = it.get("product_id")
        qty = float(it.get("qty", 0) or 0)
        unit = float(it.get("unit_price", 0) or 0)
        line = qty * unit
        cur.execute("""INSERT INTO pos_order_items(order_id,product_id,product_name,qty,unit_price,line_total)
                       VALUES(?,?,?,?,?,?)""",
                    (order_id, pid, name, qty, unit, line))
        # خصم من المخزون لو عندنا product_id
        if pid:
            try:
                product_adjust_stock(int(pid), -qty)
            except Exception:
                pass

    con.commit()
    con.close()
    return order_id
# ============ END POS HELPERS ============


# === ضِف هذا داخل utils.py ===

def _ensure_products_schema(cur: sqlite3.Cursor) -> None:
    # جدول المنتجات
    cur.execute("""
        CREATE TABLE IF NOT EXISTS products(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          sku TEXT UNIQUE NOT NULL,
          name TEXT,
          service TEXT,
          plan TEXT,
          duration_days INTEGER DEFAULT 30,
          is_bundle INTEGER DEFAULT 0,
          active INTEGER DEFAULT 1,
          notes TEXT,
          tags TEXT
        );
    """)
    # تأكد من الأعمدة الناقصة (للترقيات القديمة)
    for col, typ, default in [
        ("name",          "TEXT",    "NULL"),
        ("service",       "TEXT",    "NULL"),
        ("plan",          "TEXT",    "NULL"),
        ("duration_days", "INTEGER", "30"),
        ("is_bundle",     "INTEGER", "0"),
        ("active",        "INTEGER", "1"),
        ("notes",         "TEXT",    "NULL"),
        ("tags",          "TEXT",    "NULL"),
    ]:
        if not _table_has_column(cur, "products", col):
            cur.execute(f"ALTER TABLE products ADD COLUMN {col} {typ} DEFAULT {default}")

    # جدول أسعار المنتجات (بدون تعابير داخل المفاتيح)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS product_prices(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          sku TEXT NOT NULL,
          currency TEXT NOT NULL,
          list_price REAL DEFAULT 0,
          cost_price REAL DEFAULT 0,
          price_list TEXT DEFAULT '',
          valid_from TEXT,
          valid_to TEXT
        );
    """)
    # قيد فريد بدلاً من تعبير داخل PRIMARY KEY
    cur.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_product_prices_key
        ON product_prices(sku, currency, list_price, price_list);
    """)

    # مكونات البندل
    cur.execute("""
        CREATE TABLE IF NOT EXISTS product_items(
          bundle_sku TEXT NOT NULL,
          item_sku   TEXT NOT NULL,
          qty        INTEGER DEFAULT 1
        );
    """)

    # فهارس مفيدة
    try: cur.execute("CREATE INDEX IF NOT EXISTS idx_products_sku ON products(sku)")
    except Exception: pass
    try: cur.execute("CREATE INDEX IF NOT EXISTS idx_products_service_plan ON products(service, plan)")
    except Exception: pass
    try: cur.execute("CREATE INDEX IF NOT EXISTS idx_prices_sku ON product_prices(sku)")
    except Exception: pass



def _ensure_pos_schema(cur: sqlite3.Cursor) -> None:
    """
    اختياري: لضمان وجود جداول POS الأساسية لو ما كانت موجودة.
    يبقى كما هو إن كانت عندك بالفعل.
    """
    cur.execute("""
        CREATE TABLE IF NOT EXISTS pos_orders(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          invoice_date TEXT,         -- 'YYYY-MM-DD'
          counter TEXT,
          customer_name TEXT,
          phone TEXT,
          total REAL DEFAULT 0
        );
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS pos_order_items(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          order_id INTEGER NOT NULL,
          product_sku TEXT,
          product_name TEXT,
          qty REAL DEFAULT 1,
          unit_price REAL DEFAULT 0,
          line_total REAL DEFAULT 0,
          FOREIGN KEY(order_id) REFERENCES pos_orders(id)
        );
    """)
    try: cur.execute("CREATE INDEX IF NOT EXISTS idx_pos_orders_date ON pos_orders(invoice_date)")
    except Exception: pass
    try: cur.execute("CREATE INDEX IF NOT EXISTS idx_pos_items_order ON pos_order_items(order_id)")
    except Exception: pass


# === عدّل ensure_all_migrations() لاستدعاء الدوال أعلاه ===
def ensure_all_migrations() -> None:
    """
    Ensure required tables/columns exist (idempotent).
    Will not delete or damage existing data.
    """
    con = sqlite3.connect(DB_FILE)
    cur = con.cursor()

    # subscriptions + alerts (كما كانت)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS subscriptions(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          customer_name TEXT NOT NULL,
          phone TEXT,
          service TEXT NOT NULL,
          plan TEXT,
          start_date TEXT NOT NULL,
          end_date TEXT NOT NULL
        );
    """)
    cols_to_add = [
        ("price",           "REAL",    "NULL"),
        ("notes",           "TEXT",    "''"),
        ("payment_status",  "TEXT",    "'Unpaid'"),
        ("payment_date",    "TEXT",    "NULL"),
        ("payment_method",  "TEXT",    "NULL"),
        ("archived",        "INTEGER", "0"),
        ("tags",            "TEXT",    "''"),
        ("auto_renew_days", "INTEGER", "0"),
        ("last_reminded",   "TEXT",    "NULL"),
        ("next_reminder",   "TEXT",    "NULL"),
    ]
    for name, typ, default in cols_to_add:
        if not _table_has_column(cur, "subscriptions", name):
            cur.execute(f"ALTER TABLE subscriptions ADD COLUMN {name} {typ} DEFAULT {default}")

    try: cur.execute("CREATE INDEX IF NOT EXISTS idx_end   ON subscriptions(end_date)")
    except Exception: pass
    try: cur.execute("CREATE INDEX IF NOT EXISTS idx_arch  ON subscriptions(archived)")
    except Exception: pass
    try: cur.execute("CREATE INDEX IF NOT EXISTS idx_paid  ON subscriptions(payment_status)")
    except Exception: pass

    _init_alerts_db(cur)

    # === جديد: جداول المنتجات والأسعار والبندلات
    _ensure_products_schema(cur)

    # === اختياري/مفيد لصفحات POS والتقارير
    _ensure_pos_schema(cur)

    con.commit()
    con.close()


# ---------------- Query helpers ----------------
def db_query(search: str = "", service: str = "All", include_archived: bool = False,
             paid_filter: str = "Any", tag_query: str = "") -> list[dict]:
    ensure_all_migrations()
    con = sqlite3.connect(DB_FILE)
    cur = con.cursor()

    q = """SELECT id,customer_name,phone,service,plan,start_date,end_date,price,notes,
                  payment_status,payment_date,payment_method,archived,tags,
                  IFNULL(auto_renew_days,0), IFNULL(last_reminded,''), IFNULL(next_reminder,'')
           FROM subscriptions"""
    params = []
    cond = []

    if search:
        like = f"%{search}%"
        cond.append("(customer_name LIKE ? OR phone LIKE ? OR service LIKE ? OR plan LIKE ? OR notes LIKE ? OR tags LIKE ?)")
        params += [like, like, like, like, like, like]
    if service != "All":
        cond.append("service=?"); params.append(service)
    if not include_archived:
        cond.append("archived=0")
    if paid_filter == "Paid":
        cond.append("payment_status='Paid'")
    elif paid_filter == "Unpaid":
        cond.append("payment_status!='Paid'")
    if tag_query:
        for tag in [t.strip() for t in tag_query.split(",") if t.strip()]:
            cond.append("tags LIKE ?"); params.append(f"%{tag}%")

    if cond:
        q += " WHERE " + " AND ".join(cond)
    q += " ORDER BY date(end_date) ASC"

    cur.execute(q, params)
    rows = cur.fetchall()
    con.close()

    today = datetime.now().date()
    out = []
    for r in rows:
        end = parse_date(r[6])
        days_left = (end - today).days
        out.append({
            "id": r[0], "name": r[1], "phone": r[2], "service": r[3], "plan": r[4],
            "start": r[5], "end": r[6], "price": r[7],
            "notes": r[8] or "",
            "payment_status": r[9] or "Unpaid", "payment_date": r[10] or "",
            "payment_method": r[11] or "", "archived": int(r[12] or 0), "tags": r[13] or "",
            "status": compute_status(days_left), "days_left": days_left,
            "auto_renew_days": int(r[14] or 0),
            "last_reminded": r[15] or "",
            "next_reminder": r[16] or ""
        })
    return out

def db_add(d: dict) -> None:
    ensure_all_migrations()
    con = sqlite3.connect(DB_FILE)
    cur = con.cursor()
    cur.execute("""INSERT INTO subscriptions(customer_name,phone,service,plan,start_date,end_date,price,notes,tags,auto_renew_days)
                   VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (d["customer_name"], d["phone"], d["service"], d["plan"], d["start_date"], d["end_date"],
                 d.get("price", None), d.get("notes",""), d.get("tags",""), int(d.get("auto_renew_days",0) or 0)))
    con.commit()
    con.close()

def db_update(id_: int, d: dict) -> None:
    ensure_all_migrations()
    con = sqlite3.connect(DB_FILE)
    cur = con.cursor()
    cur.execute("""UPDATE subscriptions
                   SET customer_name=?,phone=?,service=?,plan=?,start_date=?,end_date=?,price=?,notes=?,tags=?,auto_renew_days=?
                   WHERE id=?""",
                (d["customer_name"], d["phone"], d["service"], d["plan"], d["start_date"], d["end_date"],
                 d.get("price", None), d.get("notes",""), d.get("tags",""), int(d.get("auto_renew_days",0) or 0), id_))
    con.commit()
    con.close()

def db_delete(id_: int) -> None:
    con = sqlite3.connect(DB_FILE)
    cur = con.cursor()
    cur.execute("DELETE FROM subscriptions WHERE id=?", (id_,))
    con.commit()
    con.close()

def db_mark_paid(ids: list[int], method: str, date_str: str) -> None:
    con = sqlite3.connect(DB_FILE)
    cur = con.cursor()
    for sid in ids:
        cur.execute("""UPDATE subscriptions SET payment_status='Paid', payment_method=?, payment_date=? WHERE id=?""",
                    (method, date_str, sid))
    con.commit()
    con.close()

def db_mark_unpaid(ids: list[int]) -> None:
    con = sqlite3.connect(DB_FILE)
    cur = con.cursor()
    for sid in ids:
        cur.execute("""UPDATE subscriptions SET payment_status='Unpaid', payment_method=NULL, payment_date=NULL WHERE id=?""", (sid,))
    con.commit()
    con.close()

def kpi_counts(currency: str = "USD"):
    rows = db_query()
    counts = {"Active": 0, "Soon": 0, "Expired": 0}
    total_paid = 0.0
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
        if r["payment_status"] == "Paid" and r["price"] is not None:
            total_paid += float(r["price"])
    return counts, total_paid, currency

# ---------------- WhatsApp / phones ----------------
def normalize_phone(raw: str, cc: str = "+961") -> str:
    t = (raw or "").strip()
    digits = "".join(ch for ch in t if ch.isdigit())
    if not digits:
        return ""
    if t.startswith("+"):
        return "+" + digits
    if t.startswith("00"):
        return "+" + digits[2:]
    if digits.startswith("0"):
        return cc + digits[1:]
    return cc + digits

def open_wa(text: str, raw_phone: str, default_cc: str = "+961") -> bool:
    pn = normalize_phone(raw_phone, default_cc)
    if not pn:
        return False
    url = f"https://wa.me/{pn.lstrip('+')}?text=" + urllib.parse.quote(text)
    webbrowser.open(url)
    return True

# ---------------- Invoice PDF ----------------
def generate_invoice_pdf(row: dict, app_name: str = "Subscription Manager", currency: str = "USD") -> str:
    inv_dir = os.path.join(app_data_dir(), "invoices")
    os.makedirs(inv_dir, exist_ok=True)
    inv_no = f"{datetime.now().strftime('%Y%m%d%H%M%S')}-{row['id']}"
    filename = os.path.join(inv_dir, f"INV_{inv_no}.pdf")

    c = canvas.Canvas(filename, pagesize=A4)
    w, h = A4
    c.setFont("Helvetica-Bold", 18); c.drawString(40, h-60, app_name)
    c.setFont("Helvetica", 10)
    c.drawString(40, h-78, f"Invoice No: {inv_no}")
    c.drawString(40, h-92, f"Date: {datetime.now().strftime('%Y-%m-%d')}")
    c.setFont("Helvetica-Bold", 12); c.drawString(40, h-130, "Bill To:")
    c.setFont("Helvetica", 12)
    c.drawString(40, h-148, f"Name: {row['name']}")
    c.drawString(40, h-164, f"Phone: {row['phone']}")
    y = h-210
    c.setFont("Helvetica-Bold", 12)
    c.drawString(40, y, "Service"); c.drawString(220, y, "Plan"); c.drawString(340, y, "Period"); c.drawString(500, y, "Price")
    c.setFont("Helvetica", 12)
    y -= 20
    period = f"{row['start']} -> {row['end']}"
    price_txt = f"{(row['price'] or 0):.2f} {currency}"
    c.drawString(40, y, str(row["service"]))
    c.drawString(220, y, str(row["plan"]))
    c.drawString(340, y, period)
    c.drawRightString(560, y, price_txt)
    c.setFont("Helvetica-Oblique", 9); c.drawRightString(560, 40, "Thank you!")
    c.showPage(); c.save()
    return filename

# ---------------- CSV / Backup / iCal / Reports / Duplicates ----------------
def export_csv(path: str, rows: list[dict]) -> None:
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["id","customer_name","phone","service","plan","start_date","end_date",
                    "price","status","days_left","tags","notes","payment_status","payment_date","payment_method","auto_renew_days"])
        for r in rows:
            w.writerow([r["id"], r["name"], r["phone"], r["service"], r["plan"], r["start"], r["end"],
                        r["price"], r["status"], r["days_left"], r.get("tags",""), r["notes"],
                        r["payment_status"], r["payment_date"], r["payment_method"], r.get("auto_renew_days",0)])

def import_csv_dedup(path: str) -> tuple[int, int]:
    mapping = {
        "customer_name": {"customer_name","name","fullname","full_name"},
        "phone": {"phone","mobile","tel"},
        "service": {"service","platform"},
        "plan": {"plan","pkg","package"},
        "start_date": {"start","start_date","begin"},
        "end_date": {"end","end_date","expiry","expires"},
        "price": {"price","amount","cost"},
        "notes": {"notes","note","comment"},
        "payment_status": {"payment_status","paid"},
        "payment_date": {"payment_date","paid_date"},
        "payment_method": {"payment_method","paid_by","method"},
        "tags": {"tags"},
        "auto_renew_days": {"auto_renew_days", "auto_renew", "renew_days"}
    }
    def map_key(k: str):
        k = k.strip().lower()
        for tgt, keys in mapping.items():
            if k in keys: return tgt
        return None

    ins, upd = 0, 0
    con = sqlite3.connect(DB_FILE)
    cur = con.cursor()
    with open(path, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            d = {"customer_name":"", "phone":"", "service":"Other", "plan":"",
                 "start_date": datetime.now().strftime(DATE_FMT),
                 "end_date": (datetime.now().date()+timedelta(days=30)).strftime(DATE_FMT),
                 "price": None, "notes":"", "payment_status":"Unpaid",
                 "payment_date": None, "payment_method": None, "tags":"", "auto_renew_days": 0}
            for k, v in row.items():
                mk = map_key(k)
                if not mk: continue
                v = (v or "").strip()
                if mk in ("start_date","end_date","payment_date") and v:
                    try:
                        if "/" in v:
                            dd, mm, yy = v.split("/")
                            v = f"{yy}-{mm.zfill(2)}-{dd.zfill(2)}"
                    except Exception:
                        pass
                d[mk] = v
            if not d["customer_name"]: continue
            try: d["price"] = float(d["price"]) if d["price"] not in (None,""," ") else None
            except Exception: d["price"] = None
            try: d["auto_renew_days"] = int(d.get("auto_renew_days") or 0)
            except Exception: d["auto_renew_days"] = 0

            cur.execute("""SELECT id FROM subscriptions
                           WHERE customer_name=? AND phone=? AND service=?
                           ORDER BY id DESC LIMIT 1""",
                        (d["customer_name"], d["phone"], d["service"]))
            ex = cur.fetchone()
            if ex:
                sid = ex[0]
                cur.execute("""UPDATE subscriptions SET plan=?, start_date=?, end_date=?, price=?, notes=?, tags=?,
                               payment_status=?, payment_date=?, payment_method=?, auto_renew_days=?
                               WHERE id=?""",
                            (d["plan"], d["start_date"], d["end_date"], d["price"], d["notes"], d.get("tags",""),
                             d["payment_status"], d["payment_date"], d["payment_method"], int(d.get("auto_renew_days",0) or 0), sid))
                upd += 1
            else:
                cur.execute("""INSERT INTO subscriptions(customer_name,phone,service,plan,start_date,end_date,price,notes,tags,payment_status,payment_date,payment_method,auto_renew_days)
                               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                            (d["customer_name"], d["phone"], d["service"], d["plan"], d["start_date"], d["end_date"],
                             d["price"], d["notes"], d.get("tags",""), d["payment_status"], d["payment_date"], d["payment_method"], int(d.get("auto_renew_days",0) or 0)))
                ins += 1
    con.commit()
    con.close()
    return ins, upd

def backup_db(dest_path: str | None = None) -> str:
    ts = datetime.now().strftime('%Y%m%d_%H%M%S')
    if not dest_path:
        dest_path = os.path.join(app_data_dir(), "backups", f"subs_{ts}.db")
    shutil.copy2(DB_FILE, dest_path)
    return dest_path

def restore_db(from_path: str) -> None:
    shutil.copy2(from_path, DB_FILE)

def find_duplicates_groups() -> list[list[dict]]:
    rows = db_query("", "All", include_archived=True)
    key_to_rows = defaultdict(list)
    for r in rows:
        key = (r["name"].strip().lower(), r["phone"].strip(), r["service"].strip().lower())
        key_to_rows[key].append(r)
    return [v for v in key_to_rows.values() if len(v) > 1]

def export_ical(path: str, days: int = 14) -> None:
    rows = db_query("", "All", include_archived=False)
    today = datetime.now().date()
    upcoming = [r for r in rows if 0 <= (parse_date(r["end"]) - today).days <= days]
    with open(path, "w", encoding="utf-8") as f:
        f.write("BEGIN:VCALENDAR\nVERSION:2.0\nPRODID:-//NEO Pro+//EN\n")
        for i, r in enumerate(sorted(upcoming, key=lambda x: x["end"])):
            end_d = parse_date(r["end"])
            uid = f"{end_d.strftime('%Y%m%d')}-{i}@neo"
            summary = f"{r['name']} — {r['service']} ({r['plan']}) [{r['days_left']}d]"
            f.write("BEGIN:VEVENT\n")
            f.write(f"UID:{uid}\n")
            f.write(f"DTSTART;VALUE=DATE:{end_d.strftime('%Y%m%d')}\n")
            f.write(f"SUMMARY:{summary}\n")
            f.write("END:VEVENT\n")
        f.write("END:VCALENDAR\n")

def monthly_report(y: int | None = None, m: int | None = None):
    if y is None or m is None:
        today = datetime.now()
        y, m = today.year, today.month
    rows = db_query("", "All", include_archived=False, paid_filter="Paid")
    per_service = defaultdict(float)
    for r in rows:
        if r["payment_status"] != "Paid" or not r["payment_date"] or r["price"] is None:
            continue
        try:
            d = parse_date(r["payment_date"])
        except Exception:
            continue
        if d.year == y and d.month == m:
            per_service[r["service"]] += float(r["price"])
    return y, m, dict(sorted(per_service.items(), key=lambda kv: -kv[1]))

# ---------------- Alerts API ----------------
def alerts_add(alert: dict) -> None:
    con = sqlite3.connect(DB_FILE)
    cur = con.cursor()
    cur.execute("""INSERT INTO alerts(type,level,title,message,created_at,due_date,
                                      subscription_id,customer_name,phone,status,snooze_until)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (alert.get("type"), alert.get("level","info"), alert.get("title"),
                 alert.get("message"), alert.get("created_at"), alert.get("due_date"),
                 alert.get("subscription_id"), alert.get("customer_name"), alert.get("phone"),
                 alert.get("status","new"), alert.get("snooze_until")))
    con.commit()
    con.close()

def alerts_add_many(alerts: list[dict]) -> int:
    if not alerts:
        return 0
    con = sqlite3.connect(DB_FILE)
    cur = con.cursor()
    cur.executemany("""INSERT INTO alerts(type,level,title,message,created_at,due_date,
                                          subscription_id,customer_name,phone,status,snooze_until)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                    [(a.get("type"),
                      a.get("level","info"),
                      a.get("title"),
                      a.get("message"),
                      a.get("created_at"),
                      a.get("due_date"),
                      a.get("subscription_id"),
                      a.get("customer_name"),
                      a.get("phone"),
                      a.get("status","new"),
                      a.get("snooze_until")) for a in alerts])
    con.commit()
    con.close()
    return len(alerts)

def alerts_fetch(search: str = "", type_filter: str = "All", status_filter: str = "open") -> list[dict]:
    """
    status_filter: open (new + snoozed-but-due), new, read, all
    type_filter: 'All' | 'reminder' | 'auto_renew' | 'expired' | 'unpaid'
    """
    today = datetime.now().date()
    con = sqlite3.connect(DB_FILE)
    cur = con.cursor()
    base = """SELECT id,type,level,title,message,created_at,due_date,subscription_id,
                     customer_name,phone,status,IFNULL(snooze_until,'')
              FROM alerts"""
    cond = []
    params = []
    if search:
        like = f"%{search}%"
        cond.append("(title LIKE ? OR message LIKE ? OR customer_name LIKE ? OR phone LIKE ?)")
        params += [like, like, like, like]
    if type_filter and type_filter != "All":
        cond.append("type=?"); params.append(type_filter)
    if status_filter == "new":
        cond.append("status='new'")
    elif status_filter == "read":
        cond.append("status='read'")
    elif status_filter == "open":
        cond.append("(status='new' OR (status='snoozed' AND date(IFNULL(snooze_until,'1900-01-01')) <= date(?)))")
        params.append(fmt_date(today))
    if cond:
        base += " WHERE " + " AND ".join(cond)
    base += " ORDER BY date(created_at) DESC, id DESC"
    cur.execute(base, params)
    rows = cur.fetchall()
    con.close()
    out = []
    for r in rows:
        out.append({
            "id": r[0], "type": r[1], "level": r[2] or "info",
            "title": r[3] or "", "message": r[4] or "",
            "created_at": r[5] or "", "due_date": r[6] or "",
            "subscription_id": r[7], "customer_name": r[8] or "", "phone": r[9] or "",
            "status": r[10] or "new", "snooze_until": r[11] or ""
        })
    return out

def alerts_mark(ids: list[int], status: str, snooze_days: int | None = None) -> int:
    if not ids:
        return 0
    con = sqlite3.connect(DB_FILE)
    cur = con.cursor()
    if status == "snoozed" and snooze_days is not None:
        until = fmt_date(datetime.now().date() + timedelta(days=int(snooze_days)))
        for aid in ids:
            cur.execute("UPDATE alerts SET status='snoozed', snooze_until=? WHERE id=?", (until, aid))
    else:
        for aid in ids:
            cur.execute("UPDATE alerts SET status=? WHERE id=?", (status, aid))
    con.commit()
    con.close()
    return len(ids)

def alerts_delete(ids: list[int] | None = None, older_than_days: int | None = None) -> None:
    con = sqlite3.connect(DB_FILE)
    cur = con.cursor()
    if ids:
        cur.executemany("DELETE FROM alerts WHERE id=?", [(i,) for i in ids])
    elif older_than_days is not None:
        cutoff = fmt_date(datetime.now().date() - timedelta(days=older_than_days))
        cur.execute("DELETE FROM alerts WHERE date(created_at) < date(?)", (cutoff,))
    con.commit()
    con.close()

# ---------------- Maintenance / Auto-Renew / Reminders ----------------
def _perform_auto_renew() -> int:
    """
    Returns number of subscriptions auto-renewed today.
    """
    today = datetime.now().date()
    con = sqlite3.connect(DB_FILE)
    cur = con.cursor()
    cur.execute("""SELECT id,end_date,IFNULL(auto_renew_days,0)
                   FROM subscriptions
                   WHERE archived=0 AND IFNULL(auto_renew_days,0) > 0""")
    rows = cur.fetchall()
    renewed = 0
    for sid, end_s, days in rows:
        try:
            end_d = parse_date(end_s)
        except Exception:
            end_d = today
        if (end_d - today).days <= 0 and int(days) > 0:
            new_end = today + timedelta(days=int(days))
            cur.execute("UPDATE subscriptions SET end_date=? WHERE id=?", (fmt_date(new_end), sid))
            renewed += 1
    con.commit()
    con.close()
    return renewed

def _update_reminder_bookkeeping(cur: sqlite3.Cursor, sid: int, schedule: list[int], today: date) -> None:
    cur.execute("UPDATE subscriptions SET last_reminded=?, next_reminder=NULL WHERE id=?", (fmt_date(today), sid))

def get_due_reminders(schedule: list[int] | None = None, currency: str = "USD") -> list[dict]:
    """
    Returns list of reminders due today based on schedule (days before expiry).
    Also updates last_reminded to avoid duplicates per day.
    """
    if not schedule or not isinstance(schedule, (list, tuple)):
        schedule = [7, 3, 1, 0]
    schedule = sorted(set(int(x) for x in schedule), reverse=True)

    today = datetime.now().date()
    con = sqlite3.connect(DB_FILE)
    cur = con.cursor()
    cur.execute("""SELECT id,customer_name,phone,service,plan,start_date,end_date,price,
                          IFNULL(last_reminded,''), IFNULL(next_reminder,'')
                   FROM subscriptions
                   WHERE archived=0""")
    rows = cur.fetchall()

    due = []
    for sid, name, phone, service, plan, st_s, en_s, price, last_rem, next_rem in rows:
        try:
            end_d = parse_date(en_s)
        except Exception:
            continue
        days_left = (end_d - today).days
        if days_left in schedule:
            if last_rem:
                try:
                    if parse_date(last_rem) == today:
                        continue
                except Exception:
                    pass
            msg_price = f" for {float(price):.2f} {currency}" if price not in (None, "") else ""
            message = f"Reminder: {service} ({plan}) ends on {fmt_date(end_d)} (in {days_left} day(s)){msg_price}."
            due.append({
                "id": sid, "name": name, "phone": phone, "service": service, "plan": plan,
                "start": st_s, "end": en_s, "days_left": days_left, "message": message
            })

    if due:
        for d in due:
            _update_reminder_bookkeeping(cur, d["id"], schedule, today)

    con.commit()
    con.close()
    return due

def daily_maintenance() -> dict:
    """
    To be called daily (or on-demand from Tools):
    - Auto-renew expired subscriptions with auto_renew_days > 0.
    - Generate reminder alerts according to settings.reminder_schedule.
    """
    settings = load_settings()
    currency = settings.get("currency", "USD")
    today = fmt_date(datetime.now().date())

    renewed = _perform_auto_renew()

    if renewed:
        alerts_add({
            "type": "auto_renew",
            "level": "info",
            "title": "Auto-renew executed",
            "message": f"{renewed} subscription(s) were auto-renewed.",
            "created_at": today,
            "due_date": today
        })

    reminders = get_due_reminders(settings.get("reminder_schedule"), currency)

    to_add = []
    for r in reminders:
        to_add.append({
            "type": "reminder",
            "level": "warn" if r["days_left"] <= 1 else "info",
            "title": f"Expiry in {r['days_left']}d: {r['name']}",
            "message": r.get("message"),
            "created_at": today,
            "due_date": r["end"],
            "subscription_id": r["id"],
            "customer_name": r["name"],
            "phone": r.get("phone",""),
            "status": "new"
        })

    alerts_add_many(to_add)
    return {"renewed": renewed, "reminders": reminders}

# ---------- POS helpers ----------
from domain import SaleOrder, SaleItem  # تأكد المسار صحيح

def pos_insert_order(order: SaleOrder) -> int:
    ensure_all_migrations()
    con = sqlite3.connect(DB_FILE)
    cur = con.cursor()
    cur.execute("""INSERT INTO pos_orders(invoice_date,counter,customer_name,phone,total,total_cost,profit)
                   VALUES(?,?,?,?,?,?,?)""",
                (order.invoice_date, order.counter, order.customer_name, order.phone,
                 order.total, order.total_cost, order.profit))
    oid = cur.lastrowid
    for it in order.items:
        cur.execute("""INSERT INTO pos_order_items(order_id,item_name,qty,unit_price,wholesale_price,cost,
                                                   line_total,line_cost,line_profit)
                       VALUES(?,?,?,?,?,?,?,?,?)""",
                    (oid, it.name, it.qty, it.unit_price, it.wholesale_price, it.cost,
                     it.line_total, it.line_cost, it.line_profit))
    con.commit(); con.close()
    return oid

def pos_update_order(order_id: int, order: SaleOrder) -> None:
    ensure_all_migrations()
    con = sqlite3.connect(DB_FILE); cur = con.cursor()
    cur.execute("""UPDATE pos_orders SET invoice_date=?, counter=?, customer_name=?, phone=?,
                   total=?, total_cost=?, profit=? WHERE id=?""",
                (order.invoice_date, order.counter, order.customer_name, order.phone,
                 order.total, order.total_cost, order.profit, order_id))
    cur.execute("DELETE FROM pos_order_items WHERE order_id=?", (order_id,))
    for it in order.items:
        cur.execute("""INSERT INTO pos_order_items(order_id,item_name,qty,unit_price,wholesale_price,cost,
                                                   line_total,line_cost,line_profit)
                       VALUES(?,?,?,?,?,?,?,?,?)""",
                    (order_id, it.name, it.qty, it.unit_price, it.wholesale_price, it.cost,
                     it.line_total, it.line_cost, it.line_profit))
    con.commit(); con.close()

def pos_fetch_order(order_id: int) -> dict:
    con = sqlite3.connect(DB_FILE); con.row_factory = sqlite3.Row; cur = con.cursor()
    h = cur.execute("SELECT * FROM pos_orders WHERE id=?", (order_id,)).fetchone()
    items = cur.execute("""SELECT item_name, qty, unit_price, wholesale_price, cost,
                                  line_total, line_cost, line_profit
                           FROM pos_order_items WHERE order_id=? ORDER BY id""", (order_id,)).fetchall()
    con.close()
    return {"header": dict(h) if h else None, "items": [dict(x) for x in items]}

def pos_delete_order(order_id: int) -> None:
    con = sqlite3.connect(DB_FILE); cur = con.cursor()
    cur.execute("DELETE FROM pos_orders WHERE id=?", (order_id,))
    con.commit(); con.close()
