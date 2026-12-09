"""Tests for dnf-candy's wrapper argument handling."""

from dnf_candy import cli
from dnf_candy.cli import _extract_wrapper_options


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
            "ready": True,
            "error": None,
        },
    )

    assert cli.main(["--check-backend"]) == 0
    output = capsys.readouterr().out
    assert "libdnf5 Python bindings: available" in output
    assert "Backend capability: ready for integration testing" in output
    assert "transactions still use the native dnf5 executable" in output


def test_check_backend_rejects_extra_arguments(capsys):
    assert cli.main(["--check-backend", "install"]) == 2
    assert "--check-backend cannot be combined" in capsys.readouterr().err
