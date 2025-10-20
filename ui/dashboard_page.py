from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QFrame, QLabel
from PySide6.QtCore import Qt
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from utils import kpi_counts

class _Chart(FigureCanvasQTAgg):
    def __init__(self):
        fig = Figure(figsize=(4,2.2), dpi=100)
        self.ax = fig.add_subplot(111)
        super().__init__(fig)
    def update(self, counts):
        self.ax.clear()
        labs = ["Active","Soon","Expired"]
        vals = [counts.get(k,0) for k in labs]
        self.ax.bar(labs, vals)
        self.ax.set_title("Subscriptions by status")
        self.draw_idle()

def _kpi(title):
    card = QFrame(); card.setObjectName("Card")
    v = QVBoxLayout(card); v.setContentsMargins(10,10,10,10)
    lbl = QLabel(title)     # يتبع الثيم (أسود)
    val = QLabel("0")       # يتبع الثيم (أسود)
    v.addWidget(lbl); v.addStretch(1); v.addWidget(val, 0, Qt.AlignRight)
    card.value_label = val
    return card

class DashboardPage(QWidget):
    def __init__(self):
        super().__init__()
        self._vals = {}
        v = QVBoxLayout(self)

        top = QFrame(); top.setObjectName("Card")
        tv = QVBoxLayout(top)
        h = QLabel("Dashboard")
        sub = QLabel("Quick overview of your subscriptions.")
        sub.setProperty("muted", True)
        tv.addWidget(h); tv.addWidget(sub)
        v.addWidget(top)

        row = QHBoxLayout()
        for title, key in [
            ("Active",  "Active"),
            ("Soon",    "Soon"),
            ("Expired", "Expired"),
            ("Total $", "Total"),
        ]:
            card = QFrame(); card.setObjectName("Card")
            cv = QVBoxLayout(card); cv.setContentsMargins(12, 12, 12, 12)
            t = QLabel(title)
            val = QLabel("--")
            cv.addWidget(t); cv.addStretch(1); cv.addWidget(val, 0, Qt.AlignRight)
            row.addWidget(card)
            self._vals[key] = val
        v.addLayout(row)
        v.addStretch(1)

        self.refresh()

    def refresh(self):
        counts, total_paid, currency = kpi_counts()
        self._vals["Active"].setText(str(counts.get("Active", 0)))
        self._vals["Soon"].setText(str(counts.get("Soon", 0)))
        self._vals["Expired"].setText(str(counts.get("Expired", 0)))
        self._vals["Total"].setText(f"{total_paid:,.2f} {currency}")
