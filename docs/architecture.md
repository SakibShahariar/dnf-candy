# DNF5 integration architecture

## Current implementation

The command entry point currently uses `os.execv()` to hand control to the installed
`dnf5` executable. This intentionally preserves DNF5's native argument parsing,
prompts, standard streams, signal handling, exit status, and transaction behavior.

The Pac-Man renderer started as an independent terminal demo. It is not attached
to package transactions and must not be presented as real download progress.

## Implemented increment: candy download

`dnf-candy download <specs...>` (optionally `--destdir`) is implemented via
Option A, scoped to downloads only: load available repositories, resolve each
spec to its latest available package, then download with a
`libdnf5.repo.DownloadCallbacks` implementation whose real
(total, downloaded) values drive `render_progress`. No RPM transaction is
performed, so this path needs no privileges beyond writing the destination.

Fallbacks to native DNF5 passthrough: `--no-candy`, non-interactive stderr,
missing libdnf5 bindings, and any unsupported `download` option
(`--resolve`, `--url`, `--srpm`, ...). Fedora installs the bindings in the
system site-packages, invisible inside venvs, so the importer also probes
the standard system locations for the running Python version before giving
up.

## What the DNF5 interfaces provide

DNF5 exposes structured progress interfaces rather than requiring a frontend to
scrape human-readable terminal output:

- The libdnf5 Python API provides `repo.DownloadCallbacks` for per-download
  lifecycle and progress callbacks.
- The transaction API provides transaction callbacks for RPM transaction events.
- The DNF5 daemon exposes D-Bus signals such as `download_add_new`,
  `download_progress`, `download_end`, and transaction progress signals.

References:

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

Before enabling the new backend by default, test behavior on Fedora 45 for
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
