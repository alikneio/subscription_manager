# ui/notifications_center.py
from __future__ import annotations

import csv
import datetime as dt
from typing import List, Dict, Any, Optional

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFrame, QLabel, QTableView, QPushButton,
    QComboBox, QLineEdit, QAbstractItemView, QMessageBox, QMenu, QFileDialog,
    QStatusBar, QStyledItemDelegate, QApplication
)
from PySide6.QtGui import (
    QStandardItemModel, QStandardItem, QBrush, QColor, QAction, QKeySequence
)
from PySide6.QtCore import Qt, QTimer, QModelIndex

# --- Project utilities (موجودة عندك) ---
from utils import alerts_fetch, alerts_mark, alerts_delete, load_settings, open_wa, daily_maintenance

# --- Optional system toast notifier (لا يكسر لو غير موجود) ---
try:
    from subscription_manager.notifications.notifier_win import get_notifier  # type: ignore
except Exception:
    get_notifier = None  # fallback


TYPE_OPTIONS = ["All", "reminder", "auto_renew", "expired", "unpaid"]
STATUS_OPTIONS = ["open", "new", "read", "all"]


# Delegate بسيط ليلطّف مظهر النص المقروء
class ReadDelegate(QStyledItemDelegate):
    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        is_read = index.model().data(index, Qt.UserRole + 10)  # نحط العلامة على الأعمدة النصية
        if is_read:
            option.font.setItalic(True)
            option.palette.setColor(option.palette.Text, QColor("#555"))


