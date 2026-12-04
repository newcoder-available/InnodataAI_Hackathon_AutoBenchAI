"""Agent 3: Reference Implementation Agent — produces clean, isolated Git diffs against baseline."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.agents.base import BaseAgent
from app.core.errors import AgentExecutionError
from app.llm.provider import BaseLLMProvider, LocalDevProvider
from app.prompts.registry import get_prompt
from app.schemas.agents import CandidateTaskSpec, ReferenceImplementationOutput
from app.services.git_service import GitService, safe_rmtree


@dataclass
class ReferenceImplementationInput:
    task: CandidateTaskSpec
    snapshot_path: Path
    baseline_commit_sha: str


class ReferenceImplementationAgent(BaseAgent[ReferenceImplementationInput, ReferenceImplementationOutput]):
    """Implements a candidate task strictly inside an isolated copy of the baseline snapshot."""

    agent_name = "ReferenceImplementationAgent"
    prompt_version = "v1.0.0"

    def __init__(
        self,
        git_service: GitService,
        llm_provider: Optional[BaseLLMProvider] = None,
    ) -> None:
        super().__init__(max_retries=2, timeout_seconds=120)
        self.git_service = git_service
        self.llm_provider = llm_provider or LocalDevProvider()

    def _summarize_input(self, payload: ReferenceImplementationInput) -> Dict[str, Any]:
        return {
            "task_code": payload.task.task_code,
            "baseline_commit_sha": payload.baseline_commit_sha[:12],
            "modules": payload.task.relevant_modules,
        }

    def _summarize_output(self, result: ReferenceImplementationOutput) -> Dict[str, Any]:
        return {
            "task_code": result.task_code,
            "modified_files": result.modified_files,
            "patch_lines": len(result.patch_diff.splitlines()),
            "status": result.status,
            "generation_mode": result.generation_mode,
        }

    def _execute(self, payload: ReferenceImplementationInput) -> ReferenceImplementationOutput:
        work_dir = self.git_service.create_isolated_copy(payload.snapshot_path, prefix="refimpl")
        logs: List[str] = [f"Created isolated workspace from baseline {payload.baseline_commit_sha[:12]}"]
        try:
            if not self.llm_provider.is_local_dev:
                files_to_write, explanation = self._generate_via_llm(payload.task, work_dir)
                gen_mode = self.llm_provider.provider_name
            else:
                files_to_write, explanation = self._generate_local_dev(payload.task, work_dir)
                gen_mode = "local_dev"

            written = self.git_service.write_files_safely(work_dir, files_to_write)
            logs.append(f"Wrote {len(written)} file(s): {', '.join(written)}")

            patch_diff, modified_files = self.git_service.generate_diff(work_dir)
            if not patch_diff.strip():
                raise AgentExecutionError(
                    message=f"Reference implementation produced an empty Git diff for {payload.task.task_code}.",
                    error_category="EMPTY_PATCH",
                )
            logs.append(f"Generated unified Git diff ({len(patch_diff.splitlines())} lines)")

            # Note: status is GENERATED — Agent 3 is NEVER allowed to self-certify validation!
            return ReferenceImplementationOutput(
                task_code=payload.task.task_code,
                baseline_commit_sha=payload.baseline_commit_sha,
                patch_diff=patch_diff,
                modified_files=modified_files,
                explanation=explanation,
                execution_logs="\n".join(logs),
                status="GENERATED",
                generation_mode=gen_mode,
            )
        finally:
            safe_rmtree(work_dir)

    def _generate_via_llm(self, task: CandidateTaskSpec, work_dir: Path) -> tuple[Dict[str, str], str]:
        tpl = get_prompt("reference_implementation")
        files_ctx: Dict[str, str] = {}
        for rel in task.relevant_modules:
            p = work_dir / rel
            if p.exists() and p.is_file():
                files_ctx[rel] = p.read_text(encoding="utf-8", errors="replace")

        raw = self.llm_provider.complete_json(
            system_prompt=tpl.system_prompt,
            user_prompt=tpl.user_template.format(
                task_json=task.model_dump_json(indent=2),
                files_context=json.dumps(files_ctx, indent=2),
            ),
            temperature=0.1,
        )
        files = raw.get("files")
        if not isinstance(files, dict) or not files:
            raise AgentExecutionError("LLM did not return a non-empty 'files' map.", error_category="LLM_SCHEMA_ERROR")
        return {str(k): str(v) for k, v in files.items()}, str(raw.get("explanation", "LLM reference implementation."))

    def _generate_local_dev(self, task: CandidateTaskSpec, work_dir: Path) -> tuple[Dict[str, str], str]:
        key = task.template_key or ""
        if key == "orderflow_tiered_loyalty":
            return self._impl_orderflow_tiered_loyalty(work_dir)
        if key == "orderflow_order_analytics":
            return self._impl_orderflow_order_analytics(work_dir)
        if key == "orderflow_partial_refund":
            return self._impl_orderflow_partial_refund(work_dir)
        if key == "orderflow_reservation_expiry":
            return self._impl_orderflow_reservation_expiry(work_dir)
        if key == "orderflow_bulk_tax_exempt":
            return self._impl_orderflow_bulk_tax_exempt(work_dir)
        return self._impl_generic_audit_ledger(task)

    def _impl_orderflow_tiered_loyalty(self, work_dir: Path) -> tuple[Dict[str, str], str]:
        models_src = (work_dir / "orderflow/models.py").read_text(encoding="utf-8")
        models_updated = models_src.replace(
            'class DiscountType(str, Enum):\n    PERCENTAGE = "percentage"\n    FIXED = "fixed"\n',
            (
                'class DiscountType(str, Enum):\n'
                '    PERCENTAGE = "percentage"\n'
                '    FIXED = "fixed"\n\n\n'
                'class CustomerTier(str, Enum):\n'
                '    STANDARD = "standard"\n'
                '    SILVER = "silver"\n'
                '    GOLD = "gold"\n'
                '    PLATINUM = "platinum"\n'
            ),
        ).replace(
            "    applied_coupon: Optional[str] = None\n",
            "    applied_coupon: Optional[str] = None\n    loyalty_discount: float = 0.0\n",
        )

        pricing_updated = '''"""Pricing engine for subtotals, coupons, loyalty tiers, and tax computation."""

from __future__ import annotations

from typing import Dict, List, Optional

from orderflow.models import (
    CartItem,
    Coupon,
    CustomerTier,
    DiscountType,
    PricingBreakdown,
    Product,
)

LOYALTY_DISCOUNT_RATES: Dict[CustomerTier, float] = {
    CustomerTier.STANDARD: 0.0,
    CustomerTier.SILVER: 0.05,
    CustomerTier.GOLD: 0.10,
    CustomerTier.PLATINUM: 0.15,
}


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
        customer_tier: CustomerTier = CustomerTier.STANDARD,
        allow_coupon_stacking: bool = False,
    ) -> PricingBreakdown:
        if not items:
            raise ValueError("Cannot price an empty cart")

        subtotal = 0.0
        for item in items:
            if item.sku not in products:
                raise KeyError(f"Missing product for SKU: {item.sku}")
            subtotal += products[item.sku].unit_price * item.quantity
        subtotal = round(subtotal, 2)

        tier_rate = LOYALTY_DISCOUNT_RATES.get(customer_tier, 0.0)
        raw_loyalty = round(subtotal * tier_rate, 2)

        coupon_obj: Optional[Coupon] = None
        if coupon_code is not None:
            coupon_obj = self.get_coupon(coupon_code)
            if not coupon_obj.active:
                raise InvalidCouponError(f"Coupon '{coupon_obj.code}' is inactive")
            if subtotal < coupon_obj.min_subtotal:
                raise InvalidCouponError(
                    f"Subtotal {subtotal:.2f} is below minimum {coupon_obj.min_subtotal:.2f}"
                )

        def _compute_coupon_amount(base: float, cpn: Coupon) -> float:
            if cpn.discount_type == DiscountType.PERCENTAGE:
                return round(base * (cpn.value / 100.0), 2)
            return round(min(base, cpn.value), 2)

        loyalty_discount = 0.0
        coupon_discount = 0.0
        applied_coupon: Optional[str] = None

        if coupon_obj is not None and raw_loyalty > 0:
            if allow_coupon_stacking:
                loyalty_discount = raw_loyalty
                post_loyalty = round(max(0.0, subtotal - loyalty_discount), 2)
                coupon_discount = _compute_coupon_amount(post_loyalty, coupon_obj)
                applied_coupon = coupon_obj.code
            else:
                candidate_coupon = _compute_coupon_amount(subtotal, coupon_obj)
                if candidate_coupon >= raw_loyalty:
                    coupon_discount = candidate_coupon
                    applied_coupon = coupon_obj.code
                    loyalty_discount = 0.0
                else:
                    loyalty_discount = raw_loyalty
                    coupon_discount = 0.0
                    applied_coupon = None
        elif coupon_obj is not None:
            coupon_discount = _compute_coupon_amount(subtotal, coupon_obj)
            applied_coupon = coupon_obj.code
        else:
            loyalty_discount = raw_loyalty

        discount_amount = round(min(subtotal, loyalty_discount + coupon_discount), 2)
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
            loyalty_discount=loyalty_discount,
        )
'''

        service_src = (work_dir / "orderflow/service.py").read_text(encoding="utf-8")
        service_updated = (
            service_src.replace(
                "from orderflow.models import CartItem, Order, OrderStatus",
                "from orderflow.models import CartItem, CustomerTier, Order, OrderStatus",
            )
            .replace(
                "    def create_order(\n"
                "        self,\n"
                "        customer_id: str,\n"
                "        items: List[CartItem],\n"
                "        coupon_code: Optional[str] = None,\n"
                "    ) -> Order:",
                "    def create_order(\n"
                "        self,\n"
                "        customer_id: str,\n"
                "        items: List[CartItem],\n"
                "        coupon_code: Optional[str] = None,\n"
                "        customer_tier: CustomerTier = CustomerTier.STANDARD,\n"
                "        allow_coupon_stacking: bool = False,\n"
                "    ) -> Order:",
            )
            .replace(
                "pricing = self.pricing.calculate(items=items, products=products, coupon_code=coupon_code)",
                "pricing = self.pricing.calculate(\n"
                "            items=items,\n"
                "            products=products,\n"
                "            coupon_code=coupon_code,\n"
                "            customer_tier=customer_tier,\n"
                "            allow_coupon_stacking=allow_coupon_stacking,\n"
                "        )",
            )
        )

        init_src = (work_dir / "orderflow/__init__.py").read_text(encoding="utf-8")
        init_updated = init_src.replace(
            "    Coupon,\n",
            "    Coupon,\n    CustomerTier,\n",
        ).replace(
            '    "Coupon",\n',
            '    "Coupon",\n    "CustomerTier",\n',
        )

        return (
            {
                "orderflow/models.py": models_updated,
                "orderflow/pricing.py": pricing_updated,
                "orderflow/service.py": service_updated,
                "orderflow/__init__.py": init_updated,
            },
            "Added CustomerTier enum and loyalty_discount field in models.py, implemented tier discount & stacking policy in PricingEngine.calculate(), threaded optional customer_tier/allow_coupon_stacking through OrderService.create_order(), and exported CustomerTier while preserving 100% baseline compatibility.",
        )

    def _impl_orderflow_order_analytics(self, work_dir: Path) -> tuple[Dict[str, str], str]:
        analytics_py = '''"""Deterministic order revenue, SKU velocity, and cancellation analytics."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List

