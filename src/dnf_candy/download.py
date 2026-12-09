"""libdnf5-backed ``download`` with real Pac-Man progress rendering.

Only the simple ``download`` form is handled here (package specs plus an
optional ``--destdir``). ``run_download`` returns ``None`` when libdnf5
Python bindings are unavailable or the output is not a terminal, so the
caller can fall back to plain ``dnf5`` passthrough.
"""

from __future__ import annotations

import os
import sys
from typing import TextIO

from dnf_candy.animation import render_progress, supports_color, terminal_columns
from dnf_candy.backend import import_libdnf5

# libdnf5 DownloadCallbacks transfer statuses.
_STATUS_SUCCESSFUL = 0
_STATUS_ALREADY_EXISTS = 1

_CLEAR_EOL = "\033[K"


def _human_size(size: float) -> str:
    """Format a byte count compactly, e.g. ``94.6 KiB``."""
    value = max(0.0, float(size))
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if value < 1024 or unit == "TiB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TiB"  # pragma: no cover - unreachable


def _needs_latest_filter(spec: str, rpm_module: object) -> bool:
    """Apply name-query latest filtering without discarding an explicit NEVRA.

    DNF5 accepts full NEVRA package specs to download a particular historical
    build. Applying filter_latest_evr() to that exact match can remove it when
    a newer build exists. Name-only specs still need the latest-per-name/arch
    behavior used by the ordinary download command.
    """
    nevra_type = getattr(rpm_module, "Nevra", None)
    parse = getattr(nevra_type, "parse", None)
    if not callable(parse):
        return True

    try:
        parsed = parse(spec)
    except Exception:
        # SWIG exposes IncorrectNevraString as a binding-specific exception.
        return True

    if not parsed:
        return True

    return all(item.has_just_name() for item in parsed)


class ProgressTracker:
    """Turn libdnf5 download callbacks into pacman progress lines.

    Pure (no libdnf5 import) so it can be unit tested anywhere. Updates
    are throttled to whole-percent changes; callbacks fire very often.
    """

    def __init__(
        self, *, width: int = 40, label_width: int = 16, color: bool = True
    ) -> None:
        self._width = width
        self._label_width = max(4, label_width)
        self._color = color
        self._downloads: list[dict[str, object]] = []
        self.failures = 0

    def start(self, description: str, total: float) -> tuple[int, str]:
        """Register a download and return its id and announcement line."""
        index = len(self._downloads)
        self._downloads.append(
            {"description": description, "total": total, "percent": -1}
        )
        return index, f"Downloading {description} ({_human_size(total)})"

    def update(
        self, index: int, total: float, downloaded: float
    ) -> str | None:
        """Return a progress line when the whole percent changes, else None."""
        if not (0 <= index < len(self._downloads)) or total <= 0:
            return None
        percent = min(100, max(0, int(downloaded * 100 / total)))
        item = self._downloads[index]
        if percent <= int(item["percent"]):  # type: ignore[arg-type]
            return None
        item["percent"] = percent
        lane = render_progress(percent / 100, self._width, color=self._color)
        description = str(item["description"])
        if len(description) > self._label_width:
            description = description[: self._label_width - 1] + "…"
        return f"\r{description:<{self._label_width}} {lane} {percent:3d}%"

    def finish(self, index: int, status: int, msg: str | None) -> str:
        """Return the final line for a download."""
        if 0 <= index < len(self._downloads):
            description = str(self._downloads[index]["description"])
        else:
            description = "package"
        if status == _STATUS_SUCCESSFUL:
            lane = render_progress(1.0, self._width, color=self._color)
            return f"\r{lane} 100% done: {description}{_CLEAR_EOL}\n"
        if status == _STATUS_ALREADY_EXISTS:
            return f"\r{description}: already exists{_CLEAR_EOL}\n"
        self.failures += 1
        suffix = f": {msg}" if msg else ""
        return f"\r{description}: download failed{suffix}{_CLEAR_EOL}\n"


