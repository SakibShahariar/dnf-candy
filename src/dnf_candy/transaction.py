"""libdnf5-backed ``install`` into an explicit installroot, with pacman progress.

Safety gate: this path runs only when the caller supplies a non-default
``--installroot``. Host-system transactions always stay on the native
``dnf5`` passthrough path while this frontend matures. ``run_install``
returns ``None`` when libdnf5 is unavailable or output is not a terminal,
so the caller can fall back to plain ``dnf5``.
"""

from __future__ import annotations

import os
import sys
from typing import TextIO

from dnf_candy.animation import StageIndicator, render_progress, supports_color, terminal_columns
from dnf_candy.backend import import_libdnf5, transaction_backend_ready
from dnf_candy.download import ProgressTracker, _human_size, make_download_callbacks

_CLEAR_EOL = "\033[K"

# Host repository directories are a bootstrap fallback for a new installroot.
_HOST_REPO_DIRS = ("/usr/share/dnf5/repos.d", "/etc/yum.repos.d", "/etc/dnf/repos.d")
_TARGET_REPO_DIRS = ("usr/share/dnf5/repos.d", "etc/yum.repos.d", "etc/dnf/repos.d")


def _load_repository_definitions(repo_sack, installroot: str) -> int:
    """Prefer target-root repositories; use host definitions only as fallback."""
    for relative in _TARGET_REPO_DIRS:
        directory = os.path.join(installroot, relative)
        if os.path.isdir(directory):
            repo_sack.create_repos_from_dir(directory)

    if repo_sack.size() == 0:
        for directory in _HOST_REPO_DIRS:
            if os.path.isdir(directory):
                repo_sack.create_repos_from_dir(directory)

    return repo_sack.size()


def _short(text: str, width: int) -> str:
    if len(text) > width:
        return text[: width - 1] + "…"
    return text


def _is_host_root(installroot: str) -> bool:
    """Reject direct, symlinked, and bind-mounted aliases of the host root."""
    if os.path.realpath(installroot) == os.path.sep:
        return True
    try:
        return os.path.samefile(installroot, os.path.sep)
    except OSError:
        # A not-yet-created installroot cannot be the same directory inode.
        return False


class TransactionTracker:
    """Turn libdnf5 transaction callbacks into pacman progress lines.

    Pure (no libdnf5 import) so it can be unit tested anywhere.
    """

    def __init__(
        self, *, width: int = 40, label_width: int = 16, color: bool = True
    ) -> None:
        self._width = width
        self._label_width = max(4, label_width)
        self._color = color
        self._last_percent = -1
        self.failures = 0

    def _progress_line(self, label: str, fraction: float) -> str | None:
        percent = min(100, max(0, int(fraction * 100)))
        if percent <= self._last_percent:
            return None
        self._last_percent = percent
        lane = render_progress(fraction, self._width, color=self._color)
        return f"\r{_short(label, self._label_width):<{self._label_width}} {lane} {percent:3d}%"

    def verify_start(self, total: int) -> str:
        self._last_percent = -1
        return "Verifying packages...\n"

    def verify_progress(self, amount: int, total: int) -> str | None:
        if total <= 0:
            return None
        return self._progress_line("Verifying", amount / total)

    def transaction_start(self, total: int) -> str:
        self._last_percent = -1
        return "Preparing transaction...\n"

    def transaction_progress(self, amount: int, total: int) -> str | None:
        if total <= 0:
            return None
        return self._progress_line("Preparing", amount / total)

    def element_start(
        self, action: str, description: str, amount: int, total: int
    ) -> str:
        self._last_percent = -1
        return f"[{amount + 1}/{total}] {action} {description}\n"

    def element_progress(
        self, description: str, amount: int, total: int
    ) -> str | None:
        if total <= 0:
            return None
        return self._progress_line(_short(description, self._label_width), amount / total)

    def element_stop(self, description: str) -> str:
        lane = render_progress(1.0, self._width, color=self._color)
        return f"\r{lane} 100% done: {description}{_CLEAR_EOL}\n"

    def script_error(
        self, description: str, script_type: str, return_code: int
    ) -> str:
        self.failures += 1
        return (
            f"\rScriptlet error ({script_type}, rc={return_code}) "
            f"for {description}{_CLEAR_EOL}\n"
        )

    def unpack_error(self, description: str) -> str:
        self.failures += 1
        return f"\rUnpack error: {description}{_CLEAR_EOL}\n"

    def cpio_error(self, description: str) -> str:
        self.failures += 1
        return f"\rCpio error: {description}{_CLEAR_EOL}\n"


