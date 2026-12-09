"""Tests for dnf-candy's wrapper argument handling."""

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
