# ui/pos_daily_page.py
from __future__ import annotations

import sqlite3
from datetime import date
from typing import List, Tuple

from PySide6.QtCore import Qt, QDate
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFrame, QLabel, QLineEdit, QDateEdit,
    QTableWidget, QTableWidgetItem, QPushButton, QSpinBox, QDoubleSpinBox,
    QMessageBox, QComboBox, QTextEdit
)

from utils import DB_FILE as DEFAULT_DB_FILE


def _card(title: str) -> QFrame:
    c = QFrame(); c.setObjectName("Card")
    v = QVBoxLayout(c); v.setContentsMargins(12, 12, 12, 12); v.setSpacing(8)
    h = QLabel(title); h.setProperty("heading", True)
    v.addWidget(h)
    return c

def _money(v) -> str:
    try:
        return f"{float(v):,.2f}"
    except Exception:
        return "0.00"


class POSDailyPage(QWidget):
    """
    صفحة POS يومية:
    - رأس الفاتورة: التاريخ، نقطة البيع (Counter)، اسم الزبون، الهاتف، ملاحظات.
    - جدول البنود: (الصنف، الكمية، سعر مفرد، الإجمالي).
    - شريط إدخال سريع لإضافة بند.
    - لوحة مُلخّص: Subtotal, Discount, Tax, Total + قبض/باقي.
    - زر حفظ الفاتورة (تُحفظ في pos_orders + pos_order_items).
    - أسفل الصفحة: لائحة فواتير اليوم (آخر 10).
    """
    DB_FILE = DEFAULT_DB_FILE

    def __init__(self):
        super().__init__()
        self.setAttribute(Qt.WA_StyledBackground, True)

        root = QVBoxLayout(self); root.setSpacing(10)

        # ===== رأس الفاتورة =====
        head = _card("New Invoice")
        hv = head.layout()

        row = QHBoxLayout(); row.setSpacing(8)
        self.d_date = QDateEdit(); self.d_date.setDisplayFormat("yyyy-MM-dd"); self.d_date.setCalendarPopup(True)
        self.d_date.setDate(QDate.currentDate())
        row.addWidget(QLabel("Date:")); row.addWidget(self.d_date)

        self.e_counter  = QLineEdit();  self.e_counter.setPlaceholderText("Counter (optional)")
        self.e_customer = QLineEdit();  self.e_customer.setPlaceholderText("Customer name")
        self.e_phone    = QLineEdit();  self.e_phone.setPlaceholderText("Phone")
        row.addWidget(QLabel("Counter:"));  row.addWidget(self.e_counter, 1)
        row.addWidget(QLabel("Customer:")); row.addWidget(self.e_customer, 1)
        row.addWidget(QLabel("Phone:"));    row.addWidget(self.e_phone, 1)
        hv.addLayout(row)

        # ملاحظات قصيرة على الفاتورة (اختياري)
        notes_row = QHBoxLayout(); notes_row.setSpacing(8)
        self.e_notes = QLineEdit(); self.e_notes.setPlaceholderText("Notes (optional)")
        notes_row.addWidget(QLabel("Notes:")); notes_row.addWidget(self.e_notes, 1)
        hv.addLayout(notes_row)

        # ===== جدول البنود =====
        self.tbl = QTableWidget(0, 4)
        self.tbl.setHorizontalHeaderLabels(["Item", "Qty", "Unit Price", "Line Total"])
        self.tbl.verticalHeader().setDefaultSectionSize(28)
        self.tbl.horizontalHeader().setStretchLastSection(True)
        hv.addWidget(self.tbl, 1)

        # ===== شريط إدخال سريع =====
        add_bar = QHBoxLayout(); add_bar.setSpacing(8)
        self.in_item = QLineEdit(); self.in_item.setPlaceholderText("Item name")
        self.in_qty  = QDoubleSpinBox(); self.in_qty.setRange(0.01, 1_000_000); self.in_qty.setDecimals(2); self.in_qty.setValue(1.00)
        self.in_price= QDoubleSpinBox(); self.in_price.setRange(0.00, 1_000_000); self.in_price.setDecimals(2); self.in_price.setValue(0.00)

        self.cb_price_type = QComboBox()
        self.cb_price_type.addItems(["Retail", "Wholesale"])  # للتمييز فقط (اختياري)
        self.btn_add = QPushButton("+ Add item")
        self.btn_del = QPushButton("Delete selected")

        add_bar.addWidget(self.in_item, 1)
        add_bar.addWidget(QLabel("Qty:"));   add_bar.addWidget(self.in_qty)
        add_bar.addWidget(QLabel("Price:")); add_bar.addWidget(self.in_price)
        add_bar.addWidget(self.cb_price_type)
        add_bar.addWidget(self.btn_add); add_bar.addWidget(self.btn_del)
        hv.addLayout(add_bar)

        # ===== لوحة المُلخّص =====
        summary = _card("Summary")
        sv = summary.layout()

        srow = QHBoxLayout(); srow.setSpacing(14)

        self.v_subtotal = QLabel("0.00"); self.v_total = QLabel("0.00")
        self.sp_discount = QDoubleSpinBox(); self.sp_discount.setRange(0.0, 1_000_000); self.sp_discount.setDecimals(2); self.sp_discount.setValue(0.00)
        self.sp_tax      = QDoubleSpinBox(); self.sp_tax.setRange(0.0, 100.0);        self.sp_tax.setDecimals(2);      self.sp_tax.setValue(0.00)
        self.sp_paid     = QDoubleSpinBox(); self.sp_paid.setRange(0.0, 1_000_000);   self.sp_paid.setDecimals(2);     self.sp_paid.setValue(0.00)
        self.v_change    = QLabel("0.00")

        def _kv(k: str, w: QWidget):
            box = QFrame(); l = QVBoxLayout(box); l.setContentsMargins(0,0,0,0); l.setSpacing(4)
            t = QLabel(k); t.setProperty("muted", True)
            l.addWidget(t); l.addWidget(w)
            return box

        srow.addWidget(_kv("Subtotal", self.v_subtotal))
        srow.addWidget(_kv("Discount", self.sp_discount))
        srow.addWidget(_kv("Tax %",    self.sp_tax))
        srow.addWidget(_kv("Paid",     self.sp_paid))
        srow.addWidget(_kv("Change",   self.v_change))
        srow.addStretch(1)
        srow.addWidget(_kv("Total",    self.v_total))
        sv.addLayout(srow)

        # أزرار الحفظ
        btns = QHBoxLayout(); btns.addStretch(1)
        self.btn_clear = QPushButton("Clear")
        self.btn_save  = QPushButton("Save invoice")
        btns.addWidget(self.btn_clear); btns.addWidget(self.btn_save)
        sv.addLayout(btns)

        root.addWidget(head, 3)
        root.addWidget(summary)

        # ===== أسفل: فواتير اليوم =====
        rec = _card("Today's invoices (last 10)")
        rv = rec.layout()
        self.tbl_recent = QTableWidget(0, 5)
        self.tbl_recent.setHorizontalHeaderLabels(["ID","Date","Customer","Phone","Total"])
        self.tbl_recent.verticalHeader().setDefaultSectionSize(28)
        self.tbl_recent.horizontalHeader().setStretchLastSection(True)
        rv.addWidget(self.tbl_recent, 1)
        root.addWidget(rec, 2)

        # ===== Signals =====
        self.btn_add.clicked.connect(self._add_line)
        self.btn_del.clicked.connect(self._delete_selected_lines)
        self.btn_clear.clicked.connect(self._clear_form)
        self.btn_save.clicked.connect(self._save_invoice)
        self.in_price.valueChanged.connect(self._recalc_totals)
        self.in_qty.valueChanged.connect(self._recalc_totals)
        self.sp_discount.valueChanged.connect(self._recalc_totals)
        self.sp_tax.valueChanged.connect(self._recalc_totals)
        self.sp_paid.valueChanged.connect(self._recalc_totals)

        # Init
        self._ensure_pos_schema()
        self._recalc_totals()
        self._refresh_recent()

    # ---------- DB ----------
    def _cn(self) -> sqlite3.Connection:
        cn = sqlite3.connect(self.DB_FILE)
        cn.row_factory = sqlite3.Row
        return cn

    def _ensure_pos_schema(self):
        with self._cn() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS pos_orders(
                           id INTEGER PRIMARY KEY AUTOINCREMENT,
                           invoice_date TEXT,
                           counter TEXT,
                           customer_name TEXT,
                           phone TEXT,
                           notes TEXT,
                           total REAL DEFAULT 0
                         )""")
            c.execute("""CREATE TABLE IF NOT EXISTS pos_order_items(
                           id INTEGER PRIMARY KEY AUTOINCREMENT,
                           order_id INTEGER,
                           item_name TEXT,
                           qty REAL,
                           unit_price REAL,
                           line_total REAL
                         )""")

    # ---------- UI helpers ----------
    def _add_line(self):
        name = self.in_item.text().strip()
        qty  = float(self.in_qty.value())
        price= float(self.in_price.value())
        if not name:
            QMessageBox.warning(self, "Add item", "Please enter an item name.")
            return
        if qty <= 0:
            QMessageBox.warning(self, "Add item", "Quantity must be > 0.")
            return
        row = self.tbl.rowCount(); self.tbl.insertRow(row)
        line_total = qty * price
        for col, val in enumerate([name, f"{qty:.2f}", f"{price:.2f}", f"{line_total:.2f}"]):
            self.tbl.setItem(row, col, QTableWidgetItem(val))
        self.in_item.clear(); self.in_qty.setValue(1.00); self.in_price.setValue(0.00)
        self.cb_price_type.setCurrentIndex(0)
        self._recalc_totals()

    def _delete_selected_lines(self):
        idxs = sorted({i.row() for i in self.tbl.selectedIndexes()}, reverse=True)
        for r in idxs:
            self.tbl.removeRow(r)
        self._recalc_totals()

    def _clear_form(self):
        # لا نمسح التاريخ والكونتر—مفيدين خلال اليوم
        self.e_customer.clear(); self.e_phone.clear(); self.e_notes.clear()
        self.tbl.setRowCount(0)
        self.in_item.clear(); self.in_qty.setValue(1.00); self.in_price.setValue(0.00)
        self.sp_discount.setValue(0.00); self.sp_tax.setValue(0.00); self.sp_paid.setValue(0.00)
        self._recalc_totals()

    def _recalc_totals(self):
        subtotal = 0.0
        for r in range(self.tbl.rowCount()):
            try:
                subtotal += float(self.tbl.item(r, 3).text() or "0")
            except Exception:
                pass
        discount = float(self.sp_discount.value() or 0.0)
        tax_pct  = float(self.sp_tax.value() or 0.0)
        taxed    = max(0.0, subtotal - discount)
        total    = taxed + taxed * (tax_pct / 100.0)
        paid     = float(self.sp_paid.value() or 0.0)
        change   = max(0.0, paid - total)

        self.v_subtotal.setText(_money(subtotal))
        self.v_total.setText(_money(total))
        self.v_change.setText(_money(change))

    def _save_invoice(self):
        if self.tbl.rowCount() == 0:
            QMessageBox.information(self, "Save invoice", "No items to save.")
            return

        inv_date = self.d_date.date().toString("yyyy-MM-dd")
        counter  = self.e_counter.text().strip()
        cust     = self.e_customer.text().strip()
        phone    = self.e_phone.text().strip()
        notes    = self.e_notes.text().strip()
        subtotal = float(self.v_subtotal.text().replace(",", "") or 0)
        discount = float(self.sp_discount.value() or 0.0)
        tax_pct  = float(self.sp_tax.value() or 0.0)
        taxed    = max(0.0, subtotal - discount)
        total    = taxed + taxed * (tax_pct / 100.0)

        with self._cn() as c:
            cur = c.cursor()
            cur.execute("""INSERT INTO pos_orders(invoice_date,counter,customer_name,phone,notes,total)
                           VALUES(?,?,?,?,?,?)""",
                        (inv_date, counter, cust, phone, notes, total))
            oid = cur.lastrowid

            rows: List[Tuple] = []
            for r in range(self.tbl.rowCount()):
                name = self.tbl.item(r, 0).text()
                qty  = float(self.tbl.item(r, 1).text() or "0")
                price= float(self.tbl.item(r, 2).text() or "0")
                line = float(self.tbl.item(r, 3).text() or "0")
                rows.append((oid, name, qty, price, line))
            cur.executemany("""INSERT INTO pos_order_items(order_id,item_name,qty,unit_price,line_total)
                               VALUES(?,?,?,?,?)""", rows)
            c.commit()

        self._refresh_recent()
        self._clear_form()
        QMessageBox.information(self, "Saved", "Invoice saved successfully.")

    def _refresh_recent(self):
        self.tbl_recent.setRowCount(0)
        today = date.today().strftime("%Y-%m-%d")
        with self._cn() as c:
            rs = c.execute("""SELECT id, invoice_date, COALESCE(customer_name,''), COALESCE(phone,''), ROUND(total,2)
                              FROM pos_orders
                              WHERE invoice_date=? ORDER BY id DESC LIMIT 10""", (today,)).fetchall()
            for r in rs:
                row = self.tbl_recent.rowCount(); self.tbl_recent.insertRow(row)
                self.tbl_recent.setItem(row, 0, QTableWidgetItem(str(r[0])))
                self.tbl_recent.setItem(row, 1, QTableWidgetItem(r[1]))
                self.tbl_recent.setItem(row, 2, QTableWidgetItem(r[2]))
                self.tbl_recent.setItem(row, 3, QTableWidgetItem(r[3]))
                self.tbl_recent.setItem(row, 4, QTableWidgetItem(_money(r[4])))
