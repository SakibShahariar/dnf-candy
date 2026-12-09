"""Exercise the libdnf5 download adapter with a small fake binding surface."""

import io
from types import SimpleNamespace

from dnf_candy import download


class TTY(io.StringIO):
    def isatty(self):
        return True


class FakePackage:
    def __init__(self, nevra):
        self.nevra = nevra

    def get_nevra(self):
        return self.nevra


class FakeNevra:
    def __init__(self, name_only):
        self.name_only = name_only

    def has_just_name(self):
        return self.name_only


class FakeNevraType:
    @staticmethod
    def parse(spec):
        return [FakeNevra(spec == "firefox")]


class FakeQuery:
    instances = []

    def __init__(self, base):
        self.packages = [FakePackage("firefox-0:1-1.x86_64")]
        self.latest_filter_called = False
        self.with_src = None
        self.__class__.instances.append(self)

    def resolve_pkg_spec(self, spec, settings, with_src):
        self.with_src = with_src

    def filter_available(self):
        pass

    def filter_latest_evr(self):
        self.latest_filter_called = True

    def size(self):
        return len(self.packages)

    def __iter__(self):
        return iter(self.packages)


class FakeRepoSack:
    def create_repos_from_system_configuration(self):
        pass

    def load_repos(self, repo_type):
        assert repo_type == 1


class FakeBase:
    last_instance = None

    def __init__(self):
        self.callbacks = None
        self.__class__.last_instance = self

    def set_download_callbacks(self, callbacks):
        self.callbacks = callbacks

    def load_config(self):
        pass

    def setup(self):
        pass

    def get_repo_sack(self):
        return FakeRepoSack()


class FakeDownloader:
    last_instance = None

    def __init__(self, base):
        self.base = base
        self.packages = []
        self.__class__.last_instance = self

    def force_keep_packages(self, enabled):
        assert enabled is True

    def add(self, package, destdir):
        self.packages.append((package, destdir))

    def download(self):
        callbacks = self.base.callbacks
        download_id = callbacks.add_new_download(None, "firefox", 100)
        callbacks.progress(download_id, 100, 50)
        callbacks.end(download_id, 0, None)


class FakeDownloadCallbacks:
    def __init__(self):
        pass


def fake_libdnf5():
    repo = SimpleNamespace(
        DownloadCallbacks=FakeDownloadCallbacks,
        DownloadCallbacksUniquePtr=lambda callbacks: callbacks,
        PackageDownloader=FakeDownloader,
        Repo=SimpleNamespace(Type_AVAILABLE=1),
    )
    base = SimpleNamespace(Base=FakeBase, ResolveSpecSettings=object)
    rpm = SimpleNamespace(PackageQuery=FakeQuery, Nevra=FakeNevraType)
    return SimpleNamespace(repo=repo, base=base, rpm=rpm)


def setup_fake_backend(monkeypatch):
    FakeQuery.instances.clear()
    FakeBase.last_instance = None
    FakeDownloader.last_instance = None
    monkeypatch.setattr(download, "import_libdnf5", fake_libdnf5)
    monkeypatch.setattr(download, "terminal_columns", lambda: 80)
    monkeypatch.setattr(download, "supports_color", lambda: False)


def test_run_download_uses_real_callback_flow_and_binary_packages_only(
    monkeypatch, tmp_path
):
    setup_fake_backend(monkeypatch)
    output = TTY()

    result = download.run_download(
        ["firefox"], destdir=str(tmp_path), stream=output
    )

    assert result == 0
    assert FakeQuery.instances[0].with_src is False
    assert FakeQuery.instances[0].latest_filter_called is True
    assert len(FakeDownloader.last_instance.packages) == 1
    assert FakeDownloader.last_instance.packages[0][1] == str(tmp_path)
    assert "Downloading firefox" in output.getvalue()
    assert "50%" in output.getvalue()
    assert "100% done: firefox" in output.getvalue()


def test_run_download_does_not_latest_filter_explicit_nevra(monkeypatch, tmp_path):
    setup_fake_backend(monkeypatch)
    output = TTY()

    result = download.run_download(
        ["firefox-0:1-1.x86_64"], destdir=str(tmp_path), stream=output
    )

    assert result == 0
    assert FakeQuery.instances[0].latest_filter_called is False
