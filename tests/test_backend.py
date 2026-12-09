"""Tests for read-only libdnf5 capability detection."""

from types import SimpleNamespace

from dnf_candy.backend import inspect_backend


class FakeDownloadCallbacks:
    def add_new_download(self, user_data, description, total_to_download):
        pass

    def progress(self, user_cb_data, total_to_download, downloaded):
        pass

    def end(self, user_cb_data, status, msg):
        pass


def test_reports_complete_callback_backend():
    fake = SimpleNamespace(
        repo=SimpleNamespace(
            DownloadCallbacks=FakeDownloadCallbacks,
            DownloadCallbacksUniquePtr=object,
        ),
        base=SimpleNamespace(Base=object, Goal=object),
    )

    result = inspect_backend(
        import_module=lambda name: fake,
        find_executable=lambda name: "/usr/bin/dnf5",
    )

    assert result["ready"] is True
    assert result["bindings"] is True
    assert result["download_callbacks"] is True
    assert result["callback_owner"] is True
    assert result["error"] is None


def test_reports_missing_bindings_without_raising():
    def missing_module(name):
        raise ImportError("No module named libdnf5")

    result = inspect_backend(
        import_module=missing_module,
        find_executable=lambda name: "/usr/bin/dnf5",
    )

    assert result["ready"] is False
    assert result["bindings"] is False
    assert "No module named libdnf5" in result["error"]


def test_reports_missing_dnf5_executable():
    fake = SimpleNamespace(
        repo=SimpleNamespace(
            DownloadCallbacks=FakeDownloadCallbacks,
            DownloadCallbacksUniquePtr=object,
        ),
        base=SimpleNamespace(Base=object, Goal=object),
    )

    result = inspect_backend(
        import_module=lambda name: fake,
        find_executable=lambda name: None,
    )

    assert result["ready"] is False
    assert "dnf5 executable was not found" in result["error"]


def test_rejects_incomplete_callback_api():
    fake = SimpleNamespace(
        repo=SimpleNamespace(
            DownloadCallbacks=object,
            DownloadCallbacksUniquePtr=object,
        ),
        base=SimpleNamespace(Base=object, Goal=object),
    )

    result = inspect_backend(
        import_module=lambda name: fake,
        find_executable=lambda name: "/usr/bin/dnf5",
    )

    assert result["ready"] is False
    assert result["download_callbacks"] is False
