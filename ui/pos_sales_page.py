from __future__ import annotations
from datetime import date
from PySide6.QtCore import Qt, QDate
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFrame, QLabel, QLineEdit, QDateEdit, QPushButton,
    QTableWidget, QTableWidgetItem, QAbstractItemView, QMessageBox, QDoubleSpinBox
)
from domain import SaleOrder, SaleItem
from pos_db import pos_insert_order, ensure_pos_schema

def _card(title: str) -> QFrame:
    c = QFrame(); c.setObjectName("Card")
    v = QVBoxLayout(c); v.setContentsMargins(12,12,12,12); v.setSpacing(6)
    h = QLabel(title); h.setProperty("heading", True); v.addWidget(h)
    return c

class POSPage(QWidget):
    def __init__(self):
        super().__init__()
        ensure_pos_schema()

        root = QVBoxLayout(self); root.setSpacing(10)

        # ===== Header =====
        hdr = _card("New Invoice")
        hv = hdr.layout()

        row1 = QHBoxLayout()
        self.d = QDateEdit(); self.d.setCalendarPopup(True); self.d.setDisplayFormat("yyyy-MM-dd")
        self.d.setDate(QDate.fromString(date.today().strftime("%Y-%m-%d"), "yyyy-MM-dd"))
        self.counter = QLineEdit(); self.counter.setPlaceholderText("Counter")
        self.cust = QLineEdit(); self.cust.setPlaceholderText("Customer")
        self.phone = QLineEdit(); self.phone.setPlaceholderText("Phone")
        row1.addWidget(self.d); row1.addWidget(self.counter); row1.addWidget(self.cust); row1.addWidget(self.phone)
        hv.addLayout(row1)

        # ===== Items table =====
        self.tbl = QTableWidget(0, 5)
        self.tbl.setHorizontalHeaderLabels(["Item", "Qty", "Unit Price", "Wholesale", "Cost"])
        self.tbl.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl.verticalHeader().setDefaultSectionSize(30)
        hv.addWidget(self.tbl, 1)

        # ===== Add-line controls =====
        row_add = QHBoxLayout()
        self.in_name = QLineEdit(); self.in_name.setPlaceholderText("Item name")
        self.in_qty  = QDoubleSpinBox(); self.in_qty.setRange(0.01, 1e9); self.in_qty.setValue(1.0); self.in_qty.setDecimals(2)
        self.in_price= QDoubleSpinBox(); self.in_price.setRange(0, 1e9); self.in_price.setDecimals(2)
        self.in_wh   = QDoubleSpinBox(); self.in_wh.setRange(0, 1e9); self.in_wh.setDecimals(2)
        self.in_cost = QDoubleSpinBox(); self.in_cost.setRange(0, 1e9); self.in_cost.setDecimals(2)
        btn_add = QPushButton("+ Add line"); btn_del = QPushButton("Delete selected")
        for w in (self.in_name, self.in_qty, self.in_price, self.in_wh, self.in_cost): row_add.addWidget(w)
        row_add.addWidget(btn_add); row_add.addWidget(btn_del)
        hv.addLayout(row_add)

        # ===== Totals + actions =====
        row_tot = QHBoxLayout()
        self.lbl_total  = QLabel("Total: 0.00")
        self.lbl_profit = QLabel("Profit: 0.00")
        row_tot.addWidget(self.lbl_total); row_tot.addWidget(self.lbl_profit); row_tot.addStretch(1)
        self.btn_save = QPushButton("Save Invoice"); self.btn_save.setObjectName("Primary")
        row_tot.addWidget(self.btn_save)
        hv.addLayout(row_tot)

        root.addWidget(hdr, 1)

        # Signals
        btn_add.clicked.connect(self._add_line)
        btn_del.clicked.connect(self._del_selected)
        self.btn_save.clicked.connect(self._save)
        self.tbl.itemChanged.connect(lambda *_: self._recalc())

    # ------- helpers -------
    def _add_line(self):
        name = self.in_name.text().strip()
        if not name:
            QMessageBox.warning(self, "Line", "Enter item name"); return
        r = self.tbl.rowCount(); self.tbl.insertRow(r)
        self.tbl.setItem(r, 0, QTableWidgetItem(name))
        for col, val in enumerate([self.in_qty.value(), self.in_price.value(), self.in_wh.value(), self.in_cost.value()], start=1):
            it = QTableWidgetItem(f"{val:.2f}")
            it.setTextAlignment(Qt.AlignCenter)
            self.tbl.setItem(r, col, it)
        self.in_name.clear()
        self._recalc()

    def _del_selected(self):
        idxs = self.tbl.selectionModel().selectedRows()
        for i in sorted([x.row() for x in idxs], reverse=True):
            self.tbl.removeRow(i)
        self._recalc()

    def _gather(self) -> SaleOrder:
        items = []
        for r in range(self.tbl.rowCount()):
            name = (self.tbl.item(r,0).text() if self.tbl.item(r,0) else "").strip()
            if not name: continue
            def _v(c):
                try: return float(self.tbl.item(r,c).text())
                except Exception: return 0.0
            items.append(SaleItem(
                name=name, qty=max(0.0,_v(1)), unit_price=max(0.0,_v(2)),
                wholesale_price=max(0.0,_v(3)), cost=max(0.0,_v(4))
            ))
        return SaleOrder(
            invoice_date=self.d.date().toString("yyyy-MM-dd"),
            counter=self.counter.text().strip(),
            customer_name=self.cust.text().strip(),
            phone=self.phone.text().strip(),
            items=items
        )

    def _recalc(self):
        ord = self._gather()
        self.lbl_total.setText(f"Total: {ord.total:,.2f}")
        self.lbl_profit.setText(f"Profit: {ord.profit:,.2f}")

    def _save(self):
        ord = self._gather()
        if not ord.items:
            QMessageBox.warning(self, "Invoice", "No items."); return
        oid = pos_insert_order(ord)
        QMessageBox.information(self, "Saved", f"Invoice #{oid} saved.")
        self.tbl.setRowCount(0); self.cust.clear(); self.phone.clear(); self.counter.clear()
        self._recalc()
