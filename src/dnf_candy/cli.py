"""Command-line entry point for dnf-candy."""

from __future__ import annotations

import os
import shutil
import sys
from collections.abc import Sequence

from dnf_candy import __version__


def _extract_wrapper_options(argv: Sequence[str]) -> tuple[list[str], bool]:
    """Remove dnf-candy-only options and return DNF5 arguments.

    Wrapper options are intentionally recognized only before the DNF5
    command, so an option belonging to DNF5 is never accidentally consumed.
    """
    args = list(argv)
    no_candy = False

    while args and args[0] == "--no-candy":
        no_candy = True
        args.pop(0)

    return args, no_candy


def main(argv: Sequence[str] | None = None) -> int:
    """Forward the requested operation to DNF5 without altering its behavior."""
    args, _no_candy = _extract_wrapper_options(
        sys.argv[1:] if argv is None else argv
    )

    if args and args[0] in {"--version", "-V"}:
        print(f"dnf-candy {__version__}")
        return 0

    executable = shutil.which("dnf5")
    if executable is None:
        print(
            "dnf-candy: cannot find 'dnf5'. Install the dnf5 package first.",
            file=sys.stderr,
        )
        return 127

    # Replace this process instead of capturing output. This preserves DNF5's
    # stdin/stdout/stderr, terminal prompts, signals, and exit status.
    os.execv(executable, [executable, *args])
    return 0  # Unreachable unless execv is replaced by a test double.


if __name__ == "__main__":
    raise SystemExit(main())
