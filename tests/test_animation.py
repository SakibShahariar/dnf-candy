"""Tests for the terminal animation renderer."""

from dnf_candy.animation import render_frame


def test_frame_has_stable_width():
    assert len(render_frame(0, 20, color=False)) == 20


def test_pacman_moves_forward():
    first = render_frame(0, 16, color=False)
    second = render_frame(1, 16, color=False)
    assert first.index("ᗧ") < second.index("ᗤ")


def test_eaten_dots_disappear():
    frame = render_frame(3, 16, color=False)
    assert frame.count("·") == 10
    assert frame.count(" ") == 3


def test_width_is_clamped():
    assert len(render_frame(0, 1, color=False)) == 12


def test_color_can_be_disabled():
    assert "\033[" not in render_frame(0, 20, color=False)
