import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PACKAGERS = ("auto", "pyinstaller", "nuitka")
NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


class ExeError(Exception):
    def __init__(self, message):
        super().__init__(message)
        self.message = message


def _tool_command(executable, module):
    try:
        spec = importlib.util.find_spec(module)
    except (ImportError, ValueError):
        spec = None
    if spec is not None:
        return [sys.executable, "-m", module]
    found = shutil.which(executable)
    if not found:
        return None
    path = Path(found).resolve()
    if os.name == "nt" and path.suffix.lower() in (".cmd", ".bat"):
        for candidate in (path.parent.parent / "python.exe", path.parent / "python.exe"):
            if candidate.is_file():
                return [str(candidate), "-m", module]
        return None
    return [str(path)]


def resolve_packager(preferred="auto"):
    if preferred not in PACKAGERS:
        raise ExeError(
            f'Unknown packager "{preferred}". Choose auto, pyinstaller or nuitka.'
        )
    order = ("pyinstaller", "nuitka") if preferred == "auto" else (preferred,)
    for packager in order:
        module = "PyInstaller" if packager == "pyinstaller" else "nuitka"
        command = _tool_command(packager, module)
        if command:
            return packager, command
    if preferred == "auto":
        raise ExeError(
            "Neither PyInstaller nor Nuitka is available. Install one with: "
            "python -m pip install pyinstaller or python -m pip install nuitka"
        )
    if preferred == "pyinstaller":
        raise ExeError(
            "PyInstaller is not installed or could not be launched. "
            "Install it with: python -m pip install pyinstaller"
        )
    raise ExeError(
        "Nuitka is not installed or could not be launched. "
        "Install it with: python -m pip install nuitka"
    )


def default_name(source):
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", source.stem).strip("._-")
    return cleaned or "app"


def normalize_name(name):
    if not isinstance(name, str):
        raise ExeError("Executable name must be a string.")
    cleaned = name.strip()
    if os.name == "nt" and cleaned.lower().endswith(".exe"):
        cleaned = cleaned[:-4]
    if not cleaned:
        raise ExeError("Executable name cannot be empty.")
    if Path(cleaned).name != cleaned or "/" in cleaned or "\\" in cleaned:
        raise ExeError(
            f'Invalid executable name "{name}": use a file name without directories.'
        )
    if cleaned.endswith("."):
        raise ExeError(f'Invalid executable name "{name}": it cannot end with a dot.')
    if not NAME_PATTERN.match(cleaned):
        raise ExeError(
            f'Invalid executable name "{name}": use letters, numbers, dots, hyphens and underscores only.'
        )
    return cleaned


def _tail(text, limit=20, max_chars=4000):
    if not text:
        return ""
    lines = [line.rstrip() for line in text.splitlines() if line.strip()]
    tail = "\n".join(lines[-limit:])
    if len(tail) > max_chars:
        tail = tail[-max_chars:]
    return tail


def _find_output(output_root, expected, name, suffix, onefile):
    if expected.is_file():
        return expected
    matches = sorted(
        (path for path in output_root.rglob(f"{name}{suffix}") if path.is_file()),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    if matches:
        return matches[0]
    if onefile:
        raise ExeError(
            f'Packager reported success but no executable was found at "{expected}". '
            "Retry with --verbose to inspect packager output."
        )
    raise ExeError(
        f'Packager reported success but no executable named "{name}{suffix}" was found under "{output_root}". '
        "Retry with --verbose to inspect packager output."
    )


def build_executable(
    source_path,
    output_dir,
    name=None,
    packager="auto",
    onefile=True,
    windowed=False,
    timeout=1800,
    verbose=False,
    resolved_packager=None,
):
    source = Path(source_path).expanduser().resolve()
    if not source.exists():
        raise ExeError(f"Source file not found: {source}")
    if not source.is_file():
        raise ExeError(f"Not a file: {source}")
    if source.suffix != ".py":
        raise ExeError(f'Only .py files can be packaged, got "{source.name}".')
    if not isinstance(timeout, (int, float)) or isinstance(timeout, bool) or timeout <= 0:
        raise ExeError("Build timeout must be a positive number of seconds.")
    output_root = Path(output_dir).expanduser().resolve()
    if output_root.exists() and not output_root.is_dir():
        raise ExeError(f'Output path is not a directory: "{output_root}".')
    try:
        output_root.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise ExeError(
            f'Cannot create output directory "{output_root}": {error.strerror or error}.'
        ) from error
    if resolved_packager is None:
        packager_name, base_command = resolve_packager(packager)
    else:
        packager_name, base_command = resolved_packager
    exe_name = normalize_name(name if name is not None else default_name(source))
    suffix = ".exe" if os.name == "nt" else ""

    with tempfile.TemporaryDirectory(prefix="nyami-build-") as work_dir_name:
        work_dir = Path(work_dir_name)
        if packager_name == "pyinstaller":
            build_dir = work_dir / "build"
            spec_dir = work_dir / "spec"
            build_dir.mkdir(parents=True, exist_ok=True)
            spec_dir.mkdir(parents=True, exist_ok=True)
            command = list(base_command) + [
                "--noconfirm",
                "--clean",
                "--onefile" if onefile else "--onedir",
                "--name",
                exe_name,
                "--distpath",
                str(output_root),
                "--workpath",
                str(build_dir),
                "--specpath",
                str(spec_dir),
                "--windowed" if windowed else "--console",
                str(source),
            ]
        elif packager_name == "nuitka":
            command = list(base_command) + [
                "--mode=onefile" if onefile else "--mode=standalone",
                f"--output-filename={exe_name}{suffix}",
                f"--output-dir={output_root}",
                "--remove-output",
            ]
            if windowed and os.name == "nt":
                command.append("--windows-console-mode=disable")
            command.append(str(source))
        else:
            raise ExeError(
                f'Unknown packager "{packager_name}". Choose auto, pyinstaller or nuitka.'
            )

        if verbose:
            print("running: " + subprocess.list2cmdline(command), file=sys.stderr)
        try:
            completed = subprocess.run(
                command,
                cwd=str(source.parent),
                stdin=subprocess.DEVNULL,
                stdout=None if verbose else subprocess.PIPE,
                stderr=None if verbose else subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as error:
            raise ExeError(
                f"{packager_name} timed out after {timeout:.0f}s while building {source.name}. "
                "Increase --build-timeout or run the packager manually."
            ) from error
        except FileNotFoundError as error:
            raise ExeError(
                f"Cannot launch {packager_name}: {error}. "
                "Install it in the current Python with pip."
            ) from error
        except OSError as error:
            raise ExeError(
                f"Cannot run {packager_name}: {error.strerror or error}."
            ) from error

    if completed.returncode != 0:
        detail = _tail(completed.stdout)
        extra = f"\n{detail}" if detail else ""
        hint = (
            " Check that a C compiler is installed for Nuitka."
            if packager_name == "nuitka"
            else ""
        )
        raise ExeError(
            f"{packager_name} failed with exit code {completed.returncode} while building {source.name}.{hint}{extra}"
        )

    if packager_name == "pyinstaller":
        expected = (
            output_root / f"{exe_name}{suffix}"
            if onefile
            else output_root / exe_name / f"{exe_name}{suffix}"
        )
    else:
        expected = output_root / f"{exe_name}{suffix}"
    found = _find_output(output_root, expected, exe_name, suffix, onefile)
    return {
        "exePath": str(found),
        "packager": packager_name,
        "onefile": bool(onefile),
        "windowed": bool(windowed),
        "exeSize": found.stat().st_size,
    }
