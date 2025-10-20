from __future__ import annotations

import csv, sqlite3
from datetime import timedelta
from typing import Dict, Any, List

from PySide6.QtCore import Qt, QDate, QSortFilterProxyModel, QTimer, Signal
from PySide6.QtGui import QStandardItemModel, QStandardItem, QColor, QAction, QKeySequence, QDoubleValidator
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLineEdit, QComboBox, QSpinBox,
    QTableView, QFrame, QLabel, QPushButton, QAbstractItemView, QSplitter,
    QDateEdit, QMessageBox, QMenu, QFileDialog, QCheckBox, QSizePolicy,
    QScrollArea, QHeaderView, QInputDialog
)

from utils import (
    db_query, load_settings, save_settings, load_presets,
    db_add, db_update, db_delete, db_mark_paid, db_mark_unpaid,
    generate_invoice_pdf, open_wa, DB_FILE, parse_date, fmt_date
)

SERVICES = ["Netflix","Shahid","OSN","Disney+","BeIN","Prime Video","Apple TV+","Other"]


def polish_table(tbl: QTableView):
    vh = tbl.verticalHeader(); hh = tbl.horizontalHeader()
    vh.setDefaultSectionSize(36)
    tbl.setAlternatingRowColors(True)
    tbl.setSelectionBehavior(QAbstractItemView.SelectRows)
    tbl.setSelectionMode(QAbstractItemView.ExtendedSelection)
    tbl.setEditTriggers(QAbstractItemView.NoEditTriggers)
    tbl.setSortingEnabled(True)
    hh.setStretchLastSection(False); hh.setDefaultSectionSize(140); hh.setMinimumSectionSize(90)
    hh.setSectionResizeMode(QHeaderView.Interactive)
    sizes = [70,180,140,130,140,115,115,110,110,95,160,260,95,115,115]
    for i,w in enumerate(sizes):
        if i < tbl.model().columnCount():
            hh.resizeSection(i,w)

def pill_button(text: str, obj: str|None=None, accent=False) -> QPushButton:
    b = QPushButton(text)
    if obj: b.setObjectName(obj)
    if accent: b.setObjectName("Primary")
    b.setMinimumHeight(36)
    b.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
    return b

def section_card(title: str) -> QFrame:
    card = QFrame(); card.setObjectName("Card")
    card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
    v = QVBoxLayout(card); v.setContentsMargins(12,12,12,12); v.setSpacing(8)
    h = QLabel(title); h.setProperty("heading", True)
    v.addWidget(h)
    return card


