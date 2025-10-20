# -*- coding: utf-8 -*-
# Subscription Manager NEO Pro+ (完整/كاملة)
# ميزات: Tabs, Dashboard, Save Filters, Dedup Import, WA manual + de-dup log,
# Calendar + iCal, Invoices (PDF), App Lock, Bulk Renew, Backup/Restore

import os, sys, json, csv, shutil, sqlite3, webbrowser, urllib.parse, hashlib, base64
from datetime import datetime, timedelta, date
from collections import defaultdict

from PySide6.QtCore import Qt, QSettings, QTimer, QObject, QEvent, QPoint
from PySide6.QtCore import QDate, QSize as QSizeCls
from PySide6.QtGui import QPalette, QColor, QStandardItemModel, QStandardItem, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QFrame, QLabel,
    QLineEdit, QComboBox, QSpinBox, QDateEdit, QPushButton, QTableView, QSplitter,
    QFileDialog, QMessageBox, QAbstractItemView, QDialog, QDialogButtonBox, QMenu,
    QScrollArea, QTabWidget, QListWidget, QListWidgetItem, QInputDialog, QCheckBox
)
from PySide6.QtCore import QSortFilterProxyModel
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
import requests

APP_DIR_NAME = "SubscriptionManager"
DATE_FMT = "%Y-%m-%d"
DEFAULT_DAYS = 30
ALERT_DAYS = 7
DEFAULT_IDLE_LOCK_MIN = 10

def app_data_dir():
    base = os.getenv("LOCALAPPDATA") or os.path.expanduser("~")
    d = os.path.join(base, APP_DIR_NAME)
    os.makedirs(d, exist_ok=True)
    os.makedirs(os.path.join(d, "backups"), exist_ok=True)
    os.makedirs(os.path.join(d, "invoices"), exist_ok=True)
    return d

DB_FILE = os.path.join(app_data_dir(), "subs.db")
PRESETS_FILE = os.path.join(app_data_dir(), "service_presets.json")
SETTINGS_JSON = os.path.join(app_data_dir(), "settings.json")
TEMPLATES_JSON = os.path.join(app_data_dir(), "templates.json")
WA_LOG_JSON = os.path.join(app_data_dir(), "wa_send_log.json")
SETTINGS_KEY = "SubscriptionManagerNEO"

PRESETS_DEFAULT = {
    "Netflix":    {"plan":"Standard","days":30,"price":6.99},
    "Shahid":     {"plan":"VIP","days":30,"price":5.99},
    "OSN":        {"plan":"Premium","days":30,"price":9.99},
    "Disney+":    {"plan":"Monthly","days":30,"price":8.99},
    "BeIN":       {"plan":"Monthly","days":30,"price":12.99},
    "Prime Video":{"plan":"Monthly","days":30,"price":5.99},
    "Apple TV+":  {"plan":"Monthly","days":30,"price":6.99},
}

TEMPLATES_DEFAULT = {
    "Renew_EN": "Hello {name}, from {app} — reminder: your {service} ({plan}) ends on {end} (period {start}->{end}). Renew now{price_part}.",
    "Renew_AR": "مرحباً {name}، من {app} — تذكير: اشتراك {service} ({plan}) ينتهي بتاريخ {end} (الفترة {start}->{end}). جدد الآن{price_part}.",
}

def _key_from_pass(pw: str) -> bytes:
    return hashlib.sha256((pw or "").encode("utf-8")).digest()
def obfuscate(text: str, pw: str) -> str:
    if not pw or not text: return text
    key = _key_from_pass(pw); b = text.encode("utf-8")
    x = bytes([v ^ key[i % 32] for i, v in enumerate(b)])
    return "obf:" + base64.urlsafe_b64encode(x).decode("ascii")
def deobfuscate(text: str, pw: str) -> str:
    if not pw or not text or not text.startswith("obf:"): return text
    key = _key_from_pass(pw); raw = base64.urlsafe_b64decode(text[4:].encode("ascii"))
    x = bytes([v ^ key[i % 32] for i, v in enumerate(raw)])
    try: return x.decode("utf-8")
    except: return text

