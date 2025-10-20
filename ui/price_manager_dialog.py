from __future__ import annotations
import csv
import sqlite3
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QStandardItemModel, QStandardItem
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFrame, QFormLayout, QLabel, QLineEdit,
    QPushButton, QComboBox, QTableView, QAbstractItemView, QDoubleSpinBox,
    QDateEdit, QMessageBox, QFileDialog
)

from utils import DB_FILE

# ملاحظة على السكيمة:
# نتوقع جدول product_prices بالأعمدة:
# (id INTEGER PRIMARY KEY AUTOINCREMENT,
#  sku TEXT, currency TEXT, list_price REAL, cost_price REAL,
#  price_list TEXT, valid_from TEXT, valid_to TEXT)
# ولو عندك سكيمة أقدم، يكفي وجود هذه الأعمدة. id ليس ضرورياً لو كان عندك UNIQUE أخرى؛
# هنا سنستخدم delete ثم insert كآلية "تعديل".

def _card(title: str) -> QFrame:
    box = QFrame()
    box.setObjectName("Card")
    v = QVBoxLayout(box)
    v.setContentsMargins(12, 10, 12, 10)
    h = QLabel(title)
    h.setProperty("heading", True)
    v.addWidget(h)
    return box

class PriceManagerDialog(QDialog):
    """
    Dialog مستقل لإدارة أسعار SKU محدد:
      - عرض كل الأسعار للـ SKU
      - فلترة حسب Price List
      - إضافة/تعديل/حذف
      - استيراد/تصدير CSV
    """
    def __init__(self, sku: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Manage Prices — {sku}")
        self.resize(780, 520)
        self.setModal(True)
        self.sku = sku

        root = QVBoxLayout(self)
        root.setSpacing(10)

        # ===== الجدول =====
        tbl_card = _card(f"Prices for SKU: {sku}")
        root.addWidget(tbl_card, 1)
        tv = QVBoxLayout(tbl_card)
        self.model = QStandardItemModel(0, 7)
        self.model.setHorizontalHeaderLabels(
            ["Price List", "Currency", "List Price", "Cost Price", "Valid From", "Valid To", "Notes"]
        )
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        tv.addWidget(self.table, 1)

        # أزرار الجدول
        row = QHBoxLayout()
        self.cb_filter = QComboBox()
        self.cb_filter.addItems(["All", "Retail", "Wholesale", "Special"])
        self.cb_filter.currentIndexChanged.connect(self.load_rows)

        btn_add = QPushButton("Add / Update")
        btn_del = QPushButton("Delete")
        btn_import = QPushButton("Import CSV")
        btn_export = QPushButton("Export CSV")
        row.addWidget(QLabel("Filter:"))
        row.addWidget(self.cb_filter)
        row.addStretch(1)
        row.addWidget(btn_import)
        row.addWidget(btn_export)
        row.addWidget(btn_del)
        row.addWidget(btn_add)
        tv.addLayout(row)

        # ===== النموذج =====
        form_card = _card("Edit / Add")
        root.addWidget(form_card)
        fl = QFormLayout(form_card)
        fl.setContentsMargins(12, 8, 12, 8)

        self.ed_price_list = QComboBox()
        self.ed_price_list.setEditable(True)
        # اقتراح القيم الشائعة
        self.ed_price_list.addItems(["Retail", "Wholesale", "Special"])

        self.ed_currency = QLineEdit("USD")

        self.sp_list = QDoubleSpinBox()
        self.sp_list.setDecimals(3)
        self.sp_list.setRange(0, 1_000_000_000)
        self.sp_list.setSingleStep(100)

        self.sp_cost = QDoubleSpinBox()
        self.sp_cost.setDecimals(3)
        self.sp_cost.setRange(0, 1_000_000_000)
        self.sp_cost.setSingleStep(100)

        self.dt_from = QDateEdit()
        self.dt_from.setCalendarPopup(True)
        self.dt_from.setDisplayFormat("yyyy-MM-dd")
        self.dt_from.setSpecialValueText("")  # يسمح بقيمة فارغة
        self.dt_from.setDateRange(self.dt_from.minimumDate(), self.dt_from.maximumDate())

        self.dt_to = QDateEdit()
        self.dt_to.setCalendarPopup(True)
        self.dt_to.setDisplayFormat("yyyy-MM-dd")
        self.dt_to.setSpecialValueText("")

        self.ed_notes = QLineEdit()

        fl.addRow("Price List", self.ed_price_list)
        fl.addRow("Currency", self.ed_currency)
        fl.addRow("List Price", self.sp_list)
        fl.addRow("Cost Price", self.sp_cost)
        fl.addRow("Valid From", self.dt_from)
        fl.addRow("Valid To", self.dt_to)
        fl.addRow("Notes", self.ed_notes)

        # أزرار أسفل
        bar = QHBoxLayout()
        bar.addStretch(1)
        btn_close = QPushButton("Close")
        btn_close.clicked.connect(self.accept)
        bar.addWidget(btn_close)
        root.addLayout(bar)

        # إشارات
        btn_add.clicked.connect(self._add_or_update)
        btn_del.clicked.connect(self._delete_selected)
        btn_import.clicked.connect(self._import_csv)
        btn_export.clicked.connect(self._export_csv)
        self.table.clicked.connect(self._pick_row)

        # تحميل البيانات
        self.load_rows()

    # ========== DB helpers ==========
    def _connect(self):
        return sqlite3.connect(DB_FILE)

    def load_rows(self):
        self.model.removeRows(0, self.model.rowCount())
        flt = self.cb_filter.currentText()
        con = self._connect()
        cur = con.cursor()
        base = """SELECT IFNULL(price_list,''), IFNULL(currency,'USD'),
                         IFNULL(list_price,0), IFNULL(cost_price,0),
                         IFNULL(valid_from,''), IFNULL(valid_to,''), IFNULL(notes,'')
                  FROM product_prices WHERE sku=?"""
        params = [self.sku]
        if flt != "All":
            base += " AND IFNULL(price_list,'') = ?"
            params.append(flt)
        base += " ORDER BY price_list, currency, IFNULL(valid_from,'') DESC"
        try:
            cur.execute(base, params)
            for row in cur.fetchall():
                items = [QStandardItem(str(x if x is not None else "")) for x in row]
                for it in items:
                    it.setEditable(False)
                self.model.appendRow(items)
        finally:
            con.close()

    # ========== UI ops ==========
    def _current_edit_tuple(self) -> tuple:
        # القيم الحالية من حقول الإدخال
        price_list = (self.ed_price_list.currentText() or "").strip()
        currency = (self.ed_currency.text() or "USD").strip().upper()
        list_price = float(self.sp_list.value() or 0)
        cost_price = float(self.sp_cost.value() or 0)
        vf = self.dt_from.text().strip() or ""  # قد تكون ""
        vt = self.dt_to.text().strip() or ""
        notes = (self.ed_notes.text() or "").strip()
        return price_list, currency, list_price, cost_price, vf, vt, notes

    def _pick_row(self):
        idxs = self.table.selectionModel().selectedRows()
        if not idxs:
            return
        r = idxs[0].row()
        self.ed_price_list.setCurrentText(self.model.item(r, 0).text())
        self.ed_currency.setText(self.model.item(r, 1).text())
        try:
            self.sp_list.setValue(float(self.model.item(r, 2).text().replace(",", "")))
        except Exception:
            self.sp_list.setValue(0.0)
        try:
            self.sp_cost.setValue(float(self.model.item(r, 3).text().replace(",", "")))
        except Exception:
            self.sp_cost.setValue(0.0)
        self.dt_from.setText(self.model.item(r, 4).text())
        self.dt_to.setText(self.model.item(r, 5).text())
        self.ed_notes.setText(self.model.item(r, 6).text())

    def _add_or_update(self):
        price_list, currency, list_price, cost_price, vf, vt, notes = self._current_edit_tuple()
        if not price_list:
            QMessageBox.warning(self, "Prices", "Price List is required (e.g., Retail / Wholesale / Special).")
            return

        con = self._connect()
        cur = con.cursor()
        try:
            # سياسة التعديل: لو هناك صف مطابق بالكامل (باستثناء الأسعار) سنحذفه ثم نُدخل الصف الجديد.
            cur.execute("""DELETE FROM product_prices
                           WHERE sku=? AND IFNULL(price_list,'')=IFNULL(?, '')
                             AND IFNULL(currency,'USD')=IFNULL(?, 'USD')
                             AND IFNULL(valid_from,'')=IFNULL(?, '')
                             AND IFNULL(valid_to,'')=IFNULL(?, '')""",
                        (self.sku, price_list, currency, vf, vt))
            cur.execute("""INSERT INTO product_prices
                           (sku, currency, list_price, cost_price, price_list, valid_from, valid_to, notes)
                           VALUES(?,?,?,?,?,?,?,?)""",
                        (self.sku, currency, list_price, cost_price, price_list,
                         vf if vf else None, vt if vt else None, notes or None))
            con.commit()
            QMessageBox.information(self, "Prices", "Saved.")
        except Exception as e:
            QMessageBox.warning(self, "Prices", f"DB error: {e}")
        finally:
            con.close()
            self.load_rows()

    def _delete_selected(self):
        idxs = self.table.selectionModel().selectedRows()
        if not idxs:
            return
        if QMessageBox.question(self, "Confirm", "Delete selected rows?") != QMessageBox.Yes:
            return
        con = self._connect()
        cur = con.cursor()
        try:
            for idx in idxs:
                r = idx.row()
                price_list = self.model.item(r, 0).text()
                currency = self.model.item(r, 1).text()
                list_price = float(self.model.item(r, 2).text().replace(",", "") or 0)
                cost_price = float(self.model.item(r, 3).text().replace(",", "") or 0)  # not required in WHERE
                vf = self.model.item(r, 4).text() or ""
                vt = self.model.item(r, 5).text() or ""
                cur.execute("""DELETE FROM product_prices
                               WHERE sku=? AND IFNULL(price_list,'')=IFNULL(?, '')
                                 AND IFNULL(currency,'USD')=IFNULL(?, 'USD')
                                 AND IFNULL(valid_from,'')=IFNULL(?, '')
                                 AND IFNULL(valid_to,'')=IFNULL(?, '')
                                 AND IFNULL(list_price,0)=IFNULL(?, 0)""",
                            (self.sku, price_list, currency, vf, vt, list_price))
            con.commit()
        except Exception as e:
            QMessageBox.warning(self, "Prices", f"DB error: {e}")
        finally:
            con.close()
            self.load_rows()

    # ========== CSV ==========
    def _export_csv(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export Prices CSV", "", "CSV (*.csv)")
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["sku", "price_list", "currency", "list_price", "cost_price", "valid_from", "valid_to", "notes"])
            for r in range(self.model.rowCount()):
                row = [
                    self.sku,
                    self.model.item(r, 0).text(),
                    self.model.item(r, 1).text(),
                    self.model.item(r, 2).text(),
                    self.model.item(r, 3).text(),
                    self.model.item(r, 4).text(),
                    self.model.item(r, 5).text(),
                    self.model.item(r, 6).text(),
                ]
                w.writerow(row)
        QMessageBox.information(self, "Export", "Done.")

    def _import_csv(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import Prices CSV", "", "CSV (*.csv)")
        if not path:
            return
        ins = 0
        con = self._connect()
        cur = con.cursor()
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                for row in csv.DictReader(f):
                    if (row.get("sku") or "").strip() not in (self.sku, ""):
                        # لو ملف عام فيه عدة SKU، تجاهل غير المطلوب
                        continue
                    price_list = (row.get("price_list") or "").strip() or "Retail"
                    currency = (row.get("currency") or "USD").strip().upper()
                    list_price = float(row.get("list_price") or 0)
                    cost_price = float(row.get("cost_price") or 0)
                    vf = (row.get("valid_from") or "").strip() or None
                    vt = (row.get("valid_to") or "").strip() or None
                    notes = (row.get("notes") or "").strip() or None
                    cur.execute("""INSERT INTO product_prices
                                   (sku, currency, list_price, cost_price, price_list, valid_from, valid_to, notes)
                                   VALUES(?,?,?,?,?,?,?,?)""",
                                (self.sku, currency, list_price, cost_price, price_list, vf, vt, notes))
                    ins += 1
            con.commit()
        except Exception as e:
            QMessageBox.warning(self, "Import", f"CSV error: {e}")
        finally:
            con.close()
            self.load_rows()
            QMessageBox.information(self, "Import", f"Inserted {ins} rows.")
