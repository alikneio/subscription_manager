# scan_mssql_structure.py
import pyodbc, datetime as dt

SERVERS = [r"localhost\SQLEXPRESS", r"localhost", r"(localdb)\MSSQLLocalDB"]
DRIVERS = ["{ODBC Driver 18 for SQL Server}", "{ODBC Driver 17 for SQL Server}", "{SQL Server}"]

def connect():
    last = None
    for drv in DRIVERS:
        for srv in SERVERS:
            try:
                print(f"[{dt.datetime.now():%H:%M:%S}] Try {drv} @ {srv} / ImportedDB")
                cn = pyodbc.connect(
                    f"DRIVER={drv};SERVER={srv};DATABASE=ImportedDB;Trusted_Connection=yes;Encrypt=no",
                    timeout=3,
                )
                print("  -> OK")
                return cn
            except Exception as e:
                last = e
    raise RuntimeError(f"Could not connect. Last: {last}")

def cols(cn, table):
    rows = cn.cursor().execute("""
        SELECT c.name, t.name, c.max_length, c.is_nullable
        FROM sys.columns c
        JOIN sys.types t ON t.user_type_id = c.user_type_id
        WHERE c.object_id = OBJECT_ID(?)
        ORDER BY column_id
    """, table).fetchall()
    return [(r[0], r[1]) for r in rows]

def main():
    cn = connect(); cur = cn.cursor()
    tables = [r[0] for r in cur.execute("SELECT name FROM sys.tables ORDER BY name").fetchall()]
    print("\nAll tables:")
    for t in tables: print(" -", t)
    print("\nCandidate item tables (heuristic):")

    candidates = []
    for t in tables:
        c = [n.lower() for (n, _) in cols(cn, t)]
        has_parent = any(k in c for k in ["invoiceid", "orderid", "invoice_id", "order_id", "headerid", "billid"])
        has_qty    = any(k in c for k in ["qty", "quantity", "q"])
        has_price  = any(k in c for k in ["price", "unitprice", "rate", "amount"])
        if has_parent and has_qty and has_price:
            candidates.append((t, c))

    if not candidates:
        print("  (No obvious candidates found)")
    else:
        for t, c in candidates:
            print(f" * {t}:")
            print("    columns:", ", ".join(c[:20]))

    print("\nLikely invoices header tables (contain date & totals):")
    for t in tables:
        c = [n.lower() for (n, _) in cols(cn, t)]
        if any(x in c for x in ["invoicedate","date","createdate","createdon"]) and any(y in c for y in ["total","debit","amount","sum"]):
            print(f" * {t}: {', '.join(c[:20])}")

    print("\nDone.")

if __name__ == "__main__":
    main()
