# dnf-candy

A Pac-Man-inspired terminal frontend for DNF5 on Fedora.

**Status:** Early development. The CLI forwards most commands safely to DNF5, includes a standalone `--demo` animation and a read-only `--check-backend` diagnostic for the libdnf5 Python callback API, renders real download progress for the supported interactive `download` command, and can run an experimental candy-mode `install` transaction into an explicit `--installroot`. Host-root install/upgrade/remove still use native DNF5.

## Goals

- Preserve DNF5's package-management behavior and transaction safety.
- Add an animated, Pac-Man-inspired progress display for interactive terminals.
- Keep DNF5 diagnostics, prompts, and transaction summaries readable.
- Pass through DNF5 arguments without changing their meaning.
- Fall back cleanly when output is redirected or the terminal cannot animate.

## Requirements

- Fedora Linux with DNF5 (`dnf5`)
- Python 3.10 or newer
- For candy-mode `download` and installroot `install` only: the libdnf5 Python bindings (Fedora package `python3-libdnf5`); the demo and plain passthrough do not need them

The wrapper has no third-party Python runtime dependencies. Candy-mode commands and the backend diagnostic use Fedora's `python3-libdnf5` bindings when available.

## Install for development

```bash
git clone https://github.com/SakibShahariar/dnf-candy.git
cd dnf-candy
python -m pip install .
```

Install the system bindings on Fedora when checking backend support or using candy-mode commands:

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

This diagnostic is read-only. It does not initialize DNF, load repositories, acquire the package-manager lock, or modify the system. A successful result confirms that the Python interfaces required by candy-mode downloads are present; transaction capability is reported separately and only enables the experimental installroot install below. It does not test repository access or perform a real download. Host-root install, upgrade, and remove commands still use native DNF5.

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

### Experimental candy install (`--installroot` only)

With an explicit non-default installroot, the simple `install` form runs a real libdnf5 transaction into that root, showing animated Pac-Man stage indicators for configuration, repository loading, and dependency resolution, then live package-download progress, signature verification, transaction preparation, and per-package installation. DNF5 derives `$releasever` from the target root's RPM database; when creating an empty root, provide the target release explicitly with `--releasever`:

```bash
sudo dnf-candy --installroot=/tmp/candy-root --releasever=45 install hello
```

Without `-y`/`--assumeyes` it prints the transaction summary and prompts for confirmation. This path requires privileges (RPM chroots into the target root) and currently supports package specs, `-y`/`--assumeyes`, and `--releasever`. If the target RPM database does not provide a release version, candy mode stops with an actionable error instead of silently borrowing the host's release version; use `--releasever=VERSION` for a new installroot. Repository definitions inside the installroot are preferred; host repository definitions are used only when the target has none, allowing an empty root to bootstrap from the host's configured repositories. Installs without `--installroot`, into `/`, upgrades/removes, unsupported options, `--no-candy`, and non-interactive output all use native DNF5; a stripped `--installroot` is reinserted into passthrough arguments so DNF5 always targets the root you named.

`--no-candy` disables the presentation layer and passes package commands straight to DNF5.

## Development

```bash
python -m pip install -e ".[dev]"
pytest
```

## Design principles

1. **Never reimplement the solver or RPM engine.** libdnf5 remains responsible for dependency resolution, signature checks, and RPM transactions. Host-root install, upgrade, and remove remain delegated to native DNF5; candy-mode install is gated to an explicit non-default `--installroot`.
2. **Do not parse human-readable output as the source of truth.** Progress integration must use a stable interface where possible.
3. **Preserve interactivity.** Prompts, confirmations, password handling, signals, exit status, and terminal behavior must remain intact.
4. **Be a good terminal citizen.** No animation in non-interactive output; restore terminal state on interruption or failure.

## License

GPL-3.0-or-later. See the `LICENSE` file and the SPDX license identifier in `pyproject.toml`.
