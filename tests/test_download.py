"""Tests for dnf-candy's libdnf5 download progress handling."""

import io

from dnf_candy.download import ProgressTracker, _human_size, run_download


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
    assert line is not None and "50%" in line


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


def test_run_download_falls_back_when_not_a_terminal():
    stream = io.StringIO()  # never a tty
    assert run_download(["hello"], stream=stream) is None
