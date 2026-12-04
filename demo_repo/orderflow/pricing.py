"""Pricing engine for subtotals, coupons, and tax computation."""

from __future__ import annotations

from typing import Dict, List, Optional

from orderflow.models import CartItem, Coupon, DiscountType, PricingBreakdown, Product


class InvalidCouponError(ValueError):
    """Raised when a coupon cannot be applied to an order."""


class PricingEngine:
    """Computes itemized pricing breakdowns for shopping carts."""

    def __init__(self, tax_rate: float = 0.0) -> None:
        if tax_rate < 0 or tax_rate > 1:
            raise ValueError("tax_rate must be between 0.0 and 1.0")
        self.tax_rate = tax_rate
        self._coupons: Dict[str, Coupon] = {}

    def register_coupon(self, coupon: Coupon) -> None:
        self._coupons[coupon.code.upper()] = coupon

    def get_coupon(self, code: str) -> Coupon:
        normalized = code.upper()
        if normalized not in self._coupons:
            raise InvalidCouponError(f"Coupon '{code}' does not exist")
        return self._coupons[normalized]

    def calculate(
        self,
        items: List[CartItem],
        products: Dict[str, Product],
        coupon_code: Optional[str] = None,
    ) -> PricingBreakdown:
        if not items:
            raise ValueError("Cannot price an empty cart")

        subtotal = 0.0
        for item in items:
            if item.sku not in products:
                raise KeyError(f"Missing product for SKU: {item.sku}")
            subtotal += products[item.sku].unit_price * item.quantity
        subtotal = round(subtotal, 2)

        discount_amount = 0.0
        applied_coupon: Optional[str] = None
        if coupon_code is not None:
            coupon = self.get_coupon(coupon_code)
            if not coupon.active:
                raise InvalidCouponError(f"Coupon '{coupon.code}' is inactive")
            if subtotal < coupon.min_subtotal:
                raise InvalidCouponError(
                    f"Subtotal {subtotal:.2f} is below minimum {coupon.min_subtotal:.2f}"
                )
            if coupon.discount_type == DiscountType.PERCENTAGE:
                discount_amount = round(subtotal * (coupon.value / 100.0), 2)
            else:
                discount_amount = round(min(subtotal, coupon.value), 2)
            applied_coupon = coupon.code

        taxable_amount = round(max(0.0, subtotal - discount_amount), 2)
        tax_amount = round(taxable_amount * self.tax_rate, 2)
        total = round(taxable_amount + tax_amount, 2)

        return PricingBreakdown(
            subtotal=subtotal,
            discount_amount=discount_amount,
            taxable_amount=taxable_amount,
            tax_amount=tax_amount,
            total=total,
            applied_coupon=applied_coupon,
        )
