"""Stable exit codes. Documented in docs/CLI_SPECIFICATION.md — do not renumber."""
OK = 0
ERROR = 1            # unexpected / internal
USAGE = 2            # bad arguments (Typer/Click default)
AUTH = 3             # not logged in, invalid credentials, forbidden
CONNECTION = 4       # server unreachable / timeout
VALIDATION = 5       # invalid value, confirmation required but not given, conflict
NOT_FOUND = 6
NOT_IMPLEMENTED = 7  # command planned for a later phase
DIAGNOSTIC_ERROR = 10  # `doctor` found at least one error
CANCELLED = 130      # Ctrl+C / user declined
