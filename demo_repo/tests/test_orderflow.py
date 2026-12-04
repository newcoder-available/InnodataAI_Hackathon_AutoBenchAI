"""Baseline regression test suite for OrderFlow."""

import pytest

from orderflow import (
    CartItem,
    Coupon,
    DiscountType,
    InsufficientStockError,
    InvalidCouponError,
    InventoryManager,
    OrderService,
    OrderStateError,
    OrderStatus,
    PricingEngine,
    Product,
)


def make_service(tax_rate: float = 0.1) -> OrderService:
    inv = InventoryManager()
    inv.add_product(Product(sku="KB-01", name="Keyboard", unit_price=100.0, category="peripherals"), 10)
    inv.add_product(Product(sku="MS-02", name="Mouse", unit_price=50.0, category="peripherals"), 5)
    pricing = PricingEngine(tax_rate=tax_rate)
    pricing.register_coupon(Coupon(code="SAVE10", discount_type=DiscountType.PERCENTAGE, value=10.0))
    pricing.register_coupon(
        Coupon(code="FLAT25", discount_type=DiscountType.FIXED, value=25.0, min_subtotal=100.0)
    )
    return OrderService(inventory=inv, pricing=pricing)


def test_create_order_reserves_inventory_and_computes_tax() -> None:
    svc = make_service(tax_rate=0.1)
    order = svc.create_order("cust-1", [CartItem("KB-01", 2), CartItem("MS-02", 1)])
    assert order.order_id == "ORD-00001"
    assert order.status == OrderStatus.CONFIRMED
    assert order.pricing.subtotal == 250.0
    assert order.pricing.tax_amount == 25.0
    assert order.pricing.total == 275.0
    assert svc.inventory.get_stock("KB-01") == 8
    assert svc.inventory.get_stock("MS-02") == 4


def test_percentage_and_fixed_coupons() -> None:
    svc = make_service(tax_rate=0.0)
    o1 = svc.create_order("cust-1", [CartItem("KB-01", 2)], coupon_code="save10")
    assert o1.pricing.discount_amount == 20.0
    assert o1.pricing.total == 180.0

    o2 = svc.create_order("cust-2", [CartItem("KB-01", 1)], coupon_code="FLAT25")
    assert o2.pricing.discount_amount == 25.0
    assert o2.pricing.total == 75.0


def test_coupon_below_minimum_subtotal_rejected() -> None:
    svc = make_service(tax_rate=0.0)
    with pytest.raises(InvalidCouponError):
        svc.create_order("cust-1", [CartItem("MS-02", 1)], coupon_code="FLAT25")
    assert svc.inventory.get_stock("MS-02") == 5


def test_insufficient_stock_does_not_partially_reserve() -> None:
    svc = make_service()
    with pytest.raises(InsufficientStockError):
        svc.create_order("cust-1", [CartItem("KB-01", 2), CartItem("MS-02", 99)])
    assert svc.inventory.get_stock("KB-01") == 10
    assert svc.inventory.get_stock("MS-02") == 5


def test_cancel_order_restores_inventory_and_prevents_double_cancel() -> None:
    svc = make_service()
    order = svc.create_order("cust-1", [CartItem("KB-01", 3)])
    assert svc.inventory.get_stock("KB-01") == 7

    cancelled = svc.cancel_order(order.order_id)
    assert cancelled.status == OrderStatus.CANCELLED
    assert svc.inventory.get_stock("KB-01") == 10

    with pytest.raises(OrderStateError):
        svc.cancel_order(order.order_id)


def test_low_stock_detection() -> None:
    svc = make_service()
    assert svc.inventory.list_low_stock(threshold=5) == ["MS-02"]
    svc.create_order("cust-1", [CartItem("KB-01", 6)])
    assert svc.inventory.list_low_stock(threshold=5) == ["KB-01", "MS-02"]
