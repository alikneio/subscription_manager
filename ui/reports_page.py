# ui/pos_reports_page.py
from __future__ import annotations
import os
from datetime import date, timedelta
from typing import Tuple

from PySide6.QtCore import Qt, QDate
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFrame, QLabel, QPushButton, QDateEdit,
    QTableWidget, QTableWidgetItem, QFileDialog, QMessageBox, QTabWidget
)

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure

from utils import DB_FILE as DEFAULT_DB_FILE

# ============= Helpers (UI) =============
def _card(title: str) -> QFrame:
    card = QFrame(); card.setObjectName("Card")
    v = QVBoxLayout(card); v.setContentsMargins(14, 14, 14, 14); v.setSpacing(8)
    h = QLabel(title); h.setProperty("heading", True)
    v.addWidget(h)
    return card

def _table(headers) -> QTableWidget:
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(list(headers))
    t.setSelectionBehavior(QTableWidget.SelectRows)
    t.setSelectionMode(QTableWidget.SingleSelection)
    t.setEditTriggers(QTableWidget.NoEditTriggers)
    t.verticalHeader().setDefaultSectionSize(32)
    t.horizontalHeader().setStretchLastSection(True)
    return t

def _money(v) -> str:
    try: return f"{float(v):,.2f}"
    except Exception: return "0.00"

# ============= Matplotlib mini widgets =============
class _Trend(FigureCanvasQTAgg):
    def __init__(self):
        self.fig = Figure(figsize=(6, 1.8), dpi=100)   # <-- مهم: عندها fig
        self.ax = self.fig.add_subplot(111)
        super().__init__(self.fig)

    def update(self, xs, ys):
        self.ax.clear()
        self.ax.plot(xs, ys, marker="o", linewidth=1.8)
        self.ax.grid(True, alpha=0.25)
        self.ax.set_xticks(range(len(xs)))
        self.ax.set_xticklabels(xs, rotation=0, fontsize=8)
        self.ax.set_ylabel("Total", fontsize=8)
        self.fig.tight_layout()
        self.draw_idle()

# ============= Models =============
# استوردنا الـModels الجديدة
from models.base import DBModel
from models.orders import Orders
from models.sales import Sales

