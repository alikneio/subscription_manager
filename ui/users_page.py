# ui/users_page.py
from __future__ import annotations

import csv
import sqlite3
from dataclasses import dataclass
from typing import Optional, List

from PySide6.QtCore import Qt
from PySide6.QtGui import QStandardItemModel, QStandardItem, QAction, QKeySequence
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFrame, QLabel, QLineEdit, QPushButton,
    QTableView, QAbstractItemView, QMessageBox, QFileDialog, QDialog, QFormLayout, QDialogButtonBox
)

DB_PATH = "subs.db"          # عدّل إذا DB بمكان آخر
TABLE_NAME = "users"         # بدّله بـ "customers" لو عندك جدول بهالاسم


@dataclass
class User:
    id: Optional[int]
    name: str
    phone: str
    email: str
    company: str


def db() -> sqlite3.Connection:
    return sqlite3.connect(DB_PATH)


def ensure_schema():
    con = db(); cur = con.cursor()
    cur.executescript(f"""
    CREATE TABLE IF NOT EXISTS {TABLE_NAME}(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      name TEXT NOT NULL,
      phone TEXT,
      email TEXT,
      company TEXT,
      created_at TEXT DEFAULT (datetime('now')),
      UNIQUE(name, phone)
    );
    """)
    con.commit(); con.close()


class EditDialog(QDialog):
    def __init__(self, parent=None, user: Optional[User]=None):
        super().__init__(parent)
        self.setWindowTitle("Edit user" if user and user.id else "Add user")
        self.user = user
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.name = QLineEdit(user.name if user else "")
        self.phone = QLineEdit(user.phone if user else "")
        self.email = QLineEdit(user.email if user else "")
        self.company = QLineEdit(user.company if user else "")
        form.addRow("Name:", self.name)
        form.addRow("Phone:", self.phone)
        form.addRow("Email:", self.email)
        form.addRow("Company:", self.company)
        lay.addLayout(form)
        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns.accepted.connect(self.accept); btns.rejected.connect(self.reject)
        lay.addWidget(btns)

    def get_data(self) -> Optional[User]:
        if self.exec() != QDialog.Accepted:
            return None
        n = self.name.text().strip()
        if not n:
            QMessageBox.warning(self, "Validation", "Name is required.")
            return None
        return User(
            id=self.user.id if self.user else None,
            name=n,
            phone=self.phone.text().strip(),
            email=self.email.text().strip(),
            company=self.company.text().strip(),
        )


class UsersPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        ensure_schema()

        root = QVBoxLayout(self)

        # ---------------- Top bar ----------------
        top = QFrame(); tl = QHBoxLayout(top)
        self.search = QLineEdit(); self.search.setPlaceholderText("Search name / phone / email / company")
        self.btn_add = QPushButton("Add")
        self.btn_edit = QPushButton("Edit")
        self.btn_delete = QPushButton("Delete")
        self.btn_export = QPushButton("Export CSV")
        for w in (QLabel("Users:"), self.search, self.btn_add, self.btn_edit, self.btn_delete, self.btn_export):
            tl.addWidget(w)
        root.addWidget(top)

        # ---------------- Table ----------------
        self.model = QStandardItemModel(0, 5, self)
        self.model.setHorizontalHeaderLabels(["ID","Name","Phone","Email","Company"])
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setSortingEnabled(True)
        root.addWidget(self.table, 1)

        # ---------------- Actions ----------------
        self.search.textChanged.connect(self.refresh)
        self.btn_add.clicked.connect(self.add_user)
        self.btn_edit.clicked.connect(self.edit_user)
        self.btn_delete.clicked.connect(self.delete_selected)
        self.btn_export.clicked.connect(self.export_csv)

        # Shortcuts
        QAction("Add", self, shortcut=QKeySequence("Ctrl+N"), triggered=self.add_user).setParent(self)
        QAction("Delete", self, shortcut=QKeySequence(Qt.Key_Delete), triggered=self.delete_selected).setParent(self)
        QAction("Edit", self, shortcut=QKeySequence("Ctrl+E"), triggered=self.edit_user).setParent(self)

        self.refresh()

    # ---------------- Data access ----------------
    def _fetch(self, q: str) -> List[User]:
        con = db(); cur = con.cursor()
        if q:
            like = f"%{q}%"
            cur.execute(f"""
                SELECT id,name,phone,email,company
                FROM {TABLE_NAME}
                WHERE name LIKE ? OR phone LIKE ? OR email LIKE ? OR company LIKE ?
                ORDER BY name COLLATE NOCASE
            """, (like, like, like, like))
        else:
            cur.execute(f"SELECT id,name,phone,email,company FROM {TABLE_NAME} ORDER BY name COLLATE NOCASE")
        rows = [User(*r) for r in cur.fetchall()]
        con.close()
        return rows

    def _insert(self, u: User) -> int:
        con = db(); cur = con.cursor()
        cur.execute(f"INSERT INTO {TABLE_NAME}(name,phone,email,company) VALUES (?,?,?,?)",
                    (u.name, u.phone, u.email, u.company))
        con.commit(); rid = cur.lastrowid; con.close()
        return rid

    def _update(self, u: User) -> None:
        con = db(); cur = con.cursor()
        cur.execute(f"UPDATE {TABLE_NAME} SET name=?, phone=?, email=?, company=? WHERE id=?",
                    (u.name, u.phone, u.email, u.company, u.id))
        con.commit(); con.close()

    def _delete_many(self, ids: List[int]) -> None:
        if not ids: return
        con = db(); cur = con.cursor()
        cur.executemany(f"DELETE FROM {TABLE_NAME} WHERE id=?", [(i,) for i in ids])
        con.commit(); con.close()

    # ---------------- UI ops ----------------
    def refresh(self):
        # clear
        if self.model.rowCount():
            self.model.removeRows(0, self.model.rowCount())

        users = self._fetch(self.search.text().strip())
        for u in users:
            items = [QStandardItem(str(x)) for x in (u.id, u.name, u.phone, u.email, u.company)]
            for it in items: it.setEditable(False)
            self.model.appendRow(items)

        self.table.resizeColumnsToContents()
        for col, w in [(1, 180), (2, 120), (3, 200), (4, 180)]:
            self.table.setColumnWidth(col, max(self.table.columnWidth(col), w))

    def _selected_ids(self) -> List[int]:
        ids = []
        sel = self.table.selectionModel()
        if not sel: return ids
        for idx in sel.selectedRows():
            try: ids.append(int(self.model.item(idx.row(), 0).text()))
            except: pass
        return ids

    def add_user(self):
        dlg = EditDialog(self, None)
        u = dlg.get_data()
        if not u: return
        try:
            self._insert(u)
        except sqlite3.IntegrityError as e:
            QMessageBox.warning(self, "Duplicate", str(e)); return
        self.refresh()

    def edit_user(self):
        ids = self._selected_ids()
        if len(ids) != 1:
            QMessageBox.information(self, "Info", "Select one row to edit."); return
        # load row
        r = self.table.selectionModel().selectedRows()[0].row()
        u = User(
            id=int(self.model.item(r,0).text()),
            name=self.model.item(r,1).text(),
            phone=self.model.item(r,2).text(),
            email=self.model.item(r,3).text(),
            company=self.model.item(r,4).text(),
        )
        dlg = EditDialog(self, u)
        nu = dlg.get_data()
        if not nu: return
        self._update(nu)
        self.refresh()

    def delete_selected(self):
        ids = self._selected_ids()
        if not ids:
            QMessageBox.information(self, "Info", "Select rows first."); return
        if QMessageBox.question(self, "Confirm", f"Delete {len(ids)} user(s)?") != QMessageBox.Yes:
            return
        self._delete_many(ids)
        self.refresh()

    def export_csv(self):
        if self.model.rowCount()==0:
            QMessageBox.information(self, "Export", "No data."); return
        path, _ = QFileDialog.getSaveFileName(self, "Export CSV", "users.csv", "CSV Files (*.csv)")
        if not path: return
        headers = [self.model.headerData(c, Qt.Horizontal) for c in range(self.model.columnCount())]
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(headers)
            for r in range(self.model.rowCount()):
                row = [self.model.item(r, c).text() for c in range(self.model.columnCount())]
                w.writerow(row)
