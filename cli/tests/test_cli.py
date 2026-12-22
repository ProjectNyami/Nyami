import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import nyami.cli as cli_module
from nyami.cli import main
from nyami.client import NyamiClient, NyamiError
from nyami.settings import (
    DEFAULT_SETTINGS,
    SettingsError,
    build_settings,
)


class FakeNyamiHandler(BaseHTTPRequestHandler):
    state = {}

    def log_message(self, format, *args):
        return

    def _send_json(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path != "/api/obfuscate":
            self._send_json(404, {"error": "not found"})
            return
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        if self.headers.get("X-API-Key") == "no-credits":
            self._send_json(402, {"error": "Insufficient credits."})
            return
        if self.headers.get("X-API-Key") != "test-key":
            self._send_json(401, {"error": "Invalid or revoked API key"})
            return
        self.state["last_body"] = body
        self.state["last_content_type"] = self.headers.get("Content-Type")
        self.state["polls"] = 0
        self._send_json(200, {"jobId": "job-123", "message": "Job submitted successfully."})

    def do_GET(self):
        if self.path == "/api/obfuscate/job-123":
            if self.headers.get("X-API-Key") != "test-key":
                self._send_json(401, {"error": "Unauthorized"})
                return
            self.state["polls"] = self.state.get("polls", 0) + 1
            if self.state["polls"] < 2:
                self._send_json(200, {"jobId": "job-123", "status": "PROCESSING"})
                return
            port = self.server.server_address[1]
            self._send_json(
                200,
                {
                    "jobId": "job-123",
                    "status": "COMPLETED",
                    "inputFileName": "script.py",
                    "inputFileSize": 32,
                    "outputFileSize": 14,
                    "completedAt": "2026-12-19T00:00:00.000Z",
                    "downloadUrl": f"http://127.0.0.1:{port}/download/job-123?token=abc",
                },
            )
            return
        if self.path.startswith("/download/job-123"):
            payload = b"protected-data"
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        self._send_json(404, {"error": "not found"})


class SettingsTests(unittest.TestCase):
    def test_defaults_and_presets(self):
        defaults = build_settings()
        self.assertEqual(defaults, DEFAULT_SETTINGS)
        maximum = build_settings(preset="max")
        self.assertEqual(maximum["anti_debug"], "extreme")
        self.assertEqual(maximum["optimization"], "2")
        self.assertTrue(maximum["wif"])
        self.assertTrue(maximum["lower_arith"])
        fast = build_settings(preset="fast")
        self.assertFalse(fast["func_obf"])
        self.assertFalse(fast["whitebox"])
        self.assertEqual(fast["anti_debug"], "none")

    def test_overrides_and_explicit(self):
        settings = build_settings(
            preset="max",
            overrides={"anti_debug": "medium", "lower_arith": "false"},
            explicit={"python_version": "3.12", "optimization": "1", "anti_debug": None},
        )
        self.assertEqual(settings["python_version"], "3.12")
        self.assertEqual(settings["optimization"], "1")
        self.assertEqual(settings["anti_debug"], "medium")
        self.assertFalse(settings["lower_arith"])
        self.assertTrue(settings["wif"])

    def test_validation_errors(self):
        with self.assertRaises(SettingsError):
            build_settings(overrides={"bogus": True})
        with self.assertRaises(SettingsError):
            build_settings(overrides={"anti_debug": "invalid"})
        with self.assertRaises(SettingsError):
            build_settings(overrides={"optimization": "5"})
        with self.assertRaises(SettingsError):
            build_settings(overrides={"zip_pyc": True})
        with self.assertRaises(SettingsError):
            build_settings(overrides={"webhook": "https://example.test/hook"})
        with self.assertRaises(SettingsError):
            build_settings(overrides={"wif": "maybe"})


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.dir = Path(self.temp.name)
        self.config = self.dir / "config.json"
        self.patcher = patch.dict(
            os.environ,
            {
                "NYAMI_CONFIG_FILE": str(self.config),
                "NYAMI_API_KEY": "",
                "NYAMI_BASE_URL": "",
            },
        )
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()
        self.temp.cleanup()

    def test_save_load_clear(self):
        from nyami.config import clear_credentials, load_credentials, save_credentials

        self.assertEqual(load_credentials(), {})
        save_credentials("nyami_test", "https://example.test/")
        self.assertEqual(
            load_credentials(),
            {"api_key": "nyami_test", "base_url": "https://example.test"},
        )
        if os.name != "nt":
            self.assertEqual(self.config.stat().st_mode & 0o077, 0)
        clear_credentials()
        self.assertEqual(load_credentials(), {})
        clear_credentials()

    def test_resolve_precedence(self):
        from nyami.config import resolve_credentials, save_credentials

        save_credentials("saved-key", "https://saved.test")
        self.assertEqual(
            resolve_credentials(None, None, "https://default.test"),
            ("saved-key", "https://saved.test"),
        )
        with patch.dict(
            os.environ,
            {"NYAMI_API_KEY": "env-key", "NYAMI_BASE_URL": "https://env.test/"},
        ):
            self.assertEqual(
                resolve_credentials(None, None, "https://default.test"),
                ("env-key", "https://env.test"),
            )
            self.assertEqual(
                resolve_credentials("arg-key", "https://arg.test/", "https://default.test"),
                ("arg-key", "https://arg.test"),
            )

    def test_invalid_config_raises(self):
        from nyami.config import ConfigError, load_credentials

        self.config.write_text("{not json", encoding="utf-8")
        with self.assertRaises(ConfigError):
            load_credentials()
        self.config.write_text("[]", encoding="utf-8")
        with self.assertRaises(ConfigError):
            load_credentials()


class ExeTests(unittest.TestCase):
    def test_resolve_packager_auto_and_errors(self):
        from nyami.exe import ExeError, resolve_packager

        with patch(
            "nyami.exe._tool_command",
            side_effect=lambda executable, module: ["pyinstaller"] if executable == "pyinstaller" else None,
        ):
            self.assertEqual(resolve_packager("auto"), ("pyinstaller", ["pyinstaller"]))
            self.assertEqual(resolve_packager("pyinstaller"), ("pyinstaller", ["pyinstaller"]))
            with self.assertRaises(ExeError):
                resolve_packager("nuitka")
        with patch("nyami.exe._tool_command", return_value=None):
            with self.assertRaises(ExeError) as context:
                resolve_packager("auto")
        self.assertIn("pip install", context.exception.message)

    def test_tool_command_prefers_current_interpreter_module(self):
        from nyami.exe import _tool_command

        with patch("nyami.exe.importlib.util.find_spec", return_value=object()):
            self.assertEqual(
                _tool_command("pyinstaller", "PyInstaller"),
                [sys.executable, "-m", "PyInstaller"],
            )

    def test_build_executable_pyinstaller_flags(self):
        from nyami.exe import build_executable

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "src.py"
            source.write_text("print('x')\n", encoding="utf-8")
            output_dir = root / "dist"
            commands = []

            def fake_run(command, **kwargs):
                commands.append(command)
                dist = Path(command[command.index("--distpath") + 1])
                name = command[command.index("--name") + 1]
                dist.mkdir(parents=True, exist_ok=True)
                suffix = ".exe" if os.name == "nt" else ""
                (dist / f"{name}{suffix}").write_bytes(b"MZ")
                return SimpleNamespace(returncode=0, stdout="")

            with patch("nyami.exe.subprocess.run", side_effect=fake_run):
                result = build_executable(
                    source,
                    output_dir,
                    name="app",
                    packager="pyinstaller",
                    onefile=True,
                    windowed=True,
                    resolved_packager=("pyinstaller", ["pyinstaller"]),
                )
            self.assertEqual(result["packager"], "pyinstaller")
            self.assertTrue(Path(result["exePath"]).is_file())
            command = commands[0]
            self.assertIn("--onefile", command)
            self.assertIn("--windowed", command)
            self.assertIn("--noconfirm", command)
            self.assertEqual(command[-1], str(source.resolve()))

    def test_build_executable_nuitka_flags_and_failure(self):
        from nyami.exe import ExeError, build_executable

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "src.py"
            source.write_text("print('x')\n", encoding="utf-8")
            output_dir = root / "dist"
            commands = []
            suffix = ".exe" if os.name == "nt" else ""

            def fake_run(command, **kwargs):
                commands.append(command)
                output_dir.mkdir(parents=True, exist_ok=True)
                (output_dir / f"app{suffix}").write_bytes(b"MZ")
                return SimpleNamespace(returncode=0, stdout="")

            with patch("nyami.exe.subprocess.run", side_effect=fake_run):
                result = build_executable(
                    source,
                    output_dir,
                    name="app",
                    packager="nuitka",
                    onefile=False,
                    windowed=True,
                    resolved_packager=("nuitka", ["nuitka"]),
                )
            self.assertEqual(result["packager"], "nuitka")
            command = commands[0]
            self.assertIn("--mode=standalone", command)
            self.assertIn(f"--output-filename=app{suffix}", command)
            self.assertIn(f"--output-dir={output_dir.resolve()}", command)
            if os.name == "nt":
                self.assertIn("--windows-console-mode=disable", command)
            with patch(
                "nyami.exe.subprocess.run",
                return_value=SimpleNamespace(returncode=1, stdout="compiler missing\n"),
            ):
                with self.assertRaises(ExeError) as context:
                    build_executable(
                        source,
                        output_dir,
                        name="app",
                        packager="nuitka",
                        resolved_packager=("nuitka", ["nuitka"]),
                    )
            self.assertIn("exit code 1", context.exception.message)
            self.assertIn("C compiler", context.exception.message)

    def test_build_executable_validation(self):
        from nyami.exe import ExeError, build_executable, normalize_name

        for bad in ("../evil", "a/b", "", "bad name", "trailing."):
            with self.assertRaises(ExeError):
                normalize_name(bad)
        expected = "app" if os.name == "nt" else "app.exe"
        self.assertEqual(normalize_name("app.exe"), expected)
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(ExeError):
                build_executable(
                    Path(temp) / "missing.py",
                    Path(temp) / "dist",
                    resolved_packager=("pyinstaller", ["pyinstaller"]),
                )


class ClientTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeNyamiHandler)
        cls.server.daemon_threads = True
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        FakeNyamiHandler.state = {}
        self.temp = tempfile.TemporaryDirectory()
        self.dir = Path(self.temp.name)
        self.config = self.dir / "config.json"
        self.patcher = patch.dict(
            os.environ,
            {
                "NYAMI_CONFIG_FILE": str(self.config),
                "NYAMI_API_KEY": "",
                "NYAMI_BASE_URL": "",
            },
        )
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
        self.source = self.dir / "script.py"
        self.source.write_text("print('hello')\n", encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def test_protect_round_trip(self):
        client = NyamiClient("test-key", base_url=self.base_url)
        settings = build_settings(overrides={"python_version": "3.12"})
        statuses = []
        result = client.protect(
            self.source,
            settings=settings,
            output_path=self.dir / "out.py",
            poll_interval=0.01,
            timeout=5,
            on_status=lambda name, payload: statuses.append(name),
        )
        self.assertEqual(result["status"], "COMPLETED")
        self.assertEqual(result["jobId"], "job-123")
        self.assertEqual((self.dir / "out.py").read_bytes(), b"protected-data")
        self.assertEqual(result["outputFileSize"], 14)
        self.assertIn("PROCESSING", statuses)
        self.assertIn("COMPLETED", statuses)
        body = FakeNyamiHandler.state["last_body"]
        self.assertIn(b'name="file"; filename="script.py"', body)
        self.assertIn(b'"python_version":"3.12"', body)
        self.assertIn("multipart/form-data; boundary=", FakeNyamiHandler.state["last_content_type"])

    def test_api_error_surfaces_message(self):
        client = NyamiClient("bad-key", base_url=self.base_url)
        with self.assertRaises(NyamiError) as context:
            client.submit(self.source, DEFAULT_SETTINGS)
        self.assertEqual(context.exception.status, 401)
        self.assertIn("Invalid or revoked API key", context.exception.message)

    def test_insufficient_credits_message_has_links(self):
        client = NyamiClient("no-credits", base_url=self.base_url)
        with self.assertRaises(NyamiError) as context:
            client.submit(self.source, DEFAULT_SETTINGS)
        self.assertEqual(context.exception.status, 402)
        self.assertIn("https://www.nyami.cc/pricing", context.exception.message)
        self.assertIn("https://www.nyami.cc/dashboard/redeem", context.exception.message)

    def test_missing_file_and_bad_extension(self):
        client = NyamiClient("test-key", base_url=self.base_url)
        with self.assertRaises(NyamiError):
            client.submit(self.dir / "missing.py", DEFAULT_SETTINGS)
        other = self.dir / "script.txt"
        other.write_text("x", encoding="utf-8")
        with self.assertRaises(NyamiError):
            client.submit(other, DEFAULT_SETTINGS)

    def test_protect_download_progress_and_cancel(self):
        client = NyamiClient("test-key", base_url=self.base_url)
        statuses = []
        progress = []
        output = self.dir / "progress-out.py"
        result = client.protect(
            self.source,
            settings=DEFAULT_SETTINGS,
            output_path=output,
            poll_interval=0.01,
            timeout=5,
            on_status=lambda name, payload: statuses.append(name),
            on_download=lambda downloaded, total: progress.append((downloaded, total)),
        )
        self.assertEqual(result["outputFileSize"], 14)
        self.assertIn("DOWNLOADING", statuses)
        self.assertTrue(progress)
        self.assertEqual(progress[-1], (14, 14))
        with self.assertRaises(NyamiError) as context:
            client.protect(
                self.source,
                settings=DEFAULT_SETTINGS,
                output_path=self.dir / "cancelled.py",
                poll_interval=0.01,
                timeout=5,
                should_cancel=lambda: True,
            )
        self.assertIn("cancelled", context.exception.message.lower())
        self.assertFalse((self.dir / "cancelled.py").exists())
        with self.assertRaises(NyamiError) as download_context:
            client.download(
                f"{self.base_url}/download/job-123",
                self.dir / "cancel-download.py",
                should_cancel=lambda: True,
            )
        self.assertIn("cancelled", download_context.exception.message.lower())
        self.assertFalse((self.dir / "cancel-download.py").exists())

    def test_cli_protect_json_and_default_command(self):
        output = self.dir / "cli-out.py"
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = main(
                [
                    str(self.source),
                    "--base-url",
                    self.base_url,
                    "--api-key",
                    "test-key",
                    "--preset",
                    "max",
                    "--anti-debug",
                    "high",
                    "--set",
                    "lower_arith=false",
                    "--output",
                    str(output),
                    "--poll-interval",
                    "0.01",
                    "--timeout",
                    "5",
                    "--json",
                ]
            )
        self.assertEqual(code, 0)
        parsed = json.loads(stdout.getvalue())
        self.assertEqual(parsed["jobId"], "job-123")
        self.assertEqual(parsed["outputPath"], str(output))
        self.assertTrue(output.exists())
        body = FakeNyamiHandler.state["last_body"].decode("utf-8", errors="replace")
        self.assertIn('"anti_debug":"high"', body)
        self.assertIn('"lower_arith":false', body)
        self.assertIn('"wif":true', body)

    def test_cli_status_and_download(self):
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = main(
                [
                    "status",
                    "job-123",
                    "--base-url",
                    self.base_url,
                    "--api-key",
                    "test-key",
                ]
            )
        self.assertEqual(code, 0)
        self.assertIn("Status: PROCESSING", stdout.getvalue())
        output = self.dir / "downloaded.py"
        stdout = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = main(
                [
                    "download",
                    "job-123",
                    "--base-url",
                    self.base_url,
                    "--api-key",
                    "test-key",
                    "--output",
                    str(output),
                ]
            )
        self.assertEqual(code, 0)
        self.assertEqual(output.read_bytes(), b"protected-data")

    def test_cli_uses_saved_credentials(self):
        from nyami.config import save_credentials

        save_credentials("test-key", self.base_url)
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = main(["status", "job-123"])
        self.assertEqual(code, 0)
        self.assertIn("Status: PROCESSING", stdout.getvalue())

    def test_cli_protect_queue_and_json(self):
        first = self.dir / "first.py"
        second = self.dir / "second.py"
        first.write_text("print('a')\n", encoding="utf-8")
        second.write_text("print('b')\n", encoding="utf-8")
        outdir = self.dir / "out"
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = main(
                [
                    str(first),
                    str(second),
                    "--base-url",
                    self.base_url,
                    "--api-key",
                    "test-key",
                    "--output-dir",
                    str(outdir),
                    "--poll-interval",
                    "0.01",
                    "--timeout",
                    "5",
                    "--json",
                ]
            )
        self.assertEqual(code, 0)
        parsed = json.loads(stdout.getvalue())
        self.assertEqual(len(parsed), 2)
        self.assertEqual(
            {Path(item["outputPath"]).name for item in parsed},
            {"first.protected.py", "second.protected.py"},
        )
        self.assertEqual((outdir / "second.protected.py").read_bytes(), b"protected-data")
        self.assertIn("[1/2] first.py", stderr.getvalue())
        self.assertIn("2 succeeded, 0 failed", stderr.getvalue())

    def test_cli_protect_queue_continues_and_fail_fast(self):
        missing = self.dir / "missing.py"
        good = self.dir / "good.py"
        good.write_text("print('ok')\n", encoding="utf-8")
        outdir = self.dir / "out"
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = main(
                [
                    str(missing),
                    str(good),
                    "--base-url",
                    self.base_url,
                    "--api-key",
                    "test-key",
                    "--output-dir",
                    str(outdir),
                    "--poll-interval",
                    "0.01",
                    "--timeout",
                    "5",
                ]
            )
        self.assertEqual(code, 1)
        self.assertTrue((outdir / "good.protected.py").is_file())
        self.assertIn("[1/2] missing.py: failed:", stderr.getvalue())
        self.assertIn("1 succeeded, 1 failed", stderr.getvalue())
        outdir_stop = self.dir / "out-stop"
        stderr_stop = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(stderr_stop):
            stop_code = main(
                [
                    str(missing),
                    str(good),
                    "--base-url",
                    self.base_url,
                    "--api-key",
                    "test-key",
                    "--output-dir",
                    str(outdir_stop),
                    "--fail-fast",
                    "--poll-interval",
                    "0.01",
                    "--timeout",
                    "5",
                ]
            )
        self.assertEqual(stop_code, 1)
        self.assertFalse((outdir_stop / "good.protected.py").exists())
        self.assertIn("0 succeeded, 1 failed, 1 not attempted", stderr_stop.getvalue())

    def test_cli_protect_queue_validation(self):
        left = self.dir / "left"
        right = self.dir / "right"
        left.mkdir()
        right.mkdir()
        first = left / "same.py"
        second = right / "same.py"
        first.write_text("print('a')\n", encoding="utf-8")
        second.write_text("print('b')\n", encoding="utf-8")
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            code = main(
                [
                    str(first),
                    str(second),
                    "--base-url",
                    self.base_url,
                    "--api-key",
                    "test-key",
                    "--output-dir",
                    str(self.dir / "out"),
                ]
            )
        self.assertEqual(code, 2)
        self.assertIn("both produce output name", stderr.getvalue())
        stderr_output = io.StringIO()
        with redirect_stderr(stderr_output):
            output_code = main(
                [
                    str(first),
                    str(second),
                    "--base-url",
                    self.base_url,
                    "--api-key",
                    "test-key",
                    "--output",
                    str(self.dir / "one.py"),
                ]
            )
        self.assertEqual(output_code, 2)
        self.assertIn("--output can only be used", stderr_output.getvalue())

    def test_cli_exe_flow(self):
        outdir = self.dir / "dist"
        captured = {}

        def fake_build(protected_path, **kwargs):
            protected = Path(protected_path)
            captured["protected"] = protected
            captured["kwargs"] = kwargs
            self.assertTrue(protected.is_file())
            self.assertEqual(protected.read_bytes(), b"protected-data")
            suffix = ".exe" if os.name == "nt" else ""
            exe = Path(kwargs["output_dir"]) / f"{kwargs['name']}{suffix}"
            exe.parent.mkdir(parents=True, exist_ok=True)
            exe.write_bytes(b"MZ")
            return {
                "exePath": str(exe),
                "packager": kwargs["resolved_packager"][0],
                "onefile": kwargs["onefile"],
                "windowed": kwargs["windowed"],
                "exeSize": exe.stat().st_size,
            }

        stdout = io.StringIO()
        stderr = io.StringIO()
        with patch(
            "nyami.cli.resolve_packager", return_value=("pyinstaller", ["pyinstaller"])
        ), patch("nyami.cli.build_executable", side_effect=fake_build):
            with redirect_stdout(stdout), redirect_stderr(stderr):
                code = main(
                    [
                        "exe",
                        str(self.source),
                        "--base-url",
                        self.base_url,
                        "--api-key",
                        "test-key",
                        "--output-dir",
                        str(outdir),
                        "--name",
                        "demo",
                        "--windowed",
                        "--poll-interval",
                        "0.01",
                        "--timeout",
                        "5",
                        "--json",
                    ]
                )
        self.assertEqual(code, 0)
        parsed = json.loads(stdout.getvalue())
        self.assertEqual(parsed["packager"], "pyinstaller")
        self.assertEqual(parsed["outputPath"], parsed["exePath"])
        self.assertTrue(parsed["windowed"])
        self.assertEqual(Path(parsed["exePath"]).read_bytes(), b"MZ")
        self.assertTrue(captured["kwargs"]["onefile"])
        self.assertEqual(captured["kwargs"]["name"], "demo")
        self.assertFalse(captured["protected"].exists())

    def test_cli_exe_requires_packager_before_upload(self):
        from nyami.exe import ExeError

        stdout = io.StringIO()
        stderr = io.StringIO()
        with patch(
            "nyami.cli.resolve_packager",
            side_effect=ExeError(
                "Neither PyInstaller nor Nuitka is available. Install one with: python -m pip install pyinstaller"
            ),
        ):
            with redirect_stdout(stdout), redirect_stderr(stderr):
                code = main(
                    [
                        "exe",
                        str(self.source),
                        "--base-url",
                        self.base_url,
                        "--api-key",
                        "test-key",
                    ]
                )
        self.assertEqual(code, 1)
        self.assertIn("Neither PyInstaller", stderr.getvalue())
        self.assertNotIn("last_body", FakeNyamiHandler.state)

    def test_cli_exe_validation(self):
        second = self.dir / "other.py"
        second.write_text("print('other')\n", encoding="utf-8")
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            code = main(
                [
                    "exe",
                    str(self.source),
                    str(second),
                    "--name",
                    "demo",
                    "--base-url",
                    self.base_url,
                    "--api-key",
                    "test-key",
                ]
            )
        self.assertEqual(code, 2)
        self.assertIn("--name can only be used", stderr.getvalue())
        left = self.dir / "left"
        right = self.dir / "right"
        left.mkdir()
        right.mkdir()
        first = left / "same.py"
        other = right / "same.py"
        first.write_text("print('a')\n", encoding="utf-8")
        other.write_text("print('b')\n", encoding="utf-8")
        collision_stderr = io.StringIO()
        with redirect_stderr(collision_stderr):
            collision_code = main(
                [
                    "exe",
                    str(first),
                    str(other),
                    "--base-url",
                    self.base_url,
                    "--api-key",
                    "test-key",
                ]
            )
        self.assertEqual(collision_code, 2)
        self.assertIn("both produce output name", collision_stderr.getvalue())

    def test_cli_invalid_setting_returns_two(self):
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            code = main(
                [
                    "protect",
                    str(self.source),
                    "--set",
                    "unknown_key=1",
                    "--api-key",
                    "test-key",
                ]
            )
        self.assertEqual(code, 2)
        self.assertIn("Unknown setting", stderr.getvalue())

    def test_cli_tui_requires_interactive_terminal(self):
        stderr = io.StringIO()
        with patch.object(cli_module, "_is_interactive", return_value=False):
            with redirect_stderr(stderr):
                code = main(["tui"])
        self.assertEqual(code, 2)
        self.assertIn("interactive terminal", stderr.getvalue())
        stdout = io.StringIO()
        with patch.object(cli_module, "_is_interactive", return_value=False):
            with redirect_stdout(stdout), redirect_stderr(io.StringIO()):
                code = main([])
        self.assertEqual(code, 2)
        self.assertIn("usage: nyami", stdout.getvalue())


class TuiTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeNyamiHandler)
        cls.server.daemon_threads = True
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        FakeNyamiHandler.state = {}
        self.temp = tempfile.TemporaryDirectory()
        self.dir = Path(self.temp.name)
        self.config_file = self.dir / "config.json"
        self.patcher = patch.dict(
            os.environ,
            {
                "NYAMI_CONFIG_FILE": str(self.config_file),
                "NYAMI_API_KEY": "",
                "NYAMI_BASE_URL": "",
            },
        )
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
        self.source = self.dir / "script.py"
        self.source.write_text("print('hello')\n", encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    async def _wait_until(self, pilot, predicate, timeout=5):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return
            await pilot.pause(0.05)
        self.fail("Timed out waiting for TUI state")

    async def test_tui_protect_flow(self):
        from textual.widgets import Input, ProgressBar, Static

        from nyami.tui import BuildScreen, NyamiApp

        output = self.dir / "tui-out.py"
        app = NyamiApp(
            api_key="test-key",
            base_url=self.base_url,
            poll_interval=0.01,
            timeout=5,
        )
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            app.screen.query_one("#file-path", Input).value = str(self.source)
            app.screen.query_one("#output-path", Input).value = str(output)
            self.assertTrue(await pilot.click("#protect-button"))
            await pilot.pause()
            self.assertIsInstance(app.screen, BuildScreen)
            await self._wait_until(
                pilot,
                lambda: "hidden" not in app.screen.query_one("#result-card").classes,
            )
            self.assertEqual(output.read_bytes(), b"protected-data")
            self.assertEqual(app.screen.query_one("#build-progress", ProgressBar).progress, 100)
            self.assertIn("build complete", str(app.screen.query_one("#stage-title", Static).render()))
            self.assertIn("done", str(app.screen.query_one("#stage-steps", Static).render()))
            self.assertIn("hidden", app.screen.query_one("#cancel-build").classes)
            body = FakeNyamiHandler.state["last_body"].decode("utf-8", errors="replace")
            self.assertIn('"optimization":"1"', body)
            self.assertIn('"anti_debug":"none"', body)

    async def test_tui_settings_presets_and_connection(self):
        from textual.widgets import Button, Checkbox, Input, Static

        from nyami.tui import ApiKeyScreen, NyamiApp, SettingsScreen

        app = NyamiApp(api_key="test-key", base_url="https://www.nyami.cc")
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            self.assertEqual(app.theme, "nyami-mono")
            app.screen.query_one("#open-settings", Button).press()
            await pilot.pause(0.3)
            self.assertIsInstance(app.screen, SettingsScreen)
            app.screen.query_one("#sw-wif", Checkbox).value = True
            app.screen.query_one("#settings-save", Button).press()
            await pilot.pause(0.3)
            self.assertEqual(app.screen.overrides, {"wif": True})
            app.screen.query_one("#preset-max", Button).press()
            await pilot.pause(0.2)
            self.assertEqual(app.screen.preset, "max")
            self.assertEqual(app.screen.overrides, {})
            self.assertEqual(app.screen.query_one("#optimization").value, "2")
            self.assertEqual(app.screen.query_one("#anti-debug").value, "extreme")
            app.screen.query_one("#open-api-key", Button).press()
            await pilot.pause(0.3)
            self.assertIsInstance(app.screen, ApiKeyScreen)
            app.screen.query_one("#connection-url", Input).value = "not-a-url"
            app.screen.query_one("#connection-save", Button).press()
            await pilot.pause(0.1)
            self.assertIn(
                "http",
                str(app.screen.query_one("#connection-error", Static).render()),
            )
            app.screen.query_one("#connection-url", Input).value = "https://example.test"
            app.screen.query_one("#connection-key", Input).value = "new-key"
            app.screen.query_one("#connection-save", Button).press()
            await pilot.pause(0.3)
            self.assertEqual(app.api_key, "new-key")
            self.assertEqual(app.base_url, "https://example.test")

    async def test_tui_saves_and_clears_api_key(self):
        from textual.widgets import Button, Checkbox, Input

        from nyami.tui import NyamiApp

        app = NyamiApp()
        self.assertIsNone(app.api_key)
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            app.screen.query_one("#open-api-key", Button).press()
            await pilot.pause(0.3)
            app.screen.query_one("#connection-key", Input).value = "saved-key"
            app.screen.query_one("#connection-url", Input).value = "https://saved.example/"
            app.screen.query_one("#connection-save", Button).press()
            await pilot.pause(0.3)
        self.assertEqual(
            json.loads(self.config_file.read_text(encoding="utf-8")),
            {"api_key": "saved-key", "base_url": "https://saved.example"},
        )
        if os.name != "nt":
            self.assertEqual(self.config_file.stat().st_mode & 0o077, 0)
        reloaded = NyamiApp()
        self.assertEqual(reloaded.api_key, "saved-key")
        self.assertEqual(reloaded.base_url, "https://saved.example")
        async with reloaded.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            reloaded.screen.query_one("#open-api-key", Button).press()
            await pilot.pause(0.3)
            self.assertTrue(reloaded.screen.query_one("#connection-remember", Checkbox).value)
            reloaded.screen.query_one("#connection-remember", Checkbox).value = False
            reloaded.screen.query_one("#connection-save", Button).press()
            await pilot.pause(0.3)
        self.assertFalse(self.config_file.exists())
        cleared = NyamiApp()
        self.assertIsNone(cleared.api_key)
        self.assertEqual(cleared.base_url, "https://www.nyami.cc")

    async def test_tui_job_lookup_and_download(self):
        from textual.widgets import Button, Input, Static

        from nyami.tui import NyamiApp

        output = self.dir / "job-out.py"
        app = NyamiApp(api_key="test-key", base_url=self.base_url, poll_interval=0.01, timeout=5)
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            app.screen.query_one("#open-job", Button).press()
            await pilot.pause(0.3)
            app.screen.query_one("#job-id-input", Input).value = "job-123"
            app.screen.query_one("#job-fetch", Button).press()
            await self._wait_until(
                pilot,
                lambda: "hidden" in app.screen.query_one("#job-spinner").classes
                and not app.screen.query_one("#job-fetch", Button).disabled
                and app.screen.job is not None,
            )
            self.assertEqual(app.screen.job["status"], "PROCESSING")
            self.assertIn("PROCESSING", app.export_screenshot())
            app.screen.query_one("#job-fetch", Button).press()
            await self._wait_until(
                pilot,
                lambda: "hidden" in app.screen.query_one("#job-spinner").classes
                and "hidden" not in app.screen.query_one("#job-output-row").classes,
            )
            self.assertEqual(app.screen.job["status"], "COMPLETED")
            self.assertIn("COMPLETED", app.export_screenshot())
            app.screen.query_one("#job-output", Input).value = str(output)
            app.screen.query_one("#job-download", Button).press()
            await self._wait_until(
                pilot,
                lambda: "hidden" not in app.screen.query_one("#job-download-result").classes,
            )
            self.assertEqual(output.read_bytes(), b"protected-data")


if __name__ == "__main__":
    unittest.main()
