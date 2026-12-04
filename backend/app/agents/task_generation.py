"""Agent 2: Coding Task Generation Agent — generates diverse, realistic feature-level engineering tasks."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.agents.base import BaseAgent
from app.llm.provider import BaseLLMProvider, LocalDevProvider
from app.prompts.registry import get_prompt
from app.schemas.agents import (
    AcceptanceCriterionSpec,
    CandidateTaskSpec,
    RepoIntelligenceReport,
    TaskGenerationOutput,
)


@dataclass
class TaskGenerationInput:
    intelligence: RepoIntelligenceReport
    num_tasks: int = 3
    complexity_preference: str = "mixed"  # mixed | low | medium | high
    existing_task_titles: List[str] = field(default_factory=list)


def _orderflow_task_catalog() -> List[Dict[str, Any]]:
    """Rich, meaningfully distinct enterprise feature specs grounded in OrderFlow's exact baseline modules."""
    return [
        {
            "template_key": "orderflow_tiered_loyalty",
            "title": "Implement Tiered Customer Loyalty Discounts with Stacking Policy",
            "category": "pricing_logic",
            "complexity": "medium",
            "business_scenario": (
                "Enterprise B2B and VIP retail customers participate in a 4-tier loyalty program "
                "(STANDARD, SILVER, GOLD, PLATINUM). The pricing engine must apply tier discounts cleanly "
                "alongside promotional coupons while enforcing a configurable stacking rule."
            ),
            "problem_statement": (
                "Extend OrderFlow's models, PricingEngine, and OrderService to support CustomerTier loyalty "
                "discounts (STANDARD=0%, SILVER=5%, GOLD=10%, PLATINUM=15%) with a configurable "
                "stack_loyalty_with_coupon policy. When stacking is disabled, apply whichever single discount "
                "(loyalty or coupon) yields the larger savings. Existing callers omitting customer_tier must "
                "retain identical baseline behavior."
            ),
            "functional_requirements": [
                "Add a CustomerTier(str, Enum) in orderflow/models.py with STANDARD, SILVER, GOLD, PLATINUM.",
                "Expose loyalty discount rates (0%, 5%, 10%, 15%) and accept optional customer_tier and allow_coupon_stacking=False in PricingEngine.calculate().",
                "When allow_coupon_stacking is True, apply loyalty discount first, then apply coupon discount against the post-loyalty amount (never allowing total discount to exceed subtotal).",
                "When allow_coupon_stacking is False and both a coupon and loyalty tier apply, select the discount with the greater monetary reduction (tie-break to coupon).",
                "Extend PricingBreakdown with loyalty_discount: float = 0.0 (defaulting to 0.0 for backward compatibility) and thread optional customer_tier through OrderService.create_order().",
                "Export CustomerTier from orderflow/__init__.py.",
            ],
            "non_functional_requirements": [
                "All monetary values must be rounded to 2 decimal places consistently.",
                "Zero breaking changes to existing OrderService.create_order() and PricingEngine.calculate() signatures.",
            ],
            "acceptance_criteria": [
                AcceptanceCriterionSpec(
                    criterion_code="AC-1",
                    description="CustomerTier enum defines STANDARD, SILVER, GOLD, PLATINUM and is exported from orderflow.",
                    verification_type="functional",
                ),
                AcceptanceCriterionSpec(
                    criterion_code="AC-2",
                    description="SILVER (5%), GOLD (10%), and PLATINUM (15%) tiers compute exact loyalty_discount and reduce taxable_amount and total accurately.",
                    verification_type="functional",
                ),
                AcceptanceCriterionSpec(
                    criterion_code="AC-3",
                    description="When allow_coupon_stacking=False, the higher discount between coupon and loyalty tier is applied exclusively without double-discounting.",
                    verification_type="edge_case",
                ),
                AcceptanceCriterionSpec(
                    criterion_code="AC-4",
                    description="When allow_coupon_stacking=True, loyalty discount applies before coupon discount and total discount never exceeds subtotal.",
                    verification_type="edge_case",
                ),
                AcceptanceCriterionSpec(
                    criterion_code="AC-5",
                    description="Invalid coupon codes or below-minimum subtotals still raise InvalidCouponError even when a loyalty tier is provided.",
                    verification_type="error_handling",
                ),
                AcceptanceCriterionSpec(
                    criterion_code="AC-6",
                    description="Omitting customer_tier preserves 100% backward compatibility with all existing baseline tests.",
                    verification_type="regression",
                ),
            ],
            "expected_io_behavior": {
                "method": "PricingEngine.calculate(items, products, coupon_code=None, customer_tier=CustomerTier.STANDARD, allow_coupon_stacking=False)",
                "example_input": "subtotal=200.0, customer_tier=CustomerTier.GOLD, coupon_code='SAVE10' (10%), allow_coupon_stacking=True",
                "example_output": "loyalty_discount=20.0, coupon_discount=18.0, discount_amount=38.0, taxable_amount=162.0",
            },
            "edge_cases": [
                "Fixed coupon larger than remaining post-loyalty amount must clamp total discount at subtotal (taxable_amount >= 0.0).",
                "Coupon minimum_subtotal check runs against the pre-discount cart subtotal.",
                "CustomerTier.STANDARD produces 0.0 loyalty_discount.",
            ],
            "technical_constraints": [
                "Use standard library only; do not introduce third-party dependencies.",
                "Keep PricingBreakdown frozen dataclass with default loyalty_discount=0.0.",
            ],
            "relevant_modules": ["orderflow/models.py", "orderflow/pricing.py", "orderflow/service.py", "orderflow/__init__.py"],
        },
        {
            "template_key": "orderflow_order_analytics",
            "title": "Build Order Revenue, SKU Velocity & Cancellation Audit Analytics",
            "category": "analytics_reporting",
            "complexity": "medium",
            "business_scenario": (
                "Operations and finance leads need deterministic real-time sales and fulfillment metrics "
                "directly from OrderService without exporting raw order objects to external BI scripts."
            ),
            "problem_statement": (
                "Create a dedicated analytics module (orderflow/analytics.py) and integrate a "
                "generate_sales_summary(top_n=5) method on OrderService that aggregates confirmed revenue, "
                "total discounts granted, tax collected, cancellation rate, average order value, and top-selling "
                "SKUs ranked by units sold (with deterministic tie-breaking by SKU ascending)."
            ),
            "functional_requirements": [
                "Create orderflow/analytics.py defining frozen dataclasses SkuVelocity(sku, units_sold, gross_revenue) and SalesSummary(total_orders, confirmed_orders, cancelled_orders, gross_revenue, total_discounts, total_tax, average_order_value, cancellation_rate, top_skus).",
                "Implement compute_sales_summary(orders, products, top_n=5) in orderflow/analytics.py and expose OrderService.generate_sales_summary(top_n=5).",
                "Exclude CANCELLED orders from gross_revenue, total_discounts, total_tax, average_order_value, and SKU velocity counts.",
                "Compute cancellation_rate as round(cancelled_orders / total_orders, 4) (0.0 when no orders exist) and average_order_value as round(gross_revenue / confirmed_orders, 2) (0.0 when no confirmed orders exist).",
                "Validate top_n >= 1 (raise ValueError otherwise) and sort top_skus by (-units_sold, sku).",
                "Export SalesSummary and SkuVelocity from orderflow/__init__.py.",
            ],
            "non_functional_requirements": [
                "Deterministic ordering on ties so evaluation tests produce reproducible outputs.",
                "O(N) aggregation over order items without mutating stored Order instances.",
            ],
            "acceptance_criteria": [
                AcceptanceCriterionSpec(
                    criterion_code="AC-1",
                    description="Empty OrderService returns zeroed SalesSummary with 0.0 average_order_value, 0.0 cancellation_rate, and empty top_skus.",
                    verification_type="edge_case",
                ),
                AcceptanceCriterionSpec(
                    criterion_code="AC-2",
                    description="Confirmed orders accurately sum gross_revenue (total), total_discounts, total_tax, and average_order_value.",
                    verification_type="functional",
                ),
                AcceptanceCriterionSpec(
                    criterion_code="AC-3",
                    description="Cancelled orders increment cancelled_orders and cancellation_rate but are excluded from revenue and SKU velocity.",
                    verification_type="functional",
                ),
                AcceptanceCriterionSpec(
                    criterion_code="AC-4",
                    description="top_skus respects top_n limit and orders ties deterministically by SKU ascending.",
                    verification_type="edge_case",
                ),
                AcceptanceCriterionSpec(
                    criterion_code="AC-5",
                    description="Non-positive top_n (<= 0) raises ValueError.",
                    verification_type="error_handling",
                ),
            ],
            "expected_io_behavior": {
                "method": "OrderService.generate_sales_summary(top_n: int = 5) -> SalesSummary",
                "example_input": "2 confirmed orders, 1 cancelled order, top_n=2",
                "example_output": "SalesSummary(total_orders=3, confirmed_orders=2, cancelled_orders=1, cancellation_rate=0.3333, ...)",
            },
            "edge_cases": [
                "All orders cancelled -> confirmed_orders=0, average_order_value=0.0, cancellation_rate=1.0.",
                "Multiple CartItems with the same SKU across orders aggregate into a single SkuVelocity entry.",
                "top_n larger than distinct SKU count returns all distinct SKUs without error.",
            ],
            "technical_constraints": [
                "Do not alter existing Order or OrderService.create_order behavior.",
                "Export new dataclasses from orderflow/__init__.py.",
            ],
            "relevant_modules": ["orderflow/analytics.py", "orderflow/service.py", "orderflow/__init__.py"],
        },
        {
            "template_key": "orderflow_partial_refund",
            "title": "Support Partial Order Item Returns & Proportional Refund Calculation",
            "category": "error_recovery",
            "complexity": "low",
            "business_scenario": (
                "Customers frequently return a subset of items from a multi-item order. Support agents need "
                "an atomic partial-return workflow that restocks inventory, computes accurate proportional "
                "refunds including tax, and prevents over-returning items."
            ),
            "problem_statement": (
                "Add a partial return workflow to OrderService via return_items(order_id, items) returning a "
                "ReturnReceipt dataclass. Returned quantities must restock InventoryManager, track cumulative "
                "returns per order to block over-returns, reject returns on cancelled orders or SKUs not in "
                "the order, and compute proportional subtotal, discount, tax, and net refund amounts."
            ),
            "functional_requirements": [
                "Add frozen dataclass ReturnReceipt(order_id, returned_items, refunded_subtotal, refunded_discount, refunded_tax, total_refund) in orderflow/models.py and export from orderflow/__init__.py.",
                "Implement OrderService.return_items(order_id: str, items: List[CartItem]) -> ReturnReceipt.",
                "Reject empty items list (ValueError), unknown order_id (OrderNotFoundError), cancelled orders (OrderStateError), SKUs not present in the original order (ValueError), and cumulative returned quantity exceeding ordered quantity (ValueError).",
                "Perform validation atomically before releasing any inventory back to InventoryManager.",
                "Calculate refund proportionally based on the order's effective discount ratio and tax ratio (rounded to 2 decimals).",
            ],
            "non_functional_requirements": [
                "Atomic validation ensures failed return requests never mutate inventory or return tracking state.",
            ],
            "acceptance_criteria": [
                AcceptanceCriterionSpec(
                    criterion_code="AC-1",
                    description="Returning a subset of items restocks InventoryManager by exact returned quantities and returns a populated ReturnReceipt.",
                    verification_type="functional",
                ),
                AcceptanceCriterionSpec(
                    criterion_code="AC-2",
                    description="Multiple sequential partial returns succeed until cumulative quantity equals ordered quantity, and exceeding it raises ValueError without mutating stock.",
                    verification_type="edge_case",
                ),
                AcceptanceCriterionSpec(
                    criterion_code="AC-3",
                    description="Returning items on a cancelled order raises OrderStateError; returning an unpurchased SKU raises ValueError.",
                    verification_type="error_handling",
                ),
                AcceptanceCriterionSpec(
                    criterion_code="AC-4",
                    description="Proportional refund accurately accounts for order coupon discount and tax rate.",
                    verification_type="functional",
                ),
            ],
            "expected_io_behavior": {
                "method": "OrderService.return_items(order_id: str, items: List[CartItem]) -> ReturnReceipt",
                "example_input": "Order with 2x KB-01 ($100 each) + 10% tax (total $220); return 1x KB-01",
                "example_output": "ReturnReceipt(refunded_subtotal=100.0, refunded_discount=0.0, refunded_tax=10.0, total_refund=110.0)",
            },
            "edge_cases": [
                "Duplicate SKU entries within the same return_items call must be summed when checking over-return limits.",
                "Empty return list raises ValueError.",
                "Cancelling an order after partial return only releases remaining unreturned inventory (no double restock).",
            ],
            "technical_constraints": [
                "Preserve backward compatibility with OrderService.cancel_order() for orders with no returns.",
            ],
            "relevant_modules": ["orderflow/models.py", "orderflow/service.py", "orderflow/__init__.py"],
        },
        {
            "template_key": "orderflow_reservation_expiry",
            "title": "Add Time-Bound Inventory Hold Reservations with Automatic Expiry",
            "category": "inventory_policy",
            "complexity": "high",
            "business_scenario": (
                "During flash sales, checkout carts place temporary inventory holds so items are not oversold "
                "while payment is processed. Abandoned carts must automatically release their held stock "
                "once the hold TTL expires."
            ),
            "problem_statement": (
                "Enhance InventoryManager with time-bound stock holds: hold_stock(sku, quantity, ttl_seconds, now=None) -> InventoryHold, "
                "confirm_hold(hold_id, now=None) -> InventoryHold, release_hold(hold_id) -> int, and "
                "expire_holds(now=None) -> List[str]. Expired holds must be reclaimed transparently before "
                "stock checks or new reservations so stale holds never permanently lock inventory."
            ),
            "functional_requirements": [
                "Define InventoryHold dataclass (hold_id, sku, quantity, created_at, expires_at, status) in orderflow/models.py and export from orderflow/__init__.py.",
                "Implement InventoryManager.hold_stock(sku, quantity, ttl_seconds, now=None) validating quantity > 0, ttl_seconds > 0, and available stock (after expiring stale holds).",
                "Implement InventoryManager.expire_holds(now=None) that restores stock for all active holds where expires_at <= now and marks them 'expired', returning sorted expired hold IDs.",
                "Implement InventoryManager.confirm_hold(hold_id, now=None) finalizing an active unexpired hold (raises ValueError if already confirmed/released/expired, KeyError if unknown).",
                "Implement InventoryManager.release_hold(hold_id) explicitly cancelling an active hold and restoring stock immediately.",
            ],
            "non_functional_requirements": [
                "Accept optional injectable `now: datetime` parameter on time-sensitive methods for deterministic, non-flaky testing without sleeping.",
            ],
            "acceptance_criteria": [
                AcceptanceCriterionSpec(
                    criterion_code="AC-1",
                    description="hold_stock deducts available stock immediately and returns an InventoryHold with status='active'.",
                    verification_type="functional",
                ),
                AcceptanceCriterionSpec(
                    criterion_code="AC-2",
                    description="expire_holds(now=...) reclaims stock for holds past expires_at and ignores unexpired holds.",
                    verification_type="functional",
                ),
                AcceptanceCriterionSpec(
                    criterion_code="AC-3",
                    description="confirm_hold rejects expired or already finalized holds with ValueError and leaves stock consistent.",
                    verification_type="error_handling",
                ),
                AcceptanceCriterionSpec(
                    criterion_code="AC-4",
                    description="release_hold restores stock once and raises ValueError if called twice on the same hold.",
                    verification_type="edge_case",
                ),
                AcceptanceCriterionSpec(
                    criterion_code="AC-5",
                    description="hold_stock rejects non-positive ttl_seconds or quantity with ValueError and raises InsufficientStockError when stock is short.",
                    verification_type="error_handling",
                ),
            ],
            "expected_io_behavior": {
                "method": "InventoryManager.hold_stock(sku, quantity, ttl_seconds, now=None) -> InventoryHold",
                "example_input": "stock=5, hold_stock('MS-02', 4, ttl_seconds=60, now=t0) -> stock=1; expire_holds(now=t0+61s) -> stock=5",
                "example_output": "Hold ID reclaimed and stock restored to 5",
            },
            "edge_cases": [
                "Boundary check: expires_at == now is treated as expired.",
                "Reclaiming expired holds happens automatically inside hold_stock() before checking stock availability.",
            ],
            "technical_constraints": [
                "Use timezone-aware UTC datetimes by default.",
                "Maintain full backward compatibility with existing InventoryManager.reserve() and release().",
            ],
            "relevant_modules": ["orderflow/models.py", "orderflow/inventory.py", "orderflow/__init__.py"],
        },
        {
            "template_key": "orderflow_bulk_tax_exempt",
            "title": "Implement Volume-Based Bulk Pricing & Category Tax Exemptions",
            "category": "pricing_rules",
            "complexity": "high",
            "business_scenario": (
                "Wholesale accounts receive automatic per-line volume discounts when ordering large quantities "
                "of a SKU, and regulated product categories such as 'essentials' or 'medical' must be exempt "
                "from sales tax."
            ),
            "problem_statement": (
                "Extend PricingEngine to support configurable bulk discount rules via add_bulk_rule(sku, min_quantity, discount_percent) "
                "and tax-exempt product categories via tax_exempt_categories constructor argument. Line-level bulk "
                "discounts reduce line totals prior to coupon application, and tax is computed strictly on the "
                "post-discount taxable share of non-exempt items."
            ),
            "functional_requirements": [
                "Extend PricingEngine.__init__(tax_rate=0.0, tax_exempt_categories=None) storing normalized lowercase exempt category names.",
                "Add PricingEngine.add_bulk_rule(sku: str, min_quantity: int, discount_percent: float) supporting multiple tiers per SKU (highest qualifying min_quantity applies) and rejecting invalid thresholds (min_quantity < 2 or discount_percent outside (0, 100]).",
                "Apply bulk line discounts to qualifying CartItems and record total bulk savings in PricingBreakdown.bulk_discount: float = 0.0.",
                "Compute tax_amount exclusively on non-exempt items after proportional allocation of order-level coupon discounts.",
            ],
            "non_functional_requirements": [
                "Exact 2-decimal rounding; backward compatible when no bulk rules or exempt categories are configured.",
            ],
            "acceptance_criteria": [
                AcceptanceCriterionSpec(
                    criterion_code="AC-1",
                    description="Orders meeting a SKU's min_quantity threshold receive the highest matching bulk tier percentage discount.",
                    verification_type="functional",
                ),
                AcceptanceCriterionSpec(
                    criterion_code="AC-2",
                    description="Products belonging to tax_exempt_categories incur 0.0 tax while non-exempt items in the same cart are still taxed accurately.",
                    verification_type="functional",
                ),
                AcceptanceCriterionSpec(
                    criterion_code="AC-3",
                    description="Invalid bulk rule parameters (min_quantity < 2, discount <= 0 or > 100) raise ValueError.",
                    verification_type="error_handling",
                ),
                AcceptanceCriterionSpec(
                    criterion_code="AC-4",
                    description="Combined bulk discount + coupon + mixed exempt/taxable cart computes accurate subtotal, discount_amount, tax_amount, and total.",
                    verification_type="edge_case",
                ),
            ],
            "expected_io_behavior": {
                "method": "PricingEngine(tax_rate=0.1, tax_exempt_categories={'essentials'}).add_bulk_rule('KB-01', 5, 10.0)",
                "example_input": "5x KB-01 ($100, peripherals) + 2x MED-01 ($50, essentials)",
                "example_output": "bulk_discount=50.0, taxable_amount=550.0, tax_amount=45.0 (only on $450 peripherals), total=595.0",
            },
            "edge_cases": [
                "Cart containing 100% tax-exempt items produces tax_amount == 0.0.",
                "Multiple bulk rules for the same SKU pick the highest qualifying min_quantity tier.",
            ],
            "technical_constraints": [
                "Preserve default PricingBreakdown fields and baseline coupon behavior.",
            ],
            "relevant_modules": ["orderflow/models.py", "orderflow/pricing.py"],
        },
    ]


