# dnf-candy

A Pac-Man-inspired terminal frontend for DNF5 on Fedora.

**Status:** Early development. The CLI forwards most commands safely to DNF5, includes a standalone `--demo` animation and a read-only `--check-backend` diagnostic for the libdnf5 Python callback API, and renders real download progress for the supported interactive `download` command. Animated rendering for install/upgrade transactions is not yet integrated.

## Goals

- Preserve DNF5's package-management behavior and transaction safety.
- Add an animated, Pac-Man-inspired progress display for interactive terminals.
- Keep DNF5 diagnostics, prompts, and transaction summaries readable.
- Pass through DNF5 arguments without changing their meaning.
- Fall back cleanly when output is redirected or the terminal cannot animate.

## Requirements

- Fedora Linux with DNF5 (`dnf5`)
- Python 3.10 or newer
- For candy-mode `download` only: the libdnf5 Python bindings (Fedora package `python3-libdnf5`); the demo and plain passthrough do not need them

The wrapper has no third-party Python runtime dependencies. Candy-mode `download` and the backend diagnostic use Fedora's `python3-libdnf5` bindings when available.

## Install for development

```bash
git clone https://github.com/SakibShahariar/dnf-candy.git
cd dnf-candy
python -m pip install .
```

Install the system bindings on Fedora when checking backend support or using candy-mode downloads:

```bash
sudo dnf install python3-libdnf5
```

Run it just like DNF5:

```bash
sudo dnf-candy install firefox
sudo dnf-candy upgrade
sudo dnf-candy remove firefox
```

Check whether the current Python interpreter can access the DNF5 callback API:

```bash
dnf-candy --check-backend
```

This diagnostic is read-only. It does not initialize DNF, load repositories, acquire the package-manager lock, or modify the system. A successful result confirms that the Python interfaces required by candy-mode downloads are present; it does not test repository access or perform a real download. Install, upgrade, and remove commands still use native DNF5.

The animation engine can be previewed independently:

```bash
dnf-candy --demo
```

The demo requires an interactive terminal. It does not run a package transaction.

In an interactive terminal, the supported `download` form uses libdnf5 and renders measured download progress:

```bash
dnf-candy download firefox
dnf-candy download --destdir /tmp/rpms hello
```

The destination directory must already exist and be writable. Candy download currently supports package specifications and `--destdir` only. Other download options (including `--resolve`, `--arch`, `--from-repo`, `--srpm`, and `--url`) are passed to native DNF5 instead. The same fallback applies with `--no-candy`, non-interactive stderr, or unavailable libdnf5 bindings.

`--no-candy` disables the presentation layer and passes package commands straight to DNF5.

## Development

```bash
python -m pip install -e ".[dev]"
pytest
```

## Design principles

1. **Never reimplement RPM transactions.** Install, upgrade, and remove remain delegated to native DNF5. Candy-mode download uses libdnf5 only to resolve package specs and download RPM files; it never installs packages.
2. **Do not parse human-readable output as the source of truth.** Progress integration must use a stable interface where possible.
3. **Preserve interactivity.** Prompts, confirmations, password handling, signals, exit status, and terminal behavior must remain intact.
4. **Be a good terminal citizen.** No animation in non-interactive output; restore terminal state on interruption or failure.

## License

GPL-3.0-or-later. See the `LICENSE` file and the SPDX license identifier in `pyproject.toml`.