from orderflow.models import Order, OrderStatus, Product


@dataclass(frozen=True)
class SkuVelocity:
    sku: str
    units_sold: int
    gross_revenue: float


@dataclass(frozen=True)
class SalesSummary:
    total_orders: int
    confirmed_orders: int
    cancelled_orders: int
    gross_revenue: float
    total_discounts: float
    total_tax: float
    average_order_value: float
    cancellation_rate: float
    top_skus: List[SkuVelocity]


def compute_sales_summary(
    orders: Iterable[Order],
    products: Dict[str, Product],
    top_n: int = 5,
) -> SalesSummary:
    if top_n <= 0:
        raise ValueError("top_n must be >= 1")

    order_list = list(orders)
    total_orders = len(order_list)
    confirmed_orders = 0
    cancelled_orders = 0
    gross_revenue = 0.0
    total_discounts = 0.0
    total_tax = 0.0

    sku_units: Dict[str, int] = {}
    sku_revenue: Dict[str, float] = {}

    for order in order_list:
        if order.status == OrderStatus.CANCELLED:
            cancelled_orders += 1
            continue
        confirmed_orders += 1
        gross_revenue += order.pricing.total
        total_discounts += order.pricing.discount_amount
        total_tax += order.pricing.tax_amount

        for item in order.items:
            sku_units[item.sku] = sku_units.get(item.sku, 0) + item.quantity
            unit_price = products[item.sku].unit_price if item.sku in products else 0.0
            sku_revenue[item.sku] = sku_revenue.get(item.sku, 0.0) + (unit_price * item.quantity)

    gross_revenue = round(gross_revenue, 2)
    total_discounts = round(total_discounts, 2)
    total_tax = round(total_tax, 2)
    aov = round(gross_revenue / confirmed_orders, 2) if confirmed_orders > 0 else 0.0
    cancel_rate = round(cancelled_orders / total_orders, 4) if total_orders > 0 else 0.0

    ranked = sorted(
        (
            SkuVelocity(sku=sku, units_sold=units, gross_revenue=round(sku_revenue.get(sku, 0.0), 2))
            for sku, units in sku_units.items()
        ),
        key=lambda v: (-v.units_sold, v.sku),
    )[:top_n]

    return SalesSummary(
        total_orders=total_orders,
        confirmed_orders=confirmed_orders,
        cancelled_orders=cancelled_orders,
        gross_revenue=gross_revenue,
        total_discounts=total_discounts,
        total_tax=total_tax,
        average_order_value=aov,
        cancellation_rate=cancel_rate,
        top_skus=ranked,
    )
