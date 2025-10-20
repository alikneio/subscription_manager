# ui/main_window.py
from __future__ import annotations

import os
from typing import Optional
from PySide6.QtCore import Qt, QEasingCurve, QRect, QPropertyAnimation, QSize, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QWidget, QMainWindow, QFrame, QLabel, QVBoxLayout, QHBoxLayout,
    QStackedWidget, QToolButton, QStatusBar, QLineEdit, QPushButton,
    QSizePolicy
)

# ================== QSS (Pastel) ==================
def aurora_modern_qss() -> str:
    return """
* { font-family: 'Segoe UI','Inter','Cairo',sans-serif; font-size: 12.6px; }
QMainWindow, QWidget {
  background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #EEF4FA, stop:1 #F7FAFF);
  color: #24354A;
}
QLabel[heading="true"] { font-weight: 800; font-size: 17px; color: #182739; }
QLabel[muted="true"], QLabel[muted="1"] { color: #6C7B90; }

#TopBar {
  background: #FBFDFF; border: 1px solid #DDE5F1; border-radius: 14px;
}
QLineEdit {
  background: #FFFFFF; color: #1F2C3D; border: 1px solid #D6E1F0;
  border-radius: 10px; padding: 8px 12px;
}
QLineEdit:focus { border: 1px solid #7BA8FF; }

QPushButton {
  background: #FFFFFF; color: #1F2C3D; border: 1px solid #D6E1F0;
  border-radius: 10px; padding: 8px 12px;
}
QPushButton:hover { background: #F3F7FF; }
QPushButton#Primary { background: #6B86FF; color: #fff; border: none; }
QPushButton#Primary:hover { background: #5C78F4; }
QPushButton#Dark { background: #314862; color: #fff; border: none; }
QPushButton#Dark:hover { background: #2A3F57; }

#SideRail {
  background: #FBFDFF; border: 1px solid #DDE5F1; border-radius: 14px;
}
QToolButton#NavBtn {
  background: #FFFFFF; border: 1px solid #E3EAF4; border-radius: 10px; padding: 9px 10px;
}
QToolButton#NavBtn:hover { background: #F4F8FF; }
QToolButton#NavBtn:checked { background: #EAF0FF; border: 1px solid #6B86FF; color: #1C2A3B; }

#Card, #Kpi, #Portlet {
  background: #FCFEFF; border: 1px solid #DDE5F1; border-radius: 14px;
}
#Kpi { padding: 6px; }
"""

# ============ Safe-import helper ============
def _safe_import(module_name: str, class_name: str, title: str = "Placeholder"):
    try:
        mod = __import__(module_name, fromlist=[class_name])
        return getattr(mod, class_name)
    except Exception as e:
        # مهم: اطبع الخطأ في الكونسول لتعرف ليش عم يفشل الاستيراد
        print(f"[Aurora] Failed to import {module_name}.{class_name}: {e}")
        class _Placeholder(QWidget):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                box = QFrame(self); box.setObjectName("Card")
                v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0)
                bv = QVBoxLayout(box); bv.setContentsMargins(14, 12, 14, 12)
                h = QLabel(title); h.setProperty("heading", True)
                p = QLabel("Temporary placeholder. Add the real page class.")
                p.setProperty("muted", True)
                bv.addWidget(h); bv.addWidget(p); bv.addStretch(1)
                v.addWidget(box, 1)
        return _Placeholder


# ========= Pages available in your tree =========
SettingsPage       = _safe_import("ui.settings_page",        "SettingsPage",   "Settings")
POSPage            = _safe_import("ui.pos_page",             "POSPage",        "POS")
ProductsPage       = _safe_import("ui.products_page",        "ProductsPage",   "Products")
POSReportsPage     = _safe_import("ui.pos_reports_page",     "ReportsPage",    "POS Reports")
SalesPage          = _safe_import("ui.pos_sales_page",       "SalesPage",      "POS Sales")
POSDailyPage       = _safe_import("ui.pos_daily_page",       "POSDailyPage",   "POS Daily")
GeneralReportsPage = _safe_import("ui.reports_page",         "ReportsPage",    "Reports")
DashboardPageCls   = _safe_import("ui.dashboard_page",       "DashboardPage",  "Dashboard")

