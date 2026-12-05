# First-Class Command Aliases on click.Group

## Problem Statement
Multi-command CLIs frequently expose short aliases for subcommands (e.g., `checkout` -> `co`, `delete` -> `rm`, `del`). Currently Click users must subclass `Group` and override `get_command` and `format_commands` manually. Add native alias support directly to `click.Group`.

## User-Facing Purpose
Allow CLI authors to attach aliases via `group.add_command(cmd, aliases=[...])` or `@group.command(aliases=[...])` / `@group.group(aliases=[...])`, with automatic routing, collision protection, and clean help formatting.

## Target Repository Context
- **Repository:** `pallets/click` (`Python` — Command-line interface toolkit)
- **Base Commit:** `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
- **Primary Public Surface:** `click.Group.add_command / Group.command / Group.get_command / Group.format_commands`

## Functional Requirements
- Extend `Group.__init__` to initialize an alias mapping (`_command_aliases: dict[str, str]` mapping alias -> canonical command name, and `_aliases_by_command: dict[str, tuple[str, ...]]`).
- Extend `Group.add_command(self, cmd: Command, name: str | None = None, aliases: Sequence[str] | None = None)` so aliases are validated and registered alongside the canonical command.
- Support passing `aliases=...` in `@group.command(aliases=...)` and `@group.group(aliases=...)` without breaking `Command.__init__`.
- Raise `ValueError` if an alias is empty/whitespace, duplicates the canonical command name, conflicts with an already-registered command name, or conflicts with an alias already registered for another command. Also raise `ValueError` if a newly added command's canonical name collides with an existing alias.
- Update `Group.get_command(ctx, cmd_name)` to resolve both canonical names and registered aliases (supporting `ctx.token_normalize_func` consistently when set), while keeping `Group.list_commands(ctx)` returning ONLY canonical command names.
- Add `Group.get_command_aliases(self, cmd_name: str) -> tuple[str, ...]` returning the registered aliases for a canonical command name in declaration order (empty tuple if none).
- Update `Group.format_commands(ctx, formatter)` so commands with aliases display as `<name> (<alias1>, <alias2>)` in `--help` without creating duplicate command rows, and include aliases in `Group.to_info_dict(ctx)`.

## Expected Behaviour
- Invoking `cli co` runs the `checkout` subcommand with all its options and arguments.
- `cli --help` renders `checkout (co, chk)` on a single line under Commands rather than listing `co` and `chk` separately.
- Registering two commands with the same alias raises `ValueError` immediately at registration time.
- Nested subgroups attached via `@group.group(aliases=['cfg'])` work identically when invoked via their alias.

## Relevant Public Interfaces
- `Group.add_command(cmd, name=None, aliases=None)`
- `@group.command(..., aliases=[...])`
- `@group.group(..., aliases=[...])`
- `Group.get_command_aliases(cmd_name: str) -> tuple[str, ...]`

## Acceptance Criteria
1. Commands registered with `aliases` via `add_command`, `@group.command`, or `@group.group` execute identically when invoked by any alias.
2. `Group.list_commands(ctx)` returns only canonical command names (no duplicate alias entries).
3. `Group.format_commands` displays `name (alias1, alias2)` in `--help` output for aliased commands and plain `name` for commands without aliases.
4. Duplicate aliases, empty aliases, self-aliases, and alias-vs-command collisions raise `ValueError`.
5. `Group.get_command_aliases(name)` returns the exact tuple of aliases for that command.
6. All existing Click Group, chain, and command regression tests pass.

## Edge Cases
- Passing duplicate entries inside the same `aliases=['co', 'co']` deduplicates cleanly preserving order.
- Hidden commands with aliases remain hidden in `--help` output while still invocable by alias.
- Chained groups (`chain=True`) can invoke multiple commands using their aliases in one invocation.
- Commands without aliases produce zero formatting changes in existing `--help` output.

## Constraints
- Do not break `Group` subclasses that directly inspect `self.commands`.
- Do not pass `aliases` keyword into `Command.__init__` where it is unexpected.
- Do not depend on external network access or credentials.
- Follow the repository's existing code style, typing annotations, and module structure.

## Compatibility Expectations
- Groups without aliases render identical help output and `to_info_dict()` structure.
- All existing `pytest` regression tests must continue to pass without modification.
