# Human-Readable Duration Parameter Type (click.Duration / click.DURATION)

## Problem Statement
CLI applications frequently accept timeout, TTL, retry-backoff, or retention durations such as `30s`, `5m`, `2h30m`, or `1d12h`. Click includes `DateTime`, `IntRange`, and `UUID`, but no built-in `Duration` parameter type. Implement `click.Duration` and singleton `click.DURATION`.

## User-Facing Purpose
Provide a reusable, validated duration parser in Click's standard type system supporting compound units, float seconds or `datetime.timedelta` output, and configurable min/max bounds.

## Target Repository Context
- **Repository:** `pallets/click` (`Python` — Command-line interface toolkit)
- **Base Commit:** `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
- **Primary Public Surface:** `click.types.Duration / click.Duration / click.DURATION`

## Functional Requirements
- Add `Duration(ParamType)` in `src/click/types.py` with `name = 'duration'` and constructor `Duration(min_seconds: float | None = None, max_seconds: float | None = None, as_timedelta: bool = False)`.
- Support case-insensitive duration units: `ms` (0.001s), `s` (1s), `m` (60s), `h` (3600s), `d` (86400s), `w` (604800s), including decimal numbers (e.g., `'1.5h'`, `'250ms'`) and compound sequences (e.g., `'1h30m15s'`, `'1d 2h'`).
- Support bare non-negative numeric strings (e.g., `'45'`, `'2.5'`) interpreted as seconds, and pass through `int`, `float`, or `datetime.timedelta` values cleanly.
- Return `float` total seconds by default, or `datetime.timedelta(seconds=total)` when `as_timedelta=True`.
- Validate `min_seconds` and `max_seconds` bounds (and reject invalid constructor bounds where `min_seconds > max_seconds` or negative bounds with `ValueError`), calling `self.fail(...)` (raising `BadParameter`) when parsed duration falls outside range.
- Reject empty/whitespace strings, negative durations, unknown units, duplicate units in one compound string (e.g., `'5s10s'`), and malformed tokens via `self.fail(...)`.
- Export `Duration` and default instance `DURATION = Duration()` from both `click.types` and top-level `click.__init__`, and implement `to_info_dict()`.

## Expected Behaviour
- `Duration().convert('2h30m', None, None)` returns `9000.0`.
- `Duration(as_timedelta=True).convert('1d12h', None, None)` returns `datetime.timedelta(days=1, hours=12)`.
- `Duration(min_seconds=10, max_seconds=60).convert('5s', None, None)` raises `click.BadParameter`.
- `@click.option('--timeout', type=click.DURATION, default='30s')` converts default and CLI inputs seamlessly.

## Relevant Public Interfaces
- `click.Duration(min_seconds=None, max_seconds=None, as_timedelta=False)`
- `click.DURATION`
- `click.types.Duration / click.types.DURATION`
- `Duration.to_info_dict()`

## Acceptance Criteria
1. `click.Duration` and `click.DURATION` are importable from both `click` and `click.types`.
2. Single, decimal, compound, and bare-numeric duration strings convert to exact float seconds.
3. `as_timedelta=True` returns an accurate `datetime.timedelta` instance.
4. `min_seconds` and `max_seconds` bounds accept boundary values inclusively and reject out-of-range values with `BadParameter`.
5. Negative durations, unknown units, empty strings, and duplicate units raise `BadParameter`.
6. All existing Click type and option regression tests pass.

## Edge Cases
- Zero duration `'0s'` or `'0'` returns `0.0` (unless `min_seconds > 0`).
- Compound strings with whitespace between segments (e.g., `'1h 30m'`) parse cleanly.
- Passing an already-parsed `datetime.timedelta` when `as_timedelta=False` converts to `float` seconds (and vice versa), while rejecting negative `timedelta`.
- Constructor raises `ValueError` if `min_seconds` and `max_seconds` are both set and `min_seconds > max_seconds`.

## Constraints
- Use Python standard library only (`re`, `datetime`).
- Integrate cleanly with Click's `ParamType` contract (`convert`, `to_info_dict`, `name`).
- Do not depend on external network access or credentials.
- Follow the repository's existing code style, typing annotations, and module structure.

## Compatibility Expectations
- Does not alter behavior of any existing `ParamType` (`DateTime`, `IntRange`, `FloatRange`, etc.).
- All existing `pytest` regression tests must continue to pass without modification.
