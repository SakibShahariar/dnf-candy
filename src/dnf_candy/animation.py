"""Pac-Man-inspired terminal animation primitives."""

from __future__ import annotations

import os
import shutil
import sys
import threading
import time
from typing import TextIO

_ESCAPE = "\033["
_RESET = f"{_ESCAPE}0m"
_YELLOW = f"{_ESCAPE}1;33m"
_DIM = f"{_ESCAPE}2m"


def _render_lane(position: int, pacman: str, width: int, *, color: bool) -> str:
    """Render the lane with ``pacman`` at ``position`` and eaten dots behind it."""
    width = max(12, width)
    lane_width = width - 2
    position = min(max(0, position), lane_width - 1)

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


def render_frame(frame: int, width: int = 40, *, color: bool = True) -> str:
    """Render one animation frame without writing to the terminal."""
    lane_width = max(12, width) - 2
    position = frame % lane_width
    pacman = "ᗧ" if frame % 2 == 0 else "ᗤ"
    return _render_lane(position, pacman, width, color=color)


def render_progress(fraction: float, width: int = 40, *, color: bool = True) -> str:
    """Render real progress: pacman advances as ``fraction`` (0..1) grows.

    Dots behind pacman are eaten in proportion to the fraction, so the
    display reflects measured progress rather than inventing percentages.
    """
    lane_width = max(12, width) - 2
    clamped = min(1.0, max(0.0, fraction))
    position = int(round(clamped * (lane_width - 1)))
    pacman = "ᗧ" if position % 2 == 0 else "ᗤ"
    return _render_lane(position, pacman, width, color=color)


def terminal_columns() -> int:
    """Return the terminal width in columns, falling back to 80."""
    return shutil.get_terminal_size(fallback=(80, 24)).columns


def supports_color() -> bool:
    """Return whether ANSI color should be used in this environment."""
    return "NO_COLOR" not in os.environ and os.environ.get("TERM") != "dumb"



class StageIndicator:
    """Animate a Pac-Man lane while libdnf5 performs an indeterminate stage.

    The worker only runs during synchronous setup/solver calls where libdnf5
    does not expose a progress callback. It is stopped before callback-driven
    progress begins, so terminal writes never compete with transaction bars.
    """

    def __init__(self, output: TextIO, label: str, *, color: bool = True) -> None:
        self.output = output
        self.label = label
        self.color = color
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._width = max(12, min(24, terminal_columns() - len(label) - 5))

    def _animate(self) -> None:
        frame = 0
        while not self._stop.is_set():
            lane = render_frame(frame, self._width, color=self.color)
            try:
                self.output.write(f"\\r{self.label} {lane}\\033[K")
                self.output.flush()
            except Exception:
                return
            frame += 1
            self._stop.wait(0.12)

    def __enter__(self):
        self._thread = threading.Thread(target=self._animate, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, exc_type, exc, traceback) -> bool:
        self._stop.set()
        if self._thread is not None:
            self._thread.join()
        marker = "✓" if exc_type is None else "✗"
        try:
            self.output.write(f"\\r{marker} {self.label}\\033[K\\n")
            self.output.flush()
        except Exception:
            pass
        return False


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

    width = max(12, min(terminal_columns() - 1, 48))
    color = supports_color()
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
