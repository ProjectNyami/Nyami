import argparse
import json
import sys
import tempfile
from pathlib import Path

from . import __version__
from .client import DEFAULT_BASE_URL, NyamiClient, NyamiError
from .config import ConfigError, resolve_credentials
from .exe import (
    PACKAGERS,
    ExeError,
    build_executable,
    default_name,
    resolve_packager,
)
from .settings import (
    ALL_KEYS,
    PRESETS,
    SettingsError,
    build_settings,
)

COMMANDS = {"protect", "status", "download", "exe", "tui"}


def _parse_set_value(key, raw):
    if key in ALL_KEYS:
        from .settings import BOOLEAN_KEYS

        if key in BOOLEAN_KEYS:
            normalized = raw.strip().lower()
            if normalized in ("true", "1", "yes", "on"):
                return True
            if normalized in ("false", "0", "no", "off"):
                return False
            raise SettingsError(f'Setting "{key}" expects true or false, got "{raw}".')
        return raw
    raise SettingsError(
        f'Unknown setting "{key}". See https://www.nyami.cc/docs/settings for valid keys.'
    )


def _parse_overrides(items):
    overrides = {}
    for item in items or []:
        if "=" not in item:
            raise SettingsError(f'--set expects KEY=VALUE, got "{item}".')
        key, raw = item.split("=", 1)
        key = key.strip()
        overrides[key] = _parse_set_value(key, raw)
    return overrides


def _load_settings_file(path):
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as error:
        raise SettingsError(f'Cannot read settings file "{path}": {error.strerror or error}.') from error
    try:
        parsed = json.loads(text)
    except ValueError as error:
        raise SettingsError(f'Settings file "{path}" is not valid JSON: {error}.') from error
    if not isinstance(parsed, dict):
        raise SettingsError(f'Settings file "{path}" must contain a JSON object.')
    return parsed


def _build_settings_from_args(args):
    settings_json = None
    if getattr(args, "settings", None):
        try:
            settings_json = json.loads(args.settings)
        except ValueError as error:
            raise SettingsError(f"--settings is not valid JSON: {error}.") from error
        if not isinstance(settings_json, dict):
            raise SettingsError("--settings must be a JSON object.")
    file_values = _load_settings_file(args.settings_file) if args.settings_file else None
    overrides = _parse_overrides(args.set)
    explicit = {
        "python_version": args.python,
        "optimization": args.optimization,
        "anti_debug": args.anti_debug,
    }
    if settings_json is not None:
        overrides = {**settings_json, **overrides}
    return build_settings(
        preset=args.preset,
        settings_file_values=file_values,
        overrides=overrides if overrides else None,
        explicit=explicit,
    )


def _client_from_args(args):
    api_key, base_url = resolve_credentials(
        getattr(args, "api_key", None),
        getattr(args, "base_url", None),
        DEFAULT_BASE_URL,
    )
    return NyamiClient(api_key, base_url=base_url)


_STATUS_LABELS = {
    "PENDING": "queued",
    "PROCESSING": "processing",
    "COMPLETED": "completed",
    "FAILED": "failed",
}


def _status_printer(name, payload):
    if name == "submitted":
        print(f"job {payload.get('jobId')} submitted", file=sys.stderr)
        return
    label = _STATUS_LABELS.get(name)
    if label:
        print(label, file=sys.stderr)


def _make_status_printer(prefix):
    if not prefix:
        return _status_printer

    def printer(name, payload):
        if name == "submitted":
            print(f"{prefix} job {payload.get('jobId')} submitted", file=sys.stderr)
            return
        label = _STATUS_LABELS.get(name)
        if label:
            print(f"{prefix} {label}", file=sys.stderr)

    return printer


def _queue_label(index, total, file_value):
    if total <= 1:
        return ""
    return f"[{index}/{total}] {Path(file_value).name}"