def make_download_callbacks(libdnf5_repo, tracker: ProgressTracker, output: TextIO):
    """Create libdnf5 download callbacks that render through ``tracker``.

    Callback bodies must never raise: exceptions escaping a SWIG director
    can abort the host process, so rendering failures are swallowed.
    """

    class CandyCallbacks(libdnf5_repo.DownloadCallbacks):
        def __init__(self) -> None:
            super().__init__()

        def add_new_download(self, user_data, description, total_to_download):
            try:
                index, line = tracker.start(description, total_to_download)
                output.write(line + "\n")
                output.flush()
                return index
            except Exception:
                return 0

        def progress(self, user_cb_data, total_to_download, downloaded):
            try:
                line = tracker.update(user_cb_data, total_to_download, downloaded)
                if line is not None:
                    output.write(line)
                    output.flush()
            except Exception:
                pass
            return 0

        def end(self, user_cb_data, status, msg):
            try:
                output.write(tracker.finish(user_cb_data, status, msg))
                output.flush()
            except Exception:
                pass
            return 0

        def mirror_failure(self, user_cb_data, msg, url, *args):
            try:
                output.write(f"\rMirror failed: {url}{_CLEAR_EOL}\n")
                output.flush()
            except Exception:
                pass
            return 0

    return CandyCallbacks()


def run_download(
    specs: list[str],
    *,
    destdir: str = ".",
    stream: TextIO | None = None,
) -> int | None:
    """Download ``specs`` via libdnf5 with pacman progress.

    Returns an exit code, or ``None`` to signal "fall back to dnf5".
    """
    output = stream if stream is not None else sys.stderr
    if not getattr(output, "isatty", lambda: False)():
        return None

    if not os.path.isdir(destdir):
        print(
            f'dnf-candy: destination directory "{destdir}" does not exist.',
            file=output,
        )
        return 1

    try:
        libdnf5 = import_libdnf5()
    except OSError:
        # Missing or unloadable native libraries should preserve the
        # transparent native-dnf5 fallback instead of crashing the wrapper.
        return None
    if libdnf5 is None:
        return None
    libdnf5_base, libdnf5_repo, libdnf5_rpm = libdnf5.base, libdnf5.repo, libdnf5.rpm

    columns = max(24, terminal_columns())
    label_width = max(8, min(24, columns // 3))
    width = max(12, min(columns - label_width - 8, 48))
    tracker = ProgressTracker(
        width=width,
        label_width=label_width,
        color=supports_color(),
    )

    try:
        base = libdnf5_base.Base()
        callbacks = make_download_callbacks(libdnf5_repo, tracker, output)
        base.set_download_callbacks(libdnf5_repo.DownloadCallbacksUniquePtr(callbacks))
        base.load_config()
        base.setup()
        repo_sack = base.get_repo_sack()
        repo_sack.create_repos_from_system_configuration()
        repo_sack.load_repos(libdnf5_repo.Repo.Type_AVAILABLE)

        packages: dict[str, object] = {}
        for spec in specs:
            query = libdnf5_rpm.PackageQuery(base)
            query.resolve_pkg_spec(
                spec, libdnf5_base.ResolveSpecSettings(), False
            )
            query.filter_available()
            if _needs_latest_filter(spec, libdnf5_rpm):
                query.filter_latest_evr()
            if query.size() == 0:
                output.write(_CLEAR_EOL)
                print(f'dnf-candy: no package "{spec}" available', file=output)
                return 1
            for package in query:
                packages[package.get_nevra()] = package

        downloader = libdnf5_repo.PackageDownloader(base)
        downloader.force_keep_packages(True)
        for package in packages.values():
            downloader.add(package, destdir)
        downloader.download()

        # PackageDownloader uses fail-fast by default. Transfer callback
        # failures are recorded here; hard errors are raised by download().
        return 1 if tracker.failures else 0
    except KeyboardInterrupt:
        output.write(f"\r{_CLEAR_EOL}\r")
        output.flush()
        return 130
    except Exception as exc:  # libdnf5 raises its own error types
        output.write(f"\r{_CLEAR_EOL}")
        print(f"dnf-candy: download failed: {exc}", file=output)
        return 1
