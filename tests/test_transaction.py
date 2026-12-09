"""Tests for dnf-candy's libdnf5 transaction progress handling."""

import io
from types import SimpleNamespace

import pytest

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


@pytest.mark.parametrize(
    "failure",
    ["none", "solver", "lock", "gpg", "scriptlet", "rpm-run", "releasever", "explicit-releasever"],
)
def test_run_install_handles_mocked_transaction_outcomes(monkeypatch, failure):
    import sys
    from types import ModuleType

    from dnf_candy import transaction as transaction_module

    class FakeDownloadCallbacks:
        def add_new_download(self, user_data, description, total_to_download): pass
        def progress(self, user_cb_data, total_to_download, downloaded): pass
        def end(self, user_cb_data, status, msg): pass

    class FakeTransactionCallbacks:
        def verify_start(self, total): pass
        def verify_progress(self, amount, total): pass
        def transaction_start(self, total): pass
        def transaction_progress(self, amount, total): pass
        def elem_progress(self, item, amount, total): pass
        def install_progress(self, item, amount, total): pass
        def install_stop(self, item, amount, total): pass
        def uninstall_progress(self, item, amount, total): pass
        def uninstall_stop(self, item, amount, total): pass
        def script_error(self, item, nevra, script_type, return_code): pass
        def unpack_error(self, item): pass
        def cpio_error(self, item): pass

    class FakePackage:
        def get_nevra(self): return "hello-0:1-1.x86_64"
        def get_download_size(self): return 1024

    package = FakePackage()

    class FakeItem:
        def get_package(self): return package
        def get_action(self): return 1

    item = FakeItem()

    class FakeTransaction:
        TransactionRunResult_SUCCESS = 0

        def __init__(self):
            self.callbacks = None

        def get_problems(self): return 1 if failure == "solver" else 0
        def get_resolve_logs_as_strings(self): return ["dependency resolution failed"]
        def get_transaction_packages(self): return [item]
        def download(self): pass
        def check_gpg_signatures(self): return failure != "gpg"
        def get_gpg_signature_problems(self): return ["invalid test signature"]
        def set_callbacks(self, callbacks): self.callbacks = callbacks
        def set_description(self, description): self.description = description
        def run(self):
            self.callbacks.verify_start(1)
            self.callbacks.verify_progress(1, 1)
            self.callbacks.transaction_start(1)
            self.callbacks.transaction_progress(1, 1)
            self.callbacks.elem_progress(item, 0, 1)
            self.callbacks.install_progress(item, 1, 1)
            self.callbacks.install_stop(item, 1, 1)
            if failure == "scriptlet":
                self.callbacks.script_error(item, "hello-0:1-1.x86_64", 0, 1)
            return 1 if failure == "rpm-run" else 0
        def transaction_result_to_string(self, result): return "RPM transaction failed"
        def get_rpm_messages(self): return ["RPM reported an error"]
        def get_last_script_output(self): return "mock scriptlet output"

    resolved_transaction = FakeTransaction()

    class FakeGoal:
        def __init__(self, base): self.specs = []
        def add_rpm_install(self, spec): self.specs.append(spec)
        def resolve(self): return resolved_transaction

    class FakeRepoSack:
        def create_repos_from_dir(self, directory): pass
        def size(self): return 1
        def load_repos(self): pass

    option = SimpleNamespace(set=lambda priority, value: None)
    config = SimpleNamespace(get_installroot_option=lambda: option)
    variable_values = {} if failure == "releasever" else {"releasever": "45"}
    variables = SimpleNamespace(
        set=lambda name, value: variable_values.__setitem__(name, value),
        get_value=lambda name: variable_values.get(name, ""),
    )
    repo_sack = FakeRepoSack()

    class FakeBase:
        def get_config(self): return config
        def load_config(self): pass
        def get_vars(self): return variables
        def setup(self): pass
        def lock_system_repo(self, access, blocking): return failure != "lock"
        def get_repo_sack(self): return repo_sack
        def set_download_callbacks(self, callbacks): self.download_callbacks = callbacks

    base_module = SimpleNamespace(
        Base=FakeBase,
        Goal=FakeGoal,
        GoalProblem_NO_PROBLEM=0,
        Transaction=FakeTransaction,
        transaction=SimpleNamespace(transaction_item_action_to_string=lambda action: "Install"),
    )
    repo_module = SimpleNamespace(
        DownloadCallbacks=FakeDownloadCallbacks,
        DownloadCallbacksUniquePtr=lambda callbacks: callbacks,
    )
    rpm_module = SimpleNamespace(
        TransactionCallbacks=FakeTransactionCallbacks,
        TransactionCallbacksUniquePtr=lambda callbacks: callbacks,
        to_full_nevra_string=lambda nevra: str(nevra),
    )
    libdnf5 = SimpleNamespace(base=base_module, repo=repo_module, rpm=rpm_module)

    package_module = ModuleType("libdnf5")
    package_module.__path__ = []
    package_module.base = base_module
    package_module.repo = repo_module
    package_module.rpm = rpm_module
    libdnf5 = package_module
    conf_module = ModuleType("libdnf5.conf")
    conf_module.Option = SimpleNamespace(Priority_COMMANDLINE=10)
    utils_module = ModuleType("libdnf5.utils")
    utils_module.LockAccess_WRITE = 1
    utils_module.LockBlocking_BLOCKING = 2
    package_module.conf = conf_module
    package_module.utils = utils_module
    monkeypatch.setitem(sys.modules, "libdnf5", package_module)
    monkeypatch.setitem(sys.modules, "libdnf5.conf", conf_module)
    monkeypatch.setitem(sys.modules, "libdnf5.utils", utils_module)
    monkeypatch.setattr(transaction_module, "import_libdnf5", lambda: libdnf5)
    monkeypatch.setattr(transaction_module, "_TARGET_REPO_DIRS", ("etc/fake/repos",))
    monkeypatch.setattr(transaction_module, "_HOST_REPO_DIRS", ())
    monkeypatch.setattr(transaction_module.os.path, "isdir", lambda path: True)
    monkeypatch.setattr(transaction_module, "terminal_columns", lambda: 80)
    monkeypatch.setattr(transaction_module, "supports_color", lambda: False)

    output = _Tty()
    result = run_install(
        ["hello"],
        installroot="/tmp/dnf-candy-test-root",
        assume_yes=True,
        releasever="rawhide" if failure == "explicit-releasever" else None,
        stream=output,
    )

    assert result == (0 if failure in {"none", "explicit-releasever"} else 1), output.getvalue()
    if failure in {"none", "scriptlet", "rpm-run", "explicit-releasever"}:
        assert resolved_transaction.description == "dnf-candy install hello"
    if failure not in {"lock", "solver", "releasever"}:
        assert "Install hello-0:1-1.x86_64" in output.getvalue()
    if failure == "releasever":
        assert "no detectable release version" in output.getvalue()
    elif failure == "explicit-releasever":
        assert variable_values["releasever"] == "rawhide"
    elif failure == "lock":
        assert "could not acquire the installroot RPM database lock" in output.getvalue()
    elif failure == "solver":
        assert "dependency resolution failed" in output.getvalue()
    elif failure == "gpg":
        assert "GPG problem: invalid test signature" in output.getvalue()
    elif failure == "scriptlet":
        assert "Scriptlet error" in output.getvalue()
        assert "transaction finished with 1 RPM callback error" in output.getvalue()
    elif failure == "rpm-run":
        assert "transaction failed: RPM transaction failed" in output.getvalue()
        assert "Last RPM scriptlet output:" in output.getvalue()
        assert "mock scriptlet output" in output.getvalue()
    if failure in {"none", "explicit-releasever"}:
        assert "Complete!" in output.getvalue()
    else:
        assert "Complete!" not in output.getvalue()