def _run_batch(files, process, args, success_line):
    total = len(files)
    results = []
    succeeded = 0
    failures = 0
    stopped = False
    for index, file_value in enumerate(files, 1):
        label = _queue_label(index, total, file_value)
        try:
            result = process(file_value, label)
        except (NyamiError, ExeError) as error:
            if total == 1:
                raise
            failures += 1
            results.append(
                {
                    "inputFile": str(file_value),
                    "status": "FAILED",
                    "error": error.message,
                }
            )
            print(f"{label}: failed: {error.message}", file=sys.stderr)
            if args.fail_fast:
                stopped = True
                break
            continue
        succeeded += 1
        results.append(result)
        if total == 1:
            if args.json:
                print(json.dumps(result, sort_keys=True))
            else:
                print(success_line(result))
        elif not args.json:
            print(f"{label}: {success_line(result)}")
    if total > 1:
        if args.json:
            print(json.dumps(results, sort_keys=True))
        summary = f"{succeeded} succeeded, {failures} failed"
        if stopped:
            remaining = total - succeeded - failures
            summary += f", {remaining} not attempted"
        print(summary, file=sys.stderr)
    return 1 if failures else 0


def _check_collisions(files, name_for):
    if len(files) <= 1:
        return
    seen = {}
    for file_value in files:
        name = name_for(Path(file_value))
        if name in seen:
            raise SettingsError(
                f'"{seen[name]}" and "{file_value}" both produce output name "{name}". '
                "Rename one input, use separate output directories, or build them one at a time."
            )
        seen[name] = file_value


def _cmd_protect(args):
    settings = _build_settings_from_args(args)
    files = list(args.file)
    if len(files) > 1 and args.output:
        raise SettingsError(
            "--output can only be used with one input file. Use --output-dir for multiple files."
        )
    if args.output and args.output_dir:
        raise SettingsError("Use either --output or --output-dir, not both.")
    _check_collisions(files, lambda path: path.stem)
    client = _client_from_args(args)

    def process(file_value, label):
        output_path = None
        if args.output:
            output_path = args.output
        elif args.output_dir:
            output_path = str(
                Path(args.output_dir) / f"{Path(file_value).stem}.protected.py"
            )
        status = _make_status_printer(label) if label else _status_printer
        return client.protect(
            file_value,
            settings=settings,
            output_path=output_path,
            poll_interval=args.poll_interval,
            timeout=args.timeout,
            on_status=status,
        )

    return _run_batch(
        files,
        process,
        args,
        lambda result: (
            f"Protected {result['inputFileName']} -> {result['outputPath']} "
            f"({result['outputFileSize']} bytes)"
        ),
    )


def _cmd_exe(args):
    settings = _build_settings_from_args(args)
    files = list(args.file)
    if len(files) > 1 and args.name:
        raise SettingsError("--name can only be used with one input file.")
    _check_collisions(files, default_name)
    resolved = resolve_packager(args.packager)
    packager_name = resolved[0]
    client = _client_from_args(args)

    def process(file_value, label):
        source = Path(file_value)
        prefix = f"{label} " if label else ""
        with tempfile.TemporaryDirectory(prefix="nyami-exe-") as temp_dir:
            protected_path = Path(temp_dir) / f"{source.stem}.protected.py"
            status = _make_status_printer(label) if label else _status_printer
            protect_result = client.protect(
                file_value,
                settings=settings,
                output_path=str(protected_path),
                poll_interval=args.poll_interval,
                timeout=args.timeout,
                on_status=status,
            )
            exe_name = args.name or default_name(source)
            print(
                f"{prefix}building {exe_name} with {packager_name}...",
                file=sys.stderr,
            )
            build_result = build_executable(
                protected_path,
                output_dir=args.output_dir,
                name=exe_name,
                packager=args.packager,
                onefile=not args.onedir,
                windowed=args.windowed,
                timeout=args.build_timeout,
                verbose=args.verbose,
                resolved_packager=resolved,
            )
        combined = dict(protect_result)
        combined.update(build_result)
        combined["outputPath"] = build_result["exePath"]
        combined["outputFileSize"] = build_result["exeSize"]
        return combined

    return _run_batch(
        files,
        process,
        args,
        lambda result: (
            f"Built {result['exePath']} from {result['inputFileName']} "
            f"({result['exeSize']} bytes, {result['packager']})"
        ),
    )


