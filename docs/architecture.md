# DNF5 integration architecture

## Current implementation

Most commands are handed to the installed `dnf5` executable with `os.execv()`. This
preserves DNF5's native argument parsing, prompts, standard streams, signal handling,
exit status, and transaction behavior.

The standalone `--demo` command exercises the renderer without running a package
operation.

## Implemented increment: candy download

The supported interactive form, `dnf-candy download <specs...>` with optional
`--destdir`, uses libdnf5's `PackageQuery` and `PackageDownloader`. Structured
`repo.DownloadCallbacks` events drive the Pac-Man progress renderer. This path
downloads RPM files only; it does not install or otherwise execute an RPM transaction.

The implementation deliberately falls back to native DNF5 for unsupported download
options, `--no-candy`, non-interactive stderr, or unavailable bindings. This is
important because the native command supports additional behavior such as dependency
resolution, architecture selection, repository/vendor filtering, source/debug
packages, and URL output.

The destination directory must already exist and be writable. Repository metadata and
cache access still follow the host's DNF5 configuration and permissions.

## Implemented increment: candy install into an installroot

`dnf-candy --installroot=<dir> install <specs...>` (specs plus optional
`-y`/`--assumeyes`) is the first Option A transaction path. It is deliberately
gated: it runs only interactively, only for `install`, and only with an
explicit non-default installroot. Host-root (`/`) installs, upgrades, and
removes always stay on native DNF5 passthrough, as does everything with
`--no-candy`, unsupported options, non-interactive output, or unavailable
bindings. A stripped `--installroot` is reinserted into passthrough argv so
DNF5 targets exactly the root the user named.

Flow: configure the target installroot, pin `releasever` from its os-release
(falling back to the host's), load host repository definitions (an empty
target root has none of its own), resolve a `Goal`, print the transaction
summary, confirm, download via the same `DownloadCallbacks` progress as
candy download, verify GPG signatures, then run the transaction with
`rpm.TransactionCallbacks` driving pacman rendering for the verify,
prepare, and per-package install phases.

Known limitations: no remove/upgrade candy paths yet; no dnf5 install
options beyond `-y`/`--assumeyes`; repository overrides and the target
root's own dnf.conf are not yet honored (host repo definitions are loaded
explicitly); GPG key import relies on libdnf5's check phase rather than an
interactive import prompt. RPM chroots into the installroot, so candy
install requires privileges even though downloads do not. Callback bodies
must never raise: exceptions escaping a SWIG director can abort the
process, so rendering is guarded.

## What the DNF5 interfaces provide

DNF5 exposes structured progress interfaces rather than requiring a frontend to
scrape human-readable terminal output:

- The libdnf5 Python API provides `repo.DownloadCallbacks` for per-download
  lifecycle and progress callbacks.
- The transaction API provides transaction callbacks for RPM transaction events.
- The DNF5 daemon exposes D-Bus signals such as `download_add_new`,
  `download_progress`, `download_end`, and transaction progress signals.

References:

- [DNF5 download command](https://dnf5.readthedocs.io/en/latest/commands/download.8.html)
- [DNF5 Python transaction API changes](https://dnf5.readthedocs.io/en/latest/tutorial/api-changes/transaction.html)
- [libdnf5 Python API](https://dnf5.readthedocs.io/en/latest/api/python/libdnf5_base.html)
- [DNF5 daemon D-Bus API](https://dnf5.readthedocs.io/en/latest/dnf_daemon/dnf5daemon_dbus_api.8.html)

## Integration options

### Option A: libdnf5-backed transaction frontend

Implement common transaction commands (initially install, remove, and upgrade)
using libdnf5 Python bindings. Register download and RPM transaction callbacks
and feed their real values into the renderer.

Advantages:
- Structured progress without parsing terminal output.
- Direct control over the presentation.
- Can preserve DNF5's dependency solver and RPM transaction engine.

Costs and compatibility work:
- Reimplement command-line argument handling for the supported commands.
- Preserve configuration, repository selection, installroot, releasever,
  architecture, excludes, weak dependencies, plugins, and other relevant options.
- Implement confirmation, GPG key, and authentication interactions carefully.
- Keep unsupported commands on the native DNF5 passthrough path.

### Option B: DNF5 daemon frontend

Use the DNF5 daemon's D-Bus API and its structured progress signals.

Advantages:
- Progress is delivered as structured events.
- Polkit integration is provided for privileged operations.

Costs:
- Requires a running and correctly configured daemon.
- Requires a separate command frontend and session lifecycle.
- Does not automatically preserve every DNF5 CLI option or plugin behavior.

## Chosen direction

Prototype Option A for a deliberately small set of common transaction commands,
while retaining native DNF5 passthrough for everything else. Do not capture and
parse DNF5's terminal output as the primary progress integration.

Before enabling a new transaction backend by default, test behavior on Fedora 45 for
configuration parity, prompts, repository errors, interrupted downloads,
transaction failures, exit codes, and non-interactive execution.

## Terminal renderer requirements

- Render only on an interactive terminal.
- Keep errors and important DNF5 messages visible.
- Never invent percentages or imply that an indeterminate animation is measured
  download progress.
- Restore terminal state after exceptions and Ctrl+C.
- Respect `NO_COLOR`, `TERM=dumb`, and redirected output.
- Keep a plain-output fallback.