# ============= Reports Page =============
class ReportsPage(QWidget):
    DB_FILE = DEFAULT_DB_FILE

    def __init__(self):
        super().__init__()
        self.setAttribute(Qt.WA_StyledBackground, True)

        # Models
        self.orders = Orders(self.DB_FILE)
        self.sales  = Sales(self.DB_FILE)

        root = QVBoxLayout(self); root.setSpacing(10)

        # ===== KPIs =====
        kpi_row = QHBoxLayout(); kpi_row.setSpacing(10); root.addLayout(kpi_row)

        self.kpi1 = _card("Sales Today");   self.kpi1_val = QLabel("0.00"); self.kpi1.layout().addWidget(self.kpi1_val, 0, Qt.AlignRight)
        self.kpi2 = _card("Sales This Month"); self.kpi2_val = QLabel("0.00"); self.kpi2.layout().addWidget(self.kpi2_val, 0, Qt.AlignRight)
        self.kpi3 = _card("Invoices (This Month)"); self.kpi3_val = QLabel("0"); self.kpi3.layout().addWidget(self.kpi3_val, 0, Qt.AlignRight)

        for w in (self.kpi1, self.kpi2, self.kpi3):
            w.layout().itemAt(0).widget().setStyleSheet("font-weight:700;")
            val = w.layout().itemAt(1).widget()
            val.setStyleSheet("font: 800 22px 'Segoe UI'; color:#111;")
            kpi_row.addWidget(w, 1)

        # ===== Filters (date range + quick) =====
        rng_card = _card("Date range:")
        rng = QHBoxLayout(); rng.setSpacing(8)
        self.d1 = QDateEdit(); self.d2 = QDateEdit()
        for d in (self.d1, self.d2):
            d.setDisplayFormat("yyyy-MM-dd")
            d.setCalendarPopup(True)
            d.setMinimumWidth(140)
        self.btn_apply = QPushButton("Apply"); self.btn_apply.setObjectName("Primary")
        self.btn_today = QPushButton("Today")
        self.btn_7     = QPushButton("Last 7d")
        self.btn_30    = QPushButton("Last 30d")
        self.btn_month = QPushButton("This Month")
        self.btn_csv   = QPushButton("Export CSV")

        for w in (self.d1, QLabel("—"), self.d2, self.btn_apply, self.btn_today, self.btn_7, self.btn_30, self.btn_month, self.btn_csv):
            rng.addWidget(w)
        rng.addStretch(1)
        rng_card.layout().addLayout(rng)
        root.addWidget(rng_card)

        # ===== Tabs =====
        tabs = QTabWidget()
        root.addWidget(tabs, 1)

        # --- Overview tab: trend + top customers
        tab_over = QWidget(); v_over = QVBoxLayout(tab_over); v_over.setSpacing(10)

        trend_card = _card("Daily Sales (trend)")
        self._trend = _Trend()
        trend_card.layout().addWidget(self._trend)
        v_over.addWidget(trend_card, 2)

        top_card = _card("Top Customers")
        self.tbl_top = _table(["Customer", "Phone", "Invoices", "Total Spent"])
        top_card.layout().addWidget(self.tbl_top)
        v_over.addWidget(top_card, 3)

        tabs.addTab(tab_over, "Overview")

        # --- Orders tab
        tab_orders = QWidget(); v_ord = QVBoxLayout(tab_orders); v_ord.setSpacing(10)
        orders_card = _card("Orders in Range")
        self.tbl_orders = _table(["ID", "Date", "Counter", "Customer", "Phone", "Total", "Profit"])
        orders_card.layout().addWidget(self.tbl_orders)
        v_ord.addWidget(orders_card, 1)
        tabs.addTab(tab_orders, "Orders")

        # --- Diagnostics
        self._dbinfo = QLabel(""); self._dbinfo.setStyleSheet("color:#666; font-size:12px;")
        root.addWidget(self._dbinfo)

        # Signals
        self.btn_apply.clicked.connect(self.refresh)
        self.btn_today.clicked.connect(lambda: self._quick("today"))
        self.btn_7.clicked.connect(lambda: self._quick("7"))
        self.btn_30.clicked.connect(lambda: self._quick("30"))
        self.btn_month.clicked.connect(lambda: self._quick("month"))
        self.btn_csv.clicked.connect(self._export_csv)

        # defaults
        self._quick("month")  # sets dates & calls refresh

    # ===== Date helpers =====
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

    # ===== Core refresh =====
    def refresh(self):
        try:
            today_py = date.today()
            today_str = today_py.strftime("%Y-%m-%d")
            month_start = today_py.replace(day=1).strftime("%Y-%m-%d")
            month_end   = today_str

            # KPIs via models
            v_today  = self.orders.total_sales_on(today_str)
            v_month  = self.orders.total_sales_in(month_start, month_end)
            inv_cnt  = self.orders.count_invoices_month(month_start, month_end)

            self.kpi1_val.setText(_money(v_today))
            self.kpi2_val.setText(_money(v_month))
            self.kpi3_val.setText(str(inv_cnt))
        except Exception:
            self.kpi1_val.setText("0.00"); self.kpi2_val.setText("0.00"); self.kpi3_val.setText("0")

        # selected range
        d1, d2 = self._range()

        # Trend (daily)
        try:
            rows = self.orders.daily_totals(d1, d2)
            xs = [r["day"][-2:] for r in rows]  # عرض اليوم فقط (DD)
            ys = [float(r["total"]) for r in rows]
            if not xs:
                xs, ys = ["—"], [0]
            self._trend.update(xs, ys)
        except Exception:
            self._trend.update(["—"], [0])

        # Top customers
        try:
            self.tbl_top.setRowCount(0)
            for r in self.orders.top_customers(d1, d2, limit=50):
                row = self.tbl_top.rowCount(); self.tbl_top.insertRow(row)
                self.tbl_top.setItem(row, 0, QTableWidgetItem(r["customer"]))
                self.tbl_top.setItem(row, 1, QTableWidgetItem(r["phone"]))
                self.tbl_top.setItem(row, 2, QTableWidgetItem(str(r["invoices"])))
                self.tbl_top.setItem(row, 3, QTableWidgetItem(_money(r["spent"])))
        except Exception:
            pass

        # Orders list
        try:
            self.tbl_orders.setRowCount(0)
            for r in self.orders.in_range(d1, d2):
                row = self.tbl_orders.rowCount(); self.tbl_orders.insertRow(row)
                self.tbl_orders.setItem(row, 0, QTableWidgetItem(str(r["id"])))
                self.tbl_orders.setItem(row, 1, QTableWidgetItem(r["invoice_date"]))
                self.tbl_orders.setItem(row, 2, QTableWidgetItem(r["counter"]))
                self.tbl_orders.setItem(row, 3, QTableWidgetItem(r["customer_name"]))
                self.tbl_orders.setItem(row, 4, QTableWidgetItem(r["phone"]))
                self.tbl_orders.setItem(row, 5, QTableWidgetItem(_money(r["total"])))
                self.tbl_orders.setItem(row, 6, QTableWidgetItem(_money(r["profit"] if "profit" in r.keys() else 0)))
        except Exception:
            pass

        # DB info
        try:
            with DBModel(self.DB_FILE).connect() as c:
                cnt = c.execute("SELECT COUNT(*) FROM pos_orders").fetchone()[0]
            self._dbinfo.setText(f"DB: {self.DB_FILE}  |  pos_orders: {cnt}")
        except Exception:
            self._dbinfo.setText(f"DB: {self.DB_FILE}  |  pos_orders: N/A")

    # ===== Export CSV =====
    def _export_csv(self):
        d1, d2 = self._range()
        path, _ = QFileDialog.getSaveFileName(self, "Export CSV (orders in range)", "", "CSV (*.csv)")
        if not path:
            return
        try:
            rows = self.orders.in_range(d1, d2)
            import csv
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f)
                w.writerow(["ID","Date","Counter","Customer","Phone","Total","Profit"])
                for r in rows:
                    w.writerow([
                        r["id"], r["invoice_date"], r["counter"], r["customer_name"], r["phone"],
                        f"{float(r['total']):.2f}", f"{float(r['profit'] if 'profit' in r.keys() else 0):.2f}"
                    ])
            QMessageBox.information(self, "Export", f"Saved: {path}")
        except Exception as e:
            QMessageBox.warning(self, "Export", str(e))
