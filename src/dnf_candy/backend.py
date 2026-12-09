"""Capability checks for the optional libdnf5 Python backend."""

from __future__ import annotations

import importlib
import shutil
from collections.abc import Callable
from types import ModuleType
from typing import Any


def inspect_backend(
    *,
    import_module: Callable[[str], ModuleType] = importlib.import_module,
    find_executable: Callable[[str], str | None] = shutil.which,
) -> dict[str, Any]:
    """Report whether this Python environment can access the DNF5 callback API.

    This is deliberately a read-only probe: it does not initialize libdnf5,
    load repositories, acquire the package-manager lock, or modify the system.
    """
    executable = find_executable("dnf5")
    result: dict[str, Any] = {
        "dnf5": executable,
        "bindings": False,
        "download_callbacks": False,
        "callback_owner": False,
        "ready": False,
        "error": None,
    }

    try:
        libdnf5 = import_module("libdnf5")
    except (ImportError, OSError) as error:
        result["error"] = str(error) or error.__class__.__name__
        return result

    result["bindings"] = True
    repo = getattr(libdnf5, "repo", None)
    base = getattr(libdnf5, "base", None)

    callbacks = getattr(repo, "DownloadCallbacks", None)
    callback_owner = getattr(repo, "DownloadCallbacksUniquePtr", None)
    result["download_callbacks"] = (
        callbacks is not None
        and callable(getattr(callbacks, "add_new_download", None))
        and callable(getattr(callbacks, "progress", None))
        and callable(getattr(callbacks, "end", None))
    )
    result["callback_owner"] = callback_owner is not None
    result["ready"] = bool(
        executable
        and result["download_callbacks"]
        and result["callback_owner"]
        and getattr(base, "Base", None) is not None
        and getattr(base, "Goal", None) is not None
    )

    if not executable:
        result["error"] = "The dnf5 executable was not found."
    elif not result["download_callbacks"] or not result["callback_owner"]:
        result["error"] = (
            "The installed libdnf5 bindings do not expose the expected "
            "download callback interface."
        )
    elif not result["ready"]:
        result["error"] = "The installed libdnf5 bindings are missing required transaction classes."

    return result