'''

        service_src = (work_dir / "orderflow/service.py").read_text(encoding="utf-8")
        service_updated = service_src.replace(
            "from orderflow.pricing import PricingEngine\n",
            "from orderflow.analytics import SalesSummary, compute_sales_summary\n"
            "from orderflow.pricing import PricingEngine\n",
        ) + (
            "\n    def generate_sales_summary(self, top_n: int = 5) -> SalesSummary:\n"
            "        products = {\n"
            "            item.sku: self.inventory.get_product(item.sku)\n"
            "            for order in self._orders.values()\n"
            "            for item in order.items\n"
            "        }\n"
            "        return compute_sales_summary(self._orders.values(), products=products, top_n=top_n)\n"
        )

        init_src = (work_dir / "orderflow/__init__.py").read_text(encoding="utf-8")
        init_updated = init_src.replace(
            "from orderflow.inventory import",
            "from orderflow.analytics import SalesSummary, SkuVelocity\nfrom orderflow.inventory import",
        ).replace(
            '    "ProductNotFoundError",\n',
            '    "ProductNotFoundError",\n    "SalesSummary",\n    "SkuVelocity",\n',
        )

        return (
            {
                "orderflow/analytics.py": analytics_py,
                "orderflow/service.py": service_updated,
                "orderflow/__init__.py": init_updated,
            },
            "Created orderflow/analytics.py with SkuVelocity and SalesSummary dataclasses and compute_sales_summary(), integrated OrderService.generate_sales_summary(top_n=5), and exported analytics types.",
        )

    def _impl_orderflow_partial_refund(self, work_dir: Path) -> tuple[Dict[str, str], str]:
        models_src = (work_dir / "orderflow/models.py").read_text(encoding="utf-8")
        models_updated = models_src + (
            "\n\n@dataclass(frozen=True)\n"
            "class ReturnReceipt:\n"
            "    order_id: str\n"
            "    returned_items: List[CartItem]\n"
            "    refunded_subtotal: float\n"
            "    refunded_discount: float\n"
            "    refunded_tax: float\n"
            "    total_refund: float\n"
        )

        service_updated = '''"""Order orchestration service connecting inventory, pricing, and partial returns."""

