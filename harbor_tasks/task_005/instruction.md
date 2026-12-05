# Configurable Envvar Prefix Separators & Case-Insensitive Lookup on Context

## Problem Statement
Click's `auto_envvar_prefix` hardcodes `'_'` as the hierarchy separator and performs strictly case-sensitive `os.environ.get()` lookups. Enterprise deployments frequently use double-underscore separators (`MYAPP__DEPLOY__PORT`) to distinguish hierarchy levels from snake_case option names, or require case-insensitive environment variable matching across mixed CI/container platforms.

## User-Facing Purpose
Allow applications to configure `envvar_prefix_separator` and `envvar_case_insensitive` via `Context` / `context_settings`, inherited automatically by subcontexts, and inspect resolved candidate envvar names via `Context.resolve_envvar_names(param)`.

## Target Repository Context
- **Repository:** `pallets/click` (`Python` — Command-line interface toolkit)
- **Base Commit:** `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
- **Primary Public Surface:** `click.Context(envvar_prefix_separator=..., envvar_case_insensitive=...) / Context.resolve_envvar_names`

## Functional Requirements
- Add optional `envvar_prefix_separator: str | None = None` (defaulting to `'_'` if root context, or inherited from `parent.envvar_prefix_separator`) and `envvar_case_insensitive: bool | None = None` (defaulting to `False` if root context, or inherited from `parent.envvar_case_insensitive`) to `Context.__init__`.
- Validate that `envvar_prefix_separator` is a non-empty string (raise `ValueError` if empty or whitespace-only).
- Use `self.envvar_prefix_separator` when deriving child `auto_envvar_prefix` (`f'{parent.auto_envvar_prefix}{sep}{self.info_name.upper()}'`) and when `Option` derives auto-envvar names (`f'{ctx.auto_envvar_prefix}{sep}{self.name.upper()}'`) in both `Option.resolve_envvar_value` and `Option.get_help_extra`.
- When `ctx.envvar_case_insensitive` is `True`, both `Parameter.resolve_envvar_value` and `Option.resolve_envvar_value` must match environment variables case-insensitively: check exact name first, and if unset/empty, search `os.environ` keys matching `name.casefold()` in sorted key order returning the first non-empty value.
- Add `Context.resolve_envvar_names(self, param: Parameter) -> tuple[str, ...]` returning all candidate environment variable names (explicit `param.envvar` entries followed by auto-envvar name if applicable, deduplicated in order).
- Include `envvar_prefix_separator` and `envvar_case_insensitive` in `Context.to_info_dict()`.

## Expected Behaviour
- With `auto_envvar_prefix='APP'` and `envvar_prefix_separator='__'`, option `--max-retries` under subcommand `deploy` resolves from `APP__DEPLOY__MAX_RETRIES`.
- With `envvar_case_insensitive=True`, setting `app_port=8080` in `os.environ` satisfies `envvar='APP_PORT'` or `auto_envvar_prefix='APP'`.
- When both exact-case `APP_PORT='9000'` and lowercase `app_port='8080'` exist, exact-case `APP_PORT` takes precedence.
- Subcommands automatically inherit `envvar_prefix_separator` and `envvar_case_insensitive` from their parent `Context` unless explicitly overridden.

## Relevant Public Interfaces
- `click.Context(..., envvar_prefix_separator=None, envvar_case_insensitive=None)`
- `Context.resolve_envvar_names(param: Parameter) -> tuple[str, ...]`
- `Context.to_info_dict()`

## Acceptance Criteria
1. Custom `envvar_prefix_separator` (e.g., `'__'`) joins parent prefix, subcommand name, and option name consistently across nested Groups and help text (`show_envvar=True`).
2. Empty or whitespace `envvar_prefix_separator` raises `ValueError`.
3. `envvar_case_insensitive=True` resolves lowercase/mixed-case environment variables while prioritizing exact-case matches when present.
4. When `envvar_case_insensitive=False` (default), case-sensitive lookup behavior is preserved.
5. `Context.resolve_envvar_names(param)` returns accurate ordered candidate envvar names for both explicit and auto-envvar options.
6. All existing Click envvar, context, and option regression tests pass.

## Edge Cases
- Empty-string environment variable value (`APP_PORT=''`) is treated as unset, continuing fallback search just like standard Click.
- Subcommand explicitly overriding `envvar_case_insensitive=False` overrides a parent `True` setting.
- Parameter with `allow_from_autoenv=False` does not include the auto-envvar name in `resolve_envvar_names`.
- Explicit list of multiple envvars (`envvar=['PRIMARY', 'FALLBACK']`) respects priority order under case-insensitive matching.

## Constraints
- Preserve existing default separator `'_'` and case-sensitive behavior when new parameters are omitted.
- No external dependencies.
- Do not depend on external network access or credentials.
- Follow the repository's existing code style, typing annotations, and module structure.

## Compatibility Expectations
- Zero regressions across all existing `test_options.py` and `test_context.py` tests.
- All existing `pytest` regression tests must continue to pass without modification.