def test_installroot_repositories_take_precedence_over_host(monkeypatch):
    from dnf_candy import transaction

    loaded = []

    class RepoSack:
        def create_repos_from_dir(self, directory):
            loaded.append(directory)

        def size(self):
            return len(loaded)

    monkeypatch.setattr(transaction.os.path, "isdir", lambda path: True)

    count = transaction._load_repository_definitions(
        RepoSack(), "/tmp/target-root"
    )

    assert count == len(transaction._TARGET_REPO_DIRS)
    assert loaded == [
        f"/tmp/target-root/{relative}"
        for relative in transaction._TARGET_REPO_DIRS
    ]
    assert not any(path in transaction._HOST_REPO_DIRS for path in loaded)


def test_host_repositories_are_fallback_for_empty_installroot(monkeypatch):
    from dnf_candy import transaction

    loaded = []

    class RepoSack:
        def create_repos_from_dir(self, directory):
            loaded.append(directory)

        def size(self):
            return len(loaded)

    monkeypatch.setattr(
        transaction.os.path,
        "isdir",
        lambda path: path in transaction._HOST_REPO_DIRS,
    )

    count = transaction._load_repository_definitions(
        RepoSack(), "/tmp/empty-root"
    )

    assert count == len(transaction._HOST_REPO_DIRS)
    assert loaded == list(transaction._HOST_REPO_DIRS)


def test_no_repository_definitions_returns_zero(monkeypatch):
    from dnf_candy import transaction

    class RepoSack:
        def create_repos_from_dir(self, directory):
            raise AssertionError("no repository directories should be loaded")

        def size(self):
            return 0

    monkeypatch.setattr(transaction.os.path, "isdir", lambda path: False)
    assert transaction._load_repository_definitions(
        RepoSack(), "/tmp/empty-root"
    ) == 0


def test_run_install_rejects_bind_mounted_host_root(monkeypatch):
    from dnf_candy import transaction

    monkeypatch.setattr(transaction.os.path, "realpath", lambda path: path)
    monkeypatch.setattr(transaction.os.path, "samefile", lambda path, root: True)

    def fail_import():
        raise AssertionError("must not load libdnf5 for a host-root bind mount")

    monkeypatch.setattr(transaction, "import_libdnf5", fail_import)
    assert run_install(
        ["hello"], installroot="/mnt/host-root", stream=_Tty()
    ) is None