from __future__ import annotations

from typing import Dict, List, Optional

from orderflow.inventory import InventoryManager
from orderflow.models import CartItem, Order, OrderStatus, ReturnReceipt
from orderflow.pricing import PricingEngine


class OrderNotFoundError(KeyError):
    """Raised when an order ID cannot be located."""


class OrderStateError(ValueError):
    """Raised when an invalid state transition is requested."""


class OrderService:
    """Coordinates inventory reservation, pricing, returns, and order lifecycle."""

    def __init__(self, inventory: InventoryManager, pricing: PricingEngine) -> None:
        self.inventory = inventory
        self.pricing = pricing
        self._orders: Dict[str, Order] = {}
        self._returned_quantities: Dict[str, Dict[str, int]] = {}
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

        products = {item.sku: self.inventory.get_product(item.sku) for item in items}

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
        self._returned_quantities[order.order_id] = {}
        return order

    def get_order(self, order_id: str) -> Order:
        if order_id not in self._orders:
            raise OrderNotFoundError(f"Unknown order_id: {order_id}")
        return self._orders[order_id]

    def cancel_order(self, order_id: str) -> Order:
        order = self.get_order(order_id)
        if order.status == OrderStatus.CANCELLED:
            raise OrderStateError(f"Order {order_id} is already cancelled")

        ordered_by_sku: Dict[str, int] = {}
        for item in order.items:
            ordered_by_sku[item.sku] = ordered_by_sku.get(item.sku, 0) + item.quantity
        already_returned = self._returned_quantities.get(order_id, {})

        for sku, qty in ordered_by_sku.items():
            remaining = qty - already_returned.get(sku, 0)
            if remaining > 0:
                self.inventory.release(sku, remaining)

        order.status = OrderStatus.CANCELLED
        return order

    def return_items(self, order_id: str, items: List[CartItem]) -> ReturnReceipt:
        if not items:
            raise ValueError("Return request must include at least one item")
        order = self.get_order(order_id)
        if order.status == OrderStatus.CANCELLED:
            raise OrderStateError(f"Cannot return items for cancelled order {order_id}")

        ordered_by_sku: Dict[str, int] = {}
        for item in order.items:
            ordered_by_sku[item.sku] = ordered_by_sku.get(item.sku, 0) + item.quantity

        requested_by_sku: Dict[str, int] = {}
        for item in items:
            requested_by_sku[item.sku] = requested_by_sku.get(item.sku, 0) + item.quantity

        already_returned = self._returned_quantities.setdefault(order_id, {})

        # Atomic validation before mutating stock or tracking state
        for sku, req_qty in requested_by_sku.items():
            if sku not in ordered_by_sku:
                raise ValueError(f"SKU '{sku}' was not part of order {order_id}")
            remaining = ordered_by_sku[sku] - already_returned.get(sku, 0)
            if req_qty > remaining:
                raise ValueError(
                    f"Cannot return {req_qty} of {sku}; only {remaining} unreturned unit(s) remain"
                )

        refunded_subtotal = 0.0
        for sku, req_qty in requested_by_sku.items():
            product = self.inventory.get_product(sku)
            refunded_subtotal += product.unit_price * req_qty
        refunded_subtotal = round(refunded_subtotal, 2)

        discount_ratio = (
            order.pricing.discount_amount / order.pricing.subtotal
            if order.pricing.subtotal > 0
            else 0.0
        )
        tax_ratio = (
            order.pricing.tax_amount / order.pricing.taxable_amount
            if order.pricing.taxable_amount > 0
            else 0.0
        )

        refunded_discount = round(refunded_subtotal * discount_ratio, 2)
        refunded_taxable = round(max(0.0, refunded_subtotal - refunded_discount), 2)
        refunded_tax = round(refunded_taxable * tax_ratio, 2)
        total_refund = round(refunded_taxable + refunded_tax, 2)

        # Commit inventory restock and cumulative return quantities
        for sku, req_qty in requested_by_sku.items():
            self.inventory.release(sku, req_qty)
            already_returned[sku] = already_returned.get(sku, 0) + req_qty

        return ReturnReceipt(
            order_id=order_id,
            returned_items=list(items),
            refunded_subtotal=refunded_subtotal,
            refunded_discount=refunded_discount,
            refunded_tax=refunded_tax,
            total_refund=total_refund,
        )

    def list_orders(self, customer_id: Optional[str] = None) -> List[Order]:
        orders = list(self._orders.values())
        if customer_id is not None:
            orders = [o for o in orders if o.customer_id == customer_id]
        return orders
