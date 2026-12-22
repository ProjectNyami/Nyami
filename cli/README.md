# nyami-cli

Command-line client and interactive TUI for the [Nyami](https://www.nyami.cc) Python protection API.

Submit a `.py` file or a queue of files, poll the builds, and download protected artifacts without writing your own API wrapper, or use the full-screen TUI for the same workflow. The `exe` command can also run the protected script through PyInstaller or Nuitka on your machine to produce a local executable.

## Install

```bash
pip install nyami-cli
```

Requires Python 3.9 or newer. The interactive TUI uses Textual 6.5.0; the `protect`, `status`, `download` and `exe` commands use only the standard library. The `exe` command additionally needs PyInstaller or Nuitka installed on the machine that runs the build.

PyInstaller and Nuitka are optional and are not bundled with `nyami-cli`. Install one as an extra instead of globally:

```bash
pip install "nyami-cli[pyinstaller]"
pip install "nyami-cli[nuitka]"
```

Tested with PyInstaller 6.21.0 and Nuitka 4.3.1.

## Authentication

Create an API key in your Nyami dashboard (`https://www.nyami.cc/dashboard/api-keys`) on an API plan, then export it, pass it per call, or save it from the interactive TUI (`nyami`, then `api key`):

```bash
export NYAMI_API_KEY=nyami_your_key_here
```

Resolution order is `--api-key`, then `NYAMI_API_KEY`, then the saved key.

Saved keys are stored in plain text at:

- Windows: `%APPDATA%\nyami\config.json`
- macOS: `~/Library/Application Support/nyami/config.json`
- Linux: `$XDG_CONFIG_HOME/nyami/config.json` or `~/.config/nyami/config.json`

Set `NYAMI_CONFIG_FILE` to override the path. On POSIX the file is written with `0600` permissions.

## Usage

```bash
nyami protect script.py
```

This submits `script.py`, waits for the build to finish, and writes `script.protected.py` next to it.

```bash
nyami protect script.py --python 3.12 --optimization 1 --anti-debug high --output build/app.py
```

### Queueing multiple files

```bash
nyami protect a.py b.py c.py --output-dir obfuscated
```

Files are processed in order. Each result is printed as it finishes; failures do not stop the queue unless `--fail-fast` is passed, and the command exits with code `1` if any file failed. `--json` prints a JSON list of result objects, with failed entries using `status: "FAILED"` and an `error` field.

`--output` accepts a single input file only. `--output-dir` writes `<name>.protected.py` for every input and defaults to writing next to each source file when omitted. If two inputs would produce the same output name in `--output-dir`, the queue is rejected before anything is uploaded.

### Build a local executable

```bash
nyami exe app.py
nyami exe app.py --packager pyinstaller --windowed --name app
nyami exe app.py --packager nuitka --onedir --output-dir dist
nyami exe a.py b.py --packager pyinstaller --output-dir dist
```

`nyami exe` uploads each file to Nyami for protection, downloads the protected `.py` into a temporary directory, then runs the local packager and removes the temporary script. `--packager auto` uses PyInstaller when available, otherwise Nuitka. `--onedir` builds a folder bundle instead of a single-file executable, `--windowed` (alias `--no-console`) hides the console window, `--name` sets the executable name for a single input file, `--output-dir` defaults to `dist`, `--build-timeout` defaults to 1800 seconds, and `--verbose` streams the packager command and output. Queue behavior, `--fail-fast` and `--json` match `protect`.

On Windows the output is `<name>.exe`. On other platforms the packager writes a native executable. The local Python used by the packager must be compatible with the target set by `--python`, and Nuitka requires a working C compiler on the build machine.

## Interactive TUI

Launch the compact monochrome full-screen interface with no arguments or with the `tui` command:

```bash
nyami
nyami tui
```

The TUI includes:

- File picker for `.py` files in the current folder, manual path input and optional output path.
- `Default`, `Fast` and `Max` preset selector with descriptions of what each preset enables.
- Core selectors for Python version, optimization level and anti-debug tier.
- Advanced settings editor covering every protection module, lowering family, HWID, trial, icon and webhook field.
- Live build screen with an animated loading indicator, staged progress bar, elapsed timer, activity log, download progress and cancellation.
- Job lookup screen to fetch status and download a completed artifact.
- API key and base URL dialog with a remember checkbox. When enabled the key and base URL are saved to the user config file; disabling it removes the saved file.

The TUI requires an interactive terminal and is not started when output is piped. The `protect`, `status` and `download` commands stay non-interactive and scriptable.

### Presets

```bash
nyami protect script.py --preset max
nyami protect script.py --preset fast
```

- `default` matches the Nyami defaults.
- `max` enables Wrap In Function, Extreme anti-debug with native hardening, Kill on Detection, driver detection, optimization level 2, and all lowering families.
- `fast` disables function obfuscation, whitebox, number conversion and anti-debug for quicker builds.

Presets set protection fields only. They do not change `python_version`, `hwid`, `trial_time`, `icon`, `webhook`, `debug`, `no_console`, `pyinstaller` or `windows_target`.

### Settings

Merge a JSON settings file, then override individual keys:

```bash
nyami protect script.py --settings-file settings.json --set hwid=ABCD-1234 --set trial_time=30d
```

The full settings reference is at `https://www.nyami.cc/docs/settings`. Common flags:

- `--python 3.10` to `3.14`: target interpreter version.
- `--optimization 0`, `1` or `2`: optimization level.
- `--anti-debug none`, `medium`, `high` or `extreme`: anti-debug tier.
- `--set KEY=VALUE`: repeatable override for any setting key.

### Status and download

```bash
nyami status JOB_ID
nyami download JOB_ID --output artifact.py
```

### JSON output for CI

```bash
nyami protect script.py --output dist/app.py --json
```

On success, `--json` prints a single JSON object to stdout and progress lines go to stderr. On failure, the exit code is non-zero and a readable error is printed.

## Environment variables

- `NYAMI_API_KEY`: API key used before a saved key when `--api-key` is not passed.
- `NYAMI_BASE_URL`: API base URL used before a saved base URL. Defaults to `https://www.nyami.cc`.
- `NYAMI_CONFIG_FILE`: path to the saved credentials file.

## Exit codes

- `0`: success.
- `1`: API or build failure.
- `2`: invalid arguments or settings.
- `130`: interrupted.

## Links

- Website: https://www.nyami.cc
- Documentation: https://www.nyami.cc/docs
- API reference: https://www.nyami.cc/docs/api
- Test artifacts and hashes: https://www.nyami.cc/proof
- Source: https://github.com/ProjectNyami/Nyami/tree/main/cli
- Changelog: [CHANGELOG.md](CHANGELOG.md)
- License: [MIT](LICENSE)
