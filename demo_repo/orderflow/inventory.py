"""Inventory stock management with reservation and release."""

from __future__ import annotations

from typing import Dict, List

from orderflow.models import Product


class InsufficientStockError(Exception):
    """Raised when requested stock exceeds available quantity."""


class ProductNotFoundError(KeyError):
    """Raised when a SKU does not exist in the catalog."""


class InventoryManager:
    """Manages product catalog and available stock quantities."""

    def __init__(self) -> None:
        self._products: Dict[str, Product] = {}
        self._stock: Dict[str, int] = {}

    def add_product(self, product: Product, quantity: int = 0) -> None:
        if quantity < 0:
            raise ValueError("Initial stock quantity cannot be negative")
        self._products[product.sku] = product
        self._stock[product.sku] = self._stock.get(product.sku, 0) + quantity

    def get_product(self, sku: str) -> Product:
        if sku not in self._products:
            raise ProductNotFoundError(f"Unknown SKU: {sku}")
        return self._products[sku]

    def get_stock(self, sku: str) -> int:
        if sku not in self._stock:
            raise ProductNotFoundError(f"Unknown SKU: {sku}")
        return self._stock[sku]

    def reserve(self, sku: str, quantity: int) -> int:
        if quantity <= 0:
            raise ValueError("Reservation quantity must be positive")
        available = self.get_stock(sku)
        if available < quantity:
            raise InsufficientStockError(
                f"Cannot reserve {quantity} of {sku}; only {available} available"
            )
        self._stock[sku] = available - quantity
        return self._stock[sku]

    def release(self, sku: str, quantity: int) -> int:
        if quantity <= 0:
            raise ValueError("Release quantity must be positive")
        current = self.get_stock(sku)
        self._stock[sku] = current + quantity
        return self._stock[sku]

    def list_low_stock(self, threshold: int = 5) -> List[str]:
        if threshold < 0:
            raise ValueError("Threshold must be non-negative")
        return sorted(sku for sku, qty in self._stock.items() if qty <= threshold)
