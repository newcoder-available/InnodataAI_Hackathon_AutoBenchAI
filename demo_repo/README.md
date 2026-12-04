# OrderFlow — Enterprise Order, Inventory & Pricing Engine

OrderFlow is a lightweight Python domain library for e-commerce inventory reservation,
pricing calculations, and order lifecycle orchestration.

## Features

- Product catalog and in-memory inventory stock management with reservation & release
- Percentage and fixed-amount coupon discounts with minimum subtotal checks
- Flat-rate tax calculation and itemized pricing breakdown
- Order creation, confirmation, and cancellation workflows
- Multi-currency conversion and tiered loyalty discounts (planned — see roadmap)

## Quick Start

```python
from orderflow import OrderService, InventoryManager, PricingEngine, Product

inventory = InventoryManager()
inventory.add_product(Product(sku="SKU-100", name="Mechanical Keyboard", unit_price=120.0), quantity=10)
service = OrderService(inventory=inventory, pricing=PricingEngine(tax_rate=0.08))
```

## Running Tests

```bash
pytest -v
```