class NotificationsCenter(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Notification Center")
        self.resize(1100, 620)

        # حفظ آخر وقت تحديث
        self._last_refreshed: Optional[dt.datetime] = None

        # مؤقّت للتحديث التلقائي (افتراضي OFF)
        self._auto_timer = QTimer(self)
        self._auto_timer.setInterval(60_000)  # 60 ثانية
        self._auto_timer.timeout.connect(self.refresh)

        # مؤقّت للبحث الموقّت
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(300)
        self._search_timer.timeout.connect(self.refresh)

        # ================================== Layout ==================================
        root = QVBoxLayout(self)

        # ---------------- Filters bar ----------------
        filt = QFrame()
        fl = QHBoxLayout(filt)

        self.type_combo = QComboBox()
        self.type_combo.addItems(TYPE_OPTIONS)

        self.status_combo = QComboBox()
        self.status_combo.addItems(STATUS_OPTIONS)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Search alert text / customer / phone")

        self.btn_refresh = QPushButton("Refresh (F5)")
        self.btn_refresh.clicked.connect(self.refresh)

        self.btn_generate = QPushButton("Generate now")
        self.btn_generate.clicked.connect(self.generate_now)

        self.btn_auto = QPushButton("Auto: OFF")
        self.btn_auto.setCheckable(True)
        self.btn_auto.toggled.connect(self._toggle_auto_refresh)

        for w in (
            QLabel("Type:"), self.type_combo,
            QLabel("Status:"), self.status_combo,
            self.search, self.btn_refresh, self.btn_generate, self.btn_auto
        ):
            fl.addWidget(w)
        root.addWidget(filt)

        # ---------------- Table ----------------
        self.model = QStandardItemModel(0, 9, self)
        self.model.setHorizontalHeaderLabels([
            "ID", "Type", "Level", "Title", "Message", "Created", "Due", "Customer", "Phone"
        ])

        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(5, Qt.DescendingOrder)  # Created desc
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._open_context_menu)
        self.table.doubleClicked.connect(self._show_details)
        self.table.setItemDelegate(ReadDelegate(self.table))

        root.addWidget(self.table, 1)

        # ---------------- Actions bar ----------------
        acts = QFrame()
        al = QHBoxLayout(acts)

        self.btn_mark_read = QPushButton("Mark as Read (Ctrl+R)")
        self.btn_mark_read.clicked.connect(self.mark_read)

        self.btn_snooze_1 = QPushButton("Snooze 1d (Ctrl+1)")
        self.btn_snooze_1.clicked.connect(lambda: self.snooze(1))

        self.btn_snooze_3 = QPushButton("Snooze 3d (Ctrl+3)")
        self.btn_snooze_3.clicked.connect(lambda: self.snooze(3))

        self.btn_snooze_7 = QPushButton("Snooze 7d (Ctrl+7)")
        self.btn_snooze_7.clicked.connect(lambda: self.snooze(7))

        self.btn_whatsapp = QPushButton("WhatsApp selected")
        self.btn_whatsapp.clicked.connect(self.open_whatsapp_selected)

        self.btn_dismiss = QPushButton("Dismiss (Del)")
        self.btn_dismiss.clicked.connect(self.dismiss_selected)

        self.btn_export = QPushButton("Export CSV (Ctrl+E)")
        self.btn_export.clicked.connect(self.export_csv)

        for b in (
            self.btn_mark_read, self.btn_snooze_1, self.btn_snooze_3, self.btn_snooze_7,
            self.btn_whatsapp, self.btn_dismiss, self.btn_export
        ):
            al.addWidget(b)
        al.addStretch(1)
        root.addWidget(acts)

        # ---------------- Status bar ----------------
        self.status = QStatusBar(self)
        root.addWidget(self.status)

        # ---------------- Events ----------------
        self.type_combo.currentTextChanged.connect(self.refresh)
        self.status_combo.currentTextChanged.connect(self.refresh)
        self.search.textChanged.connect(self._search_timer.start)

        # ---------------- Shortcuts ----------------
        self._install_shortcuts()

        # أول تحميل
        self.refresh()

    # =============================================================================
    # Shortcuts
    # =============================================================================
    def _install_shortcuts(self) -> None:
        QAction("Refresh", self, shortcut=QKeySequence(Qt.Key_F5), triggered=self.refresh).setParent(self)
        QAction("Delete", self, shortcut=QKeySequence(Qt.Key_Delete), triggered=self.dismiss_selected).setParent(self)
        QAction("MarkRead", self, shortcut=QKeySequence("Ctrl+R"), triggered=self.mark_read).setParent(self)
        QAction("Snooze1", self, shortcut=QKeySequence("Ctrl+1"), triggered=lambda: self.snooze(1)).setParent(self)
        QAction("Snooze3", self, shortcut=QKeySequence("Ctrl+3"), triggered=lambda: self.snooze(3)).setParent(self)
        QAction("Snooze7", self, shortcut=QKeySequence("Ctrl+7"), triggered=lambda: self.snooze(7)).setParent(self)
        QAction("ExportCSV", self, shortcut=QKeySequence("Ctrl+E"), triggered=self.export_csv).setParent(self)
        QAction("SelectAll", self, shortcut=QKeySequence("Ctrl+A"),
                triggered=lambda: self.table.selectAll()).setParent(self)

    # =============================================================================
    # Context menu
    # =============================================================================
    def _open_context_menu(self, pos) -> None:
        menu = QMenu(self)
        menu.addAction("Mark as Read", self.mark_read)
        sub = menu.addMenu("Snooze")
        sub.addAction("1 day", lambda: self.snooze(1))
        sub.addAction("3 days", lambda: self.snooze(3))
        sub.addAction("7 days", lambda: self.snooze(7))
        menu.addSeparator()
        menu.addAction("WhatsApp selected", self.open_whatsapp_selected)
        menu.addAction("Dismiss (delete)", self.dismiss_selected)
        menu.addSeparator()
        menu.addAction("Copy cell", self._copy_cell)
        menu.addAction("Copy row", self._copy_row)
        menu.addSeparator()
        menu.addAction("Export CSV", self.export_csv)
        menu.exec_(self.table.viewport().mapToGlobal(pos))

    # =============================================================================
    # Helpers
    # =============================================================================
    def _selected_ids(self) -> List[int]:
        ids: List[int] = []
        sel = self.table.selectionModel()
        if not sel:
            return ids
        for idx in sel.selectedRows():
            try:
                sid = int(self.model.item(idx.row(), 0).text())
                ids.append(sid)
            except Exception:
                pass
        return ids

    def _row_dict(self, row: int) -> Dict[str, Any]:
        # يبني dict من القيم الظاهرة
        keys = ["id", "type", "level", "title", "message", "created_at", "due_date", "customer_name", "phone"]
        vals = [self.model.item(row, c).text() for c in range(len(keys))]
        return dict(zip(keys, vals))

    def _colorize_row(self, row_items: List[QStandardItem], level: str | None, is_read: bool) -> None:
        lvl = (level or "info").lower()
        # ألوان خفيفة حتى ما تزعج
        if lvl == "warn":
            brush = QBrush(QColor("#fff8b3"))  # أصفر فاتح
        elif lvl == "error":
            brush = QBrush(QColor("#ffc9c9"))  # أحمر فاتح
        else:
            brush = None
        if brush:
            for it in row_items:
                it.setBackground(brush)
        # علّم UserRole ليستفيد منها الـDelegate
        for col in range(3, 6):  # نوسم النصوص الرئيسية فقط
            row_items[col].setData(bool(is_read), Qt.UserRole + 10)

    def _toggle_auto_refresh(self, enabled: bool) -> None:
        if enabled:
            self._auto_timer.start()
            self.btn_auto.setText("Auto: ON (60s)")
        else:
            self._auto_timer.stop()
            self.btn_auto.setText("Auto: OFF")

    def _status(self, msg: str) -> None:
        self.status.showMessage(msg, 5000)

    # =============================================================================
    # Data operations
    # =============================================================================
    def refresh(self) -> None:
        # تفريغ سريع
        rc = self.model.rowCount()
        if rc:
            self.model.removeRows(0, rc)

        try:
            rows = alerts_fetch(
                search=self.search.text().strip(),
                type_filter=self.type_combo.currentText(),
                status_filter=self.status_combo.currentText()
            )
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Failed to load alerts:\n{e}")
            return

        # تعبئة
        added = 0
        for a in rows:
            vals = [
                a.get("id", ""),
                a.get("type", ""),
                a.get("level", ""),
                a.get("title", ""),
                a.get("message", ""),
                a.get("created_at", ""),
                a.get("due_date", ""),
                a.get("customer_name", ""),
                a.get("phone", ""),
            ]
            items = [QStandardItem(str(v)) for v in vals]
            for it in items:
                it.setEditable(False)

            # تمييز مقروء/غير مقروء
            is_read = (str(a.get("status", "")).lower() == "read")
            self._colorize_row(items, a.get("level"), is_read)

            self.model.appendRow(items)
            added += 1

        # تحسين العرض
        self.table.resizeColumnsToContents()
        # حد أدنى لأعمدة Title/Message
        for col, w in [(3, 200), (4, 420)]:
            self.table.setColumnWidth(col, max(self.table.columnWidth(col), w))

        # تحديث الحالة
        self._last_refreshed = dt.datetime.now()
        stamp = self._last_refreshed.strftime("%H:%M:%S")
        self._status(f"Loaded {added} alerts — {stamp}")

    def mark_read(self) -> None:
        ids = self._selected_ids()
        if not ids:
            QMessageBox.information(self, "Info", "Select rows first")
            return
        try:
            alerts_mark(ids, "read")
        except Exception as e:
            QMessageBox.warning(self, "Error", str(e))
            return
        self.refresh()

    def snooze(self, days: int) -> None:
        ids = self._selected_ids()
        if not ids:
            QMessageBox.information(self, "Info", "Select rows first")
            return
        try:
            alerts_mark(ids, "snoozed", snooze_days=days)
        except Exception as e:
            QMessageBox.warning(self, "Error", str(e))
            return
        self.refresh()

    def dismiss_selected(self) -> None:
        ids = self._selected_ids()
        if not ids:
            QMessageBox.information(self, "Info", "Select rows first")
            return
        # تأكيد بسيط
        if QMessageBox.question(self, "Confirm", f"Delete {len(ids)} alert(s)?") != QMessageBox.Yes:
            return
        try:
            alerts_delete(ids=ids)
        except Exception as e:
            QMessageBox.warning(self, "Error", str(e))
            return
        self.refresh()

    def clear_old(self, days: int) -> None:
        try:
            alerts_delete(older_than_days=days)
        except Exception as e:
            QMessageBox.warning(self, "Error", str(e))
            return
        self.refresh()

    def open_whatsapp_selected(self) -> None:
        ids = self._selected_ids()
        if not ids:
            QMessageBox.information(self, "Info", "Select rows first")
            return
        try:
            settings = load_settings()
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Failed to load settings:\n{e}")
            return

        cc = settings.get("default_country_code", "+961")
        cnt = 0
        for row in range(self.model.rowCount()):
            try:
                if int(self.model.item(row, 0).text()) in ids:
                    phone = self.model.item(row, 8).text()
                    title = self.model.item(row, 3).text()
                    msg = self.model.item(row, 4).text()
                    text = msg or title
                    if open_wa(text, phone, cc):
                        cnt += 1
            except Exception:
                continue

        QMessageBox.information(self, "WhatsApp", f"Opened {cnt} chat(s).")

    def generate_now(self) -> None:
        # توليد تنبيهات جديدة
        try:
            daily_maintenance()
        except Exception as e:
            QMessageBox.warning(self, "Error", str(e))
            return

        self.refresh()

        # تذكير نظامي اختياري (لو توفّر الـNotifier)
        if get_notifier:
            try:
                n = get_notifier()
                n.notify(
                    title="Alerts updated",
                    message=f"Notification list refreshed at {dt.datetime.now().strftime('%H:%M:%S')}",
                    duration=4,
                    sound=True
                )
            except Exception:
                pass

    # =============================================================================
    # Table utilities
    # =============================================================================
    def _show_details(self, index: QModelIndex) -> None:
        row = index.row()
        data = self._row_dict(row)
        # رسالة تفصيلية
        info = (
            f"ID: {data.get('id')}\n"
            f"Type: {data.get('type')}\n"
            f"Level: {data.get('level')}\n"
            f"Title: {data.get('title')}\n"
            f"Message:\n{data.get('message')}\n\n"
            f"Created: {data.get('created_at')}\n"
            f"Due: {data.get('due_date')}\n"
            f"Customer: {data.get('customer_name')}\n"
            f"Phone: {data.get('phone')}"
        )
        QMessageBox.information(self, "Alert Details", info)

    def _copy_cell(self) -> None:
        idx = self.table.currentIndex()
        if not idx.isValid():
            return
        val = self.model.item(idx.row(), idx.column()).text()
        QApplication.clipboard().setText(val)
        self._status("Cell copied")

    def _copy_row(self) -> None:
        idx = self.table.currentIndex()
        if not idx.isValid():
            return
        values = [self.model.item(idx.row(), c).text() for c in range(self.model.columnCount())]
        QApplication.clipboard().setText("\t".join(values))
        self._status("Row copied")

    def export_csv(self) -> None:
        if self.model.rowCount() == 0:
            QMessageBox.information(self, "Export", "No data to export.")
            return

        path, _ = QFileDialog.getSaveFileName(self, "Export CSV", "alerts.csv", "CSV Files (*.csv)")
        if not path:
            return

        headers = [self.model.headerData(c, Qt.Horizontal) for c in range(self.model.columnCount())]
        try:
            with open(path, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(headers)
                for r in range(self.model.rowCount()):
                    row = [self.model.item(r, c).text() for c in range(self.model.columnCount())]
                    w.writerow(row)
            self._status(f"Exported to {path}")
        except Exception as e:
            QMessageBox.warning(self, "Export", f"Failed to export:\n{e}")