def _supports_transaction_backend(libdnf5) -> bool:
    """Return whether the loaded bindings expose every API this path uses."""
    return transaction_backend_ready(libdnf5)


def _acquire_system_repo_lock(base, utils) -> bool:
    """Acquire the target RPM database lock before reading repositories."""
    return bool(
        base.lock_system_repo(
            utils.LockAccess_WRITE,
            utils.LockBlocking_BLOCKING,
        )
    )


def run_install(
    specs: list[str],
    *,
    installroot: str,
    assume_yes: bool = False,
    releasever: str | None = None,
    stream: TextIO | None = None,
    input_stream: TextIO | None = None,
) -> int | None:
    """Install ``specs`` into ``installroot`` via libdnf5 with pacman progress.

    Returns an exit code, or ``None`` to signal "fall back to dnf5".
    """
    output = stream if stream is not None else sys.stderr
    if not installroot:
        return None
    # Reject direct, symlinked, and bind-mounted aliases of the host root.
    if _is_host_root(installroot):
        return None
    if not getattr(output, "isatty", lambda: False)():
        return None

    try:
        libdnf5 = import_libdnf5()
        if libdnf5 is None or not _supports_transaction_backend(libdnf5):
            return None
        import libdnf5.conf
        import libdnf5.utils
    except (ImportError, OSError):
        # An incomplete or unloadable binding installation must use native
        # dnf5 rather than failing before the normal fallback can run.
        return None

    libdnf5_base = libdnf5.base
    libdnf5_repo = libdnf5.repo
    libdnf5_rpm = libdnf5.rpm

    columns = max(24, terminal_columns())
    label_width = max(8, min(24, columns // 3))
    width = max(12, min(columns - label_width - 8, 48))
    color = supports_color()
    tracker = TransactionTracker(width=width, label_width=label_width, color=color)
    download_tracker = ProgressTracker(
        width=width, label_width=label_width, color=color
    )

    def action_string(item) -> str:
        try:
            return libdnf5_base.transaction.transaction_item_action_to_string(
                item.get_action()
            )
        except Exception:
            return "Processing"

    class CandyTransactionCallbacks(libdnf5_rpm.TransactionCallbacks):
        """Transaction callbacks. Bodies must never raise across SWIG."""

        def _emit(self, text) -> None:
            if text:
                try:
                    output.write(text)
                    output.flush()
                except Exception:
                    pass

        def _run(self, fn) -> None:
            try:
                self._emit(fn())
            except Exception:
                pass

        @staticmethod
        def _nevra(item) -> str:
            try:
                return item.get_package().get_nevra()
            except Exception:
                return "package"

        def _confirm_text(self, item, nevra) -> str:
            try:
                return libdnf5_rpm.to_full_nevra_string(nevra)
            except Exception:
                return self._nevra(item) if item is not None else "package"

        # Verification phase
        def verify_start(self, total):
            self._run(lambda: tracker.verify_start(total))

        def verify_progress(self, amount, total):
            self._run(lambda: tracker.verify_progress(amount, total))

        # Preparation phase
        def transaction_start(self, total):
            self._run(lambda: tracker.transaction_start(total))

        def transaction_progress(self, amount, total):
            self._run(lambda: tracker.transaction_progress(amount, total))

        # Install/remove elements
        def elem_progress(self, item, amount, total):
            self._run(
                lambda: tracker.element_start(
                    action_string(item), self._nevra(item), amount, total
                )
            )

        def install_progress(self, item, amount, total):
            self._run(
                lambda: tracker.element_progress(self._nevra(item), amount, total)
            )

        def install_stop(self, item, amount, total):
            self._run(lambda: tracker.element_stop(self._nevra(item)))

        def uninstall_progress(self, item, amount, total):
            self._run(
                lambda: tracker.element_progress(self._nevra(item), amount, total)
            )

        def uninstall_stop(self, item, amount, total):
            self._run(lambda: tracker.element_stop(self._nevra(item)))

        # Errors
        def script_error(self, item, nevra, script_type, return_code):
            def render() -> str:
                try:
                    label = libdnf5_rpm.TransactionCallbacks.script_type_to_string(
                        script_type
                    )
                except Exception:
                    label = "scriptlet"
                return tracker.script_error(
                    self._confirm_text(item, nevra), label, return_code
                )

            self._run(render)

        def unpack_error(self, item):
            self._run(lambda: tracker.unpack_error(self._nevra(item)))

        def cpio_error(self, item):
            self._run(lambda: tracker.cpio_error(self._nevra(item)))

    try:
        with StageIndicator(output, "Loading DNF configuration", color=color):
            base = libdnf5_base.Base()
            config = base.get_config()
            priority = libdnf5.conf.Option.Priority_COMMANDLINE
            config.get_installroot_option().set(priority, installroot)
            base.load_config()
            variables = base.get_vars()
            if releasever:
                variables.set("releasever", releasever)
            base.setup()
        if not variables.get_value("releasever"):
            print(
                "dnf-candy: the installroot has no detectable release version; "
                "specify --releasever=VERSION when creating an empty installroot.",
                file=output,
            )
            return 1
        if not _acquire_system_repo_lock(base, libdnf5.utils):
            print(
                "dnf-candy: could not acquire the installroot RPM database lock.",
                file=output,
            )
            return 1

        with StageIndicator(output, "Loading repositories", color=color):
            repo_sack = base.get_repo_sack()
            repository_count = _load_repository_definitions(repo_sack, installroot)
            if repository_count:
                repo_sack.load_repos()
        if repository_count == 0:
            print(
                "dnf-candy: no repository definitions found on this system.",
                file=output,
            )
            return 1

        # Keep a Python reference for the whole run: transferring the
        # object into the UniquePtr alone does not prevent GC from
        # collecting the Python wrapper, which crashes SWIG directors
        # on the first callback.
        download_callbacks = make_download_callbacks(
            libdnf5_repo, download_tracker, output
        )
        base.set_download_callbacks(
            libdnf5_repo.DownloadCallbacksUniquePtr(download_callbacks)
        )

        with StageIndicator(output, "Resolving dependencies", color=color):
            goal = libdnf5_base.Goal(base)
            for spec in specs:
                goal.add_rpm_install(spec)
            transaction = goal.resolve()
        if transaction.get_problems() != libdnf5_base.GoalProblem_NO_PROBLEM:
            for line in transaction.get_resolve_logs_as_strings():
                print(line, file=output)
            return 1

        packages = list(transaction.get_transaction_packages())
        if not packages:
            print("Nothing to do.", file=output)
            return 0

        total_size = 0.0
        for tspkg in packages:
            package = tspkg.get_package()
            try:
                total_size += float(package.get_download_size())
            except Exception:
                pass
            print(
                f"  {action_string(tspkg)} {package.get_nevra()}",
                file=output,
            )
        print(
            f"Transaction: {len(packages)} package(s), "
            f"download size {_human_size(total_size)}",
            file=output,
        )

        if not assume_yes:
            source = input_stream if input_stream is not None else sys.stdin
            output.write("Is this ok [y/N]: ")
            output.flush()
            answer = source.readline() if hasattr(source, "readline") else ""
            if answer.strip().lower() not in {"y", "yes"}:
                print("Operation aborted.", file=output)
                return 1

        print("Downloading packages...", file=output)
        transaction.download()
        if download_tracker.failures:
            return 1

        with StageIndicator(output, "Verifying package signatures", color=color):
            signatures_valid = transaction.check_gpg_signatures()
        if not signatures_valid:
            for problem in transaction.get_gpg_signature_problems():
                print(f"dnf-candy: GPG problem: {problem}", file=output)
            return 1

        callbacks = CandyTransactionCallbacks()
        transaction.set_callbacks(
            libdnf5_rpm.TransactionCallbacksUniquePtr(callbacks)
        )
        transaction.set_description(
            "dnf-candy install " + " ".join(specs)
        )
        print("Installing packages...", file=output)
        result = transaction.run()
        if result != libdnf5_base.Transaction.TransactionRunResult_SUCCESS:
            reason = transaction.transaction_result_to_string(result)
            print(
                f"dnf-candy: transaction failed: {reason}",
                file=output,
            )
            for message in transaction.get_rpm_messages():
                print(message, file=output)
            # libdnf5 exposes the last RPM scriptlet's captured output on
            # transaction failures. Keep this optional for older bindings.
            get_script_output = getattr(
                transaction, "get_last_script_output", None
            )
            if callable(get_script_output):
                try:
                    script_output = get_script_output()
                except Exception:
                    script_output = ""
                if script_output:
                    print("Last RPM scriptlet output:", file=output)
                    print(script_output, file=output)
            return 1

        if tracker.failures:
            print(
                f"dnf-candy: transaction finished with {tracker.failures} "
                "RPM callback error(s).",
                file=output,
            )
            return 1

        print("Complete!", file=output)
        return 0
    except KeyboardInterrupt:
        output.write(f"\r{_CLEAR_EOL}\r")
        output.flush()
        return 130
    except Exception as exc:  # libdnf5 raises its own error types
        output.write(f"\r{_CLEAR_EOL}")
        print(f"dnf-candy: transaction failed: {exc}", file=output)
        return 1