# (اختياري) صفحات غير موجودة حالياً ستظهر كـ Placeholder
UsersPage          = _safe_import("ui.users_page",           "UsersPage",      "Users")
SubscriptionsPage  = _safe_import("ui.subscriptions_page",   "SubscriptionsPage","Subscriptions")

# ------------- Helpers -------------
def _icon(path: str) -> Optional[QIcon]:
    return QIcon(path) if path and os.path.exists(path) else QIcon()

class RailButton(QToolButton):
    def __init__(self, text: str, icon: QIcon = QIcon(), checkable: bool = True):
        super().__init__()
        self.setText(text)
        self.setIcon(icon)
        self.setCheckable(checkable)
        self.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.setIconSize(QSize(24, 24))
        self.setMinimumHeight(46)
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setObjectName("NavBtn")

# ------------- Main Window -------------
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("NEO Pro+ — Aurora Edition")
        self.resize(1280, 820)

        # Assets
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self._asset_dir = os.path.join(base_dir, "assets")
        self._icons_dir = os.path.join(self._asset_dir, "icons")
        app_icon_path = os.path.join(self._icons_dir, "app.ico")
        if os.path.exists(app_icon_path):
            self.setWindowIcon(QIcon(app_icon_path))

        # Root
        root = QWidget(); self.setCentralWidget(root)
        main = QVBoxLayout(root); main.setContentsMargins(14, 14, 14, 14); main.setSpacing(10)

        # ===== Top Bar =====
        top = QFrame(); top.setObjectName("TopBar")
        th = QHBoxLayout(top); th.setContentsMargins(10, 8, 10, 8); th.setSpacing(10)

        title = QLabel("Subscription Manager — Aurora"); title.setProperty("heading", True)
        th.addWidget(title); th.addStretch(1)

        self.search = QLineEdit(); self.search.setPlaceholderText("Quick search…"); self.search.setFixedWidth(320)
        th.addWidget(self.search)

        self.btn_export_top = QPushButton("Export"); self.btn_export_top.setObjectName("Dark")
        self.btn_add_top    = QPushButton("Add");    self.btn_add_top.setObjectName("Primary")
        th.addWidget(self.btn_export_top); th.addWidget(self.btn_add_top)

        main.addWidget(top)

        # ===== Content =====
        content = QHBoxLayout(); content.setSpacing(10); main.addLayout(content, 1)

        # --- Side rail ---
        self.rail = QFrame(); self.rail.setObjectName("SideRail"); self.rail.setFixedWidth(220)
        rv = QVBoxLayout(self.rail); rv.setContentsMargins(10, 10, 10, 10); rv.setSpacing(6)

        def iconp(name): return os.path.join(self._icons_dir, name)

        self.btn_dashboard = RailButton("Dashboard", _icon(iconp("dashboard.svg")))
        self.btn_users     = RailButton("Users",     _icon(iconp("users.svg")))
        self.btn_subs      = RailButton("Subs",      _icon(iconp("stack.svg")))
        self.btn_pos       = RailButton("POS",       _icon(iconp("cart.svg")))
        self.btn_products  = RailButton("Products",  _icon(iconp("box.svg")))
        self.btn_reports   = RailButton("Reports",   _icon(iconp("chart.svg")))
        self.btn_settings  = RailButton("Settings",  _icon(iconp("settings.svg")))

        for b in (self.btn_dashboard, self.btn_users, self.btn_subs, self.btn_pos,
                  self.btn_products, self.btn_reports, self.btn_settings):
            rv.addWidget(b)
        rv.addStretch(1)

        self.btn_toggle = QToolButton()
        self.btn_toggle.setText("Collapse")
        self.btn_toggle.setCursor(Qt.PointingHandCursor)
        self.btn_toggle.clicked.connect(self._toggle_rail)
        rv.addWidget(self.btn_toggle)

        # side indicator
        self.indicator = QFrame(self.rail)
        self.indicator.setStyleSheet("background: #6B86FF; border-radius: 3px;")
        self.indicator.setGeometry(QRect(8, 20, 6, 32))
        self._indicator_anim = QPropertyAnimation(self.indicator, b"geometry", self)
        self._indicator_anim.setDuration(220); self._indicator_anim.setEasingCurve(QEasingCurve.OutCubic)

        content.addWidget(self.rail)

        # --- Pages stack ---
        self.pages = QStackedWidget()
        content.addWidget(self.pages, 1)

        # ===== Build pages =====
        # لو عندك DashboardPage في ui/dashboard_page.py نستخدمه؛ غير هيك نرسم واحدة داخلية
        try:
            self.page_dashboard = DashboardPageCls()
        except Exception:
            self.page_dashboard = self._make_dashboard()

        self.page_users     = UsersPage()          # Placeholder حالياً
        self.page_subs      = SubscriptionsPage()  # Placeholder حالياً
        self.page_pos       = POSPage()
        self.page_products  = ProductsPage()
        # يمكن تستخدم POSReportsPage أو ReportsPage العام
        try:
            self.page_reports = POSReportsPage()
        except Exception:
            self.page_reports = GeneralReportsPage()
        self.page_settings  = SettingsPage()

        # فعّل الخلفيات
        for w in (self.page_dashboard, self.page_users, self.page_subs,
                  self.page_pos, self.page_products, self.page_reports, self.page_settings):
            w.setAttribute(Qt.WA_StyledBackground, True)
            w.setAutoFillBackground(True)

        # Add to stack (keep order in nav)
        self.pages.addWidget(self.page_dashboard)  # 0
        self.pages.addWidget(self.page_users)      # 1
        self.pages.addWidget(self.page_subs)       # 2
        self.pages.addWidget(self.page_pos)        # 3
        self.pages.addWidget(self.page_products)   # 4
        self.pages.addWidget(self.page_reports)    # 5
        self.pages.addWidget(self.page_settings)   # 6

        # ===== Route product → POS (safe) =====
        if hasattr(self.page_products, "productPicked") and hasattr(self.page_pos, "receive_product_from_products"):
            try:
                self.page_products.productPicked.connect(self.page_pos.receive_product_from_products)
            except Exception:
                pass

        # Wire nav
        self._wire_rail()
        self.setStatusBar(QStatusBar())

        # Theme
        self.setStyleSheet(aurora_modern_qss())

        # Open first
        self._select(self.btn_dashboard, 0, animate=False)

        # Quick search
        self.search.returnPressed.connect(self._do_quick_search)

    # ===== Fallback Dashboard if file missing =====
    def _kpi_card(self, title: str, accent_hex: str):
        card = QFrame(); card.setObjectName("Kpi")
        cv = QVBoxLayout(card); cv.setContentsMargins(16, 14, 16, 14)
        lbl = QLabel(title); lbl.setProperty("muted", True)
        val = QLabel("—")
        val.setStyleSheet(
            f"font: 800 22px 'Segoe UI'; color: #142235;"
            f"background: {accent_hex}20; border: 1px solid {accent_hex}55;"
            f"border-radius: 10px; padding: 6px 10px;"
        )
        cv.addWidget(lbl); cv.addStretch(1); cv.addWidget(val, 0, Qt.AlignRight)
        return card, val

    def _make_dashboard(self) -> QWidget:
        from utils import kpi_counts
        w = QWidget(); v = QVBoxLayout(w); v.setSpacing(10)
        head = QFrame(); head.setObjectName("Card")
        hv = QVBoxLayout(head); hv.setContentsMargins(14, 12, 14, 12)
        t = QLabel("Dashboard"); t.setProperty("heading", True)
        sub = QLabel("Live overview of your subscriptions."); sub.setProperty("muted", True)
        hv.addWidget(t); hv.addWidget(sub); v.addWidget(head)
        row = QHBoxLayout(); row.setSpacing(10); v.addLayout(row)
        self.cards = {}; self._big_labels = {}
        c_active,  b_active  = self._kpi_card("Active",  "#2EC6A6")
        c_soon,    b_soon    = self._kpi_card("Soon",    "#F0A74B")
        c_expired, b_expired = self._kpi_card("Expired", "#EB5757")
        c_total,   b_total   = self._kpi_card("Total $", "#6B86FF")
        self.cards.update({"Active": c_active, "Soon": c_soon, "Expired": c_expired, "Total $": c_total})
        self._big_labels.update({"Active": b_active, "Soon": b_soon, "Expired": b_expired, "Total $": b_total})
        row.addWidget(c_active, 1); row.addWidget(c_soon, 1); row.addWidget(c_expired, 1); row.addWidget(c_total, 1)
        def refresh():
            counts, total, currency = kpi_counts()
            self._big_labels["Active"].setText(str(counts.get("Active", 0)))
            self._big_labels["Soon"].setText(str(counts.get("Soon", 0)))
            self._big_labels["Expired"].setText(str(counts.get("Expired", 0)))
            self._big_labels["Total $"].setText(f"{total:,.2f} {currency}")
        self._dash_refresh = refresh
        tm = QTimer(w); tm.timeout.connect(refresh); tm.start(3000)
        refresh()
        return w

    # ===== Nav logic =====
    def _wire_rail(self):
        self.btn_dashboard.clicked.connect(lambda: self._select(self.btn_dashboard, 0))
        self.btn_users.clicked.connect(    lambda: self._select(self.btn_users,     1))
        self.btn_subs.clicked.connect(     lambda: self._select(self.btn_subs,      2))
        self.btn_pos.clicked.connect(      lambda: self._select(self.btn_pos,       3))
        self.btn_products.clicked.connect( lambda: self._select(self.btn_products,  4))
        self.btn_reports.clicked.connect(  lambda: self._select(self.btn_reports,   5))
        self.btn_settings.clicked.connect( lambda: self._select(self.btn_settings,  6))

    def _select(self, btn: RailButton, index: int, animate: bool = True):
        for b in (self.btn_dashboard, self.btn_users, self.btn_subs,
                  self.btn_pos, self.btn_products, self.btn_reports, self.btn_settings):
            b.setChecked(b is btn)
        self._move_indicator(btn, animate)
        self._switch_page(index)

    def _move_indicator(self, btn: RailButton, animate: bool):
        pos = btn.mapTo(self.rail, btn.rect().center())
        y = max(12, pos.y() - 16)
        new_geom = QRect(8, y, 6, 32)
        if animate:
            self._indicator_anim.stop()
            self._indicator_anim.setStartValue(self.indicator.geometry())
            self._indicator_anim.setEndValue(new_geom)
            self._indicator_anim.start()
        else:
            self.indicator.setGeometry(new_geom)

    def _switch_page(self, index: int):
        current = self.pages.currentWidget()
        nextw   = self.pages.widget(index)
        if current is nextw:
            return
        if nextw is self.page_dashboard and hasattr(self, "_dash_refresh"):
            try: self._dash_refresh()
            except Exception: pass
        try: nextw.setGraphicsEffect(None)
        except Exception: pass
        self.pages.setCurrentIndex(index)
        nextw.update(); nextw.repaint()

    def _toggle_rail(self):
        expanded = self.rail.width() > 120
        target_w = 220 if not expanded else 72
        anim = QPropertyAnimation(self.rail, b"minimumWidth", self)
        anim.setDuration(220)
        anim.setStartValue(self.rail.width())
        anim.setEndValue(target_w)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.start()
        self._rail_anim = anim
        buttons = (self.btn_dashboard, self.btn_users, self.btn_subs,
                   self.btn_pos, self.btn_products, self.btn_reports, self.btn_settings)
        if expanded:
            for b in buttons: b.setToolButtonStyle(Qt.ToolButtonIconOnly)
            self.btn_toggle.setText("Expand")
        else:
            for b in buttons: b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            self.btn_toggle.setText("Collapse")

    def _do_quick_search(self):
        text = self.search.text().strip()
        if hasattr(self.page_subs, "set_search"):
            try:
                self.page_subs.set_search(text)
                self._select(self.btn_subs, 2)
            except Exception:
                pass