def init_db():
    con = sqlite3.connect(DB_FILE); cur = con.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS subscriptions(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          customer_name TEXT NOT NULL,
          phone TEXT,
          service TEXT NOT NULL,
          plan TEXT,
          start_date TEXT NOT NULL,
          end_date TEXT NOT NULL,
          price REAL,
          notes TEXT,
          payment_status TEXT DEFAULT 'Unpaid',
          payment_date TEXT,
          payment_method TEXT,
          archived INTEGER DEFAULT 0,
          tags TEXT DEFAULT ''
        );
    """)
    for col in [("payment_status","TEXT","'Unpaid'"),
                ("payment_date","TEXT","NULL"),
                ("payment_method","TEXT","NULL"),
                ("archived","INTEGER","0"),
                ("tags","TEXT","''")]:
        try: cur.execute(f"ALTER TABLE subscriptions ADD COLUMN {col[0]} {col[1]} DEFAULT {col[2]}")
        except sqlite3.OperationalError: pass
    cur.execute("CREATE INDEX IF NOT EXISTS idx_end ON subscriptions(end_date)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_archived ON subscriptions(archived)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_paid ON subscriptions(payment_status)")
    con.commit(); con.close()

def load_json_or_default(path, default_obj):
    try:
        with open(path, "r", encoding="utf-8") as f: return json.load(f)
    except Exception:
        return json.loads(json.dumps(default_obj))
def save_json(path, obj):
    with open(path, "w", encoding="utf-8") as f: json.dump(obj, f, ensure_ascii=False, indent=2)

def load_presets():  return load_json_or_default(PRESETS_FILE, PRESETS_DEFAULT)
def save_presets(p): save_json(PRESETS_FILE, p)
def load_templates():  return load_json_or_default(TEMPLATES_JSON, TEMPLATES_DEFAULT)
def save_templates(t): save_json(TEMPLATES_JSON, t)
def load_wa_log():    return load_json_or_default(WA_LOG_JSON, {})
def save_wa_log(l):   save_json(WA_LOG_JSON, l)

def parse_date(s): return datetime.strptime(s, DATE_FMT).date()
def fmt_date(d):   return d.strftime(DATE_FMT)
def compute_status(days_left):
    if days_left < 0: return "Expired"
    if days_left <= ALERT_DAYS: return "Soon"
    return "Active"

def load_settings():
    return load_json_or_default(SETTINGS_JSON, {
        "wa_phone_id": "", "wa_token": "", "default_country_code": "+961",
        "use_template": False, "template_name": "Renew_EN", "template_lang": "en_US",
        "app_name": "Subscription Manager", "currency": "USD",
        "master_pass": "", "last_backup": "",
        "app_password_hash": "", "idle_lock_minutes": DEFAULT_IDLE_LOCK_MIN,
        "saved_search": "", "saved_service": "All", "saved_status": "All", "saved_paid": "Any",
        "saved_tags": "",
        "saved_show_archived": False, "saved_days": ALERT_DAYS
    })
def save_settings(s): save_json(SETTINGS_JSON, s)

def normalize_phone(raw, cc="+961"):
    t = (raw or "").strip(); digits = "".join(ch for ch in t if ch.isdigit())
    if not digits: return ""
    if t.startswith("+"): return "+" + digits
    if t.startswith("00"): return "+" + digits[2:]
    if digits.startswith("0"): return cc + digits[1:]
    return cc + digits

def wa_send_text(phone_id, token, to_e164, text):
    url = f"https://graph.facebook.com/v20.0/{phone_id}/messages"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    payload = {"messaging_product": "whatsapp","to": to_e164,"type": "text","text": {"body": text}}
    r = requests.post(url, headers=headers, json=payload, timeout=20)
    return r.ok, (r.text if not r.ok else "OK")

PRIMARY = QColor(63, 99, 241); ACCENT = QColor(30, 203, 142)
WARNING = QColor(242,153,74); DANGER = QColor(235,87,87)
BG0 = QColor(24,25,28); BG1 = QColor(30,32,36); BG2 = QColor(40,42,47); FG = QColor(234,236,240)

def apply_dark(app: QApplication):
    app.setStyle("Fusion")
    pal = QPalette()
    pal.setColor(QPalette.Window, BG0); pal.setColor(QPalette.WindowText, FG)
    pal.setColor(QPalette.Base, BG2); pal.setColor(QPalette.AlternateBase, BG1)
    pal.setColor(QPalette.Text, FG); pal.setColor(QPalette.Button, BG1)
    pal.setColor(QPalette.ButtonText, FG); pal.setColor(QPalette.Highlight, PRIMARY)
    pal.setColor(QPalette.HighlightedText, QColor(255,255,255))
    app.setPalette(pal)

def apply_light(app: QApplication):
    app.setStyle("Fusion")
    pal = QPalette()
    pal.setColor(QPalette.Window, QColor(245,245,245)); pal.setColor(QPalette.WindowText, QColor(20,20,20))
    pal.setColor(QPalette.Base, QColor(255,255,255)); pal.setColor(QPalette.AlternateBase, QColor(240,240,240))
    pal.setColor(QPalette.Text, QColor(20,20,20)); pal.setColor(QPalette.Button, QColor(240,240,240))
    pal.setColor(QPalette.ButtonText, QColor(20,20,20)); pal.setColor(QPalette.Highlight, PRIMARY)
    pal.setColor(QPalette.HighlightedText, QColor(255,255,255))
    app.setPalette(pal)

QSS = f"""
* {{ border-radius: 10px; color: rgb({FG.red()},{FG.green()},{FG.blue()}); font: 12px 'Segoe UI'; }}
QMainWindow, QWidget {{ background: rgb({BG0.red()},{BG0.green()},{BG0.blue()}); }}
QFrame#Card {{ background: rgb({BG1.red()},{BG1.green()},{BG1.blue()}); border: 1px solid rgba(255,255,255,0.04); }}
QLineEdit, QComboBox, QDateEdit, QSpinBox {{
  background: rgb({BG2.red()},{BG2.green()},{BG2.blue()});
  border: 1px solid rgba(255,255,255,0.06); padding: 6px 8px;
}}
QPushButton {{ background: rgb({BG2.red()},{BG2.green()},{BG2.blue()}); border: 1px solid rgba(255,255,255,0.07); padding: 7px 12px; }}
QPushButton#Primary {{ background: rgb({PRIMARY.red()},{PRIMARY.green()},{PRIMARY.blue()}); }}
QPushButton#Success {{ background: rgb({ACCENT.red()},{ACCENT.green()},{ACCENT.blue()}); }}
QPushButton#Warning {{ background: rgb({WARNING.red()},{WARNING.green()},{WARNING.blue()}); }}
QPushButton#Danger  {{ background: rgb({DANGER.red()},{DANGER.green()},{DANGER.blue()}); }}
QTableView {{
  background: rgb({BG1.red()},{BG1.green()},{BG1.blue()});
  gridline-color: rgba(255,255,255,0.08);
  selection-background-color: rgba({PRIMARY.red()},{PRIMARY.green()},{PRIMARY.blue()},160);
  selection-color: white;
}}
QHeaderView::section {{ background: rgb({BG2.red()},{BG2.green()},{BG2.blue()}); border: 0; padding: 6px; }}
"""

class Chart(FigureCanvasQTAgg):
    def __init__(self):
        fig = Figure(figsize=(4,2.2), dpi=100)
        self.ax = fig.add_subplot(111)
        super().__init__(fig)
    def draw_counts(self, counts):
        self.ax.clear()
        labs = ["Active","Soon","Expired"]
        vals = [counts.get(k,0) for k in labs]
        bars = self.ax.bar(labs, vals)
        bars[0].set_color("#1ecb8e"); bars[1].set_color("#f2994a"); bars[2].set_color("#eb5757")
        self.ax.set_title("Subscriptions by status", color="white"); self.ax.set_ylabel("Count", color="white")
        self.ax.tick_params(colors="white")
        for sp in ["bottom","left","right","top"]: self.ax.spines[sp].set_color("white")
        self.draw_idle()

class IntDialog(QDialog):
    def __init__(self, parent, title, lab, value, minv, maxv):
        super().__init__(parent); self.setWindowTitle(title)
        lay = QVBoxLayout(self); lay.addWidget(QLabel(lab))
        self.sp = QSpinBox(); self.sp.setRange(minv, maxv); self.sp.setValue(value); lay.addWidget(self.sp)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); lay.addWidget(bb)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
def get_int(parent, title, label, value, minv, maxv):
    d = IntDialog(parent, title, label, value, minv, maxv)
    ok = d.exec() == QDialog.Accepted
    return d.sp.value(), ok

class QInputBox(QDialog):
    def __init__(self, parent, title, label, value=""):
        super().__init__(parent); self.setWindowTitle(title)
        lay = QVBoxLayout(self); lay.addWidget(QLabel(label))
        self.ed = QLineEdit(value); lay.addWidget(self.ed)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); lay.addWidget(bb)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
    @staticmethod
    def get_text(parent, title, label, value=""):
        d = QInputBox(parent, title, label, value)
        return (d.ed.text(), d.exec()==QDialog.Accepted)

class CalendarDlg(QDialog):
    def __init__(self, parent, rows):
        super().__init__(parent); self.setWindowTitle("Calendar / iCal Export"); self.resize(600, 520)
        lay = QVBoxLayout(self)
        self.days_spin = QSpinBox(); self.days_spin.setRange(1, 90); self.days_spin.setValue(14)
        top = QHBoxLayout()
        top.addWidget(QLabel("Show expiring within (days):")); top.addWidget(self.days_spin)
        b1 = QPushButton("Refresh"); b1.clicked.connect(lambda: self.fill(rows))
        b2 = QPushButton("Export iCal"); b2.clicked.connect(self.export_ical)
        top.addWidget(b1); top.addWidget(b2)
        lay.addLayout(top)
        self.list = QListWidget(); lay.addWidget(self.list, 1)
        self.rows = rows
        self.fill(rows)

    def fill(self, rows):
        self.list.clear()
        days = self.days_spin.value()
        today = datetime.now().date()
        up = [r for r in rows if 0 <= (parse_date(r["end"]) - today).days <= days]
        up.sort(key=lambda r: r["end"])
        for r in up:
            txt = f"{r['end']} | {r['name']} — {r['service']} ({r['plan']}) [{r['days_left']}d]"
            self.list.addItem(QListWidgetItem(txt))

    def export_ical(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export iCal", "", "iCal (*.ics)")
        if not path: return
        days = self.days_spin.value()
        today = datetime.now().date()
        with open(path, "w", encoding="utf-8") as f:
            f.write("BEGIN:VCALENDAR\nVERSION:2.0\nPRODID:-//NEO Pro+//EN\n")
            for i in range(self.list.count()):
                line = self.list.item(i).text()
                end_s = line.split()[0]
                try: end_d = parse_date(end_s)
                except: continue
                if not (0 <= (end_d - today).days <= days): continue
                uid = f"{end_s.replace('-','')}-{i}@neo"
                f.write("BEGIN:VEVENT\n")
                f.write(f"UID:{uid}\n")
                f.write(f"DTSTART;VALUE=DATE:{end_d.strftime('%Y%m%d')}\n")
                f.write(f"SUMMARY:{line[line.find('|')+1:].strip()}\n")
                f.write("END:VEVENT\n")
            f.write("END:VCALENDAR\n")
        QMessageBox.information(self, "iCal", f"Saved: {path}")

class IdleFilter(QObject):
    def __init__(self, on_activity): super().__init__(); self.on_activity = on_activity
    def eventFilter(self, obj, ev):
        if ev.type() in (QEvent.MouseMove, QEvent.MouseButtonPress, QEvent.KeyPress, QEvent.Wheel):
            self.on_activity()
        return False

class NEO(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Subscription Manager NEO Pro+"); self.resize(1400, 880)
        self.presets = load_presets(); self.templates = load_templates()
        self.app_settings = load_settings(); self.wa_log = load_wa_log()
        self.settings = QSettings(SETTINGS_KEY, SETTINGS_KEY)

        root = QVBoxLayout(); host = QWidget(); host.setLayout(root); self.setCentralWidget(host)

        # Menu bar
        self._build_menu()

        # Top-level pages
        self.mainTabs = QTabWidget(); root.addWidget(self.mainTabs)

        # Dashboard page (KPIs + chart only)
        dashPage = QWidget(); dLay = QVBoxLayout(dashPage)
        krow = QHBoxLayout()
        self.db_kpi_active = self._kpi("Active", "#1ecb8e"); self.db_kpi_soon = self._kpi("Soon", "#f2994a")
        self.db_kpi_exp = self._kpi("Expired", "#eb5757"); self.db_kpi_total = self._kpi("Total $", "#3f63f1")
        for w in (self.db_kpi_active, self.db_kpi_soon, self.db_kpi_exp, self.db_kpi_total): krow.addWidget(w, 1)
        dLay.addLayout(krow); dLay.addSpacing(8); self.db_chart = Chart(); dLay.addWidget(self.db_chart, 1)
        self.mainTabs.addTab(dashPage, "Dashboard")

        # Subscriptions page (existing UI)
        subsPage = QWidget(); subsLay = QVBoxLayout(subsPage)
        self.mainTabs.addTab(subsPage, "Subscriptions")

        self.tabs = QTabWidget(); subsLay.addWidget(self.tabs); self.tab_map = {}; self._build_tabs()

        self.sidebar, self.main = self.build_side_and_main()
        cont = QWidget(); lay = QHBoxLayout(cont); lay.addWidget(self.sidebar, 0); lay.addWidget(self.main, 1)
        self.tabs.widget(0).layout().addWidget(cont)

        # Tools page
        toolsPage = self.build_tools_page(); self.mainTabs.addTab(toolsPage, "Tools")
        # Reports page
        reportsPage = self.build_reports_page(); self.mainTabs.addTab(reportsPage, "Reports")
        # Settings page
        settingsPage = self.build_settings_page(); self.mainTabs.addTab(settingsPage, "Settings")

        self.create_shortcuts()
        self.restore_ui_state(); self._apply_saved_filters()
        self.refresh(); QTimer.singleShot(700, self.show_reminder_popup); QTimer.singleShot(1200, self.auto_daily_backup)

        self.idle_minutes = int(self.app_settings.get("idle_lock_minutes", DEFAULT_IDLE_LOCK_MIN) or DEFAULT_IDLE_LOCK_MIN)
        self.idle_counter = 0; self.idle_timer = QTimer(self)
        self.idle_timer.timeout.connect(self._on_idle_tick); self.idle_timer.start(60_000)
        self.installEventFilter(IdleFilter(self._reset_idle))
        self._maybe_prompt_password()

    def _build_tabs(self):
        all_tab = QWidget(); all_l = QVBoxLayout(all_tab); self.tabs.addTab(all_tab, "All")
        for svc in self.presets.keys():
            tab = QWidget(); tab_l = QVBoxLayout(tab); self.tabs.addTab(tab, svc); self.tab_map[svc] = tab_l
        self.tabs.currentChanged.connect(self.on_tab_change)

    def on_tab_change(self, idx):
        name = self.tabs.tabText(idx)
        if self.main is not None and self.sidebar is not None:
            cont = QWidget(); lay = QHBoxLayout(cont); lay.addWidget(self.sidebar, 0); lay.addWidget(self.main, 1)
            self.tabs.widget(idx).layout().addWidget(cont)
        if name == "All":
            self.service_filter.setCurrentIndex(0)
        else:
            i = self.service_filter.findText(name)
            if i != -1: self.service_filter.setCurrentIndex(i)
        self.refresh()

    def build_side_and_main(self):
        side = QFrame(); side.setObjectName("Card"); v = QVBoxLayout(side); v.setContentsMargins(14,14,14,14)
        title = QLabel("NEO Pro+"); title.setStyleSheet("font: 700 20px 'Segoe UI';"); v.addWidget(title); v.addSpacing(8)
        row = QHBoxLayout(); row.addWidget(self._btn("Filter expiring", "Primary", self.filter_expiring))
        row.addWidget(self._btn("Clear", None, self.refresh)); v.addLayout(row)
        v.addSpacing(6)
        v.addWidget(self._btn("Bulk renew", "Warning", self.bulk_renew))
        v.addWidget(self._btn("Toggle Paid", None, self.toggle_paid))
        v.addWidget(self._btn("Monthly report", None, self.monthly_report))
        v.addWidget(self._btn("Calendar / iCal", None, self.open_calendar))
        v.addWidget(self._btn("Export expiring", None, self.export_expiring))
        v.addWidget(self._btn("Export CSV", None, self.export_csv))
        v.addWidget(self._btn("Import CSV (dedup)", None, self.import_csv))
        v.addWidget(self._btn("Backup DB", None, self.backup_db))
        v.addWidget(self._btn("Restore DB", None, self.restore_db))
        v.addWidget(self._btn("Archive expired", None, self.archive_expired))
        v.addWidget(self._btn("Toggle theme", None, self.toggle_theme))
        v.addWidget(self._btn("Batch set payment date", None, self.batch_set_payment))
        v.addWidget(self._btn("Find duplicates", None, self.find_duplicates))
        v.addWidget(self._btn("Manage services", None, self.manage_services))
        v.addWidget(self._btn("Templates", None, self.open_templates))
        v.addWidget(self._btn("WhatsApp settings", None, self.open_wa_settings))
        v.addWidget(self._btn("Send WA (selected)", "Primary", self.send_whatsapp_selected))
        v.addWidget(self._btn("Send WA expiring (≤ days)", None, self.send_whatsapp_expiring))
        v.addWidget(self._btn("Custom remind…", None, self.send_whatsapp_custom))
        v.addWidget(self._btn("Clear WA log (today)", None, self.clear_wa_log))
        v.addWidget(self._btn("Invoice PDF (selected)", None, self.create_invoice_selected))
        v.addSpacing(6)
        v.addWidget(self._btn("Lock now", "Danger", self.lock_now))
        v.addWidget(self._btn("Set app password", None, self.set_app_password))
        tip = QLabel("Tip: Double-click a row to fill the form.\nUse tabs + filters above.")
        tip.setStyleSheet("color: rgb(180,180,185);"); v.addSpacing(10); v.addWidget(tip); v.addStretch(1)

        wrap = QVBoxLayout(); main = QWidget(); main.setLayout(wrap)
        top = QFrame(); top.setObjectName("Card"); topL = QHBoxLayout(top)
        self.search = QLineEdit(); self.search.setPlaceholderText("Search: name / phone / notes")
        self.service_filter = QComboBox(); self.service_filter.addItems(["All", *self.presets.keys(), "Other"])
        self.status_filter = QComboBox(); self.status_filter.addItems(["All","Active","Soon","Expired"])
        self.tag_filter = QLineEdit(); self.tag_filter.setPlaceholderText("Filter tags: tag1,tag2")
        self.paid_filter = QComboBox(); self.paid_filter.addItems(["Any","Paid","Unpaid"])
        self.archived_toggle = QCheckBox("Show archived")
        self.exp_spin = QSpinBox(); self.exp_spin.setRange(1,365); self.exp_spin.setValue(ALERT_DAYS)
        self.exp_spin.valueChanged.connect(self.refresh)
        self.search.textChanged.connect(self.refresh)
        self.service_filter.currentTextChanged.connect(self.refresh)
        self.status_filter.currentTextChanged.connect(self.refresh)
        self.tag_filter.textChanged.connect(self.refresh)
        self.paid_filter.currentTextChanged.connect(self.refresh)
        self.archived_toggle.stateChanged.connect(self.refresh)
        topL.addWidget(self.search, 1); topL.addWidget(self.service_filter); topL.addWidget(self.status_filter)
        topL.addWidget(self.tag_filter)
        topL.addWidget(self.paid_filter); topL.addWidget(self.archived_toggle)
        topL.addWidget(QLabel("≤ days")); topL.addWidget(self.exp_spin); topL.addWidget(self._btn("▶ Apply", "Primary", self.refresh, 30))
        wrap.addWidget(top)

        self._build_service_chips(wrap)

        splitter = QSplitter(Qt.Vertical); splitter.setHandleWidth(4); wrap.addWidget(splitter, 1)
        dash = QFrame(); dash.setObjectName("Card"); splitter.addWidget(dash)
        dv = QVBoxLayout(dash); krow = QHBoxLayout()
        self.kpi_active = self._kpi("Active", "#1ecb8e"); self.kpi_soon = self._kpi("Soon", "#f2994a")
        self.kpi_exp = self._kpi("Expired", "#eb5757"); self.kpi_total = self._kpi("Total $", "#3f63f1")
        for w in (self.kpi_active, self.kpi_soon, self.kpi_exp, self.kpi_total): krow.addWidget(w, 1)
        dv.addLayout(krow); dv.addSpacing(8); self.chart = Chart(); dv.addWidget(self.chart, 1)

        mid = QFrame(); mid.setObjectName("Card"); splitter.addWidget(mid); mv = QVBoxLayout(mid)
        form = QFrame(); form.setObjectName("Card"); formLay = QVBoxLayout(form)
        row1 = QHBoxLayout()
        self.name = QLineEdit(); self.name.setPlaceholderText("Full name")
        self.phone = QLineEdit(); self.phone.setPlaceholderText("Phone")
        self.service = QComboBox(); self.service.addItems([*self.presets.keys(), "Other"])
        self.plan = QLineEdit(); self.plan.setPlaceholderText("Plan")
        self.price = QLineEdit(); self.price.setPlaceholderText("Price")
        self.service.currentTextChanged.connect(self.apply_preset)
        for w in (self.name,self.phone,self.service,self.plan,self.price): row1.addWidget(w)
        formLay.addLayout(row1)
        row2 = QHBoxLayout()
        self.start = QDateEdit(); self.start.setDisplayFormat("yyyy-MM-dd"); self.start.setDate(QDate.currentDate())
        self.duration = QSpinBox(); self.duration.setRange(1,365); self.duration.setValue(DEFAULT_DAYS)
        self.end = QDateEdit(); self.end.setDisplayFormat("yyyy-MM-dd"); self.end.setDate(QDate.currentDate().addDays(DEFAULT_DAYS))
        self.tags = QLineEdit(); self.tags.setPlaceholderText("Tags (comma separated)")
        self.notes = QLineEdit(); self.notes.setPlaceholderText("Notes")
        row2.addWidget(self.start); row2.addWidget(self.duration); row2.addWidget(self.end)
        row2.addWidget(self._btn("Calculate end date", None, self.calc_end, 30)); row2.addWidget(self.tags); row2.addWidget(self.notes)
        formLay.addLayout(row2); mv.addWidget(form)
        acts = QHBoxLayout()
        acts.addWidget(self._btn("➕ Add", "Success", self.on_add, 36))
        acts.addWidget(self._btn("✏️ Update selected", "Primary", self.on_update, 36))
        acts.addWidget(self._btn("🗑 Delete selected", "Danger", self.on_delete, 36))
        acts.addWidget(self._btn("🧹 Clear form", None, self.clear_form, 36))
        acts.addWidget(self._btn("⚡ Quick +30d", "Warning", self.quick_add, 36))
        mv.addLayout(acts)

        self.model = QStandardItemModel(0,15)
        self.model.setHorizontalHeaderLabels(["ID","Name","Phone","Service","Plan","Start","End","Price","Status","Days left","Tags","Notes","Paid","Paid date","Method"])
        self.proxy = QSortFilterProxyModel(); self.proxy.setSourceModel(self.model); self.proxy.setFilterCaseSensitivity(Qt.CaseInsensitive)
        self.table = QTableView(); self.table.setModel(self.proxy)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows); self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSortingEnabled(True); self.table.doubleClicked.connect(self.fill_from_row)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu); self.table.customContextMenuRequested.connect(self.open_context_menu)
        mv.addWidget(self.table, 1)

        self.status_bar = QLabel("Ready"); wrap.addWidget(self.status_bar)
        splitter.setSizes([260, 560])
        return side, main

    def _btn(self, text, obj=None, fn=None, min_h=34):
        b = QPushButton(text); 
        if obj: b.setObjectName(obj)
        if fn:  b.clicked.connect(fn)
        b.setMinimumHeight(min_h); return b
    def _kpi(self, title, color_hex):
        card = QFrame(); card.setObjectName("Card"); v = QVBoxLayout(card); v.setContentsMargins(10,10,10,10)
        lbl = QLabel(title); lbl.setStyleSheet("font: 600 13px 'Segoe UI'; color: rgba(255,255,255,0.8);")
        val = QLabel("0"); val.setStyleSheet(f"font: 700 26px 'Segoe UI'; color: {color_hex};")
        card.value_label = val; v.addWidget(lbl); v.addStretch(1); v.addWidget(val, 0, Qt.AlignRight); return card

    def _build_service_chips(self, parent_layout):
        scroller = QScrollArea(); scroller.setWidgetResizable(True)
        cont = QWidget(); h = QHBoxLayout(cont); h.setContentsMargins(8,8,8,8); h.setSpacing(6)
        def chip(lbl):
            b = QPushButton(lbl); b.setObjectName("Primary" if lbl!="All" else None); b.setMinimumHeight(28)
            b.clicked.connect(lambda: self.on_chip(lbl)); return b
        h.addWidget(chip("All"))
        for svc in self.presets.keys(): h.addWidget(chip(svc))
        h.addStretch(1); scroller.setWidget(cont); parent_layout.addWidget(scroller)

    def _build_menu(self):
        m = self.menuBar()
        # File
        fileMenu = m.addMenu("File")
        fileMenu.addAction("Export CSV", self.export_csv)
        fileMenu.addAction("Export expiring", self.export_expiring)
        fileMenu.addAction("Import CSV (dedup)", self.import_csv)
        fileMenu.addSeparator()
        fileMenu.addAction("Backup DB", self.backup_db)
        fileMenu.addAction("Restore DB", self.restore_db)
        # View
        viewMenu = m.addMenu("View")
        viewMenu.addAction("Dashboard", lambda: self.mainTabs.setCurrentIndex(0))
        viewMenu.addAction("Subscriptions", lambda: self.mainTabs.setCurrentIndex(1))
        viewMenu.addAction("Tools", lambda: self.mainTabs.setCurrentIndex(2))
        viewMenu.addAction("Reports", lambda: self.mainTabs.setCurrentIndex(3))
        viewMenu.addAction("Settings", lambda: self.mainTabs.setCurrentIndex(4))
        # Tools
        toolsMenu = m.addMenu("Tools")
        toolsMenu.addAction("Calendar / iCal", self.open_calendar)
        toolsMenu.addAction("Archive expired", self.archive_expired)
        toolsMenu.addAction("Find duplicates", self.find_duplicates)
        toolsMenu.addAction("Clear WA log (today)", self.clear_wa_log)
        # Reports
        repMenu = m.addMenu("Reports")
        repMenu.addAction("Monthly report", self.monthly_report)
        # Settings
        setMenu = m.addMenu("Settings")
        setMenu.addAction("Manage services", self.manage_services)
        setMenu.addAction("Templates", self.open_templates)
        setMenu.addAction("WhatsApp settings", self.open_wa_settings)
        setMenu.addAction("Set app password", self.set_app_password)
        setMenu.addAction("Toggle theme", self.toggle_theme)
        # Help
        helpMenu = m.addMenu("Help")
        helpMenu.addAction("About", lambda: QMessageBox.information(self, "About", "Subscription Manager NEO Pro+\nMulti-page UI with tools and reports."))

    def build_tools_page(self):
        page = QWidget(); v = QVBoxLayout(page)
        row1 = QHBoxLayout(); v.addLayout(row1)
        row1.addWidget(self._btn("Export CSV", None, self.export_csv))
        row1.addWidget(self._btn("Export expiring", None, self.export_expiring))
        row1.addWidget(self._btn("Import CSV (dedup)", None, self.import_csv))
        row1.addWidget(self._btn("Backup DB", None, self.backup_db))
        row1.addWidget(self._btn("Restore DB", None, self.restore_db))

        row2 = QHBoxLayout(); v.addLayout(row2)
        row2.addWidget(self._btn("Calendar / iCal", None, self.open_calendar))
        row2.addWidget(self._btn("Archive expired", None, self.archive_expired))
        row2.addWidget(self._btn("Find duplicates", None, self.find_duplicates))
        row2.addWidget(self._btn("Clear WA log (today)", None, self.clear_wa_log))
        row2.addStretch(1)
        v.addStretch(1); return page

    def build_reports_page(self):
        page = QWidget(); v = QVBoxLayout(page)
        v.addWidget(self._btn("Monthly report", None, self.monthly_report))
        v.addStretch(1); return page

    def build_settings_page(self):
        page = QWidget(); v = QVBoxLayout(page)
        v.addWidget(self._btn("Manage services", None, self.manage_services))
        v.addWidget(self._btn("Templates", None, self.open_templates))
        v.addWidget(self._btn("WhatsApp settings", None, self.open_wa_settings))
        v.addWidget(self._btn("Set app password", None, self.set_app_password))
        v.addWidget(self._btn("Toggle theme", None, self.toggle_theme))
        v.addStretch(1); return page

    def on_chip(self, label):
        idx = self.service_filter.findText(label) if label!="All" else 0
        if idx != -1:
            self.service_filter.setCurrentIndex(idx)
            tab_idx = 0 if label=="All" else self._find_tab(label)
            if tab_idx is not None: self.tabs.setCurrentIndex(tab_idx)
            self.refresh()
    def _find_tab(self, name):
        for i in range(self.tabs.count()):
            if self.tabs.tabText(i).split(" (")[0]==name: return i
        return None

    def create_shortcuts(self):
        QShortcut(QKeySequence("Ctrl+F"), self, activated=lambda: self.search.setFocus())
        QShortcut(QKeySequence("Ctrl+N"), self, activated=self.on_add)
        QShortcut(QKeySequence("Delete"), self, activated=self.on_delete)
        QShortcut(QKeySequence("Ctrl+E"), self, activated=self.export_csv)
        QShortcut(QKeySequence("Ctrl+L"), self, activated=self.lock_now)

    def restore_ui_state(self):
        if self.settings.value("size"): self.resize(self.settings.value("size", type=QSizeCls))
        if self.settings.value("pos"):  self.move(self.settings.value("pos", type=QPoint))
    def closeEvent(self, e):
        self.app_settings["saved_search"] = self.search.text()
        self.app_settings["saved_service"] = self.service_filter.currentText()
        self.app_settings["saved_status"] = self.status_filter.currentText()
        self.app_settings["saved_paid"] = self.paid_filter.currentText()
        self.app_settings["saved_tags"] = self.tag_filter.text().strip()
        self.app_settings["saved_show_archived"] = bool(self.archived_toggle.isChecked())
        self.app_settings["saved_days"] = int(self.exp_spin.value())
        save_settings(self.app_settings)
        self.settings.setValue("size", self.size()); self.settings.setValue("pos", self.pos())
        super().closeEvent(e)
    def _apply_saved_filters(self):
        self.search.setText(self.app_settings.get("saved_search",""))
        ss = self.app_settings.get("saved_status","All"); i = self.status_filter.findText(ss); 
        if i!=-1: self.status_filter.setCurrentIndex(i)
        sv = self.app_settings.get("saved_service","All"); j = self.service_filter.findText(sv);
        if j!=-1: self.service_filter.setCurrentIndex(j)
        sp = self.app_settings.get("saved_paid","Any"); k = self.paid_filter.findText(sp)
        if k!=-1: self.paid_filter.setCurrentIndex(k)
        self.tag_filter.setText(self.app_settings.get("saved_tags",""))
        self.archived_toggle.setChecked(bool(self.app_settings.get("saved_show_archived", False)))
        try: self.exp_spin.setValue(int(self.app_settings.get("saved_days", ALERT_DAYS)))
        except: pass

    def set_app_password(self):
        pwd, ok = QInputDialog.getText(self, "Set Password", "New password (leave empty to clear):")
        if not ok: return
        h = hashlib.sha256(pwd.encode("utf-8")).hexdigest() if pwd else ""
        self.app_settings["app_password_hash"] = h; save_settings(self.app_settings)
        QMessageBox.information(self, "Lock", "Password updated.")
    def _maybe_prompt_password(self):
        h = self.app_settings.get("app_password_hash","")
        if not h: return
        while True:
            pwd, ok = QInputDialog.getText(self, "Unlock", "Enter password:")
            if not ok: sys.exit(0)
            if hashlib.sha256(pwd.encode("utf-8")).hexdigest()==h: break
            QMessageBox.warning(self, "Lock", "Wrong password.")
    def lock_now(self):
        h = self.app_settings.get("app_password_hash","")
        if not h:
            QMessageBox.information(self, "Lock", "No password set. Use 'Set app password'."); return
        self._maybe_prompt_password()
    def _reset_idle(self): self.idle_counter = 0
    def _on_idle_tick(self):
        self.idle_counter += 1
        if self.idle_counter >= int(self.app_settings.get("idle_lock_minutes", DEFAULT_IDLE_LOCK_MIN) or DEFAULT_IDLE_LOCK_MIN):
            self.idle_counter = 0
            if self.app_settings.get("app_password_hash",""): self._maybe_prompt_password()

    def apply_preset(self):
        svc = self.service.currentText(); p = self.presets.get(svc)
        if not p: return
        if not self.plan.text().strip(): self.plan.setText(p.get("plan",""))
        if not self.price.text().strip() and p.get("price") is not None: self.price.setText(str(p["price"]))
        if self.duration.value()==DEFAULT_DAYS and p.get("days"): self.duration.setValue(int(p["days"]))
        self.calc_end()
    def calc_end(self):
        st = self.start.date().toPython(); self.end.setDate(st + timedelta(days=self.duration.value()))
    def collect(self):
        n = self.name.text().strip(); s = self.service.currentText().strip()
        if not n: raise ValueError("Name is required")
        if not s: raise ValueError("Service is required")
        st = self.start.date().toPython(); en = self.end.date().toPython()
        if en < st: raise ValueError("End date must be after start date")
        price = self.price.text().strip()
        notes_raw = self.notes.text().strip(); mp = self.app_settings.get("master_pass","")
        notes = obfuscate(notes_raw, mp) if notes_raw else ""
        tags = ",".join([t.strip() for t in (self.tags.text().split(",") if self.tags.text().strip() else []) if t.strip()])
        return {"customer_name":n,"phone":self.phone.text().strip(),"service":s,"plan":self.plan.text().strip(),
                "start_date":fmt_date(st),"end_date":fmt_date(en),"price":float(price) if price else None,"notes":notes,"tags":tags}
    def clear_form(self):
        self.name.clear(); self.phone.clear(); self.plan.clear(); self.price.clear(); self.notes.clear()
        self.service.setCurrentIndex(0); self.start.setDate(QDate.currentDate()); self.duration.setValue(DEFAULT_DAYS)
        self.end.setDate(QDate.currentDate().addDays(DEFAULT_DAYS))

    def db_add(self, d):
        con = sqlite3.connect(DB_FILE); cur = con.cursor()
        cur.execute("""INSERT INTO subscriptions(customer_name,phone,service,plan,start_date,end_date,price,notes,tags)
                       VALUES(?,?,?,?,?,?,?,?,?)""",
                    (d["customer_name"], d["phone"], d["service"], d["plan"], d["start_date"], d["end_date"], d["price"], d["notes"], d.get("tags","")))
        con.commit(); con.close()
    def db_update(self, id_, d):
        con = sqlite3.connect(DB_FILE); cur = con.cursor()
        cur.execute("""UPDATE subscriptions SET customer_name=?,phone=?,service=?,plan=?,start_date=?,end_date=?,price=?,notes=?,tags=? WHERE id=?""",
                    (d["customer_name"], d["phone"], d["service"], d["plan"], d["start_date"], d["end_date"], d["price"], d["notes"], d.get("tags",""), id_))
        con.commit(); con.close()
    def db_mark_paid(self, ids, method, date_str):
        con = sqlite3.connect(DB_FILE); cur = con.cursor()
        for sid in ids:
            cur.execute("""UPDATE subscriptions SET payment_status='Paid', payment_method=?, payment_date=? WHERE id=?""",
                        (method, date_str, sid))
        con.commit(); con.close()
    def db_mark_unpaid(self, ids):
        con = sqlite3.connect(DB_FILE); cur = con.cursor()
        for sid in ids:
            cur.execute("""UPDATE subscriptions SET payment_status='Unpaid', payment_method=NULL, payment_date=NULL WHERE id=?""",(sid,))
        con.commit(); con.close()
    def db_delete(self, id_):
        con = sqlite3.connect(DB_FILE); cur = con.cursor()
        cur.execute("DELETE FROM subscriptions WHERE id=?", (id_,)); con.commit(); con.close()

    def db_query(self, search="", service="All", include_archived=False, paid_filter="Any", tag_query=""):
        con = sqlite3.connect(DB_FILE); cur = con.cursor()
        base = """SELECT id,customer_name,phone,service,plan,start_date,end_date,price,notes,
                         payment_status,payment_date,payment_method,archived,tags
                  FROM subscriptions"""
        params=[]; cond=[]
        if search:
            like=f"%{search}%"
            cond.append("(customer_name LIKE ? OR phone LIKE ? OR service LIKE ? OR plan LIKE ? OR notes LIKE ? OR tags LIKE ?)")
            params += [like,like,like,like,like,like]
        if service and service!="All":
            cond.append("service=?"); params.append(service)
        if not include_archived:
            cond.append("archived=0")
        if paid_filter == "Paid":
            cond.append("payment_status='Paid'")
        elif paid_filter == "Unpaid":
            cond.append("payment_status!='Paid'")
        if tag_query:
            for tag in [t.strip() for t in tag_query.split(",") if t.strip()]:
                cond.append("tags LIKE ?"); params.append(f"%{tag}%")
        if cond: base += " WHERE " + " AND ".join(cond)
        base += " ORDER BY date(end_date) ASC"
        cur.execute(base, params); rows = cur.fetchall(); con.close()

        today = datetime.now().date(); data=[]; mp = self.app_settings.get("master_pass","")
        for r in rows:
            end = parse_date(r[6]); days_left=(end - today).days
            notes = deobfuscate(r[8] or "", mp)
            data.append({"id":r[0],"name":r[1],"phone":r[2],"service":r[3],"plan":r[4],"start":r[5],"end":r[6],"price":r[7],
                         "notes":notes,"payment_status": r[9] or "Unpaid","payment_date": r[10] or "",
                         "payment_method": r[11] or "", "archived": int(r[12] or 0), "tags": r[13] or "",
                         "status": compute_status(days_left), "days_left": days_left})
        return data

    def refresh(self):
        search = self.search.text().strip(); svc = self.service_filter.currentText(); status = self.status_filter.currentText()
        rows = self.db_query(search, svc, include_archived=self.archived_toggle.isChecked(), paid_filter=self.paid_filter.currentText(), tag_query=self.tag_filter.text().strip()); 
        if status != "All": rows = [r for r in rows if r["status"] == status]
        self.model.removeRows(0, self.model.rowCount())
        total_price = 0.0; counts = {"Active":0,"Soon":0,"Expired":0}; currency = self.app_settings.get("currency","USD")
        for r in rows:
            price_disp = "" if r["price"] is None else f"{float(r['price']):.2f} {currency}"
            vals = [r["id"], r["name"], r["phone"], r["service"], r["plan"], r["start"], r["end"], price_disp,
                    r["status"], r["days_left"], r.get("tags",""), r["notes"], r["payment_status"], r["payment_date"], r["payment_method"]]
            items = [QStandardItem(str(v)) for v in vals]
            if r.get("archived",0):
                bg = QColor(128,128,128,40)
            else:
                bg = QColor(30,203,142,45) if r["status"]=="Active" else QColor(242,153,74,45) if r["status"]=="Soon" else QColor(235,87,87,45)
            for it in items: it.setBackground(bg)
            if r["price"] is not None and r["payment_status"]=="Paid": total_price += float(r["price"])
            self.model.appendRow(items); counts[r["status"]] = counts.get(r["status"],0) + 1
        self.kpi_active.value_label.setText(str(counts["Active"])); self.kpi_soon.value_label.setText(str(counts["Soon"]))
        self.kpi_exp.value_label.setText(str(counts["Expired"])); self.kpi_total.value_label.setText(f"{total_price:.2f} {currency}")
        self.chart.draw_counts(counts)
        # Update dashboard page too
        try:
            self.db_kpi_active.value_label.setText(str(counts["Active"]))
            self.db_kpi_soon.value_label.setText(str(counts["Soon"]))
            self.db_kpi_exp.value_label.setText(str(counts["Expired"]))
            self.db_kpi_total.value_label.setText(f"{total_price:.2f} {currency}")
            self.db_chart.draw_counts(counts)
        except Exception:
            pass
        self._update_tab_badges()
        sel = len(self.table.selectionModel().selectedRows()) if self.table.selectionModel() else 0
        self.status_bar.setText(f"Rows: {len(rows)} | Selected: {sel} | Paid total: {total_price:.2f} {currency}")

    def _update_tab_badges(self):
        rows_all = self.db_query("", "All"); currency = self.app_settings.get("currency","USD")
        total_paid = sum(float(r["price"]) for r in rows_all if r["price"] and r["payment_status"]=="Paid")
        self.tabs.setTabText(0, f"All ({len(rows_all)} | {total_paid:.2f} {currency})")
        by_service = defaultdict(list)
        for r in rows_all: by_service[r["service"]].append(r)
        for i in range(1, self.tabs.count()):
            name = self.tabs.tabText(i).split(" (")[0]; rows = by_service.get(name, [])
            paid = sum(float(r["price"]) for r in rows if r["price"] and r["payment_status"]=="Paid")
            self.tabs.setTabText(i, f"{name} ({len(rows)} | {paid:.2f} {currency})")

    def filter_expiring(self):
        days = self.exp_spin.value(); today = datetime.now().date()
        rows = self.db_query(self.search.text().strip(), self.service_filter.currentText(), include_archived=self.archived_toggle.isChecked(), paid_filter=self.paid_filter.currentText())
        rows = [r for r in rows if (parse_date(r["end"]) - today).days <= days]
        self.model.removeRows(0, self.model.rowCount())
        for r in rows:
            currency = self.app_settings.get("currency","USD")
            price_disp = "" if r["price"] is None else f"{float(r['price']):.2f} {currency}"
            vals = [r["id"], r["name"], r["phone"], r["service"], r["plan"], r["start"], r["end"], price_disp,
                    r["status"], r["days_left"], r.get("tags",""), r["notes"], r["payment_status"], r["payment_date"], r["payment_method"]]
            items = [QStandardItem(str(v)) for v in vals]
            bg = QColor(128,128,128,55) if r.get("archived",0) else (QColor(242,153,74,55) if r["status"]!="Expired" else QColor(235,87,87,55))
            for it in items: it.setBackground(bg)
            self.model.appendRow(items)
        self.refresh()

    # ----------- Calendar -----------
    def open_calendar(self):
        rows = self.db_query(self.search.text().strip(), self.service_filter.currentText(), include_archived=self.archived_toggle.isChecked(), paid_filter=self.paid_filter.currentText())
        CalendarDlg(self, rows).exec()

    def show_reminder_popup(self):
        days = self.exp_spin.value(); today = datetime.now().date()
        rows = self.db_query("", "All", include_archived=self.archived_toggle.isChecked(), paid_filter=self.paid_filter.currentText())
        expiring = [r for r in rows if (parse_date(r["end"]) - today).days <= days]
        if not expiring: return
        lines=[f"• {r['name']} — {r['service']} (ends {r['end']}, {r['days_left']} d)" for r in expiring]
        msg = "\n".join(lines[:30]); msg += f"\n… and {len(lines)-30} more" if len(lines)>30 else ""
        QMessageBox.information(self, f"Expiring ≤ {days} days", msg)

    def selected_id(self):
        idxs = self.table.selectionModel().selectedRows()
        if not idxs: return None
        src = self.proxy.mapToSource(idxs[0]).row()
        return int(self.model.item(src,0).text())
    def selected_ids(self):
        ids=[]
        for idx in self.table.selectionModel().selectedRows():
            r = self.proxy.mapToSource(idx).row(); ids.append(int(self.model.item(r,0).text()))
        return ids

    def fill_from_row(self):
        sid = self.selected_id()
        if sid is None: return
        for r in range(self.model.rowCount()):
            if int(self.model.item(r,0).text()) == sid:
                self.name.setText(self.model.item(r,1).text()); self.phone.setText(self.model.item(r,2).text())
                self.service.setCurrentText(self.model.item(r,3).text()); self.plan.setText(self.model.item(r,4).text())
                self.start.setDate(QDate.fromString(self.model.item(r,5).text(),"yyyy-MM-dd"))
                self.end.setDate(QDate.fromString(self.model.item(r,6).text(),"yyyy-MM-dd"))
                pd = self.model.item(r,7).text(); self.price.setText(pd.split(" ")[0] if pd else "")
                self.tags.setText(self.model.item(r,10).text()); self.notes.setText(self.model.item(r,11).text()); break

    def open_context_menu(self, pos):
        m = QMenu(self)
        m.addAction("Renew +7 days", lambda: self.context_renew(7))
        m.addAction("Renew +30 days", lambda: self.context_renew(30))
        m.addAction("Renew +90 days", lambda: self.context_renew(90))
        m.addSeparator()
        m.addAction("Archive selected", self.context_archive_selected)
        m.addAction("Unarchive selected", self.context_unarchive_selected)
        m.addSeparator()
        m.addAction("Copy Name", self.context_copy_name)
        m.addAction("Copy Phone", self.context_copy_phone)
        m.addAction("WhatsApp: send renew message", self.context_whatsapp_message)
        m.addAction("Invoice PDF (this)", self.create_invoice_selected)
        m.addSeparator()
        m.addAction("Export selected CSV", self.export_selected_csv)
        m.exec(self.table.viewport().mapToGlobal(pos))

    def context_renew(self, days):
        ids = self.selected_ids()
        if not ids: self.info("Select rows first"); return
        con = sqlite3.connect(DB_FILE); cur = con.cursor()
        for sid in ids:
            cur.execute("SELECT end_date FROM subscriptions WHERE id=?", (sid,))
            r = cur.fetchone()
            if not r: continue
            nd = parse_date(r[0]) + timedelta(days=days)
            cur.execute("UPDATE subscriptions SET end_date=? WHERE id=?", (fmt_date(nd), sid))
        con.commit(); con.close()
        self.refresh(); self.info(f"Renewed {len(ids)} row(s) +{days}d")

    def context_archive_selected(self):
        ids = self.selected_ids()
        if not ids: self.info("Select rows first"); return
        con = sqlite3.connect(DB_FILE); cur = con.cursor()
        for sid in ids:
            cur.execute("UPDATE subscriptions SET archived=1 WHERE id=?", (sid,))
        con.commit(); con.close(); self.refresh(); self.info(f"Archived {len(ids)} row(s)")

    def context_unarchive_selected(self):
        ids = self.selected_ids()
        if not ids: self.info("Select rows first"); return
        con = sqlite3.connect(DB_FILE); cur = con.cursor()
        for sid in ids:
            cur.execute("UPDATE subscriptions SET archived=0 WHERE id=?", (sid,))
        con.commit(); con.close(); self.refresh(); self.info(f"Unarchived {len(ids)} row(s)")

    def context_copy_name(self):
        sid = self.selected_id()
        if sid is None: return
        for r in range(self.model.rowCount()):
            if int(self.model.item(r,0).text()) == sid:
                QApplication.clipboard().setText(self.model.item(r,1).text()); break
    def context_copy_phone(self):
        sid = self.selected_id()
        if sid is None: return
        for r in range(self.model.rowCount()):
            if int(self.model.item(r,0).text()) == sid:
                QApplication.clipboard().setText(self.model.item(r,2).text()); break

    def context_whatsapp_message(self):
        sid = self.selected_id()
        if sid is None: return
        row=None
        for r in range(self.model.rowCount()):
            if int(self.model.item(r,0).text()) == sid:
                row = { "name": self.model.item(r,1).text(),
                        "phone": self.model.item(r,2).text(),
                        "service": self.model.item(r,3).text(),
                        "plan": self.model.item(r,4).text(),
                        "start": self.model.item(r,5).text(),
                        "end": self.model.item(r,6).text(),
                        "price": self._price_value(self.model.item(r,7).text()) }
                break
        if not row: return
        text = self._render_message(row); number = row["phone"]
        if not number: self.info("No phone number."); return
        url = f"https://wa.me/{''.join(c for c in number if c.isdigit())}?text=" + urllib.parse.quote(text)
        webbrowser.open(url)

    # ---------- WhatsApp ----------
    def open_wa_settings(self):
        app = self.app_settings
        new_app, ok1 = QInputBox.get_text(self, "App name", "App name (signature):", app.get("app_name","Subscription Manager"))
        if not ok1: return
        cur, ok2 = QInputBox.get_text(self, "Currency", "Currency code (e.g. USD/LBP):", app.get("currency","USD"))
        if not ok2: return
        cc, ok3 = QInputBox.get_text(self, "Default country code", "E.164 (+961…):", app.get("default_country_code","+961"))
        if not ok3: return
        tpl, ok4 = QInputBox.get_text(self, "Default template", "Template name:", app.get("template_name","Renew_EN"))
        if not ok4: return
        mp, ok5 = QInputBox.get_text(self, "Master pass (optional)", "For notes obfuscation:", app.get("master_pass",""))
        if not ok5: return
        self.app_settings.update({"app_name":new_app or "Subscription Manager",
                                  "currency": cur or "USD",
                                  "default_country_code": cc or "+961",
                                  "template_name": tpl or "Renew_EN",
                                  "master_pass": mp or ""})
        pid, ok6 = QInputBox.get_text(self, "WhatsApp Phone ID", "Phone Number ID (optional):", app.get("wa_phone_id",""))
        if not ok6: return
        tok, ok7 = QInputBox.get_text(self, "WhatsApp Token", "Access Token (optional):", app.get("wa_token",""))
        if not ok7: return
        self.app_settings.update({"wa_phone_id": pid, "wa_token": tok}); save_settings(self.app_settings)
        self.info("Settings saved.")

    def toggle_theme(self):
        cur = self.app_settings.get("theme","dark")
        new_t = "light" if cur=="dark" else "dark"
        self.app_settings["theme"] = new_t; save_settings(self.app_settings)
        app = QApplication.instance()
        if new_t=="light": apply_light(app)
        else: apply_dark(app)
        app.setStyleSheet(QSS)

    def _render_message(self, row, template_name=None):
        app_name = self.app_settings.get("app_name", "Subscription Manager")
        currency = self.app_settings.get("currency","USD")
        price = row.get("price"); price_part = (f" for {price:.2f} {currency}" if isinstance(price,(int,float)) else "")
        start = row.get("start",""); end = row.get("end","")
        tpl_name = template_name or self.app_settings.get("template_name","Renew_EN")
        tpl = self.templates.get(tpl_name, TEMPLATES_DEFAULT["Renew_EN"])
        return tpl.format(name=row["name"], service=row["service"], plan=row["plan"], start=start, end=end, price_part=price_part, app=app_name)

    def _price_value(self, price_disp):
        try:
            if price_disp is None: return None
            if isinstance(price_disp,(int,float)): return float(price_disp)
            part = str(price_disp).strip().split(" ")[0]; return float(part)
        except: return None

    def _row_dict_by_id(self, sid):
        for r in range(self.model.rowCount()):
            if int(self.model.item(r,0).text()) == sid:
                price = self._price_value(self.model.item(r,7).text())
                return {"id": sid,"name": self.model.item(r,1).text(),"phone": self.model.item(r,2).text(),
                        "service": self.model.item(r,3).text(),"plan": self.model.item(r,4).text(),
                        "start": self.model.item(r,5).text(),"end": self.model.item(r,6).text(),
                        "price": price,"tags": self.model.item(r,10).text(),"notes": self.model.item(r,11).text(),
                        "payment_status": self.model.item(r,12).text()}
        return None

    def send_whatsapp_selected(self):
        sid = self.selected_id()
        if sid is None: self.info("Select a row first"); return
        row=self._row_dict_by_id(sid); 
        if not row: self.info("Row not found"); return
        text = self._render_message(row); ok, msg = self._send_whatsapp(row["phone"], text)
        self.status_bar.setText(f"WhatsApp: {msg}")

    def _send_whatsapp(self, raw_phone, text):
        today = datetime.now().strftime("%Y-%m-%d")
        pn = normalize_phone(raw_phone, self.app_settings.get("default_country_code","+961"))
        if not pn: return False, "Invalid phone"
        sent_today = self.wa_log.get(today, [])
        if pn in sent_today: return False, "Already sent today"
        phone_id = self.app_settings.get("wa_phone_id",""); token = self.app_settings.get("wa_token","")
        if phone_id and token:
            try:
                ok, msg = wa_send_text(phone_id, token, pn, text)
                if ok: self.wa_log.setdefault(today, []).append(pn); save_wa_log(self.wa_log)
                return ok, msg
            except Exception as e: return False, str(e)
        url = f"https://wa.me/{pn.lstrip('+')}?text=" + urllib.parse.quote(text)
        webbrowser.open(url); self.wa_log.setdefault(today, []).append(pn); save_wa_log(self.wa_log)
        return True, "Opened WhatsApp Web"

    def clear_wa_log(self):
        today = datetime.now().strftime("%Y-%m-%d")
        if today in self.wa_log: self.wa_log.pop(today, None); save_wa_log(self.wa_log)
        self.info("Today's WA log cleared.")

    def send_whatsapp_expiring(self):
        days = self.exp_spin.value(); today = datetime.now().date()
        rows = self.db_query(self.search.text().strip(), self.service_filter.currentText(), include_archived=self.archived_toggle.isChecked(), paid_filter=self.paid_filter.currentText())
        targets = [r for r in rows if (parse_date(r["end"]) - today).days <= days]
        if not targets: self.info("No expiring rows."); return
        sent, fail = 0, 0
        for r in targets:
            text = self._render_message(r); ok, _ = self._send_whatsapp(r.get("phone",""), text)
            sent += 1 if ok else 0; fail += 0 if ok else 1
        self.info(f"WhatsApp done. Sent: {sent}, Failed: {fail}")

    def send_whatsapp_custom(self):
        days, ok = get_int(self, "Custom remind", "Send to subscriptions with exactly N days left (1-30):", 2, 1, 30)
        if not ok: return
        today = datetime.now().date()
        rows = self.db_query(self.search.text().strip(), self.service_filter.currentText(), include_archived=self.archived_toggle.isChecked(), paid_filter=self.paid_filter.currentText())
        targets = [r for r in rows if (parse_date(r["end"]) - today).days == days]
        if not targets: self.info(f"No rows with exactly {days} day(s) remaining."); return
        sent, fail = 0, 0
        for r in targets:
            text = self._render_message(r); ok, _ = self._send_whatsapp(r.get("phone",""), text)
            sent += 1 if ok else 0; fail += 0 if ok else 1
        self.info(f"Manual WA {days}d: Sent {sent}, Failed {fail}")

    # -------- CSV / Backup / Services / Templates --------
    def export_csv(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export CSV", "", "CSV (*.csv)")
        if not path: return
        rows = self.db_query(self.search.text().strip(), self.service_filter.currentText(), include_archived=self.archived_toggle.isChecked(), paid_filter=self.paid_filter.currentText())
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["id","customer_name","phone","service","plan","start_date","end_date","price","status","days_left","tags","notes","payment_status","payment_date","payment_method"])
            today = datetime.now().date()
            for r in rows:
                days_left = (parse_date(r["end"]) - today).days
                w.writerow([r["id"], r["name"], r["phone"], r["service"], r["plan"], r["start"], r["end"], r["price"], r["status"], days_left, r.get("tags",""), r["notes"], r["payment_status"], r["payment_date"], r["payment_method"]])
        self.info("Exported.")

    def export_selected_csv(self):
        ids = self.selected_ids()
        if not ids: self.info("Select rows first"); return
        path, _ = QFileDialog.getSaveFileName(self, "Export selected", "", "CSV (*.csv)")
        if not path: return
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["id","customer_name","phone","service","plan","start_date","end_date","price","status","days_left","tags","notes","payment_status","payment_date","payment_method"])  # archived not included in export
            for sid in ids:
                for r in range(self.model.rowCount()):
                    if int(self.model.item(r,0).text())==sid:
                        w.writerow([self.model.item(r,c).text() for c in range(15)]); break
        self.info("Exported selected.")

    def export_expiring(self):
        days = self.exp_spin.value(); today = datetime.now().date()
        rows = self.db_query(self.search.text().strip(), self.service_filter.currentText(), include_archived=self.archived_toggle.isChecked(), paid_filter=self.paid_filter.currentText())
        rows = [r for r in rows if (parse_date(r["end"]) - today).days <= days]
        if not rows: self.info("No expiring rows"); return
        path, _ = QFileDialog.getSaveFileName(self, f"Export expiring ≤ {days}d", "", "CSV (*.csv)")
        if not path: return
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f); w.writerow(["id","customer_name","phone","service","plan","start_date","end_date","price","status","days_left","tags","notes","payment_status","payment_date","payment_method"])
            for r in rows: w.writerow([r["id"], r["name"], r["phone"], r["service"], r["plan"], r["start"], r["end"], r["price"], r["status"], r["days_left"], r.get("tags",""), r["notes"], r["payment_status"], r["payment_date"], r["payment_method"]])
        self.info(f"Exported {len(rows)} rows.")

    def import_csv(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import CSV (dedup)", "", "CSV (*.csv)")
        if not path: return
        mapping = {
            "customer_name": {"customer_name","name","fullname","full_name"},
            "phone": {"phone","mobile","tel"},
            "service": {"service","platform"},
            "plan": {"plan","pkg","package"},
            "start_date": {"start","start_date","begin"},
            "end_date": {"end","end_date","expiry","expires"},
            "price": {"price","amount","cost"},
            "notes": {"notes","note","comment"},
            "payment_status": {"payment_status","paid"},
            "payment_date": {"payment_date","paid_date"},
            "payment_method": {"payment_method","paid_by","method"},
        }
        def map_key(k):
            k=k.strip().lower()
            for tgt, keys in mapping.items():
                if k in keys: return tgt
            return None
        count_ins, count_upd = 0, 0
        with open(path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                d = {"customer_name":"", "phone":"", "service":"Other", "plan":"", "start_date":fmt_date(datetime.now().date()),
                     "end_date":fmt_date(datetime.now().date()+timedelta(days=DEFAULT_DAYS)), "price":None, "notes":"",
                     "payment_status":"Unpaid","payment_date":None,"payment_method":None}
                for k,v in row.items():
                    mk = map_key(k)
                    if not mk: continue
                    if mk in ("start_date","end_date","payment_date") and v:
                        v=v.strip()
                        try:
                            if "/" in v:
                                dd,mm,yy=v.split("/")
                                v=f"{yy}-{mm.zfill(2)}-{dd.zfill(2)}"
                        except: pass
                    d[mk] = v
                if not d["customer_name"]: continue
                try: d["price"] = float(d["price"]) if d["price"] not in (None,""," ") else None
                except: d["price"] = None
                mp = self.app_settings.get("master_pass","")
                d["notes"] = obfuscate(d["notes"], mp) if d["notes"] else ""

                con = sqlite3.connect(DB_FILE); cur = con.cursor()
                cur.execute("""SELECT id FROM subscriptions 
                               WHERE customer_name=? AND phone=? AND service=? 
                               ORDER BY id DESC LIMIT 1""",
                            (d["customer_name"], d["phone"], d["service"]))
                ex = cur.fetchone()
                if ex:
                    sid = ex[0]
                    cur.execute("""UPDATE subscriptions SET plan=?, start_date=?, end_date=?, price=?, notes=?, tags=?, 
                                   payment_status=?, payment_date=?, payment_method=? WHERE id=?""",
                                (d["plan"], d["start_date"], d["end_date"], d["price"], d["notes"], d.get("tags",""),
                                 d["payment_status"], d["payment_date"], d["payment_method"], sid))
                    count_upd += 1
                else:
                    cur.execute("""INSERT INTO subscriptions(customer_name,phone,service,plan,start_date,end_date,price,notes,tags,payment_status,payment_date,payment_method)
                                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                                (d["customer_name"], d["phone"], d["service"], d["plan"], d["start_date"], d["end_date"], d["price"], d["notes"], d.get("tags",""), d["payment_status"], d["payment_date"], d["payment_method"]))
                    count_ins += 1
                con.commit(); con.close()
        self.refresh(); self.info(f"Imported. Inserted: {count_ins}, Updated: {count_upd}")

    def backup_db(self):
        ts = datetime.now().strftime('%Y%m%d_%H%M%S')
        path, _ = QFileDialog.getSaveFileName(self, "Backup DB", os.path.join(app_data_dir(),"backups", f"subs_{ts}.db"), "DB (*.db)")
        if not path: return
        shutil.copy2(DB_FILE, path); self.info("Backup created.")
    def restore_db(self):
        path, _ = QFileDialog.getOpenFileName(self, "Restore DB", "", "DB (*.db)")
        if not path: return
        if QMessageBox.question(self, "Confirm", "Replace current database with selected file?")==QMessageBox.Yes:
            shutil.copy2(path, DB_FILE); self.refresh(); self.info("Database restored.")
    def auto_daily_backup(self):
        last = self.app_settings.get("last_backup",""); today = datetime.now().strftime("%Y-%m-%d")
        if last == today: return
        ts = datetime.now().strftime('%Y%m%d_%H%M'); dest = os.path.join(app_data_dir(),"backups", f"auto_{ts}.db")
        try:
            shutil.copy2(DB_FILE, dest); self.app_settings["last_backup"] = today; save_settings(self.app_settings)
            self.status_bar.setText(f"Auto-backup: {dest}")
        except Exception: pass

    def manage_services(self):
        lines = []
        for svc, p in self.presets.items():
            lines.append(f"{svc}|{p.get('plan','')}|{p.get('days',30)}|{p.get('price','')}")
        blob, ok = QInputBox.get_text(self, "Manage services",
                                      "Service|Plan|Days|Price (one per line)",
                                      "\n".join(lines))
        if not ok: return
        new={}
        for ln in blob.splitlines():
            parts=[x.strip() for x in ln.split("|")]
            if not parts or not parts[0]: continue
            plan = parts[1] if len(parts)>1 else ""
            try: days = int(parts[2]) if len(parts)>2 and parts[2] else 30
            except: days=30
            try: price = float(parts[3]) if len(parts)>3 and parts[3] else None
            except: price=None
            new[parts[0]]={"plan":plan,"days":days,"price":price}
        if new:
            self.presets=new; save_presets(self.presets)
            self.service.clear(); self.service.addItems([*self.presets.keys(), "Other"])
            self.service_filter.clear(); self.service_filter.addItems(["All", *self.presets.keys(), "Other"])
            while self.tabs.count() > 0: self.tabs.removeTab(0)
            self.tab_map.clear(); self._build_tabs(); self.tabs.setCurrentIndex(0)
            cont = QWidget(); lay = QHBoxLayout(cont); lay.addWidget(self.sidebar, 0); lay.addWidget(self.main, 1)
            self.tabs.widget(0).layout().addWidget(cont)
            self.info("Services updated.")

    def find_duplicates(self):
        rows = self.db_query("", "All", include_archived=self.archived_toggle.isChecked())
        key_to_rows = defaultdict(list)
        for r in rows:
            key = (r["name"].strip().lower(), r["phone"].strip(), r["service"].strip().lower())
            key_to_rows[key].append(r)
        dups = [v for v in key_to_rows.values() if len(v) > 1]
        if not dups:
            self.info("No duplicates found."); return
        lines=[]
        for group in dups:
            lines.append(f"{group[0]['name']} | {group[0]['phone']} | {group[0]['service']} -> {len(group)} entries")
        QMessageBox.information(self, "Duplicates", "\n".join(lines[:50]))

    def archive_expired(self):
        today = datetime.now().date()
        rows = self.db_query("", "All", include_archived=True)
        ids = [r["id"] for r in rows if (parse_date(r["end"]) - today).days < 0 and not r.get("archived",0)]
        if not ids:
            self.info("No expired rows to archive."); return
        if QMessageBox.question(self, "Archive expired", f"Archive {len(ids)} expired row(s)?")==QMessageBox.Yes:
            con = sqlite3.connect(DB_FILE); cur = con.cursor()
            for sid in ids:
                cur.execute("UPDATE subscriptions SET archived=1 WHERE id=?", (sid,))
            con.commit(); con.close(); self.refresh(); self.info(f"Archived {len(ids)} row(s)")

    def open_templates(self):
        keys = list(self.templates.keys())
        name, ok = QInputDialog.getItem(self, "Templates", "Select template:", keys, 0, False)
        if not ok: return
        body, ok2 = QInputDialog.getMultiLineText(self, "Edit template", f"{name} body:", self.templates.get(name,""))
        if ok2:
            self.templates[name] = body; save_templates(self.templates); self.info("Template saved.")

    def monthly_report(self):
        today = datetime.now(); y, m = today.year, today.month
        rows = self.db_query("", "All", include_archived=self.archived_toggle.isChecked(), paid_filter="Paid"); per_service = defaultdict(float); currency = self.app_settings.get("currency","USD")
        for r in rows:
            if r["payment_status"]!="Paid" or not r["payment_date"] or r["price"] is None: continue
            try: d = parse_date(r["payment_date"])
            except: continue
            if d.year==y and d.month==m: per_service[r["service"]] += float(r["price"])
        if not per_service: self.info("No paid entries this month."); return
        lines = [f"{svc}: {amt:.2f} {currency}" for svc, amt in sorted(per_service.items(), key=lambda x:-x[1])]
        QMessageBox.information(self, f"Monthly report {y}-{str(m).zfill(2)}", "\n".join(lines))

    def toggle_paid(self):
        ids = self.selected_ids()
        if not ids: self.info("Select one or more rows"); return
        r = self._row_dict_by_id(ids[0]); 
        if not r: return
        if r.get("payment_status","Unpaid")=="Paid":
            self.db_mark_unpaid(ids); self.refresh(); self.info("Marked as Unpaid."); return
        method, okm = QInputDialog.getText(self, "Payment method", "Method (Cash/Transfer/Card):", text="Cash")
        if not okm: return
        date_str = datetime.now().strftime("%Y-%m-%d"); self.db_mark_paid(ids, method, date_str); self.refresh(); self.info("Marked as Paid.")

    def batch_set_payment(self):
        ids = self.selected_ids()
        if not ids: self.info("Select one or more rows"); return
        method, okm = QInputDialog.getText(self, "Payment method", "Method (Cash/Transfer/Card):", text="Cash")
        if not okm: return
        date_str, okd = QInputDialog.getText(self, "Payment date", "YYYY-MM-DD:", text=datetime.now().strftime("%Y-%m-%d"))
        if not okd: return
        try:
            parse_date(date_str)
        except:
            self.info("Invalid date"); return
        self.db_mark_paid(ids, method, date_str); self.refresh(); self.info(f"Set Paid for {len(ids)} row(s)")

    def create_invoice_selected(self):
        sid = self.selected_id()
        if sid is None: self.info("Select a row first"); return
        row = self._row_dict_by_id(sid)
        if not row: self.info("Row not found"); return
        if row.get("payment_status","Unpaid")!="Paid":
            if QMessageBox.question(self, "Invoice", "This entry is Unpaid. Continue generating invoice?")!=QMessageBox.Yes:
                return
        path = self.generate_invoice_pdf(row)
        if path:
            self.info(f"Invoice saved:\n{path}")
            try: os.startfile(os.path.dirname(path))
            except: pass

    def generate_invoice_pdf(self, row):
        inv_dir = os.path.join(app_data_dir(),"invoices"); os.makedirs(inv_dir, exist_ok=True)
        app_name = self.app_settings.get("app_name","Subscription Manager"); currency = self.app_settings.get("currency","USD")
        inv_no = f"{datetime.now().strftime('%Y%m%d%H%M%S')}-{row['id']}"; filename = os.path.join(inv_dir, f"INV_{inv_no}.pdf")
        try:
            c = canvas.Canvas(filename, pagesize=A4); w,h = A4
            c.setFont("Helvetica-Bold", 18); c.drawString(40, h-60, app_name)
            c.setFont("Helvetica", 10); c.drawString(40, h-78, f"Invoice No: {inv_no}"); c.drawString(40, h-92, f"Date: {datetime.now().strftime('%Y-%m-%d')}")
            c.setFont("Helvetica-Bold", 12); c.drawString(40, h-130, "Bill To:")
            c.setFont("Helvetica", 12); c.drawString(40, h-148, f"Name: {row['name']}"); c.drawString(40, h-164, f"Phone: {row['phone']}")
            y = h-210; c.setFont("Helvetica-Bold", 12); c.drawString(40, y, "Service"); c.drawString(220, y, "Plan"); c.drawString(340, y, "Period"); c.drawString(500, y, "Price")
            c.setFont("Helvetica", 12); y -= 20; period = f"{row['start']} -> {row['end']}"; price_txt = f"{(row['price'] or 0):.2f} {currency}"
            c.drawString(40, y, row["service"]); c.drawString(220, y, row["plan"]); c.drawString(340, y, period); c.drawRightString(560, y, price_txt)
            y -= 40
            if row.get("notes"):
                c.setFont("Helvetica-Bold", 12); c.drawString(40, y, "Notes:"); c.setFont("Helvetica", 11); y -= 18; c.drawString(40, y, (row["notes"] or "")[:90])
            c.setFont("Helvetica-Oblique", 9); c.drawRightString(560, 40, "Thank you!"); c.showPage(); c.save(); return filename
        except Exception as e:
            QMessageBox.critical(self, "Invoice error", str(e)); return None

    def info(self, m): QMessageBox.information(self, "Info", m)

    # --------- Bulk Renew (المفقودة سابقًا) ---------
    def bulk_renew(self):
        days, ok = get_int(self, "Bulk renew", "Add days to end date (1-365):", 30, 1, 365)
        if not ok: return
        ids = self.selected_ids()
        if not ids:
            ids = []
            for r in range(self.proxy.rowCount()):
                src_row = self.proxy.mapToSource(self.proxy.index(r, 0)).row()
                try: ids.append(int(self.model.item(src_row, 0).text()))
                except: pass
        if not ids: self.info("No rows to renew."); return
        con = sqlite3.connect(DB_FILE); cur = con.cursor(); updated = 0
        for sid in ids:
            cur.execute("SELECT end_date FROM subscriptions WHERE id=?", (sid,)); row = cur.fetchone()
            if not row or not row[0]: continue
            try:
                new_end = parse_date(row[0]) + timedelta(days=days)
                cur.execute("UPDATE subscriptions SET end_date=? WHERE id=?", (fmt_date(new_end), sid)); updated += 1
            except Exception: continue
        con.commit(); con.close(); self.refresh(); self.info(f"Renewed {updated} row(s) by +{days} day(s).")

    # ---------- Quick ops & CRUD ----------
    def quick_add(self):
        try:
            self.end.setDate(self.start.date().addDays(30)); self.on_add()
        except Exception as e:
            QMessageBox.critical(self, "Quick add", str(e))
    def on_add(self):
        try:
            d = self.collect(); self.db_add(d); self.refresh(); self.clear_form(); self.info("Added.")
        except Exception as e:
            QMessageBox.critical(self, "Add error", str(e))
    def on_update(self):
        sid = self.selected_id()
        if sid is None: self.info("Select a row first"); return
        try:
            d = self.collect(); self.db_update(sid, d); self.refresh(); self.info("Updated.")
        except Exception as e:
            QMessageBox.critical(self, "Update error", str(e))
    def on_delete(self):
        sid = self.selected_id()
        if sid is None: self.info("Select row to delete."); return
        if QMessageBox.question(self, "Confirm", "Delete selected row?")==QMessageBox.Yes:
            self.db_delete(sid); self.refresh(); self.info("Deleted.")

# ---------------- main ----------------
def main():
    init_db()
    app = QApplication(sys.argv)
    settings = load_settings()
    if settings.get("theme","dark") == "light":
        apply_light(app)
    else:
        apply_dark(app)
    app.setStyleSheet(QSS)
    w = NEO(); w.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
