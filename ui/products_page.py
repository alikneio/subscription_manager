# ui/products_page.py
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFrame, QLabel, QPushButton, QLineEdit,
    QTableView, QAbstractItemView, QDialog, QFormLayout, QSpinBox, QCheckBox,
    QMessageBox, QFileDialog
)
from ui.price_manager_dialog import PriceManagerDialog
from PySide6.QtGui import QStandardItemModel, QStandardItem
from PySide6.QtCore import Qt, Signal
import csv, sqlite3
from utils import DB_FILE

# --------------------- Prices dialog ---------------------
class PriceDialog(QDialog):
    def __init__(self, sku: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Prices — {sku}")
        self.sku = sku
        v = QVBoxLayout(self)

        self.model = QStandardItemModel(0, 6)
        self.model.setHorizontalHeaderLabels(
            ["Currency","List Price","Cost Price","Price List","Valid From","Valid To"]
        )
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        v.addWidget(self.table, 1)

        row = QHBoxLayout()
        btn_add    = QPushButton("Add/Update")
        btn_del    = QPushButton("Delete")
        btn_export = QPushButton("Export CSV")
        btn_import = QPushButton("Import CSV")
        row.addWidget(btn_add); row.addWidget(btn_del); row.addStretch(1)
        row.addWidget(btn_import); row.addWidget(btn_export)
        v.addLayout(row)

        form = QFrame(); fl = QFormLayout(form)
        self.ed_currency = QLineEdit("USD")
        self.ed_list     = QLineEdit("0.00")
        self.ed_cost     = QLineEdit("0.00")
        self.ed_plist    = QLineEdit("")
        self.ed_from     = QLineEdit("")  # yyyy-mm-dd or empty
        self.ed_to       = QLineEdit("")
        fl.addRow("Currency",   self.ed_currency)
        fl.addRow("List Price", self.ed_list)
        fl.addRow("Cost Price", self.ed_cost)
        fl.addRow("Price List", self.ed_plist)
        fl.addRow("Valid From", self.ed_from)
        fl.addRow("Valid To",   self.ed_to)
        v.addWidget(form)

        btn_add.clicked.connect(self.add_or_update)
        btn_del.clicked.connect(self.delete_selected)
        btn_export.clicked.connect(self.export_csv)
        btn_import.clicked.connect(self.import_csv)
        self.load()

    def load(self):
        self.model.removeRows(0, self.model.rowCount())
        con = sqlite3.connect(DB_FILE); cur = con.cursor()
        cur.execute("""
            SELECT currency, list_price, cost_price, price_list,
                   IFNULL(valid_from,''), IFNULL(valid_to,'')
            FROM product_prices
            WHERE sku=?
            ORDER BY currency, valid_from DESC
        """, (self.sku,))
        for row in cur.fetchall():
            items = [QStandardItem(str(x if x is not None else "")) for x in row]
            for it in items: it.setEditable(False)
            self.model.appendRow(items)
        con.close()

    def add_or_update(self):
        try:
            curcy      = self.ed_currency.text().strip().upper() or "USD"
            list_price = float(self.ed_list.text().strip() or "0")
            cost_price = float(self.ed_cost.text().strip() or "0")
            price_list = self.ed_plist.text().strip() or None
            vf         = self.ed_from.text().strip() or None
            vt         = self.ed_to.text().strip() or None
            con = sqlite3.connect(DB_FILE); cur = con.cursor()
            cur.execute("""
                INSERT INTO product_prices
                (sku,currency,list_price,cost_price,price_list,valid_from,valid_to)
                VALUES(?,?,?,?,?,?,?)
            """, (self.sku, curcy, list_price, cost_price, price_list, vf, vt))
            con.commit(); con.close()
            self.load()
        except Exception as e:
            QMessageBox.warning(self, "Error", str(e))

    def delete_selected(self):
        idxs = self.table.selectionModel().selectedRows()
        if not idxs: return
        if QMessageBox.question(self, "Confirm", "Delete selected price rows?") != QMessageBox.Yes:
            return
        con = sqlite3.connect(DB_FILE); cur = con.cursor()
        for idx in idxs:
            r = idx.row()
            currency   = self.model.item(r, 0).text()
            list_price = float(self.model.item(r, 1).text() or "0")
            price_list = self.model.item(r, 3).text() or None
            cur.execute("""
                DELETE FROM product_prices
                WHERE sku=? AND currency=? AND list_price=? AND IFNULL(price_list,'')=IFNULL(?, '')
            """, (self.sku, currency, list_price, price_list))
        con.commit(); con.close()
        self.load()

    def export_csv(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export Prices CSV", "", "CSV (*.csv)")
        if not path: return
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["sku","currency","list_price","cost_price","price_list","valid_from","valid_to"])
            for r in range(self.model.rowCount()):
                row = [self.sku] + [self.model.item(r, c).text() for c in range(self.model.columnCount())]
                w.writerow(row)
        QMessageBox.information(self, "Export", "Done.")

    def import_csv(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import Prices CSV", "", "CSV (*.csv)")
        if not path: return
        ins = 0
        with open(path, "r", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                try:
                    curcy      = (row.get("currency") or "USD").strip().upper()
                    list_price = float(row.get("list_price") or "0")
                    cost_price = float(row.get("cost_price") or "0")
                    price_list = (row.get("price_list") or "").strip() or None
                    vf         = (row.get("valid_from") or "").strip() or None
                    vt         = (row.get("valid_to") or "").strip() or None
                except Exception:
                    continue
                con = sqlite3.connect(DB_FILE); cur = con.cursor()
                cur.execute("""
                    INSERT INTO product_prices
                    (sku,currency,list_price,cost_price,price_list,valid_from,valid_to)
                    VALUES(?,?,?,?,?,?,?)
                """, (self.sku, curcy, list_price, cost_price, price_list, vf, vt))
                con.commit(); con.close(); ins += 1
        self.load()
        QMessageBox.information(self, "Import", f"Inserted {ins} rows.")

# --------------------- Bundle items dialog ---------------------
class BundleItemsDialog(QDialog):
    def __init__(self, bundle_sku: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Bundle Items — {bundle_sku}")
        self.bundle_sku = bundle_sku
        v = QVBoxLayout(self)

        self.model = QStandardItemModel(0, 2)
        self.model.setHorizontalHeaderLabels(["Item SKU","Qty"])
        self.table = QTableView(); self.table.setModel(self.model)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        v.addWidget(self.table, 1)

        row = QHBoxLayout()
        self.ed_sku = QLineEdit()
        self.ed_qty = QSpinBox(); self.ed_qty.setRange(1, 999); self.ed_qty.setValue(1)
        btn_add = QPushButton("Add"); btn_del = QPushButton("Delete")
        row.addWidget(QLabel("Item SKU")); row.addWidget(self.ed_sku, 1)
        row.addWidget(QLabel("Qty")); row.addWidget(self.ed_qty)
        row.addWidget(btn_add); row.addWidget(btn_del); row.addStretch(1)
        v.addLayout(row)

        btn_add.clicked.connect(self.add_item)
        btn_del.clicked.connect(self.delete_selected)
        self.load()

    def load(self):
        self.model.removeRows(0, self.model.rowCount())
        con = sqlite3.connect(DB_FILE); cur = con.cursor()
        cur.execute("SELECT item_sku, qty FROM product_items WHERE bundle_sku=?", (self.bundle_sku,))
        for sku, q in cur.fetchall():
            self.model.appendRow([QStandardItem(sku), QStandardItem(str(q))])
        con.close()

    def add_item(self):
        sku = self.ed_sku.text().strip()
        qty = int(self.ed_qty.value() or 1)
        if not sku: return
        con = sqlite3.connect(DB_FILE); cur = con.cursor()
        cur.execute("INSERT INTO product_items(bundle_sku,item_sku,qty) VALUES(?,?,?)",
                    (self.bundle_sku, sku, qty))
        con.commit(); con.close()
        self.ed_sku.clear(); self.ed_qty.setValue(1)
        self.load()

    def delete_selected(self):
        idxs = self.table.selectionModel().selectedRows()
        if not idxs: return
        con = sqlite3.connect(DB_FILE); cur = con.cursor()
        for idx in idxs:
            r = idx.row()
            sku = self.model.item(r,0).text()
            qty = int(self.model.item(r,1).text())
            cur.execute("""
                DELETE FROM product_items
                WHERE bundle_sku=? AND item_sku=? AND qty=?
            """, (self.bundle_sku, sku, qty))
        con.commit(); con.close()
        self.load()

# --------------------- Product dialog (add/edit) ---------------------
class ProductDialog(QDialog):
    def __init__(self, parent=None, data=None):
        super().__init__(parent)
        self.setWindowTitle("Product")
        v = QVBoxLayout(self)
        form = QFrame(); fl = QFormLayout(form)

        self.ed_sku      = QLineEdit()
        self.ed_name     = QLineEdit()
        self.ed_service  = QLineEdit()
        self.ed_plan     = QLineEdit()
        self.sp_duration = QSpinBox(); self.sp_duration.setRange(1, 365); self.sp_duration.setValue(30)
        self.chk_bundle  = QCheckBox("Is bundle?")
        self.chk_active  = QCheckBox("Active"); self.chk_active.setChecked(True)
        self.ed_tags     = QLineEdit()
        self.ed_notes    = QLineEdit()

        fl.addRow("SKU", self.ed_sku)
        fl.addRow("Name", self.ed_name)
        fl.addRow("Service", self.ed_service)
        fl.addRow("Plan", self.ed_plan)
        fl.addRow("Duration (days)", self.sp_duration)
        fl.addRow("", self.chk_bundle)
        fl.addRow("", self.chk_active)
        fl.addRow("Tags", self.ed_tags)
        fl.addRow("Notes", self.ed_notes)
        v.addWidget(form)

        row = QHBoxLayout()
        ok = QPushButton("Save"); cancel = QPushButton("Cancel")
        ok.clicked.connect(self.accept); cancel.clicked.connect(self.reject)
        row.addStretch(1); row.addWidget(ok); row.addWidget(cancel)
        v.addLayout(row)

        if data:
            self.ed_sku.setText(data.get("sku",""))
            self.ed_name.setText(data.get("name",""))
            self.ed_service.setText(data.get("service",""))
            self.ed_plan.setText(data.get("plan",""))
            self.sp_duration.setValue(int(data.get("duration_days",30)))
            self.chk_bundle.setChecked(bool(int(data.get("is_bundle",0))))
            self.chk_active.setChecked(bool(int(data.get("active",1))))
            self.ed_tags.setText(data.get("tags","") or "")
            self.ed_notes.setText(data.get("notes","") or "")

    def values(self):
        return {
            "sku": self.ed_sku.text().strip(),
            "name": self.ed_name.text().strip(),
            "service": self.ed_service.text().strip(),
            "plan": self.ed_plan.text().strip(),
            "duration_days": int(self.sp_duration.value()),
            "is_bundle": 1 if self.chk_bundle.isChecked() else 0,
            "active": 1 if self.chk_active.isChecked() else 0,
            "tags": self.ed_tags.text().strip(),
            "notes": self.ed_notes.text().strip()
        }

# --------------------- Products page ---------------------
class ProductsPage(QWidget):
    """
    صفحة إدارة السلع + تصدير إشارة للـPOS عند اختيار منتج.
    """
    productPicked = Signal(dict)  # {id, sku, name, service, plan, duration_days, is_bundle, active, tags}

    def __init__(self):
        super().__init__()
        root = QVBoxLayout(self)

        top = QFrame(); tl = QHBoxLayout(top)
        tl.addWidget(QLabel("Products")); tl.addStretch(1)
        self.search = QLineEdit(); self.search.setPlaceholderText("Search by sku/service/plan/tag")
        btn_add = QPushButton("Add"); btn_dupe = QPushButton("Duplicate")
        btn_edit = QPushButton("Edit"); btn_del = QPushButton("Delete")
        btn_toggle = QPushButton("Toggle Active"); btn_prices = QPushButton("Manage Prices")
        btn_bundle = QPushButton("Bundle Items")
        btn_send   = QPushButton("Send to POS")  # NEW
        btn_import = QPushButton("Import CSV"); btn_export = QPushButton("Export CSV")
        for b in (self.search, btn_add, btn_dupe, btn_edit, btn_del, btn_toggle,
                  btn_prices, btn_bundle, btn_send, btn_import, btn_export):
            tl.addWidget(b)
        root.addWidget(top)

        self.model = QStandardItemModel(0, 9)
        self.model.setHorizontalHeaderLabels(
            ["ID","SKU","Name","Service","Plan","Duration","Bundle","Active","Tags"]
        )
        self.table = QTableView(); self.table.setModel(self.model)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSortingEnabled(True)
        root.addWidget(self.table, 1)

        # events
        btn_add.clicked.connect(self.on_add)
        btn_dupe.clicked.connect(self.on_duplicate)
        btn_edit.clicked.connect(self.on_edit)
        btn_del.clicked.connect(self.on_delete)
        btn_toggle.clicked.connect(self.on_toggle_active)
        btn_prices.clicked.connect(self.on_manage_prices)
        btn_bundle.clicked.connect(self.on_bundle_items)
        btn_send.clicked.connect(self._emit_to_pos)
        btn_import.clicked.connect(self.on_import_csv)
        btn_export.clicked.connect(self.on_export_csv)
        self.search.textChanged.connect(self.refresh)
        self.table.doubleClicked.connect(self._row_activated_to_pos)  # دبل كلك يرسل للـPOS

        self.refresh()

    # ---------- helpers ----------
    def _selected_id(self):
        idxs = self.table.selectionModel().selectedRows()
        if not idxs: return None
        r = idxs[0].row()
        return int(self.model.item(r, 0).text())

    def _row_to_dict(self, row_idx):
        return {
            "id": int(self.model.item(row_idx,0).text()),
            "sku": self.model.item(row_idx,1).text(),
            "name": self.model.item(row_idx,2).text(),
            "service": self.model.item(row_idx,3).text(),
            "plan": self.model.item(row_idx,4).text(),
            "duration_days": int(self.model.item(row_idx,5).text()),
            "is_bundle": 1 if self.model.item(row_idx,6).text()=="Yes" else 0,
            "active": 1 if self.model.item(row_idx,7).text()=="Yes" else 0,
            "tags": self.model.item(row_idx,8).text()
        }

    # ---------- data ----------
    def refresh(self):
        q = self.search.text().strip()
        self.model.removeRows(0, self.model.rowCount())
        con = sqlite3.connect(DB_FILE); cur = con.cursor()
        base = """
            SELECT id, sku, IFNULL(name,''), IFNULL(service,''), IFNULL(plan,''), duration_days,
                   is_bundle, active, IFNULL(tags,'')
            FROM products
        """
        params=[]; cond=[]
        if q:
            like=f"%{q}%"
            cond.append("(sku LIKE ? OR service LIKE ? OR plan LIKE ? OR tags LIKE ? OR name LIKE ?)")
            params += [like,like,like,like,like]
        if cond: base += " WHERE " + " AND ".join(cond)
        base += " ORDER BY service, plan"
        cur.execute(base, params)
        for row in cur.fetchall():
            vals = [row[0], row[1], row[2], row[3], row[4], row[5],
                    "Yes" if int(row[6])==1 else "No",
                    "Yes" if int(row[7])==1 else "No",
                    row[8]]
            items = [QStandardItem(str(v)) for v in vals]
            for it in items: it.setEditable(False)
            self.model.appendRow(items)
        con.close()

    # ---------- CRUD ----------
    def on_add(self):
        dlg = ProductDialog(self)
        if dlg.exec() == QDialog.Accepted:
            v = dlg.values()
            if not v["sku"]:
                QMessageBox.warning(self, "Error", "SKU is required")
                return
            try:
                con = sqlite3.connect(DB_FILE); cur = con.cursor()
                cur.execute("""
                    INSERT INTO products(sku,name,service,plan,duration_days,is_bundle,active,notes,tags)
                    VALUES(?,?,?,?,?,?,?,?,?)
                """, (v["sku"], v["name"], v["service"], v["plan"], v["duration_days"],
                      v["is_bundle"], v["active"], v["notes"], v["tags"]))
                con.commit(); con.close()
                self.refresh()
            except Exception as e:
                QMessageBox.warning(self, "Error", str(e))

    def on_duplicate(self):
        sid = self._selected_id()
        if not sid: return
        idx  = self.table.selectionModel().selectedRows()[0].row()
        data = self._row_to_dict(idx); data["sku"] = data["sku"] + "_COPY"
        dlg = ProductDialog(self, data=data)
        if dlg.exec() == QDialog.Accepted:
            v = dlg.values()
            try:
                con = sqlite3.connect(DB_FILE); cur = con.cursor()
                cur.execute("""
                    INSERT INTO products(sku,name,service,plan,duration_days,is_bundle,active,notes,tags)
                    VALUES(?,?,?,?,?,?,?,?,?)
                """, (v["sku"], v["name"], v["service"], v["plan"], v["duration_days"],
                      v["is_bundle"], v["active"], v["notes"], v["tags"]))
                con.commit(); con.close()
                self.refresh()
            except Exception as e:
                QMessageBox.warning(self, "Error", str(e))

    def on_edit(self):
        sid = self._selected_id()
        if not sid: return
        idx  = self.table.selectionModel().selectedRows()[0].row()
        data = self._row_to_dict(idx)
        dlg = ProductDialog(self, data=data)
        if dlg.exec() == QDialog.Accepted:
            v = dlg.values()
            try:
                con = sqlite3.connect(DB_FILE); cur = con.cursor()
                cur.execute("""
                    UPDATE products
                    SET sku=?, name=?, service=?, plan=?, duration_days=?, is_bundle=?, active=?, notes=?, tags=?
                    WHERE id=?
                """, (v["sku"], v["name"], v["service"], v["plan"], v["duration_days"],
                      v["is_bundle"], v["active"], v["notes"], v["tags"], sid))
                con.commit(); con.close()
                self.refresh()
            except Exception as e:
                QMessageBox.warning(self, "Error", str(e))

    def on_delete(self):
        sid = self._selected_id()
        if not sid: return
        if QMessageBox.question(self, "Confirm", "Delete selected product?") != QMessageBox.Yes:
            return
        con = sqlite3.connect(DB_FILE); cur = con.cursor()
        cur.execute("DELETE FROM products WHERE id=?", (sid,))
        con.commit(); con.close()
        self.refresh()

    def on_toggle_active(self):
        sid = self._selected_id()
        if not sid: return
        idx = self.table.selectionModel().selectedRows()[0].row()
        current = self.model.item(idx, 7).text() == "Yes"
        new_val = 0 if current else 1
        con = sqlite3.connect(DB_FILE); cur = con.cursor()
        cur.execute("UPDATE products SET active=? WHERE id=?", (new_val, sid))
        con.commit(); con.close()
        self.refresh()

    def on_manage_prices(self):
        sid = self._selected_id()
        if not sid:  return
        idx = self.table.selectionModel().selectedRows()[0].row()
        sku = self.model.item(idx, 1).text()
        dlg = PriceManagerDialog(sku, self)
        dlg.exec()



    def on_bundle_items(self):
        sid = self._selected_id()
        if not sid: return
        idx = self.table.selectionModel().selectedRows()[0].row()
        if self.model.item(idx,6).text() != "Yes":
            QMessageBox.information(self, "Bundle", "Selected product is not marked as a bundle.")
            return
        sku = self.model.item(idx,1).text()
        dlg = BundleItemsDialog(sku, self); dlg.exec()

    def on_import_csv(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import Products CSV", "", "CSV (*.csv)")
        if not path: return
        ins=0
        with open(path, "r", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                try:
                    sku       = (row.get("sku") or "").strip()
                    name      = (row.get("name") or "").strip()
                    service   = (row.get("service") or "").strip()
                    plan      = (row.get("plan") or "").strip()
                    duration  = int(row.get("duration_days") or "30")
                    is_bundle = 1 if str(row.get("is_bundle") or "0") in ("1","true","True","yes","Yes") else 0
                    active    = 1 if str(row.get("active") or "1") in ("1","true","True","yes","Yes") else 0
                    tags      = (row.get("tags") or "").strip()
                    notes     = (row.get("notes") or "").strip()
                    if not sku: continue
                except Exception:
                    continue
                con = sqlite3.connect(DB_FILE); cur = con.cursor()
                cur.execute("""
                    INSERT OR IGNORE INTO products
                    (sku,name,service,plan,duration_days,is_bundle,active,notes,tags)
                    VALUES(?,?,?,?,?,?,?,?,?)
                """, (sku, name, service, plan, duration, is_bundle, active, notes, tags))
                con.commit(); con.close(); ins += 1
        self.refresh()
        QMessageBox.information(self, "Import", f"Inserted {ins} products.")

    def on_export_csv(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export Products CSV", "", "CSV (*.csv)")
        if not path: return
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["id","sku","name","service","plan","duration_days","is_bundle","active","tags"])
            for r in range(self.model.rowCount()):
                row = [self.model.item(r, c).text() for c in range(self.model.columnCount())]
                row[6] = "1" if row[6] == "Yes" else "0"
                row[7] = "1" if row[7] == "Yes" else "0"
                w.writerow(row)
        QMessageBox.information(self, "Export", "Done.")

    # ---------- POS integration ----------
    def _emit_to_pos(self):
        idxs = self.table.selectionModel().selectedRows()
        if not idxs: return
        row = idxs[0].row()
        self.productPicked.emit(self._row_to_dict(row))

    def _row_activated_to_pos(self, model_index):
        # دبل-كلك يرسل المختار للـPOS
        self.productPicked.emit(self._row_to_dict(model_index.row()))
