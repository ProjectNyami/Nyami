# Changelog

## 0.2.9

- Added MIT license metadata and package license file.
- Corrected package source, changelog, and issue URLs.
- Added optional `pyinstaller` and `nuitka` install extras.

## 0.2.8

- Added multi-file queue support to `nyami protect` with `--output-dir`, `--fail-fast`, and JSON list output.
- Added `nyami exe` for protecting files and building local executables with PyInstaller or Nuitka.
- Added collision validation and executable name validation for queue and exe builds.

## 0.2.7

- Added saved API key and base URL storage under the user config directory.
- Added a `remember on this machine` checkbox to the TUI connection dialog.
- Added CLI support for loaded saved credentials with explicit flag and environment precedence.

## 0.2.6

- Removed the extra brand tagline from the TUI.
- Lowercased visible TUI labels, titles, and status copy.
- Removed the hero row and moved preset overrides into the preset description.

## 0.2.5

- Balanced TUI card widths and centered the action and modal button rows.

## 0.2.4

- Reduced TUI buttons to single-row controls.

## 0.2.3

- Filled unused TUI panels and switched to flat solid buttons.

## 0.2.2

- Restored the bordered card layout.

## 0.2.1

- Compacted the monochrome TUI layout to fit without scrolling.

## 0.2.0

- Added the interactive Textual TUI with build progress, download progress, cancellation, job lookup, presets, and advanced settings.

## 0.1.0

- Initial `nyami` CLI with `protect`, `status`, and `download` commands.
