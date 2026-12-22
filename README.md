# Nyami

Nyami protects Python code that ships to machines you don't control.

This repository is the public home of the `nyami` command line client, its tests, and two protected test artifacts. The protection service runs at [nyami.cc](https://www.nyami.cc). The CLI is MIT licensed and talks to the Nyami API to upload scripts, wait for builds and download protected files. `nyami exe` can also package the protected file locally with PyInstaller or Nuitka.

Supported protection targets are Python 3.10 through 3.14.

## Install

```bash
pip install nyami-cli
```

The `nyami` command needs Python 3.9 or newer. The `protect`, `status`, `download` and `exe` commands only use the standard library. The interactive TUI uses Textual 6.5.0.

For local executable builds, install a packager as an extra:

```bash
pip install "nyami-cli[pyinstaller]"
pip install "nyami-cli[nuitka]"
```

`nyami exe` runs PyInstaller or Nuitka on your machine, so the packager must match the target OS and Python version. Nuitka also needs a working C compiler.

## Quick start

Create an API key in the [dashboard](https://www.nyami.cc/dashboard/api-keys) on an API plan, then export it:

```bash
export NYAMI_API_KEY=nyami_your_key_here
```

Protect one file:

```bash
nyami protect app.py
# writes app.protected.py next to app.py
```

Pick a preset, target a different Python version, or set the output path:

```bash
nyami protect app.py --preset max
nyami protect app.py --python 3.12 --optimization 2 --anti-debug high
nyami protect app.py --preset max --output build/app.py
```

Queue several files:

```bash
nyami protect a.py b.py c.py --output-dir obfuscated
nyami protect a.py b.py c.py --output-dir obfuscated --json
```

`--fail-fast` stops the queue at the first failure. `--json` prints a JSON list for CI, progress goes to stderr, and the command exits `1` if any file fails.

Build a local executable:

```bash
nyami exe app.py --packager pyinstaller --name app
nyami exe app.py --packager pyinstaller --windowed
nyami exe app.py --packager nuitka --onedir --output-dir dist
```

`nyami exe` protects the file through the API, downloads the protected script into a temporary directory, runs the packager locally and deletes the temporary script afterward. `--packager auto` uses PyInstaller if it is installed, otherwise Nuitka.

Open the TUI, check a job, or download a completed build:

```bash
nyami
nyami status JOB_ID
nyami download JOB_ID --output artifact.py
```

## Commands

| Command | Description |
| --- | --- |
| `nyami protect FILE...` | Submit one or more files, wait for the builds and download the results. |
| `nyami exe FILE...` | Protect files, then build local executables with PyInstaller or Nuitka. |
| `nyami status JOB_ID` | Print the status of a job. |
| `nyami download JOB_ID` | Download a completed job. |
| `nyami tui` | Open the interactive terminal UI. |

`nyami file.py` is treated as `nyami protect file.py`. Running `nyami` with no arguments opens the TUI when the terminal is interactive.

The full command, preset and settings reference is in [cli/README.md](cli/README.md).

## Credentials

The CLI looks for an API key in this order:

1. `--api-key`
2. `NYAMI_API_KEY`
3. A key saved from the TUI

The API base URL resolves the same way from `--base-url`, `NYAMI_BASE_URL` and the saved configuration. It defaults to `https://www.nyami.cc`.

Saved credentials are stored in plain text at `%APPDATA%\nyami\config.json` on Windows, `~/Library/Application Support/nyami/config.json` on macOS, or `$XDG_CONFIG_HOME/nyami/config.json` (falling back to `~/.config/nyami/config.json`) on Linux. Set `NYAMI_CONFIG_FILE` to use another path. On POSIX the file is written with permissions `0600`.

## What's in this repository

- `cli/` - the `nyami-cli` package: command line interface, API client, local executable builder and Textual TUI.
- `cli/tests/` - the unit test suite.
- `obf-test.py` - protected test artifact built for CPython 3.14 on Windows x64. 4,196,889 bytes.
- `obf-test-pytoc.py` - PYTOC-oriented protected test artifact built for CPython 3.14 on Windows x64. 4,161,058 bytes.

The two `obf-test` files are committed as real build output so you can inspect them with your own decompilers and analysis tools. They are not application templates and should only be run in an isolated environment. SHA-256 hashes for the files as stored in Git:

```text
14dabfba3d104ca007929c25c0c958cc5b8d61f52da1f4d0503d770c5a200f76  obf-test.py
887c3b8f9efa23032f2f9dbb5ee36ca20be5474dfdbae4505d2a95626ba98221  obf-test-pytoc.py
```

The same hashes and a testing checklist are at [nyami.cc/proof](https://www.nyami.cc/proof).

## How protection works

Builds run on Nyami's API. The pipeline combines source transforms, bytecode and string encryption, semantic lowering into a native Cython kernel, decompiler breaking, anti-debug checks and runtime anti-tamper. Every build gets fresh keys, renamed internals and regenerated decoys, so two builds of the same file do not share stable names or key material. Optional settings cover hardware ID binding, trial time limits and local executable packaging.

Client-side protection has a ceiling. Any Python program that runs on a machine the user controls can eventually be observed or recovered. Nyami raises the time, skill and cost needed to read, patch or copy shipped code. It is not a guarantee and it does not make secrets safe inside a client. Keep trusted licensing logic and secrets on a server where possible, and test the output with the same tools an attacker would use before you rely on it.

## Development

```bash
git clone https://github.com/ProjectNyami/Nyami.git
cd Nyami/cli
python -m pip install -e .
python -m unittest discover -s tests -v
```

The suite does not need a live API key. The TUI tests need Textual 6.5.0, which is installed by `pip install -e .`.

## Links

- Website: https://www.nyami.cc
- Documentation: https://www.nyami.cc/docs
- Quickstart: https://www.nyami.cc/docs/quickstart
- API reference: https://www.nyami.cc/docs/api
- Proof artifacts: https://www.nyami.cc/proof
- PyPI: https://pypi.org/project/nyami-cli/
- Discord: https://discord.nyami.cc

## License

The CLI in `cli/` is released under the MIT license. See [cli/LICENSE](cli/LICENSE). The Nyami service, dashboard and protection pipeline are proprietary. The `obf-test` artifacts are provided for inspection and testing.
