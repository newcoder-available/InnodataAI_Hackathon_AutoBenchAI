"""Order orchestration service connecting inventory and pricing."""

from __future__ import annotations

from typing import Dict, List, Optional

from orderflow.inventory import InventoryManager
from orderflow.models import CartItem, Order, OrderStatus
from orderflow.pricing import PricingEngine


class OrderNotFoundError(KeyError):
    """Raised when an order ID cannot be located."""


class OrderStateError(ValueError):
    """Raised when an invalid state transition is requested."""


class OrderService:
    """Coordinates inventory reservation, pricing, and order lifecycle."""

    def __init__(self, inventory: InventoryManager, pricing: PricingEngine) -> None:
        self.inventory = inventory
        self.pricing = pricing
        self._orders: Dict[str, Order] = {}
        self._sequence = 0

    def _next_order_id(self) -> str:
        self._sequence += 1
        return f"ORD-{self._sequence:05d}"

    def create_order(
        self,
        customer_id: str,
        items: List[CartItem],
        coupon_code: Optional[str] = None,
    ) -> Order:
        if not customer_id or not customer_id.strip():
            raise ValueError("customer_id must be non-empty")
        if not items:
            raise ValueError("Order must contain at least one item")

        # Validate all products exist and build product lookup before mutating stock
        products = {item.sku: self.inventory.get_product(item.sku) for item in items}

        # Pre-check aggregated quantities per SKU so partial reservation cannot leak
        required_by_sku: Dict[str, int] = {}
        for item in items:
            required_by_sku[item.sku] = required_by_sku.get(item.sku, 0) + item.quantity
        for sku, qty in required_by_sku.items():
            available = self.inventory.get_stock(sku)
            if available < qty:
                from orderflow.inventory import InsufficientStockError

                raise InsufficientStockError(
                    f"Insufficient stock for {sku}: requested {qty}, available {available}"
                )

        pricing = self.pricing.calculate(items=items, products=products, coupon_code=coupon_code)

        for sku, qty in required_by_sku.items():
            self.inventory.reserve(sku, qty)

        order = Order(
            order_id=self._next_order_id(),
            customer_id=customer_id,
            items=list(items),
            pricing=pricing,
            status=OrderStatus.CONFIRMED,
        )
        self._orders[order.order_id] = order
        return order

    def get_order(self, order_id: str) -> Order:
        if order_id not in self._orders:
            raise OrderNotFoundError(f"Unknown order_id: {order_id}")
        return self._orders[order_id]

    def cancel_order(self, order_id: str) -> Order:
        order = self.get_order(order_id)
        if order.status == OrderStatus.CANCELLED:
            raise OrderStateError(f"Order {order_id} is already cancelled")

        for item in order.items:
            self.inventory.release(item.sku, item.quantity)

        order.status = OrderStatus.CANCELLED
        return order

    def list_orders(self, customer_id: Optional[str] = None) -> List[Order]:
        orders = list(self._orders.values())
        if customer_id is not None:
            orders = [o for o in orders if o.customer_id == customer_id]
        return orders