def _cmd_status(args):
    client = _client_from_args(args)
    job = client.get_job(args.job_id)
    if args.json:
        print(json.dumps(job, sort_keys=True))
        return 0
    print(f"Job: {job.get('jobId', args.job_id)}")
    print(f"Status: {job.get('status')}")
    if job.get("inputFileName"):
        print(f"Input: {job.get('inputFileName')} ({job.get('inputFileSize')} bytes)")
    if job.get("outputFileSize") is not None:
        print(f"Output: {job.get('outputFileSize')} bytes")
    if job.get("errorMessage"):
        print(f"Error: {job.get('errorMessage')}")
    if job.get("downloadUrl"):
        print(f"Download: {job.get('downloadUrl')}")
    return 0


def _cmd_download(args):
    client = _client_from_args(args)
    job = client.get_job(args.job_id)
    status = job.get("status")
    if status != "COMPLETED":
        if status == "FAILED":
            detail = job.get("errorMessage") or "no error message"
            raise NyamiError(f"Job {args.job_id} failed: {detail}")
        raise NyamiError(f"Job {args.job_id} is {status}; wait for COMPLETED before downloading.")
    download_url = job.get("downloadUrl")
    if not isinstance(download_url, str) or not download_url:
        raise NyamiError(f"Job {args.job_id} returned no downloadUrl.")
    destination = args.output
    if not destination:
        source_name = Path(job.get("inputFileName") or "artifact.py").name
        destination = str(Path(source_name).with_name(f"{Path(source_name).stem}.protected.py"))
    size = client.download(download_url, destination)
    result = {
        "jobId": args.job_id,
        "status": "COMPLETED",
        "outputPath": destination,
        "outputFileSize": size,
    }
    if args.json:
        print(json.dumps(result, sort_keys=True))
    else:
        print(f"Downloaded {destination} ({size} bytes)")
    return 0


def _is_interactive():
    return bool(sys.stdin.isatty() and sys.stdout.isatty())


def _cmd_tui(args):
    if not _is_interactive():
        print(
            "error: The TUI requires an interactive terminal. "
            "Run it from a terminal, or use nyami protect <file> for scripted builds.",
            file=sys.stderr,
        )
        return 2
    from .tui import run_tui

    run_tui(
        api_key=getattr(args, "api_key", None),
        base_url=getattr(args, "base_url", None),
    )
    return 0


def _add_subcommand_global_flags(parser):
    parser.add_argument(
        "--api-key",
        default=argparse.SUPPRESS,
        help="Nyami API key. Defaults to NYAMI_API_KEY, then a key saved in the TUI.",
    )
    parser.add_argument(
        "--base-url",
        default=argparse.SUPPRESS,
        help=f"API base URL. Defaults to NYAMI_BASE_URL, a saved base URL or {DEFAULT_BASE_URL}.",
    )


def _add_protection_options(parser):
    parser.add_argument(
        "--preset",
        choices=sorted(PRESETS),
        help="Start from a protection preset.",
    )
    parser.add_argument("--settings", help="Settings overrides as a JSON object string.")
    parser.add_argument("--settings-file", help="Path to a JSON file of settings overrides.")
    parser.add_argument(
        "--set",
        action="append",
        metavar="KEY=VALUE",
        help="Override one setting. May be repeated.",
    )
    parser.add_argument("--python", help="Target Python version: 3.10 to 3.14.")
    parser.add_argument("--optimization", help="Optimization level: 0, 1 or 2.")
    parser.add_argument("--anti-debug", help="Anti-debug tier: none, medium, high or extreme.")
    parser.add_argument("--poll-interval", type=float, default=5.0, help="Polling interval in seconds.")
    parser.add_argument("--timeout", type=float, default=900.0, help="Maximum wait in seconds.")


