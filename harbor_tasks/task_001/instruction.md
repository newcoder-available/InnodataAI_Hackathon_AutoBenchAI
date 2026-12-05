# Declarative Mutually Exclusive CLI Options on click.Option

## Problem Statement
Click currently lacks built-in declarative support for mutually exclusive options, forcing CLI authors to write boilerplate custom Option subclasses or callback checks. Extend click.Option and Command argument parsing so options can declare `mutually_exclusive_with` and automatically reject conflicting invocations with a descriptive UsageError.

## User-Facing Purpose
Enable CLI developers to declare incompatible options (e.g., `--json` vs `--yaml`, `--quiet` vs `--verbose`) directly in `@click.option(...)` with automatic runtime validation and clear help-text annotation.

## Target Repository Context
- **Repository:** `pallets/click` (`Python` — Command-line interface toolkit)
- **Base Commit:** `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
- **Primary Public Surface:** `click.Option(mutually_exclusive_with=...) / Command.parse_args`

## Functional Requirements
- Add optional `mutually_exclusive_with: Sequence[str] | None = None` parameter to `click.Option.__init__`, stored as a tuple of normalized option parameter names (converting leading dashes and hyphens to underscores, e.g., `'--yaml-output'` or `'yaml_output'` -> `'yaml_output'`).
- During `Command.parse_args`, after all parameters are processed (and when not in `ctx.resilient_parsing`), detect conflicts where an option and any option listed in its `mutually_exclusive_with` were BOTH explicitly provided by the user via `ParameterSource.COMMANDLINE` or `ParameterSource.ENVIRONMENT`.
- Symmetric enforcement: if Option A declares `mutually_exclusive_with=['b']`, passing both `--a` and `--b` MUST raise `click.UsageError` regardless of argument order and even if Option B did not declare Option A.
- The raised `click.UsageError` message must clearly state that the two options are mutually exclusive and include the primary option flags (e.g., `'Illegal usage: --json is mutually exclusive with --yaml.'`).
- Include `mutually_exclusive_with` in `Option.to_info_dict()` and display a concise conflict hint (e.g., `[mutually exclusive with: --yaml]`) in `Option.get_help_extra()` / help text when configured.

## Expected Behaviour
- Passing only one of two mutually exclusive options succeeds normally.
- Passing neither option (falling back to defaults or default_map) succeeds normally and does NOT trigger a conflict.
- Providing one option via CLI and a conflicting option via environment variable raises `click.UsageError` (exit code 2).
- Providing an option with an explicit default value alongside a mutually exclusive CLI option succeeds when the defaulted option was NOT passed on the CLI or env.

## Relevant Public Interfaces
- `click.Option(..., mutually_exclusive_with: Sequence[str] | None = None)`
- `@click.option(..., mutually_exclusive_with=...)`
- `Option.mutually_exclusive_with -> tuple[str, ...]`
- `Option.to_info_dict() -> includes 'mutually_exclusive_with'`

## Acceptance Criteria
1. Option accepts `mutually_exclusive_with` as a sequence of parameter names or CLI flag strings and normalizes them into a tuple.
2. Supplying both conflicting options on the command line raises `click.UsageError` (exit code 2) in either argument order.
3. Conflict enforcement is symmetric even when declared on only one of the two options.
4. Options populated solely from `ParameterSource.DEFAULT` or `ParameterSource.DEFAULT_MAP` do not falsely trigger mutual-exclusivity errors.
5. Supplying one option via `envvar` and a conflicting option on the command line raises `click.UsageError`.
6. All existing Click option and command regression tests continue to pass.

## Edge Cases
- Boolean flag with `default=False` vs conflicting flag passed on CLI must NOT conflict because the default flag has source DEFAULT.
- Option referencing itself in `mutually_exclusive_with` must be ignored rather than conflicting with itself.
- Option referencing an unknown/non-existent parameter name must not crash when no conflict occurs.
- Resilient parsing (shell completion mode) must not abort on mutual exclusivity errors.

## Constraints
- Keep all existing Option parameters and defaults unchanged.
- Do not add external dependencies.
- Do not depend on external network access or credentials.
- Follow the repository's existing code style, typing annotations, and module structure.

## Compatibility Expectations
- Options without `mutually_exclusive_with` behave identically to baseline Click 8.5.1.
- Existing `Option.to_info_dict()` keys remain intact.
- All existing `pytest` regression tests must continue to pass without modification.
