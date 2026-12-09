"""Command-line entry point for dnf-candy."""

from __future__ import annotations

import os
import shutil
import sys
from collections.abc import Sequence

from dnf_candy import __version__
from dnf_candy.animation import run_demo
from dnf_candy.backend import inspect_backend
from dnf_candy.download import run_download
from dnf_candy.transaction import run_install

HELP = f"""\
Usage: dnf-candy [OPTIONS] [DNF5 ARGUMENTS...]

A Pac-Man-inspired terminal frontend for DNF5. All arguments are forwarded
to dnf5 unchanged, except the dnf-candy options below.

Options:
  --demo           Play the standalone Pac-Man animation demo
  --check-backend  Report whether the libdnf5 Python callback API is usable
  --installroot=DIR  Target root for candy-mode install (experimental)
  --no-candy       Pure dnf5 passthrough (disable dnf-candy presentation)
  --version, -V    Print dnf-candy version
  --help, -h       Print this help

In an interactive terminal, `dnf-candy download <packages...>` (optionally
with --destdir) shows real download progress from libdnf5. Use --no-candy,
or run non-interactively, to get plain dnf5 behavior.

Experimental candy install runs only into an explicit non-default
installroot, e.g. `dnf-candy --installroot=/tmp/root install hello`.
Use `--releasever=VERSION` when creating an empty installroot.
Without --installroot, install/upgrade/remove always use native dnf5.
"""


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


def _extract_installroot(argv: Sequence[str]) -> tuple[list[str], str | None]:
    """Remove leading ``--installroot`` options (dnf5 global-option position).

    Malformed forms (missing/empty value) are left in place so dnf5 itself
    reports the error on the passthrough path. Callers must reinsert a
    stripped installroot when forwarding arguments to dnf5.
    """
    args = list(argv)
    installroot: str | None = None
    while args and (
        args[0] == "--installroot" or args[0].startswith("--installroot=")
    ):
        if args[0] == "--installroot":
            if len(args) < 2 or not args[1]:
                break
            installroot = args[1]
            del args[:2]
        else:
            value = args[0].partition("=")[2]
            if not value:
                break
            installroot = value
            del args[0]
    return args, installroot


def _extract_releasever(argv: Sequence[str]) -> tuple[list[str], str | None]:
    """Remove a leading DNF5 --releasever option for candy install setup."""
    args = list(argv)
    releasever: str | None = None
    if args and args[0] == "--releasever":
        if len(args) >= 2 and args[1]:
            releasever = args[1]
            del args[:2]
    elif args and args[0].startswith("--releasever="):
        value = args[0].partition("=")[2]
        if value:
            releasever = value
            del args[0]
    return args, releasever


def _print_backend_report() -> int:
    """Print a read-only report about the local DNF5 integration interfaces."""
    report = inspect_backend()
    print("dnf-candy backend diagnostics")
    print(f"DNF5 executable: {report['dnf5'] or 'not found'}")
    print(f"libdnf5 Python bindings: {'available' if report['bindings'] else 'missing'}")
    print(
        "Download callback API: "
        f"{'available' if report['download_callbacks'] else 'unavailable'}"
    )
    print(
        "Callback ownership wrapper: "
        f"{'available' if report['callback_owner'] else 'unavailable'}"
    )
    print(
        "Package downloader: "
        f"{'available' if report['package_downloader'] else 'unavailable'}"
    )
    print(
        "Package query API: "
        f"{'available' if report['package_query'] else 'unavailable'}"
    )
    print(
        "Package spec settings: "
        f"{'available' if report['resolve_spec_settings'] else 'unavailable'}"
    )
    print(
        "NEVRA parser: "
        f"{'available' if report['nevra_parser'] else 'unavailable'}"
    )
    print(
        "Goal API: "
        f"{'available' if report.get('goal') else 'unavailable'}"
    )
    print(
        "Transaction API: "
        f"{'available' if report.get('transaction_api') else 'unavailable'}"
    )
    print(
        "Transaction callback API: "
        f"{'available' if report.get('transaction_callbacks') else 'unavailable'}"
    )
    print(
        "Transaction callback ownership: "
        f"{'available' if report.get('transaction_callback_owner') else 'unavailable'}"
    )

    if report["ready"]:
        print("Backend capability: ready for candy-mode downloads")
        if report.get("transaction_ready"):
            print(
                "Transaction capability: ready for candy-mode install "
                "into an explicit --installroot"
            )
        else:
            print(
                "Transaction capability: unavailable for explicit-installroot install"
            )
        print(
            "Note: host-root install/upgrade/remove use native dnf5; only the "
            "experimental explicit-installroot install uses libdnf5."
        )
        return 0

    print(f"Backend capability: not ready ({report['error'] or 'unknown reason'})")
    return 1


