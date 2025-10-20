# ui/tools_page.py
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QFrame, QPushButton, QFileDialog, QMessageBox, QSpinBox, QLabel
from utils import db_query, export_csv, backup_db, restore_db, export_ical, import_csv_dedup, find_duplicates_groups

class ToolsPage(QWidget):
    def __init__(self):
        super().__init__()
        v = QVBoxLayout(self)

        row1 = QFrame(); r1 = QHBoxLayout(row1)
        self.days = QSpinBox(); self.days.setRange(1,90); self.days.setValue(14)
        exp_btn = QPushButton("Export expiring (≤ days)")
        exp_btn.clicked.connect(self.do_export_expiring)
        r1.addWidget(QLabel("Days")); r1.addWidget(self.days); r1.addWidget(exp_btn,1)
        r1.addWidget(self._btn("Export CSV (all)", self.do_export_all))
        r1.addWidget(self._btn("Import CSV (dedup)", self.do_import))
        v.addWidget(row1)

        row2 = QFrame(); r2 = QHBoxLayout(row2)
        r2.addWidget(self._btn("Backup DB", self.do_backup))
        r2.addWidget(self._btn("Restore DB", self.do_restore))
        r2.addWidget(self._btn("Export iCal (≤ days)", self.do_ical))
        r2.addWidget(self._btn("Find duplicates", self.do_dups))
        v.addWidget(row2)
        v.addStretch(1)

    def _btn(self, text, fn):
        b = QPushButton(text); b.clicked.connect(fn); b.setMinimumHeight(36); return b

    def do_export_all(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export CSV", "", "CSV (*.csv)")
        if not path: return
        rows = db_query("", "All", include_archived=False, paid_filter="Any")
        export_csv(path, rows); QMessageBox.information(self, "Export", "Exported.")

    def do_export_expiring(self):
        days = self.days.value()
        path, _ = QFileDialog.getSaveFileName(self, f"Expiring ≤{days}d", "", "CSV (*.csv)")
        if not path: return
        rows = db_query("", "All", include_archived=False, paid_filter="Any")
        from utils import parse_date
        today = datetime.now().date()
        rows = [r for r in rows if (parse_date(r["end"]) - today).days <= days]
        export_csv(path, rows); QMessageBox.information(self, "Export", f"Exported {len(rows)} rows.")

    def do_backup(self):
        path, _ = QFileDialog.getSaveFileName(self, "Backup DB", "", "DB (*.db)")
        if not path: return
        dst = backup_db(path); QMessageBox.information(self, "Backup", f"Saved: {dst}")

    def do_restore(self):
        path, _ = QFileDialog.getOpenFileName(self, "Restore DB", "", "DB (*.db)")
        if not path: return
        if QMessageBox.question(self, "Confirm", "Replace current database with selected file?")==QMessageBox.Yes:
            restore_db(path); QMessageBox.information(self, "Restore", "Database restored.")

    def do_ical(self):
        days = self.days.value()
        path, _ = QFileDialog.getSaveFileName(self, "Export iCal", "", "iCal (*.ics)")
        if not path: return
        export_ical(path, days); QMessageBox.information(self, "iCal", f"Saved: {path}")

    def do_import(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import CSV", "", "CSV (*.csv)")
        if not path: return
        ins, upd = import_csv_dedup(path)
        QMessageBox.information(self, "Import", f"Inserted: {ins}, Updated: {upd}")

    def do_dups(self):
        groups = find_duplicates_groups()
        if not groups:
            QMessageBox.information(self, "Duplicates", "No duplicates found."); return
        lines=[]
        for g in groups:
            lines.append(f"{g[0]['name']} | {g[0]['phone']} | {g[0]['service']} -> {len(g)} entries")
        QMessageBox.information(self, "Duplicates", "\n".join(lines[:60]))

from datetime import datetime