def build_parser():
    parser = argparse.ArgumentParser(
        prog="nyami",
        description="Command-line client and interactive TUI for the Nyami Python protection API.",
    )
    parser.add_argument("--version", action="version", version=f"nyami {__version__}")
    parser.add_argument(
        "--api-key",
        default=None,
        help="Nyami API key. Defaults to NYAMI_API_KEY, then a key saved in the TUI.",
    )
    parser.add_argument(
        "--base-url",
        default=None,
        help=f"API base URL. Defaults to NYAMI_BASE_URL, a saved base URL or {DEFAULT_BASE_URL}.",
    )
    subparsers = parser.add_subparsers(dest="command")

    protect = subparsers.add_parser(
        "protect", help="Submit, poll and download protected builds for one or more files."
    )
    _add_subcommand_global_flags(protect)
    protect.add_argument("file", nargs="+", help="Path to one or more .py files to protect in sequence.")
    protect.add_argument("-o", "--output", help="Output path for a single protected artifact.")
    protect.add_argument(
        "--output-dir",
        help="Directory for protected artifacts when queueing multiple files.",
    )
    _add_protection_options(protect)
    protect.add_argument(
        "--fail-fast",
        action="store_true",
        help="Stop the queue on the first failed file.",
    )
    protect.add_argument(
        "--json",
        action="store_true",
        help="Print machine-readable JSON. Queue runs print a JSON list.",
    )
    protect.set_defaults(func=_cmd_protect)

    exe = subparsers.add_parser(
        "exe",
        help="Protect files and build local executables with PyInstaller or Nuitka.",
    )
    _add_subcommand_global_flags(exe)
    exe.add_argument("file", nargs="+", help="Path to one or more .py files to protect and package.")
    _add_protection_options(exe)
    exe.add_argument(
        "--packager",
        choices=PACKAGERS,
        default="auto",
        help="Local executable builder. auto prefers PyInstaller, then Nuitka.",
    )
    exe.add_argument("--output-dir", default="dist", help="Directory for built executables. Defaults to dist.")
    exe.add_argument("--name", help="Executable name without extension. Only valid with one input file.")
    exe.add_argument(
        "--onedir",
        action="store_true",
        help="Build a folder bundle instead of a single-file executable.",
    )
    exe.add_argument(
        "--windowed",
        "--no-console",
        dest="windowed",
        action="store_true",
        help="Hide the console window in the built executable.",
    )
    exe.add_argument(
        "--build-timeout",
        type=float,
        default=1800.0,
        help="Maximum packager build time in seconds.",
    )
    exe.add_argument("--verbose", action="store_true", help="Show packager command and output.")
    exe.add_argument(
        "--fail-fast",
        action="store_true",
        help="Stop the queue on the first failed file.",
    )
    exe.add_argument(
        "--json",
        action="store_true",
        help="Print machine-readable JSON. Queue runs print a JSON list.",
    )
    exe.set_defaults(func=_cmd_exe)

    status = subparsers.add_parser("status", help="Show the status of a job.")
    _add_subcommand_global_flags(status)
    status.add_argument("job_id", help="Job ID returned by protect or the API.")
    status.add_argument("--json", action="store_true", help="Print the raw JSON response.")
    status.set_defaults(func=_cmd_status)

    download = subparsers.add_parser("download", help="Download a completed job.")
    _add_subcommand_global_flags(download)
    download.add_argument("job_id", help="Job ID of a completed build.")
    download.add_argument("-o", "--output", help="Output path for the artifact.")
    download.add_argument("--json", action="store_true", help="Print machine-readable JSON.")
    download.set_defaults(func=_cmd_download)

    tui = subparsers.add_parser("tui", help="Launch the interactive terminal UI.")
    _add_subcommand_global_flags(tui)
    tui.set_defaults(func=_cmd_tui)
    return parser


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and not argv[0].startswith("-") and argv[0] not in COMMANDS:
        argv.insert(0, "protect")
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "command", None):
        if _is_interactive():
            return _cmd_tui(args)
        parser.print_help()
        return 2
    try:
        return args.func(args)
    except SettingsError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    except ConfigError as error:
        print(f"error: {error.message}", file=sys.stderr)
        return 1
    except ExeError as error:
        print(f"error: {error.message}", file=sys.stderr)
        return 1
    except NyamiError as error:
        print(f"error: {error.message}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
