"""Capability checks for the optional libdnf5 download backend."""

from __future__ import annotations

import importlib
import os
import shutil
import sys
from collections.abc import Callable
from types import ModuleType
from typing import Any


def _system_site_package_candidates() -> list[str]:
    """Standard system site-packages locations for this Python version."""
    version = f"{sys.version_info.major}.{sys.version_info.minor}"
    return [
        f"/usr/lib64/python{version}/site-packages",
        f"/usr/lib/python{version}/site-packages",
        f"/usr/local/lib64/python{version}/site-packages",
        f"/usr/local/lib/python{version}/site-packages",
    ]


def import_libdnf5() -> ModuleType | None:
    """Import libdnf5, probing system site-packages as a fallback.

    Fedora installs the bindings in the system site-packages, which are
    invisible inside a venv or pipx environment. Returns the top-level
    ``libdnf5`` module (with ``base``/``repo``/``rpm`` submodules loaded),
    or ``None`` when the bindings are unavailable.
    """
    try:
        import libdnf5
        import libdnf5.base  # noqa: F401
        import libdnf5.repo  # noqa: F401
        import libdnf5.rpm  # noqa: F401

        return libdnf5
    except ImportError:
        pass

    for path in _system_site_package_candidates():
        if os.path.isdir(os.path.join(path, "libdnf5")) and path not in sys.path:
            sys.path.append(path)

    try:
        import libdnf5
        import libdnf5.base  # noqa: F401
        import libdnf5.repo  # noqa: F401
        import libdnf5.rpm  # noqa: F401

        return libdnf5
    except ImportError:
        return None


def _default_import_module(name: str) -> ModuleType:
    if name == "libdnf5":
        module = import_libdnf5()
        if module is None:
            raise ImportError("No module named 'libdnf5'")
        return module
    return importlib.import_module(name)



_TRANSACTION_CALLBACK_METHODS = (
    "verify_start", "verify_progress", "transaction_start",
    "transaction_progress", "elem_progress", "install_progress",
    "install_stop", "uninstall_progress", "uninstall_stop",
    "script_error", "unpack_error", "cpio_error",
)
_TRANSACTION_METHODS = (
    "get_problems", "get_resolve_logs_as_strings",
    "get_transaction_packages", "download", "check_gpg_signatures",
    "get_gpg_signature_problems", "set_callbacks", "set_description",
    "run", "transaction_result_to_string", "get_rpm_messages",
)
_BASE_TRANSACTION_METHODS = (
    "get_config", "load_config", "get_vars", "setup",
    "lock_system_repo", "get_repo_sack", "set_download_callbacks",
)


def transaction_api_capabilities(libdnf5) -> dict[str, bool]:
    """Check the complete Python surface used by the experimental install path."""
    base = getattr(libdnf5, "base", None)
    rpm = getattr(libdnf5, "rpm", None)
    goal = getattr(base, "Goal", None)
    transaction = getattr(base, "Transaction", None)
    callbacks = getattr(rpm, "TransactionCallbacks", None)
    repo = getattr(libdnf5, "repo", None)
    download_callbacks = getattr(repo, "DownloadCallbacks", None)
    base_transaction = getattr(base, "transaction", None)
    goal_api = bool(
        callable(goal)
        and callable(getattr(goal, "add_rpm_install", None))
        and callable(getattr(goal, "resolve", None))
        and getattr(base, "GoalProblem_NO_PROBLEM", None) is not None
    )
    transaction_api = bool(
        callable(transaction)
        and all(callable(getattr(transaction, name, None)) for name in _TRANSACTION_METHODS)
        and getattr(transaction, "TransactionRunResult_SUCCESS", None) is not None
        and callable(getattr(base_transaction, "transaction_item_action_to_string", None))
    )
    callbacks_api = bool(
        callbacks is not None
        and all(callable(getattr(callbacks, name, None)) for name in _TRANSACTION_CALLBACK_METHODS)
    )
    download_callbacks_api = bool(
        callable(getattr(download_callbacks, "add_new_download", None))
        and callable(getattr(download_callbacks, "progress", None))
        and callable(getattr(download_callbacks, "end", None))
    )
    base_type = getattr(base, "Base", None)
    base_api = bool(
        callable(base_type)
        and all(
            callable(getattr(base_type, name, None))
            for name in _BASE_TRANSACTION_METHODS
        )
    )
    return {
        "base_api": base_api,
        "download_callbacks_api": download_callbacks_api,
        "download_callback_owner": callable(
            getattr(repo, "DownloadCallbacksUniquePtr", None)
        ),
        "goal": goal_api,
        "transaction_api": transaction_api,
        "transaction_callbacks": callbacks_api,
        "transaction_callback_owner": callable(
            getattr(rpm, "TransactionCallbacksUniquePtr", None)
        ),
    }


