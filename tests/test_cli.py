"""Tests for dnf-candy's wrapper argument handling."""

import io
import sys

from dnf_candy import cli
from dnf_candy.cli import _extract_wrapper_options, _parse_candy_download, main


def test_no_wrapper_options():
    assert _extract_wrapper_options(["install", "firefox"]) == (
        ["install", "firefox"],
        False,
        False,
    )


def test_no_candy_before_command():
    assert _extract_wrapper_options(["--no-candy", "upgrade"]) == (
        ["upgrade"],
        True,
        False,
    )


def test_demo_option():
    assert _extract_wrapper_options(["--demo"]) == ([], False, True)


def test_dnf_option_is_not_consumed():
    assert _extract_wrapper_options(["install", "--no-candy", "package"]) == (
        ["install", "--no-candy", "package"],
        False,
        False,
    )


def test_repeated_wrapper_options():
    assert _extract_wrapper_options(
        ["--no-candy", "--no-candy", "upgrade"]
    ) == (["upgrade"], True, False)


def test_demo_may_follow_no_candy():
    assert _extract_wrapper_options(["--no-candy", "--demo"]) == (
        [],
        True,
        True,
    )


def test_check_backend_prints_report(monkeypatch, capsys):
    monkeypatch.setattr(
        cli,
        "inspect_backend",
        lambda: {
            "dnf5": "/usr/bin/dnf5",
            "bindings": True,
            "download_callbacks": True,
            "callback_owner": True,
            "package_downloader": True,
            "package_query": True,
            "resolve_spec_settings": True,
            "nevra_parser": True,
            "ready": True,
            "error": None,
        },
    )

    assert cli.main(["--check-backend"]) == 0
    output = capsys.readouterr().out
    assert "libdnf5 Python bindings: available" in output
    assert "Backend capability: ready for candy-mode downloads" in output
    assert "install/upgrade/remove transactions still use the native dnf5 executable" in output


def test_check_backend_rejects_extra_arguments(capsys):
    assert cli.main(["--check-backend", "install"]) == 2
    assert "--check-backend cannot be combined" in capsys.readouterr().err


def test_parse_candy_download_simple_specs():
    assert _parse_candy_download(["hello", "curl"]) == (["hello", "curl"], ".")


def test_parse_candy_download_destdir_forms():
    assert _parse_candy_download(["--destdir", "/tmp/dl", "hello"]) == (
        ["hello"],
        "/tmp/dl",
    )
    assert _parse_candy_download(["hello", "--destdir=/tmp/dl"]) == (
        ["hello"],
        "/tmp/dl",
    )


def test_parse_candy_download_unsupported_options_pass_through():
    assert _parse_candy_download(["--resolve", "hello"]) is None
    assert _parse_candy_download(["hello", "--url"]) is None
    assert _parse_candy_download([]) is None
    assert _parse_candy_download(["--destdir"]) is None
    assert _parse_candy_download(["--destdir", ""]) is None
    assert _parse_candy_download(["--destdir="]) is None


def _fake_exec(monkeypatch, calls):
    def fake_execv(executable, argv):
        calls.append((executable, argv))

    monkeypatch.setattr(cli.shutil, "which", lambda name: "/usr/bin/dnf5")
    monkeypatch.setattr(cli.os, "execv", fake_execv)


def test_main_help_prints_wrapper_help(capsys, monkeypatch):
    def fail_exec(*args):
        raise AssertionError("must not exec dnf5 for --help")

    monkeypatch.setattr(cli.os, "execv", fail_exec)
    assert main(["--help"]) == 0
    out = capsys.readouterr().out
    assert "--demo" in out and "--no-candy" in out and "download" in out


def test_main_no_candy_help_passes_through_to_dnf5(monkeypatch):
    calls = []
    _fake_exec(monkeypatch, calls)
    assert main(["--no-candy", "--help"]) == 0
    assert calls == [("/usr/bin/dnf5", ["/usr/bin/dnf5", "--help"])]


def test_main_missing_dnf5_returns_127(capsys, monkeypatch):
    monkeypatch.setattr(cli.shutil, "which", lambda name: None)
    assert main(["list"]) == 127
    assert "dnf5" in capsys.readouterr().err


def test_main_version():
    assert main(["--version"]) == 0


class _FakeTty(io.StringIO):
    def isatty(self):
        return True


def test_main_download_routes_to_candy_when_terminal(monkeypatch):
    seen = {}

    def fake_run_download(specs, *, destdir="."):
        seen["specs"] = specs
        seen["destdir"] = destdir
        return 3

    def fail_exec(*args):
        raise AssertionError("must not exec dnf5 in candy download mode")

    monkeypatch.setattr(cli, "run_download", fake_run_download)
    monkeypatch.setattr(cli.os, "execv", fail_exec)
    monkeypatch.setattr(sys, "stderr", _FakeTty())
    assert main(["download", "--destdir", "/tmp/dl", "hello"]) == 3
    assert seen == {"specs": ["hello"], "destdir": "/tmp/dl"}


def test_main_download_falls_back_when_candy_unavailable(monkeypatch):
    calls = []
    _fake_exec(monkeypatch, calls)
    monkeypatch.setattr(cli, "run_download", lambda specs, destdir=".": None)
    monkeypatch.setattr(sys, "stderr", _FakeTty())
    assert main(["download", "hello"]) == 0
    assert calls == [("/usr/bin/dnf5", ["/usr/bin/dnf5", "download", "hello"])]
