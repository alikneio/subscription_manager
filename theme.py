# theme.py
from __future__ import annotations
from PySide6.QtWidgets import QWidget, QFrame
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QGraphicsDropShadowEffect
import os

ASSETS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets")

def _read_qss(name: str) -> str:
    path = os.path.join(ASSETS_DIR, name)
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    return ""

def add_shadow(w: QWidget, radius: int = 24, y_offset: int = 6, alpha: int = 60) -> None:
    eff = QGraphicsDropShadowEffect(w)
    eff.setBlurRadius(radius)
    eff.setXOffset(0)
    eff.setYOffset(y_offset)
    eff.setColor(QColor(17, 24, 39, alpha))  # Slate-900 مع شفافية
    w.setGraphicsEffect(eff)

def apply_theme(theme: str = "neo_light", root: QWidget | None = None) -> None:
    """
    theme: "neo_light" => assets/neo_light.qss
    """
    name = "neo_light.qss" if theme.lower() in ("neo", "neo_light", "light") else "neo_light.qss"
    qss = _read_qss(name)
    if root:
        root.setStyleSheet(qss)
        # ضيف شادو لكل الكروت الحالية
        for card in root.findChildren(QFrame, "Card"):
            add_shadow(card)
    else:
        # fallback: يطبّق عند أول setStyleSheet على نافذة
        pass
