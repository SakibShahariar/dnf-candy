"""Tests for dnf-candy's libdnf5 transaction progress handling."""

import io
from types import SimpleNamespace

from dnf_candy.transaction import (
    TransactionTracker,
    _acquire_system_repo_lock,
    _supports_transaction_backend,
    run_install,
)


def test_verify_and_prepare_lines():
    tracker = TransactionTracker(width=20, label_width=10, color=False)
    assert "Verifying" in tracker.verify_start(3)
    line = tracker.verify_progress(1, 3)
    assert line is not None and "33%" in line
    assert tracker.verify_progress(1, 3) is None  # throttled, same percent
    assert "Preparing" in tracker.transaction_start(3)


def test_element_lifecycle_lines():
    tracker = TransactionTracker(width=20, label_width=10, color=False)
    start = tracker.element_start("Install", "hello-0:1-1.x86_64", 0, 2)
    assert start == "[1/2] Install hello-0:1-1.x86_64\n"
    progress = tracker.element_progress("hello-0:1-1.x86_64", 50, 100)
    assert progress is not None and "50%" in progress and "hello-0:1…" in progress
    done = tracker.element_stop("hello-0:1-1.x86_64")
    assert "100% done: hello-0:1-1.x86_64" in done


def test_errors_are_recorded():
    tracker = TransactionTracker(width=20, color=False)
    assert tracker.failures == 0
    assert "Scriptlet error" in tracker.script_error("hello", "%post", 1)
    assert "Unpack error" in tracker.unpack_error("hello")
    assert "Cpio error" in tracker.cpio_error("hello")
    assert tracker.failures == 3


def test_run_install_never_targets_host_root():
    stream = io.StringIO()
    assert run_install(["hello"], installroot="/", stream=stream) is None
    assert run_install(["hello"], installroot="", stream=stream) is None


def test_run_install_falls_back_when_not_a_terminal():
    stream = io.StringIO()  # never a tty
    assert (
        run_install(["hello"], installroot="/tmp/root", stream=stream) is None
    )



class _Tty(io.StringIO):
    def isatty(self):
        return True


def test_run_install_rejects_paths_resolving_to_host_root(monkeypatch):
    from dnf_candy import transaction

    monkeypatch.setattr(transaction.os.path, "realpath", lambda path: "/")

    def fail_import():
        raise AssertionError("must not load libdnf5 for a host-root alias")

    monkeypatch.setattr(transaction, "import_libdnf5", fail_import)
    assert run_install(["hello"], installroot="/tmp/..", stream=_Tty()) is None



def test_transaction_backend_requires_complete_callback_api():
    incomplete = SimpleNamespace(
        base=SimpleNamespace(Base=object, Goal=object),
        repo=SimpleNamespace(
            DownloadCallbacks=object,
            DownloadCallbacksUniquePtr=object,
        ),
        rpm=SimpleNamespace(
            TransactionCallbacks=object,
            TransactionCallbacksUniquePtr=object,
        ),
    )
    assert _supports_transaction_backend(incomplete) is False


def test_run_install_falls_back_before_setup_for_incomplete_bindings(monkeypatch):
    from dnf_candy import transaction

    incomplete = SimpleNamespace(
        base=SimpleNamespace(),
        repo=SimpleNamespace(),
        rpm=SimpleNamespace(),
    )
    monkeypatch.setattr(transaction, "import_libdnf5", lambda: incomplete)

    def fail_setup(*args, **kwargs):
        raise AssertionError("must fall back before creating a libdnf5 Base")

    incomplete.base.Base = fail_setup
    assert run_install(["hello"], installroot="/tmp/candy-root", stream=_Tty()) is None



def test_system_repo_lock_result_is_respected():
    utils = SimpleNamespace(LockAccess_WRITE=1, LockBlocking_BLOCKING=2)
    calls = []

    class FakeBase:
        def __init__(self, result):
            self.result = result

        def lock_system_repo(self, access, blocking):
            calls.append((access, blocking))
            return self.result

    assert _acquire_system_repo_lock(FakeBase(True), utils) is True
    assert _acquire_system_repo_lock(FakeBase(False), utils) is False
    assert calls == [(1, 2), (1, 2)]