class CodingTaskGenerationAgent(BaseAgent[TaskGenerationInput, TaskGenerationOutput]):
    """Generates structured, non-trivial, baseline-grounded coding tasks."""

    agent_name = "CodingTaskGenerationAgent"
    prompt_version = "v1.0.0"

    def __init__(self, llm_provider: Optional[BaseLLMProvider] = None) -> None:
        super().__init__(max_retries=2, timeout_seconds=120)
        self.llm_provider = llm_provider or LocalDevProvider()

    def _summarize_input(self, payload: TaskGenerationInput) -> Dict[str, Any]:
        return {
            "repo_name": payload.intelligence.repo_name,
            "num_tasks": payload.num_tasks,
            "complexity_preference": payload.complexity_preference,
        }

    def _summarize_output(self, result: TaskGenerationOutput) -> Dict[str, Any]:
        return {
            "generated_count": len(result.tasks),
            "generation_mode": result.generation_mode,
            "complexities": [t.complexity for t in result.tasks],
        }

    def _execute(self, payload: TaskGenerationInput) -> TaskGenerationOutput:
        if not self.llm_provider.is_local_dev:
            return self._execute_via_llm(payload)
        return self._execute_local_dev(payload)

    def _execute_via_llm(self, payload: TaskGenerationInput) -> TaskGenerationOutput:
        tpl = get_prompt("task_generation")
        intel_compact = {
            "repo_name": payload.intelligence.repo_name,
            "baseline_commit_sha": payload.intelligence.baseline_commit_sha,
            "primary_language": payload.intelligence.primary_language,
            "framework": payload.intelligence.framework,
            "architecture_summary": payload.intelligence.architecture_summary,
            "modules": [
                {"path": m.path, "symbols": [s.model_dump() for s in m.symbols[:10]]}
                for m in payload.intelligence.modules
                if not m.is_test
            ][:15],
            "task_opportunities": payload.intelligence.task_opportunities,
        }
        raw = self.llm_provider.complete_json(
            system_prompt=tpl.system_prompt,
            user_prompt=tpl.user_template.format(
                intelligence_json=json.dumps(intel_compact, indent=2),
                num_tasks=payload.num_tasks,
                complexity_preference=payload.complexity_preference,
                existing_titles=payload.existing_task_titles,
            ),
            temperature=0.35,
        )
        tasks_raw = raw.get("tasks", [])
        tasks: List[CandidateTaskSpec] = []
        for idx, item in enumerate(tasks_raw[: payload.num_tasks], start=1):
            item.setdefault("task_code", f"TASK-{uuid.uuid4().hex[:6].upper()}-{idx}")
            tasks.append(CandidateTaskSpec.model_validate(item))
        return TaskGenerationOutput(tasks=tasks, generation_mode=self.llm_provider.provider_name)

    def _execute_local_dev(self, payload: TaskGenerationInput) -> TaskGenerationOutput:
        prod_paths = {m.path for m in payload.intelligence.modules if not m.is_test}
        existing_lower = {t.lower() for t in payload.existing_task_titles}
        tasks: List[CandidateTaskSpec] = []

        if "orderflow/pricing.py" in prod_paths:
            catalog = _orderflow_task_catalog()
            # Filter out already-generated titles first, then prioritize requested complexity
            available = [c for c in catalog if c["title"].lower() not in existing_lower]
            if not available:
                available = catalog

            pref = payload.complexity_preference.lower()
            if pref in {"low", "medium", "high"}:
                available.sort(key=lambda c: (0 if c["complexity"] == pref else 1))

            for idx, entry in enumerate(available[: max(1, min(payload.num_tasks, len(available)))], start=1):
                spec_dict = dict(entry)
                spec_dict["task_code"] = f"AB-{uuid.uuid4().hex[:6].upper()}-{idx:02d}"
                tasks.append(CandidateTaskSpec.model_validate(spec_dict))
        else:
            # Generic AST-grounded task synthesis for any user-uploaded Python repository
            pkg_root = self._detect_package_root(prod_paths)
            generic_templates = self._build_generic_python_tasks(pkg_root, list(prod_paths), payload.intelligence.repo_name)
            for idx, entry in enumerate(generic_templates[: max(1, min(payload.num_tasks, len(generic_templates)))], start=1):
                entry["task_code"] = f"AB-{uuid.uuid4().hex[:6].upper()}-{idx:02d}"
                tasks.append(CandidateTaskSpec.model_validate(entry))

        return TaskGenerationOutput(tasks=tasks, generation_mode="local_dev")

    def _detect_package_root(self, prod_paths: set[str]) -> str:
        for p in sorted(prod_paths):
            parts = p.split("/")
            if len(parts) >= 2 and not parts[0].startswith("test"):
                return parts[0]
        return ""

    def _build_generic_python_tasks(self, pkg_root: str, prod_paths: List[str], repo_name: str) -> List[Dict[str, Any]]:
        prefix = f"{pkg_root}/" if pkg_root else ""
        base_mod = prod_paths[0] if prod_paths else f"{prefix}__init__.py"
        return [
            {
                "template_key": "generic_audit_ledger",
                "title": f"Add Structured Operation Audit Ledger to {repo_name}",
                "category": "observability",
                "complexity": "medium",
                "business_scenario": (
                    f"Enterprise adopters of {repo_name} require an in-memory, queryable audit ledger to track "
                    "critical domain operations, timestamps, actors, and failure rates for compliance."
                ),
                "problem_statement": (
                    f"Implement `{prefix}audit_ledger.py` providing an immutable AuditRecord dataclass and "
                    "AuditLedger class with record(), query(actor=None, status=None), summary(), and clear() "
                    "methods, enforcing input validation and deterministic summary statistics."
                ),
                "functional_requirements": [
                    f"Create `{prefix}audit_ledger.py` with AuditRecord(action, actor, status, timestamp, metadata) and AuditLedger.",
                    "Support status values 'success' and 'failure' (raise ValueError on unknown status or empty action/actor).",
                    "Provide query(actor=None, status=None) returning filtered records in chronological insertion order.",
                    "Provide summary() returning total, success_count, failure_count, and failure_rate (rounded to 4 decimals).",
                ],
                "non_functional_requirements": ["Zero external dependencies; deterministic behavior."],
                "acceptance_criteria": [
                    AcceptanceCriterionSpec(
                        criterion_code="AC-1",
                        description="AuditLedger.record() appends immutable AuditRecord objects and preserves order.",
                        verification_type="functional",
                    ),
                    AcceptanceCriterionSpec(
                        criterion_code="AC-2",
                        description="AuditLedger.query() filters accurately by actor, status, or both.",
                        verification_type="functional",
                    ),
                    AcceptanceCriterionSpec(
                        criterion_code="AC-3",
                        description="AuditLedger.summary() returns exact counts and 0.0 failure_rate on empty ledger.",
                        verification_type="edge_case",
                    ),
                    AcceptanceCriterionSpec(
                        criterion_code="AC-4",
                        description="Empty action/actor or invalid status raises ValueError.",
                        verification_type="error_handling",
                    ),
                ],
                "expected_io_behavior": {
                    "module": f"{prefix}audit_ledger.py",
                    "example": "ledger.record('deploy', 'alice', 'success') -> summary()['failure_rate'] == 0.0",
                },
                "edge_cases": ["Empty ledger summary", "Metadata mutation isolation"],
                "technical_constraints": ["Do not break existing repository modules or tests."],
                "relevant_modules": [f"{prefix}audit_ledger.py", base_mod],
            }
        ]