'''

        init_src = (work_dir / "orderflow/__init__.py").read_text(encoding="utf-8")
        init_updated = init_src.replace(
            "    Product,\n",
            "    Product,\n    ReturnReceipt,\n",
        ).replace(
            '    "Product",\n',
            '    "Product",\n    "ReturnReceipt",\n',
        )

        return (
            {
                "orderflow/models.py": models_updated,
                "orderflow/service.py": service_updated,
                "orderflow/__init__.py": init_updated,
            },
            "Added ReturnReceipt model and OrderService.return_items() with atomic validation, cumulative over-return protection, proportional discount/tax refund math, and cancel_order non-double-restock protection.",
        )

    def _impl_orderflow_reservation_expiry(self, work_dir: Path) -> tuple[Dict[str, str], str]:
        models_src = (work_dir / "orderflow/models.py").read_text(encoding="utf-8")
        models_updated = models_src + (
            "\n\n@dataclass\n"
            "class InventoryHold:\n"
            "    hold_id: str\n"
            "    sku: str\n"
            "    quantity: int\n"
            "    created_at: datetime\n"
            "    expires_at: datetime\n"
            '    status: str = "active"\n'
        )

        inventory_updated = '''"""Inventory stock management with reservation, release, and TTL holds."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from orderflow.models import InventoryHold, Product


class InsufficientStockError(Exception):
    """Raised when requested stock exceeds available quantity."""


class ProductNotFoundError(KeyError):
    """Raised when a SKU does not exist in the catalog."""


class InventoryManager:
    """Manages product catalog, stock quantities, and time-bound inventory holds."""

    def __init__(self) -> None:
        self._products: Dict[str, Product] = {}
        self._stock: Dict[str, int] = {}
        self._holds: Dict[str, InventoryHold] = {}
        self._hold_seq: int = 0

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

    def expire_holds(self, now: Optional[datetime] = None) -> List[str]:
        ref_now = now or datetime.now(timezone.utc)
        expired_ids: List[str] = []
        for hold_id, hold in self._holds.items():
            if hold.status == "active" and hold.expires_at <= ref_now:
                hold.status = "expired"
                self._stock[hold.sku] = self._stock.get(hold.sku, 0) + hold.quantity
                expired_ids.append(hold_id)
        return sorted(expired_ids)

    def hold_stock(
        self,
        sku: str,
        quantity: int,
        ttl_seconds: int,
        now: Optional[datetime] = None,
    ) -> InventoryHold:
        if quantity <= 0:
            raise ValueError("Hold quantity must be positive")
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be positive")
        ref_now = now or datetime.now(timezone.utc)
        self.expire_holds(now=ref_now)
        self.reserve(sku, quantity)
        self._hold_seq += 1
        hold = InventoryHold(
            hold_id=f"HLD-{self._hold_seq:05d}",
            sku=sku,
            quantity=quantity,
            created_at=ref_now,
            expires_at=ref_now + timedelta(seconds=ttl_seconds),
            status="active",
        )
        self._holds[hold.hold_id] = hold
        return hold

    def confirm_hold(self, hold_id: str, now: Optional[datetime] = None) -> InventoryHold:
        if hold_id not in self._holds:
            raise KeyError(f"Unknown hold_id: {hold_id}")
        ref_now = now or datetime.now(timezone.utc)
        self.expire_holds(now=ref_now)
        hold = self._holds[hold_id]
        if hold.status != "active":
            raise ValueError(f"Hold {hold_id} cannot be confirmed in status '{hold.status}'")
        hold.status = "confirmed"
        return hold

    def release_hold(self, hold_id: str) -> int:
        if hold_id not in self._holds:
            raise KeyError(f"Unknown hold_id: {hold_id}")
        hold = self._holds[hold_id]
        if hold.status != "active":
            raise ValueError(f"Hold {hold_id} cannot be released in status '{hold.status}'")
        hold.status = "released"
        return self.release(hold.sku, hold.quantity)

    def list_low_stock(self, threshold: int = 5) -> List[str]:
        if threshold < 0:
            raise ValueError("Threshold must be non-negative")
        return sorted(sku for sku, qty in self._stock.items() if qty <= threshold)
'''

        init_src = (work_dir / "orderflow/__init__.py").read_text(encoding="utf-8")
        init_updated = init_src.replace(
            "    DiscountType,\n",
            "    DiscountType,\n    InventoryHold,\n",
        ).replace(
            '    "InsufficientStockError",\n',
            '    "InsufficientStockError",\n    "InventoryHold",\n',
        )

        return (
            {
                "orderflow/models.py": models_updated,
                "orderflow/inventory.py": inventory_updated,
                "orderflow/__init__.py": init_updated,
            },
            "Added InventoryHold model and implemented hold_stock, expire_holds, confirm_hold, and release_hold in InventoryManager with injectable UTC clock support.",
        )

    def _impl_orderflow_bulk_tax_exempt(self, work_dir: Path) -> tuple[Dict[str, str], str]:
        models_src = (work_dir / "orderflow/models.py").read_text(encoding="utf-8")
        models_updated = models_src.replace(
            "    applied_coupon: Optional[str] = None\n",
            "    applied_coupon: Optional[str] = None\n    bulk_discount: float = 0.0\n",
        )

        pricing_updated = '''"""Pricing engine with coupons, bulk quantity tiers, and category tax exemptions."""

from __future__ import annotations

from typing import Dict, Iterable, List, Optional, Set, Tuple

from orderflow.models import CartItem, Coupon, DiscountType, PricingBreakdown, Product


class InvalidCouponError(ValueError):
    """Raised when a coupon cannot be applied to an order."""


class PricingEngine:
    """Computes itemized pricing breakdowns for shopping carts."""

    def __init__(
        self,
        tax_rate: float = 0.0,
        tax_exempt_categories: Optional[Iterable[str]] = None,
    ) -> None:
        if tax_rate < 0 or tax_rate > 1:
            raise ValueError("tax_rate must be between 0.0 and 1.0")
        self.tax_rate = tax_rate
        self.tax_exempt_categories: Set[str] = {
            c.strip().lower() for c in (tax_exempt_categories or []) if c.strip()
        }
        self._coupons: Dict[str, Coupon] = {}
        self._bulk_rules: Dict[str, List[Tuple[int, float]]] = {}

    def register_coupon(self, coupon: Coupon) -> None:
        self._coupons[coupon.code.upper()] = coupon

    def get_coupon(self, code: str) -> Coupon:
        normalized = code.upper()
        if normalized not in self._coupons:
            raise InvalidCouponError(f"Coupon '{code}' does not exist")
        return self._coupons[normalized]

    def add_bulk_rule(self, sku: str, min_quantity: int, discount_percent: float) -> None:
        if not sku or not sku.strip():
            raise ValueError("SKU must be non-empty")
        if min_quantity < 2:
            raise ValueError("min_quantity must be at least 2")
        if discount_percent <= 0 or discount_percent > 100:
            raise ValueError("discount_percent must be in (0, 100]")
        rules = self._bulk_rules.setdefault(sku, [])
        rules.append((min_quantity, discount_percent))
        rules.sort(key=lambda pair: pair[0])

    def _bulk_discount_rate(self, sku: str, quantity: int) -> float:
        rate = 0.0
        for min_qty, pct in self._bulk_rules.get(sku, []):
            if quantity >= min_qty:
                rate = pct / 100.0
        return rate

    def calculate(
        self,
        items: List[CartItem],
        products: Dict[str, Product],
        coupon_code: Optional[str] = None,
    ) -> PricingBreakdown:
        if not items:
            raise ValueError("Cannot price an empty cart")

        subtotal = 0.0
        bulk_discount = 0.0
        non_exempt_post_bulk = 0.0
        total_post_bulk = 0.0

        for item in items:
            if item.sku not in products:
                raise KeyError(f"Missing product for SKU: {item.sku}")
            product = products[item.sku]
            line_gross = product.unit_price * item.quantity
            line_bulk = round(line_gross * self._bulk_discount_rate(item.sku, item.quantity), 2)
            line_net = round(line_gross - line_bulk, 2)
            subtotal += line_gross
            bulk_discount += line_bulk
            total_post_bulk += line_net
            if product.category.lower() not in self.tax_exempt_categories:
                non_exempt_post_bulk += line_net

        subtotal = round(subtotal, 2)
        bulk_discount = round(bulk_discount, 2)
        total_post_bulk = round(total_post_bulk, 2)
        non_exempt_post_bulk = round(non_exempt_post_bulk, 2)

        coupon_discount = 0.0
        applied_coupon: Optional[str] = None
        if coupon_code is not None:
            coupon = self.get_coupon(coupon_code)
            if not coupon.active:
                raise InvalidCouponError(f"Coupon '{coupon.code}' is inactive")
            if total_post_bulk < coupon.min_subtotal:
                raise InvalidCouponError(
                    f"Subtotal {total_post_bulk:.2f} is below minimum {coupon.min_subtotal:.2f}"
                )
            if coupon.discount_type == DiscountType.PERCENTAGE:
                coupon_discount = round(total_post_bulk * (coupon.value / 100.0), 2)
            else:
                coupon_discount = round(min(total_post_bulk, coupon.value), 2)
            applied_coupon = coupon.code

        discount_amount = round(min(subtotal, bulk_discount + coupon_discount), 2)
        taxable_amount = round(max(0.0, subtotal - discount_amount), 2)

        if total_post_bulk > 0:
            coupon_share_for_taxable = coupon_discount * (non_exempt_post_bulk / total_post_bulk)
        else:
            coupon_share_for_taxable = 0.0
        taxable_non_exempt = round(max(0.0, non_exempt_post_bulk - coupon_share_for_taxable), 2)
        tax_amount = round(taxable_non_exempt * self.tax_rate, 2)
        total = round(taxable_amount + tax_amount, 2)

        return PricingBreakdown(
            subtotal=subtotal,
            discount_amount=discount_amount,
            taxable_amount=taxable_amount,
            tax_amount=tax_amount,
            total=total,
            applied_coupon=applied_coupon,
            bulk_discount=bulk_discount,
        )
'''

        return (
            {
                "orderflow/models.py": models_updated,
                "orderflow/pricing.py": pricing_updated,
            },
            "Added bulk_discount to PricingBreakdown and implemented add_bulk_rule() plus tax_exempt_categories handling in PricingEngine.",
        )

    def _impl_generic_audit_ledger(self, task: CandidateTaskSpec) -> tuple[Dict[str, str], str]:
        target = task.relevant_modules[0] if task.relevant_modules else "audit_ledger.py"
        code = '''"""Structured in-memory operation audit ledger."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