def _parse_candy_download(argv: Sequence[str]) -> tuple[list[str], str] | None:
    """Parse the supported ``download`` form, or return None for passthrough.

    Supported: package specs and ``--destdir DIR`` / ``--destdir=DIR``.
    Any other option (``--resolve``, ``--url``, ...) means passthrough,
    since dnf5 handles those better than this frontend currently can.
    """
    specs: list[str] = []
    destdir = "."
    end_of_options = False
    index = 0
    args = list(argv)
    while index < len(args):
        arg = args[index]
        if not end_of_options and arg == "--":
            end_of_options = True
        elif not end_of_options and arg == "--destdir":
            index += 1
            if index >= len(args) or not args[index]:
                return None
            destdir = args[index]
        elif not end_of_options and arg.startswith("--destdir="):
            destdir = arg.partition("=")[2]
            if not destdir:
                return None
        elif not end_of_options and arg.startswith("-") and arg != "-":
            return None
        else:
            specs.append(arg)
        index += 1

    if not specs:
        return None
    return specs, destdir


def _parse_candy_install(
    argv: Sequence[str],
) -> tuple[list[str], bool, str | None] | None:
    """Parse supported install options, or return None for native passthrough.

    Supported: package specs, -y/--assumeyes, and --releasever VALUE.
    """
    specs: list[str] = []
    assume_yes = False
    releasever: str | None = None
    end_of_options = False
    index = 0
    args = list(argv)
    while index < len(args):
        arg = args[index]
        if not end_of_options and arg == "--":
            end_of_options = True
        elif not end_of_options and arg in {"-y", "--assumeyes"}:
            assume_yes = True
        elif not end_of_options and arg == "--releasever":
            index += 1
            if index >= len(args) or not args[index] or releasever is not None:
                return None
            releasever = args[index]
        elif not end_of_options and arg.startswith("--releasever="):
            value = arg.partition("=")[2]
            if not value or releasever is not None:
                return None
            releasever = value
        elif not end_of_options and arg.startswith("-") and arg != "-":
            return None
        else:
            specs.append(arg)
        index += 1

    if not specs:
        return None
    return specs, assume_yes, releasever


def main(argv: Sequence[str] | None = None) -> int:
    """Run a local dnf-candy command or forward arguments to DNF5."""
    args, _no_candy, demo = _extract_wrapper_options(
        sys.argv[1:] if argv is None else argv
    )
    args, installroot = _extract_installroot(args)
    args, releasever = _extract_releasever(args)
    args, more_root = _extract_installroot(args)
    installroot = more_root if more_root is not None else installroot
    if args and args[0] in {"--no-candy", "--demo"}:
        # Interleaved order, e.g. --installroot DIR --no-candy install ...
        args, more_no_candy, more_demo = _extract_wrapper_options(args)
        _no_candy = _no_candy or more_no_candy
        demo = demo or more_demo
        args, more_root = _extract_installroot(args)
        installroot = more_root if more_root is not None else installroot
        args, more_releasever = _extract_releasever(args)
        releasever = more_releasever if more_releasever is not None else releasever
        args, final_root = _extract_installroot(args)
        installroot = final_root if final_root is not None else installroot

    if demo:
        if args:
            print("dnf-candy: --demo cannot be combined with DNF5 arguments.", file=sys.stderr)
            return 2
        return run_demo()

    if args and args[0] == "--check-backend":
        if len(args) != 1:
            print("dnf-candy: --check-backend cannot be combined with other arguments.", file=sys.stderr)
            return 2
        return _print_backend_report()

    if args and args[0] in {"--help", "-h"} and not _no_candy:
        print(HELP, end="")
        return 0

    if args and args[0] in {"--version", "-V"}:
        print(f"dnf-candy {__version__}")
        return 0

    if (
        not _no_candy
        and not installroot
        and args
        and args[0] == "download"
        and sys.stderr.isatty()
    ):
        parsed = _parse_candy_download(args[1:])
        if parsed is not None:
            specs, destdir = parsed
            result = run_download(specs, destdir=destdir)
            if result is not None:
                return result

    if (
        not _no_candy
        and installroot
        and installroot != "/"
        and args
        and args[0] == "install"
        and sys.stderr.isatty()
    ):
        parsed_install = _parse_candy_install(args[1:])
        if (
            parsed_install is not None
            and not (releasever is not None and parsed_install[2] is not None)
        ):
            specs, assume_yes, command_releasever = parsed_install
            effective_releasever = (
                releasever if releasever is not None else command_releasever
            )
            result = run_install(
                specs,
                installroot=installroot,
                assume_yes=assume_yes,
                releasever=effective_releasever,
            )
            if result is not None:
                return result

    executable = shutil.which("dnf5")
    if executable is None:
        print(
            "dnf-candy: cannot find 'dnf5'. Install the dnf5 package first.",
            file=sys.stderr,
        )
        return 127

    # Replace this process instead of capturing output. This preserves DNF5's
    # stdin/stdout/stderr, terminal prompts, signals, and exit status.
    # A stripped --installroot must be reinserted so passthrough targets
    # exactly the root the user asked for.
    passthrough = (
        ([f"--installroot={installroot}"] if installroot else [])
        + ([f"--releasever={releasever}"] if releasever else [])
        + list(args)
    )
    os.execv(executable, [executable, *passthrough])
    return 0  # Unreachable unless execv is replaced by a test double.


if __name__ == "__main__":
    raise SystemExit(main())