class SubscriptionsPage(QWidget):
    changed = Signal()

    def __init__(self):
        super().__init__()
        # خلفية مصمتة
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setAutoFillBackground(True)

        self.app_settings = load_settings()
        self.presets = load_presets()

        root = QVBoxLayout(self)
        splitter = QSplitter(Qt.Horizontal); splitter.setHandleWidth(4)
        root.addWidget(splitter, 1)

        # ---------- Left quick actions ----------
        side = section_card("Quick actions")
        sv = side.layout()
        self.btn_bulk30      = pill_button("Bulk renew  +30d", "Warning")
        self.btn_toggle_paid = pill_button("Toggle Paid")
        self.btn_invoice     = pill_button("Invoice PDF (selected)")
        self.btn_wa          = pill_button("Send WA (selected)", "Primary")
        self.btn_export      = pill_button("Export CSV (visible)")
        self.btn_delete      = pill_button("Delete selected", "Danger")
        for b in (self.btn_bulk30,self.btn_toggle_paid,self.btn_invoice,self.btn_wa,self.btn_export,self.btn_delete):
            sv.addWidget(b)
        sv.addStretch(1)

        # ---------- Right column (scrollable) ----------
        right_container = QWidget(); right_container.setAttribute(Qt.WA_StyledBackground, True); right_container.setAutoFillBackground(True)
        right = QVBoxLayout(right_container); right.setSpacing(10)

        # Preset
        preset = section_card("Preset")
        pv = preset.layout()
        p_row = QHBoxLayout()
        self.preset_combo = QComboBox(); self._reload_presets_combo()
        self.btn_apply_preset = pill_button("Apply preset", "Primary", accent=True)
        self.btn_bulk_apply_preset = pill_button("Bulk → Apply to selected")
        p_row.addWidget(QLabel("Preset:")); p_row.addWidget(self.preset_combo, 1)
        p_row.addWidget(self.btn_apply_preset); p_row.addWidget(self.btn_bulk_apply_preset)
        pv.addLayout(p_row)

        # Filters
        filters = section_card("Filters")
        fv = filters.layout()
        row = QHBoxLayout()
        self.search = QLineEdit(); self.search.setPlaceholderText("Search: name / phone / notes")
        self.service_filter = QComboBox(); self.service_filter.addItems(["All", *SERVICES])
        self.status_filter  = QComboBox(); self.status_filter.addItems(["All","Active","Soon","Expired"])
        self.paid_filter    = QComboBox(); self.paid_filter.addItems(["Any","Paid","Unpaid"])
        self.tag_filter = QLineEdit(); self.tag_filter.setPlaceholderText("Tags: tag1,tag2")
        default_days = int(self.app_settings.get("saved_days", 365) or 365)
        self.days_spin = QSpinBox(); self.days_spin.setRange(1, 365); self.days_spin.setValue(default_days)
        self.btn_apply = pill_button("Apply ▶", "Primary", accent=True)
        for w in (self.search,self.service_filter,self.status_filter,self.paid_filter,self.tag_filter,QLabel("≤ days"),self.days_spin,self.btn_apply):
            row.addWidget(w)
        fv.addLayout(row)

        # Form
        form = section_card("Subscription form")
        fl = form.layout()
        r1 = QHBoxLayout()
        self.name=QLineEdit(); self.name.setPlaceholderText("Full name")
        self.phone=QLineEdit(); self.phone.setPlaceholderText("Phone")
        self.service=QComboBox(); self.service.addItems(SERVICES)
        self.plan=QLineEdit(); self.plan.setPlaceholderText("Plan")
        self.price=QLineEdit(); self.price.setPlaceholderText("Price"); self.price.setValidator(QDoubleValidator(0.0, 1e9, 2, self))
        for w in (self.name,self.phone,self.service,self.plan,self.price): r1.addWidget(w)
        fl.addLayout(r1)

        r2 = QHBoxLayout()
        self.start=QDateEdit(); self.start.setDisplayFormat("yyyy-MM-dd"); self.start.setDate(QDate.currentDate())
        self.duration=QSpinBox(); self.duration.setRange(1,365); self.duration.setValue(30)
        self.end=QDateEdit(); self.end.setDisplayFormat("yyyy-MM-dd"); self.end.setDate(QDate.currentDate().addDays(30))
        self.tags=QLineEdit(); self.tags.setPlaceholderText("Tags (comma separated)")
        self.notes=QLineEdit(); self.notes.setPlaceholderText("Notes")
        calc_btn = pill_button("Calculate end"); calc_btn.clicked.connect(self.calc_end)
        for w in (self.start,self.duration,self.end,calc_btn,self.tags,self.notes): r2.addWidget(w)
        fl.addLayout(r2)

        r3 = QHBoxLayout()
        self.auto_chk = QCheckBox("Auto-renew")
        self.auto_days = QSpinBox(); self.auto_days.setRange(0,365); self.auto_days.setValue(30)
        r3.addWidget(self.auto_chk); r3.addWidget(QLabel("Every (days):")); r3.addWidget(self.auto_days); r3.addStretch(1)
        fl.addLayout(r3)

        # Actions under form
        actions = QHBoxLayout()
        self.btn_add       = pill_button("➕ Add", "Success")
        self.btn_update    = pill_button("✏️ Update selected", "Primary", accent=True)
        self.btn_delete_row= pill_button("🗑 Delete selected", "Danger")
        self.btn_clear     = pill_button("🧹 Clear form")
        self.btn_quick     = pill_button("⚡ Quick +30d", "Warning")
        for b in (self.btn_add,self.btn_update,self.btn_delete_row,self.btn_clear,self.btn_quick): actions.addWidget(b)
        fl.addLayout(actions)

        # Bulk actions
        bulk = section_card("Bulk actions")
        bl = bulk.layout()
        b_row = QHBoxLayout()
        self.btn_sel_all   = pill_button("Select all")
        self.btn_sel_none  = pill_button("Clear selection")
        self.btn_bulk_days = pill_button("Bulk renew (custom)", "Warning")
        self.btn_paid      = pill_button("Bulk → Paid")
        self.btn_unpaid    = pill_button("Bulk → Unpaid")
        self.btn_wa_bulk   = pill_button("Bulk WhatsApp", "Primary", accent=True)
        self.btn_inv_bulk  = pill_button("Bulk Invoice PDFs")
        for b in (self.btn_sel_all,self.btn_sel_none,self.btn_bulk_days,self.btn_paid,self.btn_unpaid,self.btn_wa_bulk,self.btn_inv_bulk):
            b_row.addWidget(b)
        b_row.addStretch(1); bl.addLayout(b_row)

        # Table
        table_card = section_card("Subscriptions")
        tv = table_card.layout()
        self.model = QStandardItemModel(0, 15)
        self.model.setHorizontalHeaderLabels(["ID","Name","Phone","Service","Plan","Start","End","Price","Status","Days left","Tags","Notes","Paid","Paid date","Method"])
        self.proxy = QSortFilterProxyModel(); self.proxy.setSourceModel(self.model)
        self.proxy.setFilterCaseSensitivity(Qt.CaseInsensitive); self.proxy.setDynamicSortFilter(True)
        self.table = QTableView(); self.table.setModel(self.proxy)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.open_context_menu)
        self.table.doubleClicked.connect(self.fill_from_row)
        self.table.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        polish_table(self.table)
        tv.addWidget(self.table)

        # Status bar
        self.status = QLabel("Ready")
        s_card = QFrame(); s_card.setObjectName("Card")
        sv2 = QHBoxLayout(s_card); sv2.setContentsMargins(12, 8, 12, 8); sv2.addWidget(self.status)

        # pack → scroll
        for w in (preset, filters, form, bulk, table_card, s_card): right.addWidget(w)
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(right_container)

        splitter.addWidget(side)
        splitter.addWidget(scroll)
        splitter.setSizes([260, 980])

        # ---------- Events ----------
        self.btn_bulk30.clicked.connect(self._bulk_renew_30)
        self.btn_toggle_paid.clicked.connect(self.toggle_paid)
        self.btn_invoice.clicked.connect(self.invoice_selected)
        self.btn_wa.clicked.connect(self.send_wa_selected)
        self.btn_export.clicked.connect(self.export_visible)
        self.btn_delete.clicked.connect(self.on_delete)

        self.btn_sel_all.clicked.connect(self.table.selectAll)
        self.btn_sel_none.clicked.connect(lambda: self.table.clearSelection())
        self.btn_bulk_days.clicked.connect(self.bulk_renew_custom)
        self.btn_paid.clicked.connect(self.bulk_mark_paid)
        self.btn_unpaid.clicked.connect(self.bulk_mark_unpaid)
        self.btn_wa_bulk.clicked.connect(self.bulk_send_wa)
        self.btn_inv_bulk.clicked.connect(self.bulk_invoices)

        self.btn_add.clicked.connect(self.on_add)
        self.btn_update.clicked.connect(self.on_update)
        self.btn_delete_row.clicked.connect(self.on_delete)
        self.btn_clear.clicked.connect(self.clear_form)
        self.btn_quick.clicked.connect(self.quick_add)

        # Filters + shortcuts
        self._debounce = QTimer(self); self._debounce.setSingleShot(True); self._debounce.setInterval(280)
        self.search.textChanged.connect(self._debounce.start); self._debounce.timeout.connect(self.refresh)
        self.service_filter.currentTextChanged.connect(self.refresh)
        self.status_filter.currentTextChanged.connect(self.refresh)
        self.paid_filter.currentTextChanged.connect(self.refresh)
        self.tag_filter.textChanged.connect(self.refresh)
        self.days_spin.valueChanged.connect(self.refresh)
        self.btn_apply.clicked.connect(self.refresh)

        # اختصارات (بدون parent مكرر)
        self.act_refresh = QAction("Refresh", self); self.act_refresh.setShortcut(QKeySequence(Qt.Key_F5)); self.act_refresh.triggered.connect(self.refresh)
        self.act_delete  = QAction("Delete", self);  self.act_delete.setShortcut(QKeySequence(Qt.Key_Delete)); self.act_delete.triggered.connect(self.on_delete)
        self.act_export  = QAction("ExportCSV", self); self.act_export.setShortcut(QKeySequence("Ctrl+E")); self.act_export.triggered.connect(self.export_visible)
        self.act_focus   = QAction("Focus Search", self); self.act_focus.setShortcut(QKeySequence("Ctrl+F")); self.act_focus.triggered.connect(self.search.setFocus)
        self.act_new     = QAction("New (focus name)", self); self.act_new.setShortcut(QKeySequence("Ctrl+N")); self.act_new.triggered.connect(self.name.setFocus)
        for a in (self.act_refresh, self.act_delete, self.act_export, self.act_focus, self.act_new):
            a.setShortcutContext(Qt.WidgetWithChildrenShortcut)
            self.addAction(a)

        # selection counter + recompute end
        self.table.selectionModel().selectionChanged.connect(self._update_selected_count)
        self.start.dateChanged.connect(lambda *_: self.calc_end())
        self.duration.valueChanged.connect(lambda *_: self.calc_end())

        # presets
        self.btn_apply_preset.clicked.connect(self.apply_preset_to_form)
        self.btn_bulk_apply_preset.clicked.connect(self.bulk_apply_preset_to_selected)

        self._apply_saved_filters()
        self.refresh()

    # ===== public for TopBar quick search =====
    def set_search(self, text: str):
        self.search.setText(text or ""); self.refresh()

    # ===== Presets =====
    def _reload_presets_combo(self):
        self.preset_combo.clear()
        keys = list(self.presets.keys()); keys.sort(key=lambda x: x.lower())
        self.preset_combo.addItems(keys)

    def _current_preset(self) -> Dict[str, Any]:
        svc = self.preset_combo.currentText().strip()
        p = self.presets.get(svc, {}) or {}
        return {"service": svc or "Other", "plan": p.get("plan",""), "days": int(p.get("days",30) or 30), "price": p.get("price", None)}

    def apply_preset_to_form(self):
        p = self._current_preset()
        idx = self.service.findText(p["service"]); self.service.setCurrentIndex(idx if idx != -1 else self.service.findText("Other"))
        self.plan.setText(str(p["plan"] or ""))
        if p["price"] is None: self.price.clear()
        else:
            try: self.price.setText(f"{float(p['price']):.2f}")
            except: self.price.setText(str(p["price"]))
        self.duration.setValue(int(p["days"] or 30)); self.calc_end()
        self._toast("Preset applied to form.", "success")

    def bulk_apply_preset_to_selected(self):
        ids = self.selected_ids()
        if not ids: self._toast("Select rows first"); return
        p = self._current_preset()
        con = sqlite3.connect(DB_FILE); cur = con.cursor(); updated = 0
        for sid in ids:
            cur.execute("SELECT start_date FROM subscriptions WHERE id=?", (sid,))
            r = cur.fetchone()
            if not r: continue
            try: start_d = parse_date(r[0])
            except Exception:
                from datetime import datetime; start_d = datetime.now().date()
            new_end = start_d + timedelta(days=int(p["days"] or 30))
            price_val = None
            if p["price"] is not None:
                try: price_val = float(p["price"])
                except: price_val = None
            cur.execute("""UPDATE subscriptions SET service=?, plan=?, price=?, end_date=? WHERE id=?""",
                        (p["service"], str(p["plan"] or ""), price_val, fmt_date(new_end), sid))
            updated += 1
        con.commit(); con.close()
        self.refresh(); self._toast(f"Applied preset to {updated} row(s).", "success")

    # ===== Filters persist =====
    def _apply_saved_filters(self):
        self.search.setText(self.app_settings.get("saved_search",""))
        for w, key in ((self.service_filter,"saved_service"),(self.status_filter,"saved_status"),(self.paid_filter,"saved_paid")):
            txt = self.app_settings.get(key, w.currentText()); i = w.findText(txt)
            if i != -1: w.setCurrentIndex(i)

    # ===== Form helpers =====
    def calc_end(self): self.end.setDate(self.start.date().addDays(int(self.duration.value())))
    def _parse_price(self): 
        t = self.price.text().strip()
        return float(t) if t else None

    def collect(self):
        n = self.name.text().strip()
        if not n: raise ValueError("Name is required")
        s = self.service.currentText().strip()
        st = self.start.date().toPython(); en = self.end.date().toPython()
        if en < st: raise ValueError("End date must be after start date")
        tags = ",".join([t.strip() for t in (self.tags.text().split(",") if self.tags.text().strip() else []) if t.strip()])
        auto_days = int(self.auto_days.value() or 0) if self.auto_chk.isChecked() else 0
        return {"customer_name": n, "phone": self.phone.text().strip(), "service": s, "plan": self.plan.text().strip(),
                "start_date": st.strftime("%Y-%m-%d"), "end_date": en.strftime("%Y-%m-%d"),
                "price": self._parse_price(), "notes": self.notes.text().strip(),
                "tags": tags, "auto_renew_days": auto_days}

    def clear_form(self):
        self.name.clear(); self.phone.clear(); self.plan.clear(); self.price.clear(); self.notes.clear(); self.tags.clear()
        self.service.setCurrentIndex(0); self.start.setDate(QDate.currentDate()); self.duration.setValue(30)
        self.end.setDate(QDate.currentDate().addDays(30)); self.auto_chk.setChecked(False); self.auto_days.setValue(30)

    # ===== Selection helpers =====
    def selected_id(self):
        if not self.table.selectionModel(): return None
        idxs = self.table.selectionModel().selectedRows()
        if not idxs: return None
        src = self.proxy.mapToSource(idxs[0]).row()
        return int(self.model.item(src, 0).text())

    def selected_ids(self) -> List[int]:
        ids: List[int] = []
        if not self.table.selectionModel(): return ids
        for idx in self.table.selectionModel().selectedRows():
            r = self.proxy.mapToSource(idx).row()
            try: ids.append(int(self.model.item(r, 0).text()))
            except: pass
        return ids

    def _row_dict_by_id(self, sid):
        for r in range(self.model.rowCount()):
            try:
                if int(self.model.item(r, 0).text()) != sid: continue
            except Exception:
                continue
            price_txt = self.model.item(r, 7).text()
            try: price = float(price_txt.split(" ")[0]) if price_txt else None
            except: price = None
            return {"id": sid, "name": self.model.item(r,1).text(), "phone": self.model.item(r,2).text(),
                    "service": self.model.item(r,3).text(), "plan": self.model.item(r,4).text(),
                    "start": self.model.item(r,5).text(), "end": self.model.item(r,6).text(), "price": price}
        return None

    def fill_from_row(self, *_):
        sid = self.selected_id()
        if sid is None: return
        for r in range(self.model.rowCount()):
            try:
                if int(self.model.item(r, 0).text()) != sid: continue
            except Exception:
                continue
            self.name.setText(self.model.item(r,1).text())
            self.phone.setText(self.model.item(r,2).text())
            self.service.setCurrentText(self.model.item(r,3).text())
            self.plan.setText(self.model.item(r,4).text())
            self.start.setDate(QDate.fromString(self.model.item(r,5).text(),"yyyy-MM-dd"))
            self.end.setDate(QDate.fromString(self.model.item(r,6).text(),"yyyy-MM-dd"))
            price_disp = self.model.item(r,7).text(); self.price.setText(price_disp.split(" ")[0] if price_disp else "")
            self.tags.setText(self.model.item(r,10).text())
            self.notes.setText(self.model.item(r,11).text())
            break

    # ===== Context menu / actions =====
    def open_context_menu(self, pos):
        m = QMenu(self)
        m.addAction("Renew +7 days", lambda: self.context_renew(7))
        m.addAction("Renew +30 days", lambda: self.context_renew(30))
        m.addAction("Renew +90 days", lambda: self.context_renew(90))
        m.addSeparator()
        m.addAction("Invoice PDF (selected)", self.invoice_selected)
        m.addAction("Send WA (selected)", self.send_wa_selected)
        m.addSeparator()
        m.addAction("Export visible CSV", self.export_visible)
        m.exec(self.table.viewport().mapToGlobal(pos))

    def quick_add(self):
        try: self.end.setDate(self.start.date().addDays(30)); self.on_add()
        except Exception as e: self._toast(str(e), "error")

    def on_add(self):
        try:
            d = self.collect(); db_add(d); self.refresh(); self.clear_form()
            self._toast("Added.", "success"); self.changed.emit()
        except Exception as e:
            self._toast(str(e), "error")

    def on_update(self):
        sid = self.selected_id()
        if sid is None: self._toast("Select a row first","warning"); return
        try:
            d = self.collect(); db_update(sid,d); self.refresh()
            self._toast("Updated.","success"); self.changed.emit()
        except Exception as e:
            self._toast(str(e), "error")

    def on_delete(self):
        sid = self.selected_id()
        if sid is None: self._toast("Select row to delete.","warning"); return
        if QMessageBox.question(self,"Confirm","Delete selected row?")==QMessageBox.Yes:
            db_delete(sid); self.refresh(); self._toast("Deleted.","success"); self.changed.emit()

    def _bulk_renew_30(self): self.context_renew(30)

    def context_renew(self, days):
        ids = self.selected_ids()
        if not ids: self._toast("Select rows first","warning"); return
        con = sqlite3.connect(DB_FILE); cur = con.cursor()
        for sid in ids:
            cur.execute("SELECT end_date FROM subscriptions WHERE id=?", (sid,))
            r = cur.fetchone()
            if not r: continue
            nd = parse_date(r[0]) + timedelta(days=days)
            cur.execute("UPDATE subscriptions SET end_date=? WHERE id=?", (fmt_date(nd), sid))
        con.commit(); con.close()
        self.refresh(); self._toast(f"Renewed {len(ids)} row(s) +{days}d","success")

    def bulk_renew_custom(self):
        ids = self.selected_ids()
        if not ids: self._toast("Select rows first","warning"); return
        days, ok = QInputDialog.getInt(self,"Bulk renew","Add days:",30,1,365,1)
        if not ok: return
        self.context_renew(days)

    def toggle_paid(self):
        ids = self.selected_ids()
        if not ids: self._toast("Select one or more rows","warning"); return
        sel = self.table.selectionModel().selectedRows(); r0 = self.proxy.mapToSource(sel[0]).row()
        paid_txt = self.model.item(r0, 12).text()
        if paid_txt == "Paid":
            db_mark_unpaid(ids); self.refresh(); self._toast("Marked as Unpaid.","success")
        else:
            method, okm = QInputDialog.getText(self,"Payment method","Method (Cash/Transfer/Card):",text="Cash")
            if not okm: return
            date_str = QDate.currentDate().toString("yyyy-MM-dd")
            db_mark_paid(ids, method, date_str); self.refresh(); self._toast("Marked as Paid.","success")

    def bulk_mark_paid(self):
        ids = self.selected_ids()
        if not ids: self._toast("Select one or more rows","warning"); return
        method, okm = QInputDialog.getText(self,"Payment method","Method (Cash/Transfer/Card):",text="Cash")
        if not okm: return
        date_str = QDate.currentDate().toString("yyyy-MM-dd")
        db_mark_paid(ids, method, date_str); self.refresh(); self._toast(f"Marked {len(ids)} row(s) as Paid.","success")

    def bulk_mark_unpaid(self):
        ids = self.selected_ids()
        if not ids: self._toast("Select one or more rows","warning"); return
        db_mark_unpaid(ids); self.refresh(); self._toast(f"Marked {len(ids)} row(s) as Unpaid.","success")

    def bulk_send_wa(self):
        ids = self.selected_ids()
        if not ids: self._toast("Select rows first","warning"); return
        currency = self.app_settings.get("currency","USD"); cc = self.app_settings.get("default_country_code","+961")
        cnt = 0
        for sid in ids:
            row = self._row_dict_by_id(sid)
            if not row: continue
            price_part = f" for {row['price']:.2f} {currency}" if isinstance(row["price"], (int,float)) else ""
            text = f"Hello {row['name']}, reminder: your {row['service']} ({row['plan']}) ends on {row['end']}. Renew now{price_part}."
            if open_wa(text, row["phone"], cc): cnt += 1
        self._toast(f"Opened WhatsApp for {cnt} row(s).","success")

    def bulk_invoices(self):
        ids = self.selected_ids()
        if not ids: self._toast("Select rows first","warning"); return
        app_name = self.app_settings.get("app_name","Subscription Manager"); currency = self.app_settings.get("currency","USD")
        cnt = 0
        for sid in ids:
            row = self._row_dict_by_id(sid)
            if not row: continue
            try: generate_invoice_pdf(row, app_name, currency); cnt += 1
            except Exception: pass
        self._toast(f"Generated {cnt} invoice PDF(s).","success")

    def invoice_selected(self):
        sid = self.selected_id()
        if sid is None: self._toast("Select a row first","warning"); return
        row = self._row_dict_by_id(sid)
        if not row: self._toast("Row not found","warning"); return
        path = generate_invoice_pdf(row, self.app_settings.get("app_name","Subscription Manager"), self.app_settings.get("currency","USD"))
        self._toast(f"Invoice saved:\n{path}","success")

    def send_wa_selected(self):
        sid = self.selected_id()
        if sid is None: self._toast("Select a row first","warning"); return
        row = self._row_dict_by_id(sid)
        if not row: return
        currency = self.app_settings.get("currency","USD")
        price_part = f" for {row['price']:.2f} {currency}" if isinstance(row["price"], (int,float)) else ""
        text = f"Hello {row['name']}, reminder: your {row['service']} ({row['plan']}) ends on {row['end']}. Renew now{price_part}."
        ok = open_wa(text, row["phone"], self.app_settings.get("default_country_code","+961"))
        if not ok: self._toast("Invalid phone","warning")

    def export_visible(self):
        path, _ = QFileDialog.getSaveFileName(self,"Export CSV (visible rows)","","CSV (*.csv)")
        if not path: return
        with open(path,"w",newline="",encoding="utf-8-sig") as f:
            w = csv.writer(f)
            hdr=[self.model.headerData(c,Qt.Horizontal) for c in range(self.model.columnCount())]; w.writerow(hdr)
            for r in range(self.proxy.rowCount()):
                src_row = self.proxy.mapToSource(self.proxy.index(r,0)).row()
                w.writerow([self.model.item(src_row,c).text() for c in range(self.model.columnCount())])
        self._toast(f"Exported to {path}","success")

    # ===== Refresh / toast =====
    def refresh(self):
        search=self.search.text().strip(); svc=self.service_filter.currentText()
        status=self.status_filter.currentText(); paid=self.paid_filter.currentText()
        tags=self.tag_filter.text().strip()
        rows = db_query(search, svc, include_archived=False, paid_filter=paid, tag_query=tags)
        if status!="All": rows = [r for r in rows if r["status"]==status]
        max_days = int(self.days_spin.value() or 365)
        if max_days < 365: rows = [r for r in rows if r["days_left"]<=max_days or r["status"]=="Expired"]

        self.model.removeRows(0, self.model.rowCount())
        currency = self.app_settings.get("currency","USD")
        for r in rows:
            price_disp = "" if r["price"] is None else f"{float(r['price']):.2f} {currency}"
            vals=[r["id"],r["name"],r["phone"],r["service"],r["plan"],r["start"],r["end"],price_disp,
                  r["status"],r["days_left"],r.get("tags",""),r["notes"],r["payment_status"],r["payment_date"],r["payment_method"]]
            items=[QStandardItem(str(v)) for v in vals]
            for it in items: it.setEditable(False)
            bg=None
            if r["status"]=="Soon":    bg=QColor("#fff7d6")
            elif r["status"]=="Expired": bg=QColor("#ffe3e3")
            if bg:
                for it in items: it.setBackground(bg)
            self.model.appendRow(items)

        self.app_settings.update({"saved_search":search,"saved_service":svc,"saved_status":status,"saved_paid":paid,"saved_days":max_days})
        save_settings(self.app_settings)
        self._update_selected_count()

    def _update_selected_count(self):
        sel = len(self.table.selectionModel().selectedRows()) if self.table.selectionModel() else 0
        rows_count = self.model.rowCount()
        self.status.setStyleSheet("color: #607086;")
        self.status.setText(f"Rows: {rows_count} | Selected: {sel}")

    def _toast(self, msg: str, kind: str="info"):
        pal = {"info":"#607086","success":"#19c27f","warning":"#f2a34a","error":"#e65050"}
        self.status.setStyleSheet(f"color: {pal.get(kind,'#607086')};")
        self.status.setText(msg)
        QTimer.singleShot(2600, lambda: self.status.setStyleSheet("color: #607086;"))
