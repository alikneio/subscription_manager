from __future__ import annotations
import os, csv, sqlite3
from datetime import date, timedelta
from typing import Iterable, Tuple, List

from PySide6.QtCore import Qt, QDate
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFrame, QLabel, QPushButton,
    QDateEdit, QTableWidget, QTableWidgetItem, QFileDialog, QMessageBox
)

# ========= Matplotlib (Canvas آمن بدون تعارض update) =========
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure

class _Canvas(FigureCanvasQTAgg):
    """Canvas أساس يحافظ على سلوك update الافتراضي لِـ Qt/Matplotlib."""
    def update(self):  # قد تُستدعى داخليًا بدون معاملات
        return FigureCanvasQTAgg.update(self)

class _LineChart(_Canvas):
    def __init__(self, title: str, ylabel: str):
        self.fig = Figure(figsize=(6, 1.8), dpi=100)
        self.ax = self.fig.add_subplot(111)
        super().__init__(self.fig)
        self._title = title
        self._ylabel = ylabel

    def set_data(self, xs: List[str], ys: List[float]):
        self.ax.clear()
        self.ax.plot(range(len(xs)), ys, marker="o", linewidth=1.8)
        self.ax.set_xticks(range(len(xs)))
        self.ax.set_xticklabels(xs, rotation=0, fontsize=8)
        self.ax.set_title(self._title, fontsize=10)
        self.ax.set_ylabel(self._ylabel, fontsize=8)
        self.ax.grid(True, alpha=0.25)
        self.fig.tight_layout()
        self.draw_idle()

# ========= أدوات واجهة بسيطة =========
def _card(title: str) -> QFrame:
    card = QFrame(); card.setObjectName("Card")
    v = QVBoxLayout(card); v.setContentsMargins(12, 12, 12, 12); v.setSpacing(6)
    h = QLabel(title); h.setProperty("heading", True)
    v.addWidget(h)
    return card

def _money(v) -> str:
    try:
        return f"{float(v):,.2f}"
    except Exception:
        return "0.00"

def _table(headers: Iterable[str]) -> QTableWidget:
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(list(headers))
    t.setSelectionBehavior(QTableWidget.SelectRows)
    t.setSelectionMode(QTableWidget.SingleSelection)
    t.setEditTriggers(QTableWidget.NoEditTriggers)
    t.verticalHeader().setDefaultSectionSize(32)
    t.horizontalHeader().setStretchLastSection(True)
    return t

