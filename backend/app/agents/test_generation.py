"""Agent 4: Independent Test Generation Agent — STRICTLY BLINDED from Reference Implementation."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from app.agents.base import BaseAgent
from app.llm.provider import BaseLLMProvider, LocalDevProvider
from app.prompts.registry import get_prompt
from app.schemas.agents import (
    CandidateTaskSpec,
    RepoIntelligenceReport,
    TestCaseDescription,
    TestSuiteOutput,
)


@dataclass(frozen=True)
class TestGenerationInput:
    """Deliberate information barrier: contains ONLY baseline intelligence and task spec.
    Reference implementation patches or explanations are NEVER passed to Agent 4.
    """

    task: CandidateTaskSpec
    intelligence: RepoIntelligenceReport
    baseline_commit_sha: str


class TestGenerationAgent(BaseAgent[TestGenerationInput, TestSuiteOutput]):
    """Generates independent feature, edge-case, negative, boundary, and regression tests."""

    agent_name = "TestGenerationAgent"
    prompt_version = "v1.0.0"

    def __init__(self, llm_provider: Optional[BaseLLMProvider] = None) -> None:
        super().__init__(max_retries=2, timeout_seconds=120)
        self.llm_provider = llm_provider or LocalDevProvider()

    def _summarize_input(self, payload: TestGenerationInput) -> Dict[str, Any]:
        return {
            "task_code": payload.task.task_code,
            "blinded_from_implementation": True,
            "acceptance_criteria_count": len(payload.task.acceptance_criteria),
        }

    def _summarize_output(self, result: TestSuiteOutput) -> Dict[str, Any]:
        return {
            "task_code": result.task_code,
            "blinded": result.blinded_from_implementation,
            "test_files": list(result.test_files.keys()),
            "total_tests": result.total_tests,
            "mapped_criteria": len(result.requirement_to_test_map),
        }

    def _execute(self, payload: TestGenerationInput) -> TestSuiteOutput:
        if not self.llm_provider.is_local_dev:
            return self._execute_via_llm(payload)
        return self._execute_local_dev(payload)

    def _execute_via_llm(self, payload: TestGenerationInput) -> TestSuiteOutput:
        tpl = get_prompt("test_generation")
        interfaces = [
            {"path": m.path, "symbols": [s.model_dump() for s in m.symbols]}
            for m in payload.intelligence.modules
            if not m.is_test
        ]
        raw = self.llm_provider.complete_json(
            system_prompt=tpl.system_prompt,
            user_prompt=tpl.user_template.format(
                task_json=payload.task.model_dump_json(indent=2),
                interfaces_context=json.dumps(interfaces, indent=2),
            ),
            temperature=0.15,
        )
        test_files = {str(k): str(v) for k, v in raw.get("test_files", {}).items()}
        descriptions = [TestCaseDescription.model_validate(d) for d in raw.get("test_case_descriptions", [])]
        req_map = {str(k): [str(t) for t in v] for k, v in raw.get("requirement_to_test_map", {}).items()}
        expected = {str(k): str(v) for k, v in raw.get("expected_outcomes", {}).items()}
        total_tests = sum(len(re.findall(r"^\s*def\s+(test_\w+)\s*\(", src, re.M)) for src in test_files.values())
        return TestSuiteOutput(
            task_code=payload.task.task_code,
            blinded_from_implementation=True,
            test_files=test_files,
            test_case_descriptions=descriptions,
            requirement_to_test_map=req_map,
            expected_outcomes=expected,
            coverage_report={
                "criteria_total": len(payload.task.acceptance_criteria),
                "criteria_mapped": len(req_map),
                "criteria_coverage_pct": round(
                    100.0 * len(req_map) / max(1, len(payload.task.acceptance_criteria)), 1
                ),
            },
            total_tests=total_tests,
            generation_mode=self.llm_provider.provider_name,
        )

    def _execute_local_dev(self, payload: TestGenerationInput) -> TestSuiteOutput:
        key = payload.task.template_key or ""
        if key == "orderflow_tiered_loyalty":
            return self._tests_orderflow_tiered_loyalty(payload.task)
        if key == "orderflow_order_analytics":
            return self._tests_orderflow_order_analytics(payload.task)
        if key == "orderflow_partial_refund":
            return self._tests_orderflow_partial_refund(payload.task)
        if key == "orderflow_reservation_expiry":
            return self._tests_orderflow_reservation_expiry(payload.task)
        if key == "orderflow_bulk_tax_exempt":
            return self._tests_orderflow_bulk_tax_exempt(payload.task)
        return self._tests_generic_audit_ledger(payload.task)

    def _build_suite(
        self,
        task: CandidateTaskSpec,
        filename: str,
        code: str,
        cases: List[TestCaseDescription],
    ) -> TestSuiteOutput:
        req_map: Dict[str, List[str]] = {}
        expected_map: Dict[str, str] = {}
        for c in cases:
            expected_map[c.test_name] = c.expected_outcome
            for ac in c.criterion_codes:
                req_map.setdefault(ac, []).append(c.test_name)

        total_criteria = len(task.acceptance_criteria)
        mapped_criteria = len(set(req_map.keys()) & {ac.criterion_code for ac in task.acceptance_criteria})
        categories = sorted({c.category for c in cases})

        return TestSuiteOutput(
            task_code=task.task_code,
            blinded_from_implementation=True,
            test_files={filename: code},
            test_case_descriptions=cases,
            requirement_to_test_map=req_map,
            expected_outcomes=expected_map,
            coverage_report={
                "criteria_total": total_criteria,
                "criteria_mapped": mapped_criteria,
                "criteria_coverage_pct": round(100.0 * mapped_criteria / max(1, total_criteria), 1),
                "categories_covered": categories,
            },
            total_tests=len(cases),
            generation_mode="local_dev",
        )

    def _tests_orderflow_tiered_loyalty(self, task: CandidateTaskSpec) -> TestSuiteOutput:
        code = '''"""Independent specification-driven tests for Tiered Customer Loyalty Discounts."""

import pytest
from orderflow import (
    CartItem,
    Coupon,
    CustomerTier,
    DiscountType,
    InvalidCouponError,
    InventoryManager,
    OrderService,
    PricingEngine,
    Product,
)


def _setup_service(tax_rate: float = 0.1) -> OrderService:
    inv = InventoryManager()
    inv.add_product(Product(sku="KB-01", name="Keyboard", unit_price=100.0), 20)
    inv.add_product(Product(sku="MS-02", name="Mouse", unit_price=50.0), 20)
    pricing = PricingEngine(tax_rate=tax_rate)
    pricing.register_coupon(Coupon(code="SAVE10", discount_type=DiscountType.PERCENTAGE, value=10.0))
    pricing.register_coupon(Coupon(code="FLAT25", discount_type=DiscountType.FIXED, value=25.0, min_subtotal=100.0))
    pricing.register_coupon(Coupon(code="HUGE200", discount_type=DiscountType.FIXED, value=200.0))
    return OrderService(inventory=inv, pricing=pricing)


def test_customer_tier_enum_exports_all_four_tiers() -> None:
    assert {t.name for t in CustomerTier} == {"STANDARD", "SILVER", "GOLD", "PLATINUM"}


def test_loyalty_tier_discount_rates_without_coupon() -> None:
    svc = _setup_service(tax_rate=0.1)
    silver = svc.create_order("c1", [CartItem("KB-01", 2)], customer_tier=CustomerTier.SILVER)
    assert silver.pricing.loyalty_discount == 10.0
    assert silver.pricing.taxable_amount == 190.0
    assert silver.pricing.tax_amount == 19.0
    assert silver.pricing.total == 209.0

    gold = svc.create_order("c2", [CartItem("KB-01", 2)], customer_tier=CustomerTier.GOLD)
    assert gold.pricing.loyalty_discount == 20.0
    assert gold.pricing.total == 198.0

    plat = svc.create_order("c3", [CartItem("KB-01", 2)], customer_tier=CustomerTier.PLATINUM)
    assert plat.pricing.loyalty_discount == 30.0
    assert plat.pricing.total == 187.0


def test_non_stacking_selects_higher_discount_exclusively() -> None:
    svc = _setup_service(tax_rate=0.0)
    # Subtotal $200: PLATINUM = $30 vs SAVE10 = $20 -> PLATINUM wins
    o1 = svc.create_order("c1", [CartItem("KB-01", 2)], coupon_code="SAVE10", customer_tier=CustomerTier.PLATINUM, allow_coupon_stacking=False)
    assert o1.pricing.loyalty_discount == 30.0
    assert o1.pricing.discount_amount == 30.0
    assert o1.pricing.applied_coupon is None
    assert o1.pricing.total == 170.0

    # Subtotal $100: SILVER = $5 vs FLAT25 = $25 -> FLAT25 wins
    o2 = svc.create_order("c2", [CartItem("KB-01", 1)], coupon_code="FLAT25", customer_tier=CustomerTier.SILVER, allow_coupon_stacking=False)
    assert o2.pricing.loyalty_discount == 0.0
    assert o2.pricing.discount_amount == 25.0
    assert o2.pricing.applied_coupon == "FLAT25"
    assert o2.pricing.total == 75.0


def test_stacking_applies_loyalty_then_coupon_and_clamps_at_subtotal() -> None:
    svc = _setup_service(tax_rate=0.0)
    # Subtotal $200: GOLD ($20) -> post-loyalty $180 -> SAVE10 ($18) -> total discount $38
    stacked = svc.create_order("c1", [CartItem("KB-01", 2)], coupon_code="SAVE10", customer_tier=CustomerTier.GOLD, allow_coupon_stacking=True)
    assert stacked.pricing.loyalty_discount == 20.0
    assert stacked.pricing.discount_amount == 38.0
    assert stacked.pricing.taxable_amount == 162.0
    assert stacked.pricing.applied_coupon == "SAVE10"

    # Clamping boundary: huge fixed coupon must never create negative total
    clamped = svc.create_order("c2", [CartItem("MS-02", 1)], coupon_code="HUGE200", customer_tier=CustomerTier.PLATINUM, allow_coupon_stacking=True)
    assert clamped.pricing.taxable_amount == 0.0
    assert clamped.pricing.total == 0.0


def test_invalid_coupon_still_rejected_with_loyalty_tier() -> None:
    svc = _setup_service()
    with pytest.raises(InvalidCouponError):
        svc.create_order("c1", [CartItem("MS-02", 1)], coupon_code="FLAT25", customer_tier=CustomerTier.PLATINUM)
    with pytest.raises(InvalidCouponError):
        svc.create_order("c1", [CartItem("KB-01", 1)], coupon_code="NONEXISTENT", customer_tier=CustomerTier.GOLD)


def test_standard_default_preserves_baseline_backward_compatibility() -> None:
    svc = _setup_service(tax_rate=0.1)
    order = svc.create_order("c1", [CartItem("KB-01", 1)])
    assert order.pricing.loyalty_discount == 0.0
    assert order.pricing.discount_amount == 0.0
    assert order.pricing.total == 110.0
'''
        cases = [
            TestCaseDescription(test_name="test_customer_tier_enum_exports_all_four_tiers", category="positive", criterion_codes=["AC-1"], description="Verify CustomerTier enum values and package export.", expected_outcome="All 4 tiers exported"),
            TestCaseDescription(test_name="test_loyalty_tier_discount_rates_without_coupon", category="feature", criterion_codes=["AC-2"], description="Verify SILVER 5%, GOLD 10%, PLATINUM 15% math.", expected_outcome="Exact discount and tax values"),
            TestCaseDescription(test_name="test_non_stacking_selects_higher_discount_exclusively", category="edge_case", criterion_codes=["AC-3"], description="Verify best-single-discount selection when stacking disabled.", expected_outcome="Higher discount applied exclusively"),
            TestCaseDescription(test_name="test_stacking_applies_loyalty_then_coupon_and_clamps_at_subtotal", category="boundary", criterion_codes=["AC-4"], description="Verify sequential stacking and zero-floor clamping.", expected_outcome="Loyalty then coupon applied without negative totals"),
            TestCaseDescription(test_name="test_invalid_coupon_still_rejected_with_loyalty_tier", category="negative", criterion_codes=["AC-5"], description="Verify invalid/min-subtotal coupons still raise InvalidCouponError.", expected_outcome="InvalidCouponError raised"),
            TestCaseDescription(test_name="test_standard_default_preserves_baseline_backward_compatibility", category="regression", criterion_codes=["AC-6"], description="Verify omitted tier defaults to 0% loyalty discount.", expected_outcome="Baseline behavior preserved"),
        ]
        return self._build_suite(task, "tests/test_feature_tiered_loyalty.py", code, cases)

    def _tests_orderflow_order_analytics(self, task: CandidateTaskSpec) -> TestSuiteOutput:
        code = '''"""Independent specification-driven tests for Order Sales & SKU Velocity Analytics."""

import pytest
from orderflow import (
    CartItem,
    Coupon,
    DiscountType,
    InventoryManager,
    OrderService,
    PricingEngine,
    Product,
    SalesSummary,
    SkuVelocity,
)


def _setup_service() -> OrderService:
    inv = InventoryManager()
    inv.add_product(Product(sku="A-100", name="Adapter", unit_price=40.0), 50)
    inv.add_product(Product(sku="B-200", name="Battery", unit_price=100.0), 50)
    inv.add_product(Product(sku="C-300", name="Cable", unit_price=20.0), 50)
    pricing = PricingEngine(tax_rate=0.1)
    pricing.register_coupon(Coupon(code="TEN", discount_type=DiscountType.PERCENTAGE, value=10.0))
    return OrderService(inventory=inv, pricing=pricing)


def test_empty_service_returns_zeroed_summary() -> None:
    svc = _setup_service()
    summary = svc.generate_sales_summary()
    assert isinstance(summary, SalesSummary)
    assert summary.total_orders == 0
    assert summary.confirmed_orders == 0
    assert summary.cancelled_orders == 0
    assert summary.gross_revenue == 0.0
    assert summary.average_order_value == 0.0
    assert summary.cancellation_rate == 0.0
    assert summary.top_skus == []


def test_confirmed_orders_aggregate_revenue_discounts_tax_and_aov() -> None:
    svc = _setup_service()
    svc.create_order("c1", [CartItem("B-200", 1)], coupon_code="TEN")  # sub 100, disc 10, tax 9, tot 99
    svc.create_order("c2", [CartItem("A-100", 2)])  # sub 80, disc 0, tax 8, tot 88
    summary = svc.generate_sales_summary()
    assert summary.total_orders == 2
    assert summary.confirmed_orders == 2
    assert summary.total_discounts == 10.0
    assert summary.total_tax == 17.0
    assert summary.gross_revenue == 187.0
    assert summary.average_order_value == 93.5


def test_cancelled_orders_excluded_from_revenue_and_velocity() -> None:
    svc = _setup_service()
    svc.create_order("c1", [CartItem("A-100", 2)])
    cancelled = svc.create_order("c2", [CartItem("B-200", 5)])
    svc.cancel_order(cancelled.order_id)

    summary = svc.generate_sales_summary()
    assert summary.total_orders == 2
    assert summary.confirmed_orders == 1
    assert summary.cancelled_orders == 1
    assert summary.cancellation_rate == 0.5
    assert [s.sku for s in summary.top_skus] == ["A-100"]


def test_top_n_and_deterministic_tie_breaking() -> None:
    svc = _setup_service()
    svc.create_order("c1", [CartItem("C-300", 3), CartItem("A-100", 3), CartItem("B-200", 1)])
    summary = svc.generate_sales_summary(top_n=2)
    assert len(summary.top_skus) == 2
    assert [s.sku for s in summary.top_skus] == ["A-100", "C-300"]
    assert all(isinstance(s, SkuVelocity) for s in summary.top_skus)


def test_invalid_top_n_raises_value_error() -> None:
    svc = _setup_service()
    with pytest.raises(ValueError):
        svc.generate_sales_summary(top_n=0)
    with pytest.raises(ValueError):
        svc.generate_sales_summary(top_n=-3)
'''
        cases = [
            TestCaseDescription(test_name="test_empty_service_returns_zeroed_summary", category="boundary", criterion_codes=["AC-1"], description="Verify empty order ledger produces safe zeroed metrics.", expected_outcome="Zeroed SalesSummary without division by zero"),
            TestCaseDescription(test_name="test_confirmed_orders_aggregate_revenue_discounts_tax_and_aov", category="positive", criterion_codes=["AC-2"], description="Verify revenue, discount, tax, and AOV sums.", expected_outcome="Exact numeric totals"),
            TestCaseDescription(test_name="test_cancelled_orders_excluded_from_revenue_and_velocity", category="feature", criterion_codes=["AC-3"], description="Verify cancelled orders excluded from revenue and SKU ranking.", expected_outcome="Accurate cancellation rate and clean net revenue"),
            TestCaseDescription(test_name="test_top_n_and_deterministic_tie_breaking", category="edge_case", criterion_codes=["AC-4"], description="Verify top_n slicing and lexicographical tie-break.", expected_outcome="Sorted top_skus matching (-units, sku)"),
            TestCaseDescription(test_name="test_invalid_top_n_raises_value_error", category="input_validation", criterion_codes=["AC-5"], description="Verify top_n <= 0 raises ValueError.", expected_outcome="ValueError raised"),
        ]
        return self._build_suite(task, "tests/test_feature_order_analytics.py", code, cases)

    def _tests_orderflow_partial_refund(self, task: CandidateTaskSpec) -> TestSuiteOutput:
        code = '''"""Independent specification-driven tests for Partial Order Returns & Refunds."""

import pytest
from orderflow import (
    CartItem,
    Coupon,
    DiscountType,
    InventoryManager,
    OrderNotFoundError,
    OrderService,
    OrderStateError,
    PricingEngine,
    Product,
    ReturnReceipt,
)


def _setup_service() -> OrderService:
    inv = InventoryManager()
    inv.add_product(Product(sku="KB-01", name="Keyboard", unit_price=100.0), 10)
    inv.add_product(Product(sku="MS-02", name="Mouse", unit_price=50.0), 10)
    pricing = PricingEngine(tax_rate=0.1)
    pricing.register_coupon(Coupon(code="SAVE10", discount_type=DiscountType.PERCENTAGE, value=10.0))
    return OrderService(inventory=inv, pricing=pricing)


def test_partial_return_restocks_and_returns_receipt() -> None:
    svc = _setup_service()
    order = svc.create_order("c1", [CartItem("KB-01", 2), CartItem("MS-02", 2)])
    assert svc.inventory.get_stock("KB-01") == 8

    receipt = svc.return_items(order.order_id, [CartItem("KB-01", 1)])
    assert isinstance(receipt, ReturnReceipt)
    assert receipt.order_id == order.order_id
    assert receipt.refunded_subtotal == 100.0
    assert receipt.refunded_tax == 10.0
    assert receipt.total_refund == 110.0
    assert svc.inventory.get_stock("KB-01") == 9


def test_sequential_returns_and_over_return_atomic_rejection() -> None:
    svc = _setup_service()
    order = svc.create_order("c1", [CartItem("KB-01", 2)])
    svc.return_items(order.order_id, [CartItem("KB-01", 1)])
    assert svc.inventory.get_stock("KB-01") == 9

    with pytest.raises(ValueError):
        svc.return_items(order.order_id, [CartItem("KB-01", 2)])
    assert svc.inventory.get_stock("KB-01") == 9

    # Final valid unit return
    svc.return_items(order.order_id, [CartItem("KB-01", 1)])
    assert svc.inventory.get_stock("KB-01") == 10


def test_return_on_cancelled_or_unknown_order_or_unpurchased_sku_rejected() -> None:
    svc = _setup_service()
    order = svc.create_order("c1", [CartItem("KB-01", 1)])
    with pytest.raises(ValueError):
        svc.return_items(order.order_id, [CartItem("MS-02", 1)])
    with pytest.raises(ValueError):
        svc.return_items(order.order_id, [])
    with pytest.raises(OrderNotFoundError):
        svc.return_items("ORD-99999", [CartItem("KB-01", 1)])

    svc.cancel_order(order.order_id)
    with pytest.raises(OrderStateError):
        svc.return_items(order.order_id, [CartItem("KB-01", 1)])


def test_proportional_refund_with_coupon_and_cancel_no_double_restock() -> None:
    svc = _setup_service()
    # 2x KB-01 ($200) -> 10% coupon ($20) -> taxable $180 -> 10% tax ($18) -> total $198
    order = svc.create_order("c1", [CartItem("KB-01", 2)], coupon_code="SAVE10")
    receipt = svc.return_items(order.order_id, [CartItem("KB-01", 1)])
    assert receipt.refunded_subtotal == 100.0
    assert receipt.refunded_discount == 10.0
    assert receipt.refunded_tax == 9.0
    assert receipt.total_refund == 99.0

    # Cancelling after partial return only releases the 1 remaining unit
    svc.cancel_order(order.order_id)
    assert svc.inventory.get_stock("KB-01") == 10
'''
        cases = [
            TestCaseDescription(test_name="test_partial_return_restocks_and_returns_receipt", category="positive", criterion_codes=["AC-1"], description="Verify partial return restocks SKU and computes receipt.", expected_outcome="Inventory +1 and exact ReturnReceipt"),
            TestCaseDescription(test_name="test_sequential_returns_and_over_return_atomic_rejection", category="edge_case", criterion_codes=["AC-2"], description="Verify cumulative return cap rejects over-returns atomically.", expected_outcome="ValueError without stock mutation"),
            TestCaseDescription(test_name="test_return_on_cancelled_or_unknown_order_or_unpurchased_sku_rejected", category="failure_handling", criterion_codes=["AC-3"], description="Verify error handling for invalid orders/SKUs.", expected_outcome="Expected domain exceptions raised"),
            TestCaseDescription(test_name="test_proportional_refund_with_coupon_and_cancel_no_double_restock", category="feature", criterion_codes=["AC-4"], description="Verify proportional discount/tax refund and safe subsequent cancellation.", expected_outcome="Proportional refund and exact stock=10"),
        ]
        return self._build_suite(task, "tests/test_feature_partial_refund.py", code, cases)

    def _tests_orderflow_reservation_expiry(self, task: CandidateTaskSpec) -> TestSuiteOutput:
        code = '''"""Independent specification-driven tests for Time-Bound Inventory Holds."""

from datetime import datetime, timedelta, timezone
import pytest
from orderflow import InsufficientStockError, InventoryHold, InventoryManager, Product


def _setup_inv() -> InventoryManager:
    inv = InventoryManager()
    inv.add_product(Product(sku="GPU-1", name="Accelerator", unit_price=999.0), 5)
    return inv


def test_hold_stock_deducts_inventory_and_returns_active_hold() -> None:
    inv = _setup_inv()
    t0 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
    hold = inv.hold_stock("GPU-1", 3, ttl_seconds=120, now=t0)
    assert isinstance(hold, InventoryHold)
    assert hold.status == "active"
    assert inv.get_stock("GPU-1") == 2


def test_expire_holds_reclaims_only_expired_holds() -> None:
    inv = _setup_inv()
    t0 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
    h1 = inv.hold_stock("GPU-1", 2, ttl_seconds=60, now=t0)
    h2 = inv.hold_stock("GPU-1", 2, ttl_seconds=300, now=t0)
    assert inv.get_stock("GPU-1") == 1

    expired = inv.expire_holds(now=t0 + timedelta(seconds=60))
    assert expired == [h1.hold_id]
    assert inv.get_stock("GPU-1") == 3
    assert h2.status == "active"


def test_confirm_hold_succeeds_when_active_and_fails_when_expired() -> None:
    inv = _setup_inv()
    t0 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
    h1 = inv.hold_stock("GPU-1", 2, ttl_seconds=60, now=t0)
    confirmed = inv.confirm_hold(h1.hold_id, now=t0 + timedelta(seconds=30))
    assert confirmed.status == "confirmed"
    assert inv.get_stock("GPU-1") == 3

    h2 = inv.hold_stock("GPU-1", 2, ttl_seconds=30, now=t0)
    with pytest.raises(ValueError):
        inv.confirm_hold(h2.hold_id, now=t0 + timedelta(seconds=45))
    assert inv.get_stock("GPU-1") == 3


def test_release_hold_restores_once_and_rejects_double_release() -> None:
    inv = _setup_inv()
    t0 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
    h = inv.hold_stock("GPU-1", 4, ttl_seconds=60, now=t0)
    assert inv.release_hold(h.hold_id) == 5
    with pytest.raises(ValueError):
        inv.release_hold(h.hold_id)


def test_hold_validation_and_automatic_reclamation_on_new_hold() -> None:
    inv = _setup_inv()
    t0 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
    with pytest.raises(ValueError):
        inv.hold_stock("GPU-1", 0, ttl_seconds=60, now=t0)
    with pytest.raises(ValueError):
        inv.hold_stock("GPU-1", 1, ttl_seconds=0, now=t0)

    inv.hold_stock("GPU-1", 5, ttl_seconds=30, now=t0)
    with pytest.raises(InsufficientStockError):
        inv.hold_stock("GPU-1", 1, ttl_seconds=30, now=t0 + timedelta(seconds=10))

    # After TTL expires, new hold automatically reclaims expired stock
    h_new = inv.hold_stock("GPU-1", 4, ttl_seconds=60, now=t0 + timedelta(seconds=31))
    assert h_new.status == "active"
    assert inv.get_stock("GPU-1") == 1
'''
        cases = [
            TestCaseDescription(test_name="test_hold_stock_deducts_inventory_and_returns_active_hold", category="positive", criterion_codes=["AC-1"], description="Verify active hold deducts available stock.", expected_outcome="Active InventoryHold created"),
            TestCaseDescription(test_name="test_expire_holds_reclaims_only_expired_holds", category="boundary", criterion_codes=["AC-2"], description="Verify TTL boundary expires due holds only.", expected_outcome="Expired hold reclaimed, unexpired intact"),
            TestCaseDescription(test_name="test_confirm_hold_succeeds_when_active_and_fails_when_expired", category="failure_handling", criterion_codes=["AC-3"], description="Verify confirm_hold enforces expiration.", expected_outcome="ValueError on expired hold"),
            TestCaseDescription(test_name="test_release_hold_restores_once_and_rejects_double_release", category="edge_case", criterion_codes=["AC-4"], description="Verify idempotency guard on release_hold.", expected_outcome="Stock restored once; second call raises ValueError"),
            TestCaseDescription(test_name="test_hold_validation_and_automatic_reclamation_on_new_hold", category="input_validation", criterion_codes=["AC-5"], description="Verify input validation and transparent reclamation.", expected_outcome="Invalid inputs rejected and expired stock reclaimed"),
        ]
        return self._build_suite(task, "tests/test_feature_inventory_holds.py", code, cases)

    def _tests_orderflow_bulk_tax_exempt(self, task: CandidateTaskSpec) -> TestSuiteOutput:
        code = '''"""Independent specification-driven tests for Bulk Pricing & Category Tax Exemptions."""

import pytest
from orderflow import CartItem, Coupon, DiscountType, PricingEngine, Product


def test_bulk_tier_applies_highest_qualifying_bracket() -> None:
    engine = PricingEngine(tax_rate=0.0)
    engine.add_bulk_rule("KB-01", min_quantity=5, discount_percent=10.0)
    engine.add_bulk_rule("KB-01", min_quantity=10, discount_percent=20.0)
    products = {"KB-01": Product(sku="KB-01", name="Keyboard", unit_price=100.0, category="peripherals")}

    below = engine.calculate([CartItem("KB-01", 4)], products)
    assert below.bulk_discount == 0.0
    assert below.total == 400.0

    tier1 = engine.calculate([CartItem("KB-01", 5)], products)
    assert tier1.bulk_discount == 50.0
    assert tier1.total == 450.0

    tier2 = engine.calculate([CartItem("KB-01", 10)], products)
    assert tier2.bulk_discount == 200.0
    assert tier2.total == 800.0


def test_tax_exempt_categories_incur_zero_tax() -> None:
    engine = PricingEngine(tax_rate=0.1, tax_exempt_categories={"essentials"})
    products = {
        "MED-1": Product(sku="MED-1", name="First Aid", unit_price=50.0, category="essentials"),
        "KB-01": Product(sku="KB-01", name="Keyboard", unit_price=100.0, category="peripherals"),
    }
    exempt_only = engine.calculate([CartItem("MED-1", 2)], products)
    assert exempt_only.tax_amount == 0.0
    assert exempt_only.total == 100.0

    mixed = engine.calculate([CartItem("MED-1", 2), CartItem("KB-01", 1)], products)
    assert mixed.tax_amount == 10.0
    assert mixed.total == 210.0


def test_invalid_bulk_rule_parameters_rejected() -> None:
    engine = PricingEngine()
    with pytest.raises(ValueError):
        engine.add_bulk_rule("KB-01", min_quantity=1, discount_percent=10.0)
    with pytest.raises(ValueError):
        engine.add_bulk_rule("KB-01", min_quantity=5, discount_percent=0.0)
    with pytest.raises(ValueError):
        engine.add_bulk_rule("KB-01", min_quantity=5, discount_percent=101.0)


def test_combined_bulk_coupon_and_mixed_tax_exempt_cart() -> None:
    engine = PricingEngine(tax_rate=0.1, tax_exempt_categories={"essentials"})
    engine.add_bulk_rule("KB-01", min_quantity=5, discount_percent=10.0)
    engine.register_coupon(Coupon(code="TEN", discount_type=DiscountType.PERCENTAGE, value=10.0))
    products = {
        "KB-01": Product(sku="KB-01", name="Keyboard", unit_price=100.0, category="peripherals"),
        "MED-1": Product(sku="MED-1", name="First Aid", unit_price=50.0, category="essentials"),
    }
    # KB-01: 5*100=500 - 10% bulk(50) = 450 (taxable). MED-1: 2*50=100 (exempt). Post-bulk = 550.
    # TEN coupon = 55 -> taxable_amount = 495. Non-exempt post-coupon = 450 - 45 = 405 -> tax = 40.5 -> total = 535.5
    res = engine.calculate([CartItem("KB-01", 5), CartItem("MED-1", 2)], products, coupon_code="TEN")
    assert res.bulk_discount == 50.0
    assert res.discount_amount == 105.0
    assert res.tax_amount == 40.5
    assert res.total == 535.5
'''
        cases = [
            TestCaseDescription(test_name="test_bulk_tier_applies_highest_qualifying_bracket", category="positive", criterion_codes=["AC-1"], description="Verify bulk bracket progression.", expected_outcome="Highest qualifying tier discount applied"),
            TestCaseDescription(test_name="test_tax_exempt_categories_incur_zero_tax", category="feature", criterion_codes=["AC-2"], description="Verify tax-exempt category exclusion.", expected_outcome="Exempt items untaxed, standard items taxed"),
            TestCaseDescription(test_name="test_invalid_bulk_rule_parameters_rejected", category="input_validation", criterion_codes=["AC-3"], description="Verify invalid min_quantity and discount_percent raise ValueError.", expected_outcome="ValueError raised"),
            TestCaseDescription(test_name="test_combined_bulk_coupon_and_mixed_tax_exempt_cart", category="edge_case", criterion_codes=["AC-4"], description="Verify bulk + coupon + mixed exemption calculation.", expected_outcome="Exact proportional tax and total"),
        ]
        return self._build_suite(task, "tests/test_feature_bulk_tax_exempt.py", code, cases)

    def _tests_generic_audit_ledger(self, task: CandidateTaskSpec) -> TestSuiteOutput:
        mod_path = task.relevant_modules[0] if task.relevant_modules else "audit_ledger.py"
        import_path = mod_path.removesuffix(".py").replace("/", ".")
        code = f'''"""Independent specification-driven tests for AuditLedger."""

import pytest
from {import_path} import AuditLedger, AuditRecord


def test_record_and_order_preservation() -> None:
    ledger = AuditLedger()
    r1 = ledger.record("create", "alice", "success", {{"id": 1}})
    r2 = ledger.record("delete", "bob", "failure")
    assert isinstance(r1, AuditRecord)
    assert [r.action for r in ledger.query()] == ["create", "delete"]
    assert r2.status == "failure"


def test_query_filters_by_actor_and_status() -> None:
    ledger = AuditLedger()
    ledger.record("op1", "alice", "success")
    ledger.record("op2", "alice", "failure")
    ledger.record("op3", "bob", "failure")
    assert len(ledger.query(actor="alice")) == 2
    assert len(ledger.query(status="failure")) == 2
    assert [r.action for r in ledger.query(actor="alice", status="failure")] == ["op2"]


def test_summary_counts_and_empty_ledger() -> None:
    ledger = AuditLedger()
    assert ledger.summary() == {{"total": 0, "success_count": 0, "failure_count": 0, "failure_rate": 0.0}}
    ledger.record("op1", "alice", "success")
    ledger.record("op2", "bob", "failure")
    assert ledger.summary() == {{"total": 2, "success_count": 1, "failure_count": 1, "failure_rate": 0.5}}


def test_invalid_inputs_raise_value_error() -> None:
    ledger = AuditLedger()
    with pytest.raises(ValueError):
        ledger.record("", "alice", "success")
    with pytest.raises(ValueError):
        ledger.record("op", "", "success")
    with pytest.raises(ValueError):
        ledger.record("op", "alice", "unknown")
'''
        cases = [
            TestCaseDescription(test_name="test_record_and_order_preservation", category="positive", criterion_codes=["AC-1"], description="Verify record creation and chronological order.", expected_outcome="Immutable records preserved in order"),
            TestCaseDescription(test_name="test_query_filters_by_actor_and_status", category="feature", criterion_codes=["AC-2"], description="Verify filtering by actor and status.", expected_outcome="Accurate filtered list"),
            TestCaseDescription(test_name="test_summary_counts_and_empty_ledger", category="edge_case", criterion_codes=["AC-3"], description="Verify summary statistics including empty ledger.", expected_outcome="Exact counts and failure rate"),
            TestCaseDescription(test_name="test_invalid_inputs_raise_value_error", category="negative", criterion_codes=["AC-4"], description="Verify invalid action, actor, or status rejected.", expected_outcome="ValueError raised"),
        ]
        return self._build_suite(task, "tests/test_feature_audit_ledger.py", code, cases)
