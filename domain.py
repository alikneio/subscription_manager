from __future__ import annotations
from dataclasses import dataclass, field
from typing import List

@dataclass
class SaleItem:
    name: str
    qty: float
    unit_price: float                 # سعر البيع (مفرّق)
    wholesale_price: float = 0.0      # سعر جملة (اختياري)
    cost: float = 0.0                 # تكلفة شراء الوحدة (اختياري)

    @property
    def line_total(self) -> float:
        return round(self.qty * self.unit_price, 2)

    @property
    def line_cost(self) -> float:
        return round(self.qty * self.cost, 2)

    @property
    def line_profit(self) -> float:
        return round(self.line_total - self.line_cost, 2)

@dataclass
class SaleOrder:
    invoice_date: str                 # "YYYY-MM-DD"
    counter: str = ""
    customer_name: str = ""
    phone: str = ""
    items: List[SaleItem] = field(default_factory=list)

    @property
    def total(self) -> float:
        return round(sum(i.line_total for i in self.items), 2)

    @property
    def total_cost(self) -> float:
        return round(sum(i.line_cost for i in self.items), 2)

    @property
    def profit(self) -> float:
        return round(self.total - self.total_cost, 2)
