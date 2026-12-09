# dnf-candy

A Pac-Man-inspired terminal frontend for DNF5 on Fedora.

**Status:** Early development. The initial repository scaffold provides a safe command-forwarding CLI and a standalone `--demo` animation; animated rendering is not yet attached to DNF5 transactions.

## Goals

- Preserve DNF5's package-management behavior and transaction safety.
- Add an animated, Pac-Man-inspired progress display for interactive terminals.
- Keep DNF5 diagnostics, prompts, and transaction summaries readable.
- Pass through DNF5 arguments without changing their meaning.
- Fall back cleanly when output is redirected or the terminal cannot animate.

## Requirements

- Fedora Linux with DNF5 (`dnf5`)
- Python 3.10 or newer

The initial wrapper has no third-party runtime dependencies.

## Install for development

```bash
git clone https://github.com/SakibShahariar/dnf-candy.git
cd dnf-candy
python -m pip install .
```

Run it just like DNF5:

```bash
sudo dnf-candy install firefox
sudo dnf-candy upgrade
sudo dnf-candy remove firefox
```

The current development version forwards package-management commands directly to `dnf5`. The animation engine can be previewed independently:

```bash
dnf-candy --demo
```

The demo requires an interactive terminal. It does not run a package transaction.

`--no-candy` is reserved for disabling the presentation layer when it is integrated with DNF5; package commands currently pass straight through to DNF5.

## Development

```bash
python -m pip install -e ".[dev]"
pytest
```

## Design principles

1. **Never interfere with package transactions.** DNF5 remains responsible for dependency resolution, downloads, RPM verification, installation, and error handling.
2. **Do not parse human-readable output as the source of truth.** Progress integration must use a stable interface where possible.
3. **Preserve interactivity.** Prompts, confirmations, password handling, signals, exit status, and terminal behavior must remain intact.
4. **Be a good terminal citizen.** No animation in non-interactive output; restore terminal state on interruption or failure.

## License

GPL-3.0-or-later. See the `LICENSE` file and the SPDX license identifier in `pyproject.toml`.