# ========= صفحة التقارير =========
class ReportsPage(QWidget):
    """
    تعتمد على جدول pos_orders (الأعمدة المتوقعة: id, invoice_date, counter, customer_name, phone, total)
    """
    # يتم تعيين DB_FILE من utils.main_window سابقًا؛ نستخدم النسخة القديمة إن وُجدت:
    DB_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "subs.db")

    def __init__(self):
        super().__init__()
        self.setAttribute(Qt.WA_StyledBackground, True)
        root = QVBoxLayout(self); root.setSpacing(10)

        # === KPIs ===
        row_kpi = QHBoxLayout(); row_kpi.setSpacing(10); root.addLayout(row_kpi)

        self.k1 = _card("Sales Today")
        self.kpi_today  = QLabel("0.00"); self.k1.layout().addWidget(self.kpi_today, 0, Qt.AlignRight)
        self.k2 = _card("Sales This Month")
        self.kpi_month = QLabel("0.00");  self.k2.layout().addWidget(self.kpi_month, 0, Qt.AlignRight)
        self.k3 = _card("Invoices (This Month)")
        self.kpi_inv = QLabel("0");       self.k3.layout().addWidget(self.kpi_inv, 0, Qt.AlignRight)

        for w in (self.k1, self.k2, self.k3):
            row_kpi.addWidget(w, 1)

        # === Range controls ===
        range_card = _card("Date range:")
        rv = range_card.layout()
        ctr = QHBoxLayout(); ctr.setSpacing(8)
        self.d1 = QDateEdit(); self.d2 = QDateEdit()
        for d in (self.d1, self.d2):
            d.setDisplayFormat("yyyy-MM-dd")
            d.setCalendarPopup(True)
        self.btn_apply = QPushButton("Apply"); self.btn_apply.setObjectName("Primary")
        self.btn_today = QPushButton("Today")
        self.btn_7     = QPushButton("Last 7d")
        self.btn_30    = QPushButton("Last 30d")
        self.btn_month = QPushButton("This Month")
        self.btn_csv   = QPushButton("Export CSV")
        ctr.addWidget(self.d1); ctr.addWidget(QLabel("—")); ctr.addWidget(self.d2)
        for b in (self.btn_apply, self.btn_today, self.btn_7, self.btn_30, self.btn_month, self.btn_csv):
            ctr.addWidget(b)
        rv.addLayout(ctr)
        root.addWidget(range_card)

        # === Trend line ===
        trend_card = _card("Daily Sales (trend)")
        self._trend = _LineChart("Daily Sales", "Total")
        trend_card.layout().addWidget(self._trend)
        root.addWidget(trend_card, 2)

        # === Top customers ===
        topc = _card("Top Customers")
        self.tbl_top = _table(["Customer", "Phone", "Invoices", "Total Spent"])
        topc.layout().addWidget(self.tbl_top)
        root.addWidget(topc, 2)

        # === Orders in range ===
        orders = _card("Orders in Range (double-click for details)")
        self.tbl_orders = _table(["ID", "Date", "Counter", "Customer", "Phone", "Total"])
        orders.layout().addWidget(self.tbl_orders)
        root.addWidget(orders, 3)

        # DB info (diagnostic)
        self._dbinfo = QLabel(""); self._dbinfo.setStyleSheet("color: rgba(32,48,70,0.55); font-size: 12px;")
        root.addWidget(self._dbinfo)

        # signals
        self.btn_apply.clicked.connect(self.refresh)
        self.btn_today.clicked.connect(lambda: self._quick("today"))
        self.btn_7.clicked.connect(lambda: self._quick("7"))
        self.btn_30.clicked.connect(lambda: self._quick("30"))
        self.btn_month.clicked.connect(lambda: self._quick("month"))
        self.btn_csv.clicked.connect(self.export_csv)
        self.tbl_orders.doubleClicked.connect(self._open_order_dialog)

        # defaults
        self._quick("month")  # يضبط التاريخين ويدعو refresh

    # ---------- DB utils ----------
    def _cn(self) -> sqlite3.Connection:
        cn = sqlite3.connect(self.DB_FILE)
        cn.row_factory = sqlite3.Row
        return cn

    def _qscalar(self, sql: str, params: Tuple = ()) -> float:
        with self._cn() as c:
            r = c.execute(sql, params).fetchone()
            return 0 if r is None or r[0] is None else r[0]

    def _rows(self, sql: str, params: Tuple = ()) -> list[sqlite3.Row]:
        with self._cn() as c:
            return c.execute(sql, params).fetchall()

    # ---------- UI logic ----------
    def _quick(self, mode: str):
        today = date.today()
        if mode == "today":
            d1, d2 = today, today
        elif mode == "7":
            d1, d2 = today - timedelta(days=6), today
        elif mode == "30":
            d1, d2 = today - timedelta(days=29), today
        else:  # month
            d1 = today.replace(day=1)
            d2 = today
        self.d1.setDate(QDate.fromString(d1.strftime("%Y-%m-%d"), "yyyy-MM-dd"))
        self.d2.setDate(QDate.fromString(d2.strftime("%Y-%m-%d"), "yyyy-MM-dd"))
        self.refresh()

    def _range(self) -> Tuple[str, str]:
        return self.d1.date().toString("yyyy-MM-dd"), self.d2.date().toString("yyyy-MM-dd")

    def refresh(self):
        # KPIs
        try:
            today_py = date.today()
            today_str = today_py.strftime("%Y-%m-%d")
            month_start = today_py.replace(day=1).strftime("%Y-%m-%d")
            month_end   = today_str
            v_today = self._qscalar("SELECT COALESCE(SUM(total),0) FROM pos_orders WHERE invoice_date = ?", (today_str,))
            v_month = self._qscalar("SELECT COALESCE(SUM(total),0) FROM pos_orders WHERE invoice_date BETWEEN ? AND ?", (month_start, month_end))
            inv_cnt = self._qscalar("SELECT COUNT(*) FROM pos_orders WHERE invoice_date BETWEEN ? AND ?", (month_start, month_end))
            self.kpi_today.setText(_money(v_today))
            self.kpi_month.setText(_money(v_month))
            self.kpi_inv.setText(str(int(inv_cnt)))
        except Exception:
            self.kpi_today.setText("0.00"); self.kpi_month.setText("0.00"); self.kpi_inv.setText("0")

        # selected range
        d1, d2 = self._range()

        # Trend data (يومياً ضمن المدى)
        try:
            rows = self._rows("""
                SELECT invoice_date AS day, ROUND(COALESCE(SUM(total),0),2) AS total
                FROM pos_orders
                WHERE invoice_date BETWEEN ? AND ?
                GROUP BY invoice_date
                ORDER BY invoice_date
            """, (d1, d2))
            xs = [r["day"] for r in rows]
            ys = [float(r["total"]) for r in rows]
            if not xs:  # لا بيانات
                xs, ys = [], []
            self._trend.set_data(xs, ys)
        except Exception:
            self._trend.set_data([], [])

        # Top customers
        self.tbl_top.setRowCount(0)
        for r in self._rows("""
            SELECT COALESCE(customer_name,'(Unknown)') AS c, COALESCE(phone,'') AS p,
                   COUNT(*) AS invoices, ROUND(COALESCE(SUM(total),0),2) AS spent
            FROM pos_orders
            WHERE invoice_date BETWEEN ? AND ?
            GROUP BY c, p
            ORDER BY spent DESC
            LIMIT 50
        """, (d1, d2)):
            row = self.tbl_top.rowCount(); self.tbl_top.insertRow(row)
            self.tbl_top.setItem(row, 0, QTableWidgetItem(r["c"]))
            self.tbl_top.setItem(row, 1, QTableWidgetItem(r["p"]))
            self.tbl_top.setItem(row, 2, QTableWidgetItem(str(r["invoices"])))
            self.tbl_top.setItem(row, 3, QTableWidgetItem(_money(r["spent"])))

        # Orders list
        self.tbl_orders.setRowCount(0)
        for r in self._rows("""
            SELECT id, invoice_date, counter, COALESCE(customer_name,'') AS customer_name,
                   COALESCE(phone,'') AS phone, ROUND(total,2) AS total
            FROM pos_orders
            WHERE invoice_date BETWEEN ? AND ?
            ORDER BY invoice_date, id
        """, (d1, d2)):
            row = self.tbl_orders.rowCount(); self.tbl_orders.insertRow(row)
            self.tbl_orders.setItem(row, 0, QTableWidgetItem(str(r["id"])))
            self.tbl_orders.setItem(row, 1, QTableWidgetItem(r["invoice_date"]))
            self.tbl_orders.setItem(row, 2, QTableWidgetItem(r["counter"] or ""))
            self.tbl_orders.setItem(row, 3, QTableWidgetItem(r["customer_name"]))
            self.tbl_orders.setItem(row, 4, QTableWidgetItem(r["phone"]))
            self.tbl_orders.setItem(row, 5, QTableWidgetItem(_money(r["total"])))

        # DB info
        try:
            with self._cn() as c:
                cnt = c.execute("SELECT COUNT(*) FROM pos_orders").fetchone()[0]
            self._dbinfo.setText(f"DB: {self.DB_FILE}  |  pos_orders: {cnt}")
        except Exception:
            self._dbinfo.setText(f"DB: {self.DB_FILE}  |  pos_orders: N/A")

    # ---------- Export ----------
    def export_csv(self):
        d1, d2 = self._range()
        path, _ = QFileDialog.getSaveFileName(self, "Export CSV (orders in range)", "", "CSV (*.csv)")
        if not path:
            return
        rows = self._rows("""
            SELECT id, invoice_date, counter, COALESCE(customer_name,'') AS customer, COALESCE(phone,'') AS phone, total
            FROM pos_orders
            WHERE invoice_date BETWEEN ? AND ?
            ORDER BY invoice_date, id
        """, (d1, d2))
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["ID", "Date", "Counter", "Customer", "Phone", "Total"])
            for r in rows:
                w.writerow([r["id"], r["invoice_date"], r["counter"] or "", r["customer"], r["phone"], f"{float(r['total']):.2f}"])
        QMessageBox.information(self, "Export", f"Saved: {path}")

    # ---------- Order details ----------
    def _open_order_dialog(self):
        idxs = self.tbl_orders.selectionModel().selectedRows()
        if not idxs:
            return
        row = idxs[0].row()
        order_id = int(self.tbl_orders.item(row, 0).text())
        # لو عندك حوار التفاصيل القديم، استعمله. إن لم يوجد، تجاهل بأمان.
        try:
            from ui.pos_reports_view_dialog import show_order_dialog
            show_order_dialog(self, self.DB_FILE, order_id)
        except Exception:
            # لا شيء
            pass
