# ui/settings_page.py
import os, webbrowser
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFrame, QLabel, QLineEdit, QComboBox, QPushButton,
    QFileDialog, QMessageBox, QTableWidget, QTableWidgetItem, QAbstractItemView, QSpinBox
)
from PySide6.QtWidgets import QApplication
from utils import (
    load_settings, save_settings, load_presets, save_presets,
    backup_db, restore_db, app_data_dir, import_csv_dedup, find_duplicates_groups
)
from theme import apply_theme

CURRENCIES = ["USD","EUR","AED","SAR","LBP"]

class SettingsPage(QWidget):
    def __init__(self):
        super().__init__()
        self.s = load_settings()
        self.presets = load_presets()

        v = QVBoxLayout(self)

        # ===== App settings =====
        card = QFrame(); card.setObjectName("Card")
        cv = QVBoxLayout(card)
        title = QLabel("Application Settings"); title.setStyleSheet("font: 700 16px;")
        cv.addWidget(title)

        row1 = QHBoxLayout()
        self.app_name = QLineEdit(self.s.get("app_name","Subscription Manager")); self.app_name.setPlaceholderText("App name")
        self.currency = QComboBox(); self.currency.addItems(CURRENCIES)
        i = self.currency.findText(self.s.get("currency","USD")); 
        if i != -1: self.currency.setCurrentIndex(i)
        self.ccode = QLineEdit(self.s.get("default_country_code","+961")); self.ccode.setPlaceholderText("Default country code (+961)")
        self.theme = QComboBox(); self.theme.addItems(["dark","light"]); 
        self.theme.setCurrentText(self.s.get("theme","dark"))
        row1.addWidget(self.app_name); row1.addWidget(self.currency); row1.addWidget(self.ccode); row1.addWidget(self.theme)
        cv.addLayout(row1)

        row2 = QHBoxLayout()
        btn_save = QPushButton("Save Settings"); btn_save.setObjectName("Primary")
        btn_reload_qss = QPushButton("Reload current theme")
        btn_toggle_theme = QPushButton("Toggle Theme")
        btn_open_dir = QPushButton("Open Data Folder")
        row2.addWidget(btn_save); row2.addWidget(btn_reload_qss); row2.addWidget(btn_toggle_theme); row2.addWidget(btn_open_dir); row2.addStretch(1)
        cv.addLayout(row2)

        v.addWidget(card)

        # ===== Service presets =====
        pcard = QFrame(); pcard.setObjectName("Card")
        pv = QVBoxLayout(pcard)
        plab = QLabel("Service Presets"); plab.setStyleSheet("font: 700 16px;")
        pv.addWidget(plab)

        self.tbl = QTableWidget(0, 4)
        self.tbl.setHorizontalHeaderLabels(["Service","Plan","Days","Price"])
        self.tbl.setAlternatingRowColors(True)
        self.tbl.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked | QAbstractItemView.EditTrigger.SelectedClicked)
        self._fill_presets_table()
        pv.addWidget(self.tbl, 1)

        prow = QHBoxLayout()
        btn_add = QPushButton("Add"); btn_del = QPushButton("Delete"); btn_savep = QPushButton("Save Presets")
        for b in (btn_add, btn_del, btn_savep): prow.addWidget(b)
        pv.addLayout(prow)

        v.addWidget(pcard, 1)

        # ===== Data tools =====
        tools = QFrame(); tools.setObjectName("Card")
        tv = QVBoxLayout(tools)
        labt = QLabel("Data Tools"); labt.setStyleSheet("font: 700 16px;")
        tv.addWidget(labt)

        r = QHBoxLayout()
        self.days_dup = QSpinBox(); self.days_dup.setRange(1, 365); self.days_dup.setValue(60)
        btn_backup = QPushButton("Backup DB")
        btn_restore = QPushButton("Restore DB")
        btn_import = QPushButton("Import CSV (dedup)")
        btn_dups = QPushButton("Find Duplicates")
        btn_backup.setObjectName("Success"); btn_restore.setObjectName("Warning")
        for b in (btn_backup, btn_restore, btn_import, btn_dups):
            r.addWidget(b)
        r.addStretch(1)
        tv.addLayout(r)

        v.addWidget(tools)

        # ===== Signals =====
        btn_save.clicked.connect(self._save_settings)
        btn_reload_qss.clicked.connect(lambda: apply_theme(self.theme.currentText()))
        btn_toggle_theme.clicked.connect(self._toggle_theme)
        btn_open_dir.clicked.connect(lambda: webbrowser.open(app_data_dir()))
        btn_add.clicked.connect(self._add_preset_row)
        btn_del.clicked.connect(self._del_preset_row)
        btn_savep.clicked.connect(self._save_presets)
        btn_backup.clicked.connect(self._backup)
        btn_restore.clicked.connect(self._restore)
        btn_import.clicked.connect(self._import_csv)
        btn_dups.clicked.connect(self._show_duplicates)

    # ---------- helpers ----------
    def _toggle_theme(self):
        cur = self.theme.currentText().lower()
        new_t = "light" if cur == "dark" else "dark"
        self.theme.setCurrentText(new_t)
        apply_theme(new_t)

    def _save_settings(self):
        self.s["app_name"] = self.app_name.text().strip() or "Subscription Manager"
        self.s["currency"] = self.currency.currentText()
        self.s["default_country_code"] = self.ccode.text().strip() or "+961"
        self.s["theme"] = self.theme.currentText()
        save_settings(self.s)
        QMessageBox.information(self, "Saved", "Settings saved.")

    def _fill_presets_table(self):
        pres = self.presets or {}
        self.tbl.setRowCount(0)
        for svc, cfg in pres.items():
            r = self.tbl.rowCount(); self.tbl.insertRow(r)
            self.tbl.setItem(r, 0, QTableWidgetItem(svc))
            self.tbl.setItem(r, 1, QTableWidgetItem(str(cfg.get("plan",""))))
            self.tbl.setItem(r, 2, QTableWidgetItem(str(cfg.get("days", 30))))
            self.tbl.setItem(r, 3, QTableWidgetItem(str(cfg.get("price", ""))))
        self.tbl.resizeColumnsToContents()

    def _add_preset_row(self):
        r = self.tbl.rowCount(); self.tbl.insertRow(r)
        for c in range(4):
            self.tbl.setItem(r, c, QTableWidgetItem(""))

    def _del_preset_row(self):
        r = self.tbl.currentRow()
        if r >= 0:
            self.tbl.removeRow(r)

    def _save_presets(self):
        from PySide6.QtWidgets import QTableWidgetItem
        pres = {}
        for r in range(self.tbl.rowCount()):
            svc = (self.tbl.item(r,0).text() if self.tbl.item(r,0) else "").strip()
            if not svc: continue
            plan = (self.tbl.item(r,1).text() if self.tbl.item(r,1) else "").strip()
            try:
                days = int(self.tbl.item(r,2).text()) if self.tbl.item(r,2) else 30
            except Exception:
                days = 30
            try:
                price = float(self.tbl.item(r,3).text()) if self.tbl.item(r,3) else None
            except Exception:
                price = None
            pres[svc] = {"plan": plan, "days": days, "price": price}
        self.presets = pres
        save_presets(pres)
        QMessageBox.information(self, "Presets", "Presets saved.")

    def _backup(self):
        dest = backup_db()
        QMessageBox.information(self, "Backup", f"Backup created:\n{dest}")

    def _restore(self):
        path, _ = QFileDialog.getOpenFileName(self, "Restore DB", app_data_dir(), "SQLite DB (*.db)")
        if not path: return
        try:
            restore_db(path)
            QMessageBox.information(self, "Restore", "Database restored. Please restart the app.")
        except Exception as e:
            QMessageBox.warning(self, "Restore", str(e))

    def _import_csv(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import CSV (dedup)", "", "CSV (*.csv)")
        if not path: return
        try:
            ins, upd = import_csv_dedup(path)
            QMessageBox.information(self, "Import", f"Imported: {ins} new, {upd} updated.")
        except Exception as e:
            QMessageBox.warning(self, "Import", str(e))

    def _show_duplicates(self):
        groups = find_duplicates_groups()
        if not groups:
            QMessageBox.information(self, "Duplicates", "No duplicates found 🎉")
            return
        msg = []
        for g in groups[:100]:
            lines = [f"• {r['name']} | {r['phone']} | {r['service']} ({r['plan']}) [{r['end']}]"
                     for r in g]
            msg.append("\n".join(lines))
        QMessageBox.information(self, "Duplicates", "\n\n---\n\n".join(msg))