def transaction_backend_ready(libdnf5) -> bool:
    """Return whether all APIs required for candy-mode install are present."""
    return all(transaction_api_capabilities(libdnf5).values())

def inspect_backend(
    *,
    import_module: Callable[[str], ModuleType] | None = None,
    find_executable: Callable[[str], str | None] = shutil.which,
) -> dict[str, Any]:
    """Report whether this Python environment can run candy-mode downloads.

    This is deliberately a read-only probe: it does not initialize libdnf5,
    load repositories, acquire the package-manager lock, or modify the system.
    """
    executable = find_executable("dnf5")
    result: dict[str, Any] = {
        "dnf5": executable,
        "bindings": False,
        "download_callbacks": False,
        "callback_owner": False,
        "package_downloader": False,
        "package_query": False,
        "resolve_spec_settings": False,
        "nevra_parser": False,
        "goal": False,
        "transaction_api": False,
        "transaction_callbacks": False,
        "transaction_callback_owner": False,
        "transaction_ready": False,
        "ready": False,
        "error": None,
    }

    loader = import_module if import_module is not None else _default_import_module
    try:
        libdnf5 = loader("libdnf5")
    except (ImportError, OSError) as error:
        result["error"] = str(error) or error.__class__.__name__
        return result

    result["bindings"] = True
    repo = getattr(libdnf5, "repo", None)
    base = getattr(libdnf5, "base", None)
    rpm = getattr(libdnf5, "rpm", None)

    callbacks = getattr(repo, "DownloadCallbacks", None)
    callback_owner = getattr(repo, "DownloadCallbacksUniquePtr", None)
    result["download_callbacks"] = (
        callbacks is not None
        and callable(getattr(callbacks, "add_new_download", None))
        and callable(getattr(callbacks, "progress", None))
        and callable(getattr(callbacks, "end", None))
    )
    result["callback_owner"] = callable(callback_owner)
    result["package_downloader"] = callable(
        getattr(repo, "PackageDownloader", None)
    )
    result["package_query"] = callable(getattr(rpm, "PackageQuery", None))
    result["resolve_spec_settings"] = callable(
        getattr(base, "ResolveSpecSettings", None)
    )
    result["nevra_parser"] = callable(
        getattr(getattr(rpm, "Nevra", None), "parse", None)
    )

    result["ready"] = bool(
        executable
        and result["download_callbacks"]
        and result["callback_owner"]
        and callable(getattr(base, "Base", None))
        and result["package_downloader"]
        and result["package_query"]
        and result["resolve_spec_settings"]
        and result["nevra_parser"]
    )

    result.update(transaction_api_capabilities(libdnf5))
    result["transaction_ready"] = bool(
        executable and result["ready"] and transaction_backend_ready(libdnf5)
    )

    if not executable:
        result["error"] = "The dnf5 executable was not found."
    elif not result["download_callbacks"] or not result["callback_owner"]:
        result["error"] = (
            "The installed libdnf5 bindings do not expose the expected "
            "download callback interface."
        )
    elif not result["ready"]:
        result["error"] = (
            "The installed libdnf5 bindings are missing one or more "
            "package download or package query interfaces."
        )

    return result
