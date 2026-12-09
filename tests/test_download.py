"""Tests for dnf-candy's libdnf5 download progress handling."""

import io

from dnf_candy.download import (
    ProgressTracker,
    _human_size,
    _needs_latest_filter,
    run_download,
)


def test_human_size_bytes_and_kibibytes():
    assert _human_size(512) == "512 B"
    assert _human_size(96899) == "94.6 KiB"
    assert _human_size(5 * 1024 * 1024) == "5.0 MiB"


def test_tracker_announces_download():
    tracker = ProgressTracker(width=20, color=False)
    index, line = tracker.start("hello-0:1-1.x86_64", 96899)
    assert index == 0
    assert line == "Downloading hello-0:1-1.x86_64 (94.6 KiB)"


def test_tracker_throttles_updates_to_percent_changes():
    tracker = ProgressTracker(width=20, color=False)
    index, _ = tracker.start("hello", 1000)
    assert tracker.update(index, 1000, 100) is not None
    assert tracker.update(index, 1000, 105) is None  # still 10%
    line = tracker.update(index, 1000, 500)
    assert line is not None and "50%" in line and "hello" in line


def test_tracker_ignores_unknown_downloads():
    tracker = ProgressTracker(width=20, color=False)
    assert tracker.update(3, 1000, 500) is None
    assert "already exists" in tracker.finish(3, 1, None)


def test_tracker_finish_success_and_failure():
    tracker = ProgressTracker(width=20, color=False)
    index, _ = tracker.start("hello", 1000)
    done = tracker.finish(index, 0, None)
    assert "100%" in done and "hello" in done
    assert tracker.failures == 0

    failed = tracker.finish(index, 2, "boom")
    assert "failed" in failed and "boom" in failed
    assert tracker.failures == 1


class _FakeNevra:
    def __init__(self, name_only):
        self.name_only = name_only

    def has_just_name(self):
        return self.name_only


class _FakeNevraType:
    @staticmethod
    def parse(spec):
        if spec == "bad-spec":
            raise ValueError("not a NEVRA")
        if spec == "firefox":
            return [_FakeNevra(True)]
        return [_FakeNevra(False)]


class _FakeRpmModule:
    Nevra = _FakeNevraType


def test_latest_filter_is_used_for_name_only_specs():
    assert _needs_latest_filter("firefox", _FakeRpmModule)


def test_latest_filter_does_not_remove_explicit_nevra():
    assert not _needs_latest_filter(
        "firefox-0:100.0-1.fc45.x86_64", _FakeRpmModule
    )


def test_latest_filter_falls_back_for_non_nevra_specs():
    assert _needs_latest_filter("bad-spec", _FakeRpmModule)


def test_run_download_falls_back_when_not_a_terminal():
    stream = io.StringIO()  # never a tty
    assert run_download(["hello"], stream=stream) is None


def test_run_download_rejects_missing_destination_before_loading_bindings(
    tmp_path, monkeypatch
):
    class TTY(io.StringIO):
        def isatty(self):
            return True

    def fail_import():
        raise AssertionError("bindings must not be loaded for an invalid destination")

    monkeypatch.setattr("dnf_candy.download.import_libdnf5", fail_import)
    output = TTY()
    missing = tmp_path / "missing"
    assert run_download(["hello"], destdir=str(missing), stream=output) == 1
    assert "does not exist" in output.getvalue()


def test_run_download_falls_back_when_native_library_cannot_load(
    monkeypatch, tmp_path
):
    class TTY(io.StringIO):
        def isatty(self):
            return True

    def broken_import():
        raise OSError("libdnf5 shared library unavailable")

    monkeypatch.setattr("dnf_candy.download.import_libdnf5", broken_import)
    assert run_download(["hello"], destdir=str(tmp_path), stream=TTY()) is None
