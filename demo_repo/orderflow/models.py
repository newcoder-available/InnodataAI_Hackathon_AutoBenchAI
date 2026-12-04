"""Core domain models for OrderFlow."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Dict, List, Optional


class OrderStatus(str, Enum):
    DRAFT = "draft"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"


class DiscountType(str, Enum):
    PERCENTAGE = "percentage"
    FIXED = "fixed"


@dataclass(frozen=True)
class Product:
    sku: str
    name: str
    unit_price: float
    category: str = "general"

    def __post_init__(self) -> None:
        if not self.sku or not self.sku.strip():
            raise ValueError("Product SKU must be non-empty")
        if self.unit_price < 0:
            raise ValueError("Product unit_price must be non-negative")


@dataclass(frozen=True)
class Coupon:
    code: str
    discount_type: DiscountType
    value: float
    min_subtotal: float = 0.0
    active: bool = True

    def __post_init__(self) -> None:
        if not self.code or not self.code.strip():
            raise ValueError("Coupon code must be non-empty")
        if self.value < 0:
            raise ValueError("Coupon value must be non-negative")
        if self.discount_type == DiscountType.PERCENTAGE and self.value > 100:
            raise ValueError("Percentage coupon value cannot exceed 100")


@dataclass(frozen=True)
class CartItem:
    sku: str
    quantity: int

    def __post_init__(self) -> None:
        if self.quantity <= 0:
            raise ValueError("CartItem quantity must be positive")


@dataclass(frozen=True)
class PricingBreakdown:
    subtotal: float
    discount_amount: float
    taxable_amount: float
    tax_amount: float
    total: float
    applied_coupon: Optional[str] = None


@dataclass
class Order:
    order_id: str
    customer_id: str
    items: List[CartItem]
    pricing: PricingBreakdown
    status: OrderStatus = OrderStatus.CONFIRMED
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    metadata: Dict[str, str] = field(default_factory=dict)