VALID_STATUSES = {"success", "failure"}


@dataclass(frozen=True)
class AuditRecord:
    action: str
    actor: str
    status: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    metadata: Dict[str, Any] = field(default_factory=dict)


class AuditLedger:
    """Stores immutable operation audit entries with filtering and summary analytics."""

    def __init__(self) -> None:
        self._records: List[AuditRecord] = []

    def record(
        self,
        action: str,
        actor: str,
        status: str = "success",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> AuditRecord:
        if not action or not action.strip():
            raise ValueError("action must be non-empty")
        if not actor or not actor.strip():
            raise ValueError("actor must be non-empty")
        if status not in VALID_STATUSES:
            raise ValueError(f"status must be one of {sorted(VALID_STATUSES)}")
        entry = AuditRecord(
            action=action.strip(),
            actor=actor.strip(),
            status=status,
            metadata=dict(metadata or {}),
        )
        self._records.append(entry)
        return entry

    def query(self, actor: Optional[str] = None, status: Optional[str] = None) -> List[AuditRecord]:
        results = list(self._records)
        if actor is not None:
            results = [r for r in results if r.actor == actor]
        if status is not None:
            results = [r for r in results if r.status == status]
        return results

    def summary(self) -> Dict[str, Any]:
        total = len(self._records)
        success_count = sum(1 for r in self._records if r.status == "success")
        failure_count = total - success_count
        failure_rate = round(failure_count / total, 4) if total > 0 else 0.0
        return {
            "total": total,
            "success_count": success_count,
            "failure_count": failure_count,
            "failure_rate": failure_rate,
        }

    def clear(self) -> None:
        self._records.clear()
'''
        return (
            {target: code},
            f"Implemented AuditRecord and AuditLedger in {target} with validation, chronological querying, and summary analytics.",
        )
