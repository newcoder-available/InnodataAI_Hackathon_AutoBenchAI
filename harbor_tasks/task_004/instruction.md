# Structured JSON CLI Schema Introspection (to_schema & --help-json)

## Problem Statement
Developer platforms, AI tool-calling frameworks, and documentation generators need a clean, machine-readable JSON schema of a Click CLI tree. Click's `to_info_dict()` contains non-JSON-safe Python objects (callables, Sentinels, ParamType internals) and no CLI flag to emit JSON help. Add `Command.to_schema()` / `Group.to_schema()` and opt-in `help_json_option=True` (`--help-json`).

## User-Facing Purpose
Enable CLI tools and agent platforms to export a deterministic, JSON-serializable specification of commands, options, arguments, types, defaults, and nested subcommands programmatically or via `--help-json`.

## Target Repository Context
- **Repository:** `pallets/click` (`Python` — Command-line interface toolkit)
- **Base Commit:** `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
- **Primary Public Surface:** `click.Command.to_schema / Group.to_schema / Command(help_json_option=True)`

## Functional Requirements
- Add optional `help_json_option: bool = False` parameter to `Command.__init__` (inherited by `Group`).
- Implement `Command.to_schema(self, ctx: Context | None = None, *, include_hidden: bool = False) -> dict[str, Any]` returning a strictly `json.dumps()`-serializable dictionary with keys: `name`, `kind` (`'command'` or `'group'`), `help`, `short_help`, `deprecated`, `hidden`, and `params`.
- Each entry in `params` must include: `name`, `param_type` (`'option'` or `'argument'`), `opts`, `secondary_opts`, `type_name` (from `param.type.name`), `required`, `multiple`, `is_flag`, `default` (JSON-safe: primitives/lists/dicts/None, falling back to `str(...)` for non-JSON objects, converting `UNSET`/callables safely), `envvar`, `help`, and `choices` (list of strings when `param.type` is `click.Choice`, else `None`). Exclude hidden parameters unless `include_hidden=True`, and exclude internal default help/help-json options.
- Override `Group.to_schema(self, ctx: Context | None = None, *, include_hidden: bool = False)` setting `kind='group'` and adding `chain: bool` and `subcommands: dict[str, dict[str, Any]]` (recursively serialized in sorted command order, skipping hidden subcommands unless `include_hidden=True`).
- When `help_json_option=True`, register an eager `--help-json` option on the command (unless a user parameter already declares `--help-json`) whose callback prints `json.dumps(cmd.to_schema(ctx), indent=2, sort_keys=True)` via `click.echo` and calls `ctx.exit(0)`.

## Expected Behaviour
- `json.dumps(cmd.to_schema())` always succeeds even when parameters have callable defaults, `UNSET` defaults, `Path`, `IntRange`, or `Choice` types.
- Running `cli --help-json` on a command with `help_json_option=True` outputs valid JSON matching `cmd.to_schema()` and exits with status 0 without running the command body.
- Nested `Group` hierarchies serialize recursively into `subcommands`.
- Commands with `help_json_option=False` (default) do NOT add `--help-json` to `--help` or `get_params()`.

## Relevant Public Interfaces
- `Command(..., help_json_option: bool = False)`
- `Command.to_schema(ctx=None, *, include_hidden=False) -> dict[str, Any]`
- `Group.to_schema(ctx=None, *, include_hidden=False) -> dict[str, Any]`
- `--help-json CLI flag when help_json_option=True`

## Acceptance Criteria
1. `Command.to_schema()` works both with an explicit `Context` and with `ctx=None`.
2. Output of `to_schema()` is 100% JSON-serializable via `json.dumps()` even with callable defaults, `Choice`, `IntRange`, and custom objects.
3. `Group.to_schema()` recursively includes subcommands and respects `include_hidden` for both params and subcommands.
4. `help_json_option=True` adds an eager `--help-json` flag that outputs valid JSON and exits with code 0 without invoking the command callback.
5. If a command already defines its own `--help-json` option, the built-in one is skipped cleanly without duplicate-option warnings or collisions.
6. All existing Click command, help, and formatting regression tests pass.

## Edge Cases
- Hidden options and hidden subcommands are omitted by default (`include_hidden=False`) and included when `include_hidden=True`.
- Callable default (e.g., `default=lambda: 42`) does not crash JSON serialization.
- Command with `required=True` arguments still succeeds when invoked with `--help-json` because `--help-json` is eager.
- Command with `help_json_option=False` rejects `--help-json` as an unknown option (preserving baseline behavior).

## Constraints
- Use Python stdlib `json` only.
- Preserve `Command.to_info_dict()` unchanged.
- Do not depend on external network access or credentials.
- Follow the repository's existing code style, typing annotations, and module structure.

## Compatibility Expectations
- Default `help_json_option=False` ensures zero impact on existing CLIs or existing `--help` text.
- All existing `pytest` regression tests must continue to pass without modification.
