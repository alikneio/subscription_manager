from __future__ import annotations
import os, sqlite3
from typing import List, Tuple
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFrame, QLabel, QTableView, QPushButton,
    QHeaderView, QAbstractItemView
)
from PySide6.QtGui import QStandardItemModel, QStandardItem

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "subs.db")
def _conn(): return sqlite3.connect(DB_PATH)

def _table_exists(cn, name: str) -> bool:
    return cn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (name,)
    ).fetchone() is not None

def _cols(cn, table: str) -> List[str]:
    try:
        return [r[1].lower() for r in cn.execute(f"PRAGMA table_info('{table}')")]
    except Exception:
        return []

def _badge(pairs: List[Tuple[str,str]]) -> QFrame:
    card = QFrame(); card.setObjectName("Card")
    h = QHBoxLayout(card); h.setContentsMargins(12,8,12,8); h.setSpacing(16)
    for k,v in pairs:
        col = QVBoxLayout()
        t = QLabel(k); t.setStyleSheet("font-weight:700; opacity:.7;")
        val = QLabel(v); val.setStyleSheet("font:800 18px 'Segoe UI';")
        col.addWidget(t); col.addWidget(val)
        h.addLayout(col)
    h.addStretch(1)
    return card

class OrderDialog(QDialog):
    def __init__(self, order_id: int, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Order #{order_id}")
        self.resize(860, 560)
        self.setAttribute(Qt.WA_StyledBackground, True)

        root = QVBoxLayout(self); root.setSpacing(10)

        # رأس الفاتورة
        with _conn() as cn:
            hdr = cn.execute("""
                SELECT id, COALESCE(invoice_date,''), COALESCE(counter,''), 
                       COALESCE(customer_name,''), COALESCE(phone,''), 
                       ROUND(COALESCE(total,0),2)
                FROM pos_orders WHERE id=?""", (order_id,)).fetchone()

        if not hdr:
            root.addWidget(_badge([("Not found", f"#{order_id}")]))
            return

        oid, invd, counter, cust, phone, total = hdr
        root.addWidget(_badge([
            ("ID", str(oid)), ("Date", invd), ("Counter", counter),
            ("Customer", cust), ("Phone", phone), ("Total", f"{total:,.2f}")
        ]))

        # جدول البنود
        self.model = QStandardItemModel(0, 5)
        self.model.setHorizontalHeaderLabels(["#", "Item", "Qty", "Price", "Line Total"])

        tbl = QTableView(); tbl.setModel(self.model)
        tbl.setSelectionBehavior(QAbstractItemView.SelectRows)
        tbl.setEditTriggers(QAbstractItemView.NoEditTriggers)
        tbl.horizontalHeader().setStretchLastSection(True)
        tbl.verticalHeader().setDefaultSectionSize(28)
        tbl.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        root.addWidget(tbl, 1)

        rows = []
        with _conn() as cn:
            if _table_exists(cn, "pos_order_items"):
                icols = _cols(cn, "pos_order_items")

                # معرّف صف البند: إما id وإلا rowid
                id_expr = "i.id" if "id" in icols else "i.rowid"

                # أسماء محتملة للأعمدة
                name_col = next((c for c in ["product_name","item_name","name","description","title"] if c in icols), None)
                sku_col  = next((c for c in ["product_sku","sku","code","barcode"] if c in icols), None)
                pid_col  = next((c for c in ["product_id","item_id"] if c in icols), None)
                qty_col  = next((c for c in ["qty","quantity","q","count"] if c in icols), None)
                price_col= next((c for c in ["unit_price","price","rate","amount","unitprice"] if c in icols), None)

                # أعمدة بديلة افتراضية
                qty_expr   = f"COALESCE(i.{qty_col},1)"   if qty_col   else "1"
                price_expr = f"COALESCE(i.{price_col},0)" if price_col else "0"

                # اسم الصنف المعرَض
                display_expr = None
                # جرّب join على products لو فيه product_id وجدول products
                if pid_col and _table_exists(cn, "products"):
                    pcols = _cols(cn, "products")
                    if "id" in pcols and "name" in pcols:
                        display_expr = "COALESCE(p.name, COALESCE(i.{}, COALESCE(i.{}, 'Item')))".format(
                            name_col or "rowid", sku_col or "rowid"
                        )
                        rows = cn.execute(f"""
                            SELECT {id_expr} AS id,
                                   {display_expr} AS item_name,
                                   {qty_expr} AS qty,
                                   ROUND({price_expr},2) AS price,
                                   ROUND(({qty_expr})*({price_expr}),2) AS line_total
                            FROM pos_order_items i
                            LEFT JOIN products p ON p.id = i.{pid_col}
                            WHERE i.order_id=? ORDER BY {id_expr}
                        """, (order_id,)).fetchall()

                # بدون join
                if not rows:
                    if name_col or sku_col:
                        base = f"COALESCE(i.{name_col}, i.{sku_col})" if (name_col and sku_col) else f"i.{(name_col or sku_col)}"
                        display_expr = f"COALESCE({base}, 'Item')"
                    else:
                        display_expr = "'Item'"
                    rows = cn.execute(f"""
                        SELECT {id_expr} AS id,
                               {display_expr} AS item_name,
                               {qty_expr} AS qty,
                               ROUND({price_expr},2) AS price,
                               ROUND(({qty_expr})*({price_expr}),2) AS line_total
                        FROM pos_order_items i
                        WHERE i.order_id=? ORDER BY {id_expr}
                    """, (order_id,)).fetchall()

        if not rows:
            self.model.appendRow([QStandardItem(s) for s in ["—", "No line items found (or not migrated)", "—", "—", "—"]])
        else:
            for r in rows:
                self.model.appendRow([QStandardItem(str(x)) for x in r])

        # زر إغلاق
        bar = QFrame(); bar.setObjectName("Card")
        hb = QHBoxLayout(bar); hb.addStretch(1)
        close = QPushButton("Close"); close.clicked.connect(self.accept)
        hb.addWidget(close)
        root.addWidget(bar)
