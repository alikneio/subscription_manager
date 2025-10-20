from __future__ import annotations
from typing import Dict, Any, Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QDoubleValidator
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QGridLayout, QLabel, QRadioButton,
    QDoubleSpinBox, QHBoxLayout, QPushButton, QFrame, QWidget
)


class PriceDialog(QDialog):
    """
    Price/Quantity picker dialog.

    Expects product dict with (optional) keys:
      - "sku", "name", "stock"
      - "price_retail", "price_wholesale", "price_special"
      - optionally "currency" (default "USD")

    Usage:
        result = PriceDialog.run(product, parent)
        if result is not None:
            # result -> {"unit","qty","unit_price","line_total"}
    """

    # -------- convenience --------
    @staticmethod
    def run(product: Dict[str, Any], parent: Optional[QWidget] = None) -> Optional[Dict[str, float]]:
        dlg = PriceDialog(product, parent)
        ok = dlg.exec() == QDialog.Accepted
        return dlg.result if ok else None

    # -------- UI --------
    def __init__(self, product: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Choose price / quantity")
        self.setModal(True)
        self.resize(560, 300)
        self.setAttribute(Qt.WA_StyledBackground, True)

        # ---- product fields (robust coercion) ----
        p = product or {}
        self.product = p
        self.currency = str(p.get("currency") or "USD")

        name = str(p.get("name") or "(Item)")
        sku = str(p.get("sku") or "")
        stock = self._num(p.get("stock"), 0.0)

        retail = self._num(p.get("price_retail"), 0.0)
        wholesale = self._num(p.get("price_wholesale"), 0.0)
        special = self._num(p.get("price_special"), 0.0)

        # dialog layout
        root = QVBoxLayout(self)
        root.setSpacing(10)

        # ---------- Header ----------
        head = QFrame()
        head.setObjectName("Card")
        hv = QGridLayout(head)
        hv.setContentsMargins(12, 10, 12, 10)
        title = QLabel(name)
        title.setProperty("heading", True)
        sub = QLabel(f"SKU: {sku or '-'}")
        sub.setProperty("muted", True)
        stock_lbl = QLabel(f"Stock: {self._fmt_qty(stock)}")
        stock_lbl.setProperty("muted", True)
        hv.addWidget(title, 0, 0, 1, 2)
        hv.addWidget(sub, 1, 0)
        hv.addWidget(stock_lbl, 1, 1, Qt.AlignRight)
        root.addWidget(head)

        # ---------- Body ----------
        body = QGridLayout()
        body.setHorizontalSpacing(14)
        body.setVerticalSpacing(8)

        # price choices
        self.rb_retail = QRadioButton(f"Retail ({self.currency})")
        self.rb_wholesale = QRadioButton(f"Wholesale ({self.currency})")
        self.rb_special = QRadioButton(f"Special ({self.currency})")

        self.sp_retail = self._money_spin(retail)
        self.sp_wholesale = self._money_spin(wholesale)
        self.sp_special = self._money_spin(special)

        # disable radio if price is zero/absent
        self.rb_retail.setEnabled(retail > 0)
        self.rb_wholesale.setEnabled(wholesale > 0)
        self.rb_special.setEnabled(special > 0)

        # default selection preference
        if wholesale > 0:
            self.rb_wholesale.setChecked(True)
        elif retail > 0:
            self.rb_retail.setChecked(True)
        elif special > 0:
            self.rb_special.setChecked(True)
        else:
            # all zero → enable retail as editable and pick it
            self.rb_retail.setEnabled(True)
            self.rb_retail.setChecked(True)

        body.addWidget(self.rb_retail, 0, 0)
        body.addWidget(self.sp_retail, 0, 1)
        body.addWidget(self.rb_wholesale, 1, 0)
        body.addWidget(self.sp_wholesale, 1, 1)
        body.addWidget(self.rb_special, 2, 0)
        body.addWidget(self.sp_special, 2, 1)

        # qty / unit price / total
        self.qty = QDoubleSpinBox()
        self.qty.setDecimals(3)
        self.qty.setRange(0.001, 1_000_000)
        self.qty.setSingleStep(1.000)
        self.qty.setValue(1.000)

        self.unit_price = self._money_spin(0)
        self.line_total = QLabel("0.00")
        self.line_total.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        # hints (discount/markup & stock warning)
        self.hint_price_change = QLabel("")   # shows -%/+%
        self.hint_price_change.setProperty("muted", True)
        self.hint_stock = QLabel("")          # shows stock exceeded
        self.hint_stock.setStyleSheet("color:#C0392B;")  # soft red

        body.addWidget(QLabel("Qty:"), 3, 0)
        body.addWidget(self.qty, 3, 1)
        body.addWidget(QLabel("Unit price:"), 4, 0)
        body.addWidget(self.unit_price, 4, 1)
        body.addWidget(QLabel("Line total:"), 5, 0)
        body.addWidget(self.line_total, 5, 1)
        body.addWidget(self.hint_price_change, 6, 0, 1, 2)
        body.addWidget(self.hint_stock, 7, 0, 1, 2)

        root.addLayout(body)

        # ---------- Footer ----------
        bar = QHBoxLayout()
        bar.addStretch(1)
        self.btn_cancel = QPushButton("Cancel")
        self.btn_add = QPushButton("Add")
        self.btn_add.setObjectName("Primary")
        self.btn_add.setDefault(True)
        bar.addWidget(self.btn_cancel)
        bar.addWidget(self.btn_add)
        root.addLayout(bar)

        # ---------- Signals ----------
        self.qty.valueChanged.connect(self._recalc)
        self.sp_retail.valueChanged.connect(self._sync)
        self.sp_wholesale.valueChanged.connect(self._sync)
        self.sp_special.valueChanged.connect(self._sync)

        self.rb_retail.toggled.connect(self._sync)
        self.rb_wholesale.toggled.connect(self._sync)
        self.rb_special.toggled.connect(self._sync)

        self.unit_price.valueChanged.connect(self._recalc)

        self.btn_cancel.clicked.connect(self.reject)
        self.btn_add.clicked.connect(self._accept)

        # keep for validation
        self._stock = stock

        # initial sync
        self._sync()

        # keyboard: Esc cancel / Enter accept already handled by default button
        self.btn_add.setAutoDefault(True)
        self.btn_add.setDefault(True)

    # -------- Helpers --------
    @staticmethod
    def _num(v: Any, default: float = 0.0) -> float:
        try:
            return float(v if v not in (None, "") else default)
        except Exception:
            return float(default)

    @staticmethod
    def _fmt_qty(v: float) -> str:
        # nice formatting for quantities like 10 / 10.5 / 10.050
        if abs(v - int(v)) < 1e-9:
            return f"{int(v)}"
        return f"{v:.3f}".rstrip("0").rstrip(".")

    def _money_spin(self, val: float) -> QDoubleSpinBox:
        sp = QDoubleSpinBox()
        sp.setDecimals(3)
        sp.setRange(0, 1_000_000_000)
        # smart step: 100 if big price, else 1
        sp.setSingleStep(100 if (val or 0) > 100 else 1)
        sp.setValue(float(val or 0))
        sp.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        return sp

    def _unit(self) -> str:
        if self.rb_special.isChecked():
            return "Special"
        if self.rb_wholesale.isChecked():
            return "Wholesale"
        return "Retail"

    def _selected_source_spin(self) -> QDoubleSpinBox:
        return {
            "Retail": self.sp_retail,
            "Wholesale": self.sp_wholesale,
            "Special": self.sp_special,
        }[self._unit()]

    def _sync(self):
        # copy selected price into editable unit_price
        src = self._selected_source_spin()
        self.unit_price.blockSignals(True)
        self.unit_price.setValue(src.value())
        self.unit_price.blockSignals(False)
        self._recalc()

    def _recalc(self):
        qty = float(self.qty.value())
        up = float(self.unit_price.value())
        total = qty * up
        self.line_total.setText(f"{total:,.2f} {self.currency}")

        # show discount/markup vs selected baseline
        base = float(self._selected_source_spin().value() or 0)
        delta_txt = ""
        if base > 0:
            diff = up - base
            pct = (diff / base) * 100.0
            if abs(pct) >= 0.01:
                sign = "-" if pct < 0 else "+"
                delta_txt = f"{sign}{abs(pct):.2f}% vs {self._unit().lower()}"
        self.hint_price_change.setText(delta_txt)

        # stock warning
        if self._stock > 0 and qty > self._stock + 1e-9:
            self.hint_stock.setText("Warning: quantity exceeds available stock.")
        else:
            self.hint_stock.setText("")

    # -------- Accept --------
    def _accept(self):
        qty = float(self.qty.value())
        up = float(self.unit_price.value())
        self.result = {
            "unit": self._unit(),             # "Retail" | "Wholesale" | "Special"
            "qty": qty,
            "unit_price": up,
            "line_total": qty * up,
            "currency": self.currency,
        }
        self.accept()
