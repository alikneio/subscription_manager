# ui/product_search_dialog.py
from __future__ import annotations
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLineEdit, QPushButton,
    QTableWidget, QTableWidgetItem, QAbstractItemView, QLabel
)
from utils import products_search

class ProductSearchDialog(QDialog):
    """
    نافذة منبثقة للبحث عن المنتجات.
    - اكتب كلمة البحث واضغط Enter أو زر Search.
    - دبل كليك على أي صف لاختياره (أو زر Select).
    - الخاصية self.selected_product ستحتوي dict للصنف المختار أو None.
    """
    def __init__(self, parent=None, initial_query: str = ""):
        super().__init__(parent)
        self.setWindowTitle("Find product")
        self.resize(900, 520)
        self.setModal(True)
        self.selected_product = None

        root = QVBoxLayout(self); root.setSpacing(10)

        top = QHBoxLayout(); top.setSpacing(8)
        self.q = QLineEdit(initial_query)
        self.q.setPlaceholderText("Search by name or SKU…")
        btn = QPushButton("Search")
        btn.clicked.connect(self._do_search)
        top.addWidget(QLabel("Search:"))
        top.addWidget(self.q, 1)
        top.addWidget(btn)
        root.addLayout(top)

        self.tbl = QTableWidget(0, 6)
        self.tbl.setHorizontalHeaderLabels(["ID", "Name", "SKU", "Retail", "Wholesale", "Stock"])
        self.tbl.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl.verticalHeader().setDefaultSectionSize(28)
        self.tbl.horizontalHeader().setStretchLastSection(True)
        self.tbl.doubleClicked.connect(self._select_current)
        root.addWidget(self.tbl, 1)

        actions = QHBoxLayout(); actions.addStretch(1)
        ok = QPushButton("Select"); ok.setObjectName("Primary")
        cancel = QPushButton("Cancel")
        ok.clicked.connect(self._select_current)
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel); actions.addWidget(ok)
        root.addLayout(actions)

        # search on enter
        self.q.returnPressed.connect(self._do_search)

        # أول تحميل
        self._do_search()

    # ---------- Fill table ----------
    def _do_search(self):
        query = (self.q.text() or "").strip()
        rows = products_search(query, limit=500)
        self.tbl.setRowCount(0)
        for r in rows:
            row = self.tbl.rowCount(); self.tbl.insertRow(row)
            self.tbl.setItem(row, 0, QTableWidgetItem(str(r.get("id",""))))
            self.tbl.setItem(row, 1, QTableWidgetItem(r.get("name","")))
            self.tbl.setItem(row, 2, QTableWidgetItem(r.get("sku","") or ""))
            self.tbl.setItem(row, 3, QTableWidgetItem(self._fmt(r.get("price_retail",0))))
            self.tbl.setItem(row, 4, QTableWidgetItem(self._fmt(r.get("price_wholesale",0))))
            self.tbl.setItem(row, 5, QTableWidgetItem(self._fmt(r.get("stock_qty",0))))
            # خزّن الداتا الكاملة في أول عمود
            self.tbl.item(row, 0).setData(Qt.UserRole, r)

    def _fmt(self, v):
        try: return f"{float(v):,.3f}"
        except Exception: return "0.000"

    # ---------- Select ----------
    def _select_current(self):
        idxs = self.tbl.selectionModel().selectedRows()
        if not idxs:
            self.selected_product = None
            return
        row = idxs[0].row()
        self.selected_product = self.tbl.item(row, 0).data(Qt.UserRole)
        self.accept()
