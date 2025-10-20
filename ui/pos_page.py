# ui/pos_page.py
from __future__ import annotations
import sqlite3
from datetime import date

from PySide6.QtCore import Qt, Slot
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFrame, QLabel, QLineEdit, QPushButton,
    QTableWidget, QTableWidgetItem, QAbstractItemView, QMessageBox
)

from utils import DB_FILE, ensure_pos_schema
from ui.product_search_dialog import ProductSearchDialog
from ui.pos_price_dialog import PriceDialog  # Dialog الأسعار (Retail/Wholesale/Special + Qty)

# ---- helpers ----
def _card(title: str) -> QFrame:
    card = QFrame()
    card.setObjectName("Card")
    v = QVBoxLayout(card)
    v.setContentsMargins(12, 12, 12, 12)
    v.setSpacing(6)
    h = QLabel(title)
    h.setProperty("heading", True)
    v.addWidget(h)
    return card

def _money(v) -> str:
    try:
        return f"{float(v):,.2f}"
    except Exception:
        return "0.00"


class POSPage(QWidget):
    """
    صفحة POS النهائية (نسخة كاملة غير مخففة):
      - شريط بحث أعلى الصفحة يفتح Dialog منبثق للبحث.
      - بعد اختيار المنتج يفتح Dialog الأسعار لتحديد (Retail/Wholesale/Special) والكمية.
      - جدول Invoice lines يملأ بقية الصفحة.
      - حفظ الفاتورة يسجلها في pos_orders/pos_order_items.
      - تستقبل منتجًا مباشرة من صفحة المنتجات عبر slot: receive_product_from_products(dict).
    """
    def __init__(self):
        super().__init__()
        self.setAttribute(Qt.WA_StyledBackground, True)

        # تأكيد سكيمة الـ POS
        ensure_pos_schema()

        root = QVBoxLayout(self)
        root.setSpacing(10)

        # ===== Find product (Popup) =====
        find = _card("Find product")
        fv = find.layout()
        srow = QHBoxLayout()
        srow.setSpacing(8)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Search by name or SKU…")
        btn = QPushButton("Search")
        btn.clicked.connect(self._open_search_popup)

        srow.addWidget(self.search, 1)
        srow.addWidget(btn)
        fv.addLayout(srow)
        root.addWidget(find, 0)

        # Enter في خانة البحث يفتح الـ Popup
        self.search.returnPressed.connect(self._open_search_popup)

        # ===== Invoice lines =====
        lines = _card("Invoice lines")
        lv = lines.layout()

        self.tbl_lines = QTableWidget(0, 6)
        self.tbl_lines.setHorizontalHeaderLabels(["#", "Item", "Qty", "Unit", "Unit price", "Line"])
        self.tbl_lines.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl_lines.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tbl_lines.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_lines.verticalHeader().setDefaultSectionSize(28)
        self.tbl_lines.horizontalHeader().setStretchLastSection(True)
        lv.addWidget(self.tbl_lines, 1)

        bar = QHBoxLayout()
        bar.addStretch(1)
        self.lbl_total = QLabel("Total: 0.00")
        self.lbl_total.setStyleSheet("font:700 14px;")
        btn_del = QPushButton("Delete selected")
        btn_del.clicked.connect(self._del_selected)
        btn_save = QPushButton("Save invoice")
        btn_save.setObjectName("Primary")
        btn_save.clicked.connect(self._save)
        bar.addWidget(self.lbl_total)
        bar.addSpacing(10)
        bar.addWidget(btn_del)
        bar.addWidget(btn_save)
        lv.addLayout(bar)

        root.addWidget(lines, 1)

    # ---------- Popup search ----------
    def _open_search_popup(self):
        """يفتح Dialog البحث، ثم Dialog الأسعار، ثم يضيف السطر."""
        dlg = ProductSearchDialog(self, initial_query=(self.search.text() or "").strip())
        if not dlg.exec():
            return
        product = dlg.selected_product
        if not product:
            return

        # افتح Popup الأسعار (Retail/Wholesale/Special + qty)
        pd = PriceDialog(product, self)
        if not pd.exec():
            return
        data = getattr(pd, "result", {}) or {}
        self._add_line(
            name=product.get("name") or product.get("plan") or product.get("sku") or "Item",
            qty=float(data.get("qty", 1)),
            unit=str(data.get("unit", "Retail")),
            unit_price=float(data.get("unit_price", 0)),
        )

    # ---------- Slot: استقبال من صفحة Products ----------
    @Slot(dict)
    def receive_product_from_products(self, p: dict):
        """
        يُستدعى عند اختيار منتج من صفحة المنتجات.
        السلوك: يتحرى سعر التجزئة تلقائيًا (إن وُجد في product_prices)،
        ويضيف السطر بكمية 1. يمكن تعديل السعر لاحقًا عبر الـ Dialog لو رغبت.
        """
        if not p:
            return

        sku = p.get("sku", "")
        name = p.get("name", "") or p.get("plan", "") or sku

        # حاول جلب سعر تجزئة (أحدث list_price من product_prices إن وجد):
        price = 0.0
        try:
            con = sqlite3.connect(DB_FILE)
            cur = con.cursor()
            cur.execute(
                """
                SELECT list_price
                FROM product_prices
                WHERE sku=? AND (price_list IS NULL OR price_list='')
                ORDER BY IFNULL(valid_from,'' ) DESC
                LIMIT 1
                """,
                (sku,),
            )
            r = cur.fetchone()
            if r and r[0] is not None:
                price = float(r[0])
            con.close()
        except Exception:
            pass

        self._add_line(name=name, qty=1.0, unit="Retail", unit_price=price)

    # ---------- Lines ops ----------
    def _add_line(self, name: str, qty: float, unit: str, unit_price: float):
        row = self.tbl_lines.rowCount()
        self.tbl_lines.insertRow(row)
        self.tbl_lines.setItem(row, 0, QTableWidgetItem(str(row + 1)))
        self.tbl_lines.setItem(row, 1, QTableWidgetItem(name))
        self.tbl_lines.setItem(row, 2, QTableWidgetItem(f"{qty:g}"))
        self.tbl_lines.setItem(row, 3, QTableWidgetItem(unit))
        self.tbl_lines.setItem(row, 4, QTableWidgetItem(_money(unit_price)))
        self.tbl_lines.setItem(row, 5, QTableWidgetItem(_money(qty * unit_price)))
        self._recalc_total()

    def _del_selected(self):
        idxs = self.tbl_lines.selectionModel().selectedRows()
        for m in sorted(idxs, key=lambda x: x.row(), reverse=True):
            self.tbl_lines.removeRow(m.row())
        # إعادة ترقيم العمود الأول
        for i in range(self.tbl_lines.rowCount()):
            self.tbl_lines.setItem(i, 0, QTableWidgetItem(str(i + 1)))
        self._recalc_total()

    def _recalc_total(self):
        total = 0.0
        for i in range(self.tbl_lines.rowCount()):
            try:
                total += float((self.tbl_lines.item(i, 5).text() or "0").replace(",", ""))
            except Exception:
                pass
        self.lbl_total.setText(f"Total: {total:,.2f}")

    # ---------- Save ----------
    def _save(self):
        if self.tbl_lines.rowCount() == 0:
            QMessageBox.information(self, "POS", "No lines to save.")
            return

        inv_date = date.today().strftime("%Y-%m-%d")
        counter = ""   # لاحقًا: اربطه بواجهة الـ Counter
        customer = ""  # لاحقًا: اربطه بواجهة العميل
        phone = ""

        lines_data = []
        total = 0.0
        for i in range(self.tbl_lines.rowCount()):
            name = self.tbl_lines.item(i, 1).text()
            qty = float(self.tbl_lines.item(i, 2).text() or 0)
            unit = self.tbl_lines.item(i, 3).text()
            up = float((self.tbl_lines.item(i, 4).text() or "0").replace(",", ""))
            line_total = qty * up
            total += line_total
            lines_data.append((name, qty, unit, up, line_total))

        try:
            cn = sqlite3.connect(DB_FILE)
            cur = cn.cursor()
            cur.execute(
                """INSERT INTO pos_orders(invoice_date,counter,customer_name,phone,total)
                   VALUES(?,?,?,?,?)""",
                (inv_date, counter, customer, phone, total),
            )
            oid = cur.lastrowid
            for name, qty, unit, up, line_total in lines_data:
                cur.execute(
                    """INSERT INTO pos_order_items(order_id,product_id,product_name,qty,unit_price,line_total)
                       VALUES(?,?,?,?,?,?)""",
                    (oid, None, name, qty, up, line_total),
                )
            cn.commit()
            cn.close()
            QMessageBox.information(self, "POS", f"Invoice saved (#{oid}).")
            self.tbl_lines.setRowCount(0)
            self._recalc_total()
        except Exception as e:
            QMessageBox.warning(self, "POS", f"Failed to save invoice:\n{e}")
