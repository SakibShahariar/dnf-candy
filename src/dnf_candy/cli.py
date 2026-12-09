"""Command-line entry point for dnf-candy."""

from __future__ import annotations

import os
import shutil
import sys
from collections.abc import Sequence

from dnf_candy import __version__
from dnf_candy.animation import run_demo


def _extract_wrapper_options(argv: Sequence[str]) -> tuple[list[str], bool, bool]:
    """Remove dnf-candy-only options appearing before the DNF5 command."""
    args = list(argv)
    no_candy = False
    demo = False

    while args and args[0] in {"--no-candy", "--demo"}:
        option = args.pop(0)
        no_candy = no_candy or option == "--no-candy"
        demo = demo or option == "--demo"

    return args, no_candy, demo


def main(argv: Sequence[str] | None = None) -> int:
    """Run a local dnf-candy command or forward arguments to DNF5."""
    args, _no_candy, demo = _extract_wrapper_options(
        sys.argv[1:] if argv is None else argv
    )

    if demo:
        if args:
            print("dnf-candy: --demo cannot be combined with DNF5 arguments.", file=sys.stderr)
            return 2
        return run_demo()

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
