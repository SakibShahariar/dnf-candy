"""Pac-Man-inspired terminal animation primitives."""

from __future__ import annotations

import shutil
import sys
import time
from typing import TextIO

_ESCAPE = "\033["
_RESET = f"{_ESCAPE}0m"
_YELLOW = f"{_ESCAPE}1;33m"
_DIM = f"{_ESCAPE}2m"


def render_frame(frame: int, width: int = 40, *, color: bool = True) -> str:
    """Render one animation frame without writing to the terminal."""
    width = max(12, width)
    lane_width = width - 2
    position = frame % lane_width
    pacman = "ᗧ" if frame % 2 == 0 else "ᗤ"

    lane = ["·"] * lane_width
    for index in range(position):
        lane[index] = " "
    lane[position] = pacman

    if not color:
        return "[" + "".join(lane) + "]"

    rendered = []
    for index, char in enumerate(lane):
        if index == position:
            rendered.append(f"{_YELLOW}{char}{_RESET}")
        elif char == "·":
            rendered.append(f"{_DIM}{char}{_RESET}")
        else:
            rendered.append(char)
    return "[" + "".join(rendered) + "]"


def run_demo(
    *,
    stream: TextIO | None = None,
    duration: float = 4.0,
    interval: float = 0.12,
) -> int:
    """Play the animation in an interactive terminal."""
    output = stream if stream is not None else sys.stderr
    if not getattr(output, "isatty", lambda: False)():
        print("dnf-candy: the animation demo needs an interactive terminal.", file=output)
        return 2

    columns = shutil.get_terminal_size(fallback=(80, 24)).columns
    width = max(12, min(columns - 1, 48))
    color = "NO_COLOR" not in __import__("os").environ and (
        __import__("os").environ.get("TERM") != "dumb"
    )
    frame = 0
    deadline = time.monotonic() + max(0.0, duration)

    try:
        while time.monotonic() < deadline:
            output.write("\r" + render_frame(frame, width, color=color))
            output.flush()
            frame += 1
            time.sleep(max(0.02, interval))
    except KeyboardInterrupt:
        return 130
    finally:
        output.write("\r" + " " * (width + 2) + "\r")
        output.flush()

    return 0
