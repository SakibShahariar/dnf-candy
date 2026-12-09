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

    transaction_callbacks = getattr(rpm, "TransactionCallbacks", None)
    result["goal"] = callable(getattr(base, "Goal", None))
    result["transaction_callbacks"] = bool(
        transaction_callbacks
        and callable(getattr(transaction_callbacks, "verify_start", None))
        and callable(getattr(transaction_callbacks, "verify_progress", None))
        and callable(getattr(transaction_callbacks, "transaction_start", None))
        and callable(getattr(transaction_callbacks, "transaction_progress", None))
        and callable(getattr(transaction_callbacks, "elem_progress", None))
        and callable(getattr(transaction_callbacks, "install_progress", None))
        and callable(getattr(transaction_callbacks, "install_stop", None))
        and callable(getattr(transaction_callbacks, "uninstall_progress", None))
        and callable(getattr(transaction_callbacks, "uninstall_stop", None))
        and callable(getattr(transaction_callbacks, "script_error", None))
        and callable(getattr(transaction_callbacks, "unpack_error", None))
        and callable(getattr(transaction_callbacks, "cpio_error", None))
    )
    result["transaction_callback_owner"] = callable(
        getattr(rpm, "TransactionCallbacksUniquePtr", None)
    )
    result["transaction_ready"] = bool(
        executable
        and result["bindings"]
        and result["goal"]
        and result["transaction_callbacks"]
        and result["transaction_callback_owner"]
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
