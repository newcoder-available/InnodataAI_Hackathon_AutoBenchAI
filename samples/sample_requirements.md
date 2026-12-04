# Implement Tiered Customer Loyalty Discounts with Stacking Policy

- **Task ID:** `AB-C9CF04-01`
- **Repository:** `orderflow` (`main` @ `061af3f1e0904b1c9645e1d106b70b8e17c6e5e1`)
- **Category:** `pricing_logic` | **Complexity:** `medium`

## Business Scenario
Enterprise B2B and VIP retail customers participate in a 4-tier loyalty program (STANDARD, SILVER, GOLD, PLATINUM). The pricing engine must apply tier discounts cleanly alongside promotional coupons while enforcing a configurable stacking rule.

## Problem Statement
Extend OrderFlow's models, PricingEngine, and OrderService to support CustomerTier loyalty discounts (STANDARD=0%, SILVER=5%, GOLD=10%, PLATINUM=15%) with a configurable stack_loyalty_with_coupon policy. When stacking is disabled, apply whichever single discount (loyalty or coupon) yields the larger savings. Existing callers omitting customer_tier must retain identical baseline behavior.

## Functional Requirements
- Add a CustomerTier(str, Enum) in orderflow/models.py with STANDARD, SILVER, GOLD, PLATINUM.
- Expose loyalty discount rates (0%, 5%, 10%, 15%) and accept optional customer_tier and allow_coupon_stacking=False in PricingEngine.calculate().
- When allow_coupon_stacking is True, apply loyalty discount first, then apply coupon discount against the post-loyalty amount (never allowing total discount to exceed subtotal).
- When allow_coupon_stacking is False and both a coupon and loyalty tier apply, select the discount with the greater monetary reduction (tie-break to coupon).
- Extend PricingBreakdown with loyalty_discount: float = 0.0 (defaulting to 0.0 for backward compatibility) and thread optional customer_tier through OrderService.create_order().
- Export CustomerTier from orderflow/__init__.py.

## Non-Functional Requirements
- All monetary values must be rounded to 2 decimal places consistently.
- Zero breaking changes to existing OrderService.create_order() and PricingEngine.calculate() signatures.

## Acceptance Criteria
- **AC-1** (functional): CustomerTier enum defines STANDARD, SILVER, GOLD, PLATINUM and is exported from orderflow.
- **AC-2** (functional): SILVER (5%), GOLD (10%), and PLATINUM (15%) tiers compute exact loyalty_discount and reduce taxable_amount and total accurately.
- **AC-3** (edge_case): When allow_coupon_stacking=False, the higher discount between coupon and loyalty tier is applied exclusively without double-discounting.
- **AC-4** (edge_case): When allow_coupon_stacking=True, loyalty discount applies before coupon discount and total discount never exceeds subtotal.
- **AC-5** (error_handling): Invalid coupon codes or below-minimum subtotals still raise InvalidCouponError even when a loyalty tier is provided.
- **AC-6** (regression): Omitting customer_tier preserves 100% backward compatibility with all existing baseline tests.

## Edge Cases
- Fixed coupon larger than remaining post-loyalty amount must clamp total discount at subtotal (taxable_amount >= 0.0).
- Coupon minimum_subtotal check runs against the pre-discount cart subtotal.
- CustomerTier.STANDARD produces 0.0 loyalty_discount.

## Technical Constraints
- Use standard library only; do not introduce third-party dependencies.
- Keep PricingBreakdown frozen dataclass with default loyalty_discount=0.0.

## Relevant Modules
- `orderflow/models.py`
- `orderflow/pricing.py`
- `orderflow/service.py`
- `orderflow/__init__.py`
