# inspect_items_tables.py
import pyodbc, datetime as dt

DRIVERS = ["{ODBC Driver 18 for SQL Server}", "{ODBC Driver 17 for SQL Server}", "{SQL Server}"]
SERVERS = [r"localhost\SQLEXPRESS", r"localhost", r"(localdb)\MSSQLLocalDB"]

CANDIDATES = [
    "InvoicesItems",
    "InvoiceItemsPrintingTable",
    "InvoiceDetailsPrintingTable",
    "ReturnedInvoicesItems",
]

def connect():
    last = None
    for d in DRIVERS:
        for s in SERVERS:
            try:
                print(f"[{dt.datetime.now():%H:%M:%S}] Try {d} @ {s} / ImportedDB")
                cn = pyodbc.connect(
                    f"DRIVER={d};SERVER={s};DATABASE=ImportedDB;Trusted_Connection=yes;Encrypt=no",
                    timeout=4,
                )
                print("  -> OK")
                return cn
            except Exception as e:
                last = e
    raise RuntimeError(f"Could not connect. Last: {last}")

def print_table_info(cn, table):
    cur = cn.cursor()
    print(f"\n=== {table} ===")
    # columns
    cols = cur.execute("""
        SELECT c.name, t.name, c.max_length
        FROM sys.columns c
        JOIN sys.types t ON t.user_type_id = c.user_type_id
        WHERE c.object_id = OBJECT_ID(?)
        ORDER BY column_id
    """, f"dbo.{table}").fetchall()
    if not cols:
        print("  (table not found)")
        return
    print("  columns:", ", ".join([c[0] for c in cols]))
    # sample rows
    try:
        rows = cur.execute(f"SELECT TOP 5 * FROM dbo.{table}").fetchall()
        if rows:
            print("  sample row 1:", dict(zip([c[0] for c in cols], rows[0])))
        else:
            print("  (no rows)")
    except Exception as e:
        print("  sample failed:", e)

def main():
    cn = connect()
    for t in CANDIDATES:
        print_table_info(cn, t)
    print("\nDone.")
    cn.close()

if __name__ == "__main__":
    main()
