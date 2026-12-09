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


class FakeNevra:
    @staticmethod
    def parse(spec):
        return []



class FakeGoal:
    def add_rpm_install(self, spec): pass
    def resolve(self): pass


class FakeTransaction:
    TransactionRunResult_SUCCESS = 0
    def get_problems(self): pass
    def get_resolve_logs_as_strings(self): pass
    def get_transaction_packages(self): pass
    def download(self): pass
    def check_gpg_signatures(self): pass
    def get_gpg_signature_problems(self): pass
    def set_callbacks(self, callbacks): pass
    def set_description(self, description): pass
    def run(self): pass
    def transaction_result_to_string(self, result): pass
    def get_rpm_messages(self): pass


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


class FakeBase:
    def get_config(self): pass
    def load_config(self): pass
    def get_vars(self): pass
    def setup(self): pass
    def lock_system_repo(self, access, blocking): pass
    def get_repo_sack(self): pass
    def set_download_callbacks(self, callbacks): pass


def _complete_backend():
    return SimpleNamespace(
        repo=SimpleNamespace(
            DownloadCallbacks=FakeDownloadCallbacks,
            DownloadCallbacksUniquePtr=lambda callbacks: callbacks,
            PackageDownloader=object,
        ),
        base=SimpleNamespace(Base=FakeBase, ResolveSpecSettings=object),
        rpm=SimpleNamespace(
            PackageQuery=object,
            Nevra=FakeNevra,
            TransactionCallbacksUniquePtr=lambda callbacks: callbacks,
        ),
    )


def test_reports_complete_download_backend():
    result = inspect_backend(
        import_module=lambda name: _complete_backend(),
        find_executable=lambda name: "/usr/bin/dnf5",
    )

    assert result["ready"] is True
    assert result["bindings"] is True
    assert result["download_callbacks"] is True
    assert result["callback_owner"] is True
    assert result["package_downloader"] is True
    assert result["package_query"] is True
    assert result["resolve_spec_settings"] is True
    assert result["nevra_parser"] is True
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
    result = inspect_backend(
        import_module=lambda name: _complete_backend(),
        find_executable=lambda name: None,
    )

    assert result["ready"] is False
    assert "dnf5 executable was not found" in result["error"]


def test_rejects_incomplete_callback_api():
    fake = _complete_backend()
    fake.repo.DownloadCallbacks = object

    result = inspect_backend(
        import_module=lambda name: fake,
        find_executable=lambda name: "/usr/bin/dnf5",
    )

    assert result["ready"] is False
    assert result["download_callbacks"] is False


def test_rejects_missing_package_downloader():
    fake = _complete_backend()
    fake.repo.PackageDownloader = None

    result = inspect_backend(
        import_module=lambda name: fake,
        find_executable=lambda name: "/usr/bin/dnf5",
    )

    assert result["ready"] is False
    assert result["package_downloader"] is False



def test_reports_transaction_capability_separately():
    fake = _complete_backend()
    result = inspect_backend(
        import_module=lambda name: fake,
        find_executable=lambda name: "/usr/bin/dnf5",
    )
    # Download-ready does not imply transaction-ready.
    assert result["ready"] is True
    assert result["goal"] is False
    assert result["transaction_callbacks"] is False
    assert result["transaction_callback_owner"] is True
    assert result["transaction_ready"] is False

    fake.base.Goal = FakeGoal
    fake.base.Transaction = FakeTransaction
    fake.base.GoalProblem_NO_PROBLEM = 0
    fake.base.transaction = SimpleNamespace(transaction_item_action_to_string=lambda action: str(action))
    fake.rpm.TransactionCallbacks = FakeTransactionCallbacks
    result = inspect_backend(
        import_module=lambda name: fake,
        find_executable=lambda name: "/usr/bin/dnf5",
    )
    assert result["goal"] is True
    assert result["transaction_callbacks"] is True
    assert result["transaction_api"] is True
    assert result["base_api"] is True
    assert result["download_callbacks_api"] is True
    assert result["download_callback_owner"] is True
    assert result["transaction_callback_owner"] is True
    assert result["transaction_ready"] is True

    fake.rpm.TransactionCallbacksUniquePtr = None
    result = inspect_backend(
        import_module=lambda name: fake,
        find_executable=lambda name: "/usr/bin/dnf5",
    )
    assert result["transaction_callbacks"] is True
    assert result["transaction_callback_owner"] is False
    assert result["transaction_ready"] is False



def test_transaction_readiness_also_requires_download_backend():
    fake = _complete_backend()
    fake.base.Goal = FakeGoal
    fake.base.Transaction = FakeTransaction
    fake.base.GoalProblem_NO_PROBLEM = 0
    fake.base.transaction = SimpleNamespace(transaction_item_action_to_string=lambda action: str(action))
    fake.rpm.TransactionCallbacks = FakeTransactionCallbacks
    result = inspect_backend(
        import_module=lambda name: fake,
        find_executable=lambda name: "/usr/bin/dnf5",
    )
    assert result["transaction_ready"] is True

    fake.repo.PackageDownloader = None
    result = inspect_backend(
        import_module=lambda name: fake,
        find_executable=lambda name: "/usr/bin/dnf5",
    )
    assert result["ready"] is False
    assert result["transaction_ready"] is False


def test_transaction_readiness_rejects_incomplete_base_api():
    fake = _complete_backend()
    fake.base.Goal = FakeGoal
    fake.base.Transaction = FakeTransaction
    fake.base.GoalProblem_NO_PROBLEM = 0
    fake.base.transaction = SimpleNamespace(
        transaction_item_action_to_string=lambda action: str(action)
    )
    fake.rpm.TransactionCallbacks = FakeTransactionCallbacks

    class IncompleteBase:
        def get_config(self): pass
        def load_config(self): pass
        # get_vars is intentionally missing.
        def setup(self): pass
        def lock_system_repo(self, access, blocking): pass
        def get_repo_sack(self): pass
        def set_download_callbacks(self, callbacks): pass

    fake.base.Base = IncompleteBase
    result = inspect_backend(
        import_module=lambda name: fake,
        find_executable=lambda name: "/usr/bin/dnf5",
    )

    assert result["ready"] is True
    assert result["base_api"] is False
    assert result["transaction_ready"] is False
