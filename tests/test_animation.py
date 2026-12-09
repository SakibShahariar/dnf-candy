"""Tests for the terminal animation renderer."""

from dnf_candy.animation import render_frame, render_progress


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


def test_progress_starts_with_all_dots_ahead():
    frame = render_progress(0.0, 22, color=False)
    assert len(frame) == 22
    assert frame[1] == "ᗧ"
    assert frame.count("·") == 19


def test_progress_advances_and_eats_dots():
    halfway = render_progress(0.5, 22, color=False)
    assert halfway.count("·") == 9
    assert halfway.count(" ") == 10
    assert halfway.index("ᗧ") > halfway.count("·")  # pacman is past the eaten half


def test_progress_complete_has_no_dots_left():
    frame = render_progress(1.0, 22, color=False)
    assert frame.count("·") == 0
    assert frame[-2] in ("ᗧ", "ᗤ")


def test_progress_fraction_is_clamped():
    assert render_progress(-1.0, 22, color=False) == render_progress(0.0, 22, color=False)
    assert render_progress(2.0, 22, color=False) == render_progress(1.0, 22, color=False)


def test_progress_color_can_be_disabled():
    assert "\033[" not in render_progress(0.25, 20, color=False)



def test_stage_indicator_reports_success_and_cleans_line():
    import io

    from dnf_candy.animation import StageIndicator

    output = io.StringIO()
    with StageIndicator(output, "Resolving dependencies", color=False):
        pass

    rendered = output.getvalue()
    assert "Resolving dependencies" in rendered
    assert "✓" in rendered
    assert "\\033[K" in rendered
    assert rendered.endswith("\\n")
