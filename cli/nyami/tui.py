from __future__ import annotations

import hashlib
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlsplit

from rich.markup import escape
from rich.table import Table
from rich.text import Text
from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen, Screen
from textual.theme import Theme
from textual.widgets import (
    Button,
    Checkbox,
    Input,
    LoadingIndicator,
    ProgressBar,
    RichLog,
    Select,
    Static,
)

from . import __version__
from .client import DEFAULT_BASE_URL, MAX_FILE_SIZE, NyamiClient, NyamiError
from .config import (
    ConfigError,
    clear_credentials,
    resolve_credentials,
    save_credentials,
)
from .settings import (
    ANTI_DEBUG_VALUES,
    DEFAULT_SETTINGS,
    OPTIMIZATION_VALUES,
    PRESETS,
    PYTHON_VALUES,
    SettingsError,
    build_settings,
)

CORE_KEYS = {"python_version", "optimization", "anti_debug"}

MONO_THEME = Theme(
    name="nyami-mono",
    primary="#e5e5e5",
    secondary="#a3a3a3",
    warning="#c4c4c4",
    error="#f5f5f5",
    success="#ffffff",
    accent="#d4d4d4",
    foreground="#e5e5e5",
    background="#0b0b0b",
    surface="#121212",
    panel="#1a1a1a",
    boost="#222222",
    dark=True,
)

PRESET_DESCRIPTIONS = {
    "default": "function obfuscation, variable renaming, mixed format, whitebox, lowering",
    "fast": "no function obfuscation, whitebox, mixed format, or anti-debug",
    "max": "wrap in function, extreme anti-debug, kill on detection, driver checks, optimization 2, all lowering",
}

BOOLEAN_FIELD_GROUPS = [
    (
        "protection",
        "protection",
        [
            ("func_obf", "function obfuscation"),
            ("lite_fobf", "lite function obfuscation"),
            ("var_renaming", "variable renaming"),
            ("mixed_format", "mixed format"),
            ("whitebox", "whitebox"),
            ("wif", "wrap in function"),
            ("rename_public_api", "rename public api"),
            ("pytoc", "py to c"),
        ],
    ),
    (
        "hardening",
        "hardening",
        [
            ("anti_debug_native", "native anti-debug"),
            ("kod", "kill on detection"),
            ("drv", "driver detection"),
            ("debug", "debug mode"),
        ],
    ),
    (
        "packaging",
        "packaging",
        [
            ("zip_light", "light archive"),
            ("zip_pyc", "compiled archive"),
            ("no_console", "no console"),
            ("pyinstaller", "pyinstaller output"),
            ("windows_target", "windows target"),
        ],
    ),
    (
        "lowering",
        "lowering",
        [
            ("lower_io", "i/o lowering"),
            ("lower_scalar", "scalar lowering"),
            ("lower_str", "string lowering"),
            ("lower_container", "container lowering"),
            ("lower_service", "service lowering"),
            ("lower_protocol", "protocol lowering"),
            ("lower_functions", "function lowering"),
            ("lower_import", "import lowering"),
            ("lower_fusion", "fusion lowering"),
            ("lower_arith", "arithmetic lowering"),
            ("lower_truth", "truth lowering"),
            ("lower_slice", "slice lowering"),
            ("lower_format", "format lowering"),
            ("lower_augassign", "aug assign lowering"),
        ],
    ),
]

STRING_FIELDS = [
    ("hwid", "hwid lock", False),
    ("trial_time", "trial duration", False),
    ("icon", "icon path", False),
    ("webhook", "webhook url", False),
    ("webhook_provision_secret", "webhook secret (16+ chars)", True),
]

TAB_ORDER = [
    ("protection", "protection"),
    ("hardening", "hardening"),
    ("packaging", "packaging"),
    ("lowering", "lowering"),
    ("fields", "fields"),
]

BOOLEAN_FIELD_KEYS = [key for _, _, fields in BOOLEAN_FIELD_GROUPS for key, _ in fields]
STRING_FIELD_KEYS = [key for key, _, _ in STRING_FIELDS]

APP_CSS = """
Screen {
    background: #0b0b0b;
    color: #d4d4d4;
}
.topbar {
    height: 1;
    background: #151515;
    padding: 0 1;
    layout: horizontal;
    align-vertical: middle;
}
.brand {
    width: 1fr;
    content-align: left middle;
}
.topbar-status {
    width: auto;
    content-align: right middle;
}
.hidden {
    display: none;
}
#home-body {
    height: 1fr;
    padding: 0 1;
}
#build-body {
    height: 1fr;
    padding: 0 1;
}
#job-body {
    height: 1fr;
    padding: 0 1;
}
.hint {
    width: auto;
    height: 1;
    color: #6f6f6f;
    padding: 0 1;
}
.hint-line {
    height: 1;
    color: #8a8a8a;
    padding: 0 1;
}
.card {
    background: #121212;
    border: round #2a2a2a;
    padding: 0 1;
    height: auto;
}
.summary {
    height: 1fr;
    color: #bdbdbd;
}
.card-title {
    height: 1;
    text-style: bold;
    color: #f5f5f5;
}
.banner {
    height: auto;
    padding: 0 1;
}
.banner.error {
    background: #242424;
    color: #f5f5f5;
}
.banner.success {
    background: #1f1f1f;
    color: #f5f5f5;
}
Input {
    background: #0f0f0f;
    border: tall #2e2e2e;
    color: #e5e5e5;
}
Input:focus {
    border: tall #e5e5e5;
}
Select {
    height: 3;
    background: #0f0f0f;
    color: #e5e5e5;
}
SelectCurrent {
    background: #0f0f0f;
    color: #e5e5e5;
    border: tall #2e2e2e;
    padding: 0 1;
}
Select:focus > SelectCurrent {
    border: tall #e5e5e5;
}
Button {
    height: 1;
    min-height: 1;
    min-width: 0;
    border: none;
    background: #1e1e1e;
    color: #d4d4d4;
    text-style: none;
}
Button.-textual-compact {
    height: 1;
    border: none;
}
Button:hover {
    background: #2c2c2c;
    color: #ffffff;
}
Button:focus {
    background: #333333;
    color: #ffffff;
}
Button.-primary {
    background: #f5f5f5;
    color: #0b0b0b;
    text-style: bold;
}
Button.-primary:hover {
    background: #ffffff;
    color: #0b0b0b;
}
Button.-primary:focus {
    background: #ffffff;
    color: #0b0b0b;
}
Button.-success {
    background: #d4d4d4;
    color: #0b0b0b;
    text-style: bold;
}
Button.-success:hover {
    background: #ffffff;
    color: #0b0b0b;
}
Button.-success:focus {
    background: #ffffff;
    color: #0b0b0b;
}
Button.-error {
    background: #2b2b2b;
    color: #f5f5f5;
}
Button.-error:hover {
    background: #3a3a3a;
    color: #ffffff;
}
Button.-error:focus {
    background: #3a3a3a;
    color: #ffffff;
}
.pick-button {
    width: 6;
    height: 1;
    min-height: 1;
    min-width: 0;
    border: none;
    background: #1e1e1e;
    color: #d4d4d4;
    margin-left: 1;
    text-style: none;
}
.pick-button:hover {
    background: #2c2c2c;
    color: #ffffff;
}
.pick-button:focus {
    background: #333333;
    color: #ffffff;
}
#home-columns {
    height: 1fr;
    layout: horizontal;
    margin-top: 1;
}
#left-card {
    width: 1fr;
    height: 100%;
    margin-right: 1;
}
#right-card {
    width: 1fr;
    height: 100%;
}
.form-row {
    height: 3;
    layout: horizontal;
    align-vertical: middle;
}
.row-label {
    width: 10;
    height: 1;
    color: #8a8a8a;
}
.form-row Input {
    width: 1fr;
}
.form-row Select {
    width: 1fr;
}
.preset-row {
    width: 1fr;
    height: 3;
    layout: horizontal;
    align-vertical: middle;
    align-horizontal: center;
}
.preset-button {
    width: auto;
    margin-right: 1;
}
#preset-max {
    margin-right: 0;
}
.preset-button.selected {
    background: #f5f5f5;
    color: #0b0b0b;
    text-style: bold;
}
.preset-button.selected:hover {
    background: #ffffff;
    color: #0b0b0b;
}
.preset-button.selected:focus {
    background: #ffffff;
    color: #0b0b0b;
}
#action-row {
    dock: bottom;
    height: 2;
    background: #111111;
    border-top: solid #242424;
    padding: 0 1;
    layout: horizontal;
    align-vertical: middle;
    align-horizontal: center;
}
#protect-button {
    width: auto;
    margin-right: 1;
}
#open-job {
    width: auto;
    margin-right: 1;
}
#open-settings {
    width: auto;
    margin-right: 1;
}
#open-api-key {
    width: auto;
    margin-right: 1;
}
#quit-button {
    width: auto;
    margin-right: 0;
}
#progress-card {
    height: auto;
    margin-top: 1;
}
#progress-header {
    height: 1;
    layout: horizontal;
    align-vertical: middle;
}
#build-spinner {
    width: 8;
    height: 1;
    color: #e5e5e5;
    margin-right: 1;
}
.stage-title {
    width: auto;
    height: 1;
    color: #ffffff;
    text-style: bold;
    padding-right: 1;
}
.stage-detail {
    width: 1fr;
    height: 1;
    color: #8a8a8a;
}
.elapsed {
    width: auto;
    height: 1;
    color: #d4d4d4;
    text-style: bold;
}
ProgressBar {
    width: 1fr;
    height: 1;
    margin: 0;
}
ProgressBar Bar {
    width: 1fr;
}
ProgressBar Bar > .bar--bar {
    color: #e5e5e5;
    background: #2e2e2e;
}
ProgressBar Bar > .bar--complete {
    color: #ffffff;
    background: #2e2e2e;
}
ProgressBar #percentage {
    color: #8a8a8a;
    width: 5;
}
.steps {
    height: 1;
    color: #6f6f6f;
}
#log-card {
    height: 1fr;
    margin-top: 1;
}
#build-log {
    height: 1fr;
    background: #0e0e0e;
    padding: 0 1;
}
#build-error {
    margin-top: 1;
}
#result-card {
    height: 1fr;
    margin-top: 1;
}
.result-details {
    height: 1fr;
    color: #d4d4d4;
}
#build-actions {
    dock: bottom;
    height: 2;
    background: #111111;
    border-top: solid #242424;
    padding: 0 1;
    layout: horizontal;
    align-vertical: middle;
    align-horizontal: center;
}
#cancel-build {
    width: auto;
    margin-right: 0;
}
#protect-another {
    width: auto;
    margin-right: 1;
}
#build-back {
    width: auto;
    margin-right: 1;
}
#quit-build {
    width: auto;
    margin-right: 0;
}
#job-input-row {
    height: 3;
    layout: horizontal;
    align-vertical: middle;
    margin-top: 1;
}
#job-input-row Input {
    width: 1fr;
}
#job-fetch {
    width: 10;
    margin-left: 1;
}
#job-spinner {
    width: 8;
    height: 1;
    color: #e5e5e5;
}
#job-result-card {
    height: 1fr;
    margin-top: 1;
}
.job-result {
    height: 1fr;
}
#job-output-row {
    height: 3;
    layout: horizontal;
    align-vertical: middle;
    margin-top: 1;
}
#job-output-row Input {
    width: 1fr;
}
#job-download {
    width: 12;
    margin-left: 1;
}
#job-actions {
    dock: bottom;
    height: 2;
    background: #111111;
    border-top: solid #242424;
    padding: 0 1;
    layout: horizontal;
    align-vertical: middle;
    align-horizontal: center;
}
#job-back {
    width: auto;
    margin-right: 0;
}
SettingsScreen {
    align: center middle;
    background: #050505 88%;
}
ApiKeyScreen {
    align: center middle;
    background: #050505 88%;
}
FilePickerScreen {
    align: center middle;
    background: #050505 88%;
}
#settings-dialog {
    width: 92%;
    height: auto;
    background: #121212;
    border: round #2a2a2a;
    padding: 1 2;
}
#connection-dialog {
    width: 70%;
    height: auto;
    background: #121212;
    border: round #2a2a2a;
    padding: 1 2;
}
#picker-dialog {
    width: 70%;
    height: auto;
    background: #121212;
    border: round #2a2a2a;
    padding: 1 2;
}
.modal-title {
    height: 1;
    color: #ffffff;
    text-style: bold;
}
#settings-tabs {
    height: 1;
    layout: horizontal;
    align-horizontal: center;
    margin-top: 1;
}
.settings-tab {
    width: auto;
    height: 1;
    min-height: 1;
    border: none;
    background: #1c1c1c;
    color: #8a8a8a;
    padding: 0 1;
    margin-right: 1;
    text-style: none;
}
#tab-fields {
    margin-right: 0;
}
.settings-tab:hover {
    background: #2c2c2c;
    border: none;
    color: #ffffff;
}
.settings-tab:focus {
    background: #333333;
    border: none;
    color: #ffffff;
}
.settings-tab.selected {
    background: #f5f5f5;
    border: none;
    color: #0b0b0b;
    text-style: bold;
}
.settings-tab.selected:hover {
    background: #ffffff;
    border: none;
    color: #0b0b0b;
}
.settings-page {
    height: auto;
    margin-top: 1;
}
.toggle-row {
    height: 1;
    layout: horizontal;
}
.toggle-item {
    width: 1fr;
    height: 1;
}
Checkbox {
    background: transparent;
    color: #d4d4d4;
    height: 1;
    padding: 0;
}
Checkbox:focus {
    background: #262626;
    color: #ffffff;
}
Checkbox.-on {
    color: #f5f5f5;
}
.field-row {
    height: 4;
    layout: horizontal;
}
.field-box {
    width: 1fr;
    height: 4;
    margin-right: 1;
}
.field-box Input {
    width: 1fr;
}
.dialog-row {
    height: 3;
    layout: horizontal;
    align-vertical: middle;
}
.dialog-label {
    width: 10;
    height: 1;
    color: #8a8a8a;
}
.dialog-row Input {
    width: 1fr;
}
.modal-actions {
    height: 1;
    layout: horizontal;
    margin-top: 1;
}
.modal-actions Button {
    width: 1fr;
    margin-right: 1;
}
#connection-cancel {
    margin-right: 0;
}
#connection-remember {
    height: 1;
    margin-top: 1;
}
#settings-cancel {
    margin-right: 0;
}
#picker-cancel {
    margin-right: 0;
}
"""


def format_bytes(value: Any) -> str:
    if not isinstance(value, (int, float)) or isinstance(value, bool) or value < 0:
        return "unknown"
    size = float(value)
    if size < 1024:
        return f"{int(size)} B"
    for unit in ("KB", "MB", "GB"):
        size /= 1024.0
        if size < 1024 or unit == "GB":
            return f"{size:.1f} {unit}"
    return f"{size:.1f} GB"


def format_duration(seconds: float) -> str:
    return f"{max(0.0, seconds):.1f}s"


def sha256_file(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def brand_markup() -> str:
    return f"[bold #f5f5f5]nyami[/] [#525252]{escape(__version__)}[/]"


def connection_markup(api_key: str | None, base_url: str) -> str:
    if api_key:
        key_status = "[#d4d4d4]api key set[/]"
    else:
        key_status = "[#6f6f6f]no api key[/]"
    return f"{key_status}  [#525252]·[/]  [#8a8a8a]{escape(base_url)}[/]"


def build_steps_markup(stage: str, failed: bool) -> str:
    steps = [
        ("upload", "upload"),
        ("queue", "queue"),
        ("build", "build"),
        ("download", "download"),
        ("done", "done"),
    ]
    keys = [key for key, _ in steps]
    current_index = keys.index(stage) if stage in keys else 0
    active_index = len(steps) if stage == "done" else current_index
    parts = []
    for index, (key, label) in enumerate(steps):
        if stage == "done" or index < active_index:
            parts.append(f"[bold #f5f5f5]✓ {label}[/]")
        elif index == active_index:
            if failed:
                parts.append(f"[bold #ffffff]× {label}[/]")
            else:
                parts.append(f"[bold #d4d4d4]● {label}[/]")
        else:
            parts.append(f"[#555555]○ {label}[/]")
    return "  ".join(parts)


def settings_summary_markup(settings: dict[str, Any]) -> str:
    group_totals = {
        page: [key for key, _ in fields] for page, _, fields in BOOLEAN_FIELD_GROUPS
    }
    module_keys = group_totals["protection"] + group_totals["hardening"]
    lowering_keys = group_totals["lowering"]
    packaging_keys = group_totals["packaging"]
    modules_on = sum(1 for key in module_keys if settings.get(key))
    lowering_on = sum(1 for key in lowering_keys if settings.get(key))
    packaging_on = sum(1 for key in packaging_keys if settings.get(key))
    return (
        f"[#6f6f6f]python[/] {escape(str(settings['python_version']))}  "
        f"[#6f6f6f]opt[/] {escape(str(settings['optimization']))}\n"
        f"[#6f6f6f]anti-debug[/] {escape(str(settings['anti_debug']))}\n"
        f"[#6f6f6f]modules[/] {modules_on}/{len(module_keys)}  "
        f"[#6f6f6f]lowering[/] {lowering_on}/{len(lowering_keys)}\n"
        f"[#6f6f6f]packaging[/] {packaging_on}/{len(packaging_keys)}"
    )


def topbar_status_for_job(job_id: str | None, stage: str) -> str:
    if job_id:
        return f"[#8a8a8a]job[/] [#f5f5f5]{escape(job_id)}[/] [#525252]·[/] [#8a8a8a]{escape(stage)}[/]"
    return f"[#8a8a8a]{escape(stage)}[/]"


def result_table(result: dict[str, Any], elapsed: float) -> Table:
    table = Table.grid(padding=(0, 1))
    table.add_column(style="bold #f5f5f5", no_wrap=True)
    table.add_column(style="#d4d4d4", no_wrap=True, overflow="ellipsis")
    table.add_row("job", str(result.get("jobId", "")))
    table.add_row(
        "input",
        f"{result.get('inputFileName', '')}  ({format_bytes(result.get('inputFileSize'))})",
    )
    table.add_row("output", str(result.get("outputPath", "")))
    table.add_row("size", format_bytes(result.get("outputFileSize")))
    table.add_row("time", format_duration(elapsed))
    if result.get("sha256"):
        table.add_row("sha256", str(result["sha256"]))
    return table


def job_table(job: dict[str, Any]) -> Table:
    table = Table.grid(padding=(0, 1))
    table.add_column(style="bold #f5f5f5", no_wrap=True)
    table.add_column(style="#d4d4d4", no_wrap=True, overflow="ellipsis")
    table.add_row("job", str(job.get("jobId", "")))
    status = str(job.get("status", "UNKNOWN"))
    status_style = {
        "COMPLETED": "bold #ffffff",
        "FAILED": "bold #f5f5f5",
        "PROCESSING": "#d4d4d4",
        "PENDING": "#a3a3a3",
    }.get(status, "#d4d4d4")
    table.add_row("status", Text(status, style=status_style))
    if job.get("inputFileName"):
        table.add_row(
            "input",
            f"{job.get('inputFileName')}  ({format_bytes(job.get('inputFileSize'))})",
        )
    if job.get("outputFileSize") is not None:
        table.add_row("size", format_bytes(job.get("outputFileSize")))
    if job.get("errorMessage"):
        table.add_row("error", Text(str(job.get("errorMessage")), style="bold #f5f5f5"))
    if job.get("downloadUrl"):
        table.add_row("download", Text("ready", style="bold #ffffff"))
    return table


@dataclass
class BuildRequest:
    file_path: str
    output_path: str | None
    settings: dict[str, Any]
    api_key: str
    base_url: str


class FilePickerScreen(ModalScreen):
    BINDINGS = [Binding("escape", "cancel", "cancel")]

    def __init__(self) -> None:
        super().__init__(id="file-picker-screen")
        self.files = self._python_files()

    def _python_files(self) -> list[tuple[str, str]]:
        try:
            entries = sorted(
                path.name
                for path in Path.cwd().iterdir()
                if path.is_file() and path.suffix == ".py"
            )
        except OSError:
            entries = []
        return [(name, name) for name in entries[:200]]

    def compose(self) -> ComposeResult:
        with Vertical(id="picker-dialog"):
            yield Static("pick a python file", classes="modal-title")
            yield Static(f"folder: {escape(str(Path.cwd()))}", classes="hint")
            yield Static("", id="picker-error", classes="banner error hidden")
            if self.files:
                yield Select(
                    self.files,
                    prompt="choose a .py file",
                    allow_blank=True,
                    id="picker-select",
                )
            else:
                yield Static(
                    "no .py files in this folder. type a path on the home screen instead.",
                    classes="hint-line",
                )
            with Horizontal(classes="modal-actions"):
                yield Button("open", variant="primary", id="picker-open")
                yield Button("cancel", id="picker-cancel")

    def _show_error(self, message: str) -> None:
        banner = self.query_one("#picker-error", Static)
        banner.update(escape(message))
        banner.set_class(not message, "hidden")

    def _open(self) -> None:
        if not self.files:
            self._show_error("No .py files are available in this folder.")
            return
        selected = self.query_one("#picker-select", Select).value
        if not isinstance(selected, str) or not selected:
            self._show_error("Choose a .py file before opening.")
            return
        self.dismiss(str((Path.cwd() / selected).resolve()))

    @on(Button.Pressed, "#picker-open")
    def _open_pressed(self) -> None:
        self._open()

    @on(Button.Pressed, "#picker-cancel")
    def _cancel_pressed(self) -> None:
        self.dismiss(None)

    def action_cancel(self) -> None:
        self.dismiss(None)


class ApiKeyScreen(ModalScreen):
    BINDINGS = [Binding("escape", "cancel", "cancel")]

    def __init__(self, current_key: str | None, base_url: str) -> None:
        super().__init__(id="api-key-screen")
        self.current_key = current_key
        self.base_url = base_url

    def compose(self) -> ComposeResult:
        placeholder = "leave blank to keep current key" if self.current_key else "nyami_..."
        with Vertical(id="connection-dialog"):
            yield Static("connection", classes="modal-title")
            yield Static("keys saved on this machine are stored in plain text.", classes="hint")
            yield Static("", id="connection-error", classes="banner error hidden")
            with Horizontal(classes="dialog-row"):
                yield Static("api key", classes="dialog-label")
                yield Input(password=True, placeholder=placeholder, id="connection-key")
            with Horizontal(classes="dialog-row"):
                yield Static("base url", classes="dialog-label")
                yield Input(value=self.base_url, id="connection-url")
            yield Checkbox(
                "remember on this machine",
                value=True,
                compact=True,
                id="connection-remember",
            )
            with Horizontal(classes="modal-actions"):
                yield Button("save", variant="primary", id="connection-save")
                yield Button("cancel", id="connection-cancel")

    def on_mount(self) -> None:
        self.query_one("#connection-key", Input).focus()

    def _show_error(self, message: str) -> None:
        banner = self.query_one("#connection-error", Static)
        banner.update(escape(message))
        banner.set_class(not message, "hidden")

    def _save(self) -> None:
        typed_key = self.query_one("#connection-key", Input).value.strip()
        api_key = typed_key or (self.current_key or "")
        if not api_key:
            self._show_error(
                "Enter an API key. Create one at https://www.nyami.cc/dashboard/api-keys on an API plan."
            )
            return
        base_url = self.query_one("#connection-url", Input).value.strip().rstrip("/")
        parsed = urlsplit(base_url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            self._show_error("Base URL must start with http:// or https:// and include a host.")
            return
        remember = self.query_one("#connection-remember", Checkbox).value
        try:
            if remember:
                save_credentials(api_key, base_url)
            else:
                clear_credentials()
        except ConfigError as error:
            self._show_error(error.message)
            return
        self.dismiss({"api_key": api_key, "base_url": base_url})

    @on(Button.Pressed, "#connection-save")
    def _save_pressed(self) -> None:
        self._save()

    @on(Button.Pressed, "#connection-cancel")
    def _cancel_pressed(self) -> None:
        self.dismiss(None)

    @on(Input.Submitted, "#connection-key")
    def _key_submitted(self) -> None:
        self._save()

    @on(Input.Submitted, "#connection-url")
    def _url_submitted(self) -> None:
        self._save()

    def action_cancel(self) -> None:
        self.dismiss(None)


class SettingsScreen(ModalScreen):
    BINDINGS = [Binding("escape", "cancel", "cancel")]

    def __init__(self, values: dict[str, Any], preset: str, core: dict[str, str]) -> None:
        super().__init__(id="settings-screen")
        self.values = dict(values)
        self.preset = preset
        self.core = dict(core)
        self.page = "protection"

    def _toggle_page(self, title: str, fields: list[tuple[str, str]], hidden: bool) -> ComposeResult:
        page_id = f"page-{title}"
        classes = "settings-page hidden" if hidden else "settings-page"
        with Vertical(id=page_id, classes=classes):
            for index in range(0, len(fields), 2):
                with Horizontal(classes="toggle-row"):
                    for key, label in fields[index : index + 2]:
                        yield Checkbox(
                            label,
                            value=bool(self.values.get(key, DEFAULT_SETTINGS[key])),
                            compact=True,
                            id=f"sw-{key}",
                            classes="toggle-item",
                        )

    def _fields_page(self) -> ComposeResult:
        with Vertical(id="page-fields", classes="settings-page hidden"):
            for index in range(0, len(STRING_FIELDS), 3):
                with Horizontal(classes="field-row"):
                    for key, label, secret in STRING_FIELDS[index : index + 3]:
                        with Vertical(classes="field-box"):
                            yield Static(label, classes="field-label")
                            yield Input(
                                value=str(self.values.get(key, "")),
                                password=secret,
                                id=f"in-{key}",
                            )

    def compose(self) -> ComposeResult:
        with Vertical(id="settings-dialog"):
            yield Static("advanced settings", classes="modal-title")
            with Horizontal(id="settings-tabs"):
                for page, label in TAB_ORDER:
                    classes = "settings-tab selected" if page == self.page else "settings-tab"
                    yield Button(label, compact=True, flat=True, id=f"tab-{page}", classes=classes)
            yield Static("", id="settings-error", classes="banner error hidden")
            for page, _, fields in BOOLEAN_FIELD_GROUPS:
                yield from self._toggle_page(page, fields, page != self.page)
            yield from self._fields_page()
            with Horizontal(classes="modal-actions"):
                yield Button("save settings", variant="primary", id="settings-save")
                yield Button("cancel", id="settings-cancel")

    def _show_error(self, message: str) -> None:
        banner = self.query_one("#settings-error", Static)
        banner.update(escape(message))
        banner.set_class(not message, "hidden")

    def _show_page(self, page: str) -> None:
        if page == self.page:
            return
        self.page = page
        for name, _ in TAB_ORDER:
            self.query_one(f"#page-{name}").set_class(name != page, "hidden")
            self.query_one(f"#tab-{name}", Button).set_class(name == page, "selected")
        self._show_error("")

    def _collect(self) -> dict[str, Any]:
        edited = {key: value for key, value in self.values.items() if key not in CORE_KEYS}
        for key in BOOLEAN_FIELD_KEYS:
            edited[key] = self.query_one(f"#sw-{key}", Checkbox).value
        for key in STRING_FIELD_KEYS:
            edited[key] = self.query_one(f"#in-{key}", Input).value.strip()
        return edited

    def _save(self) -> None:
        edited = self._collect()
        try:
            build_settings(preset=self.preset, overrides=edited, explicit=self.core)
        except SettingsError as error:
            self._show_error(str(error))
            return
        self.dismiss(edited)

    @on(Button.Pressed, ".settings-tab")
    def _tab_pressed(self, event: Button.Pressed) -> None:
        button_id = event.button.id or ""
        if button_id.startswith("tab-"):
            self._show_page(button_id.split("-", 1)[1])

    @on(Button.Pressed, "#settings-save")
    def _save_pressed(self) -> None:
        self._save()

    @on(Button.Pressed, "#settings-cancel")
    def _cancel_pressed(self) -> None:
        self.dismiss(None)

    def action_cancel(self) -> None:
        self.dismiss(None)


class HomeScreen(Screen):
    BINDINGS = [Binding("q", "quit_app", "quit")]

    def __init__(self) -> None:
        super().__init__(id="home-screen")
        self.preset = "default"
        self.overrides: dict[str, Any] = {}

    def compose(self) -> ComposeResult:
        with Horizontal(classes="topbar"):
            yield Static(brand_markup(), classes="brand")
            yield Static("", id="home-status", classes="topbar-status")
        with Vertical(id="home-body"):
            yield Static("", id="home-error", classes="banner error hidden")
            with Horizontal(id="home-columns"):
                with Vertical(classes="card", id="left-card"):
                    yield Static("target", classes="card-title")
                    with Horizontal(classes="form-row"):
                        yield Static("file", classes="row-label")
                        yield Input(placeholder="path/to/script.py", id="file-path")
                        yield Button("pick", id="pick-file", classes="pick-button")
                    with Horizontal(classes="form-row"):
                        yield Static("output", classes="row-label")
                        yield Input(
                            placeholder="default: <name>.protected.py",
                            id="output-path",
                        )
                    with Horizontal(classes="form-row"):
                        yield Static("preset", classes="row-label")
                        with Horizontal(classes="preset-row"):
                            yield Button(
                                "default",
                                id="preset-default",
                                classes="preset-button selected",
                            )
                            yield Button("fast", id="preset-fast", classes="preset-button")
                            yield Button("max", id="preset-max", classes="preset-button")
                    yield Static("", id="module-summary", classes="summary")
                with Vertical(classes="card", id="right-card"):
                    yield Static("core options", classes="card-title")
                    with Horizontal(classes="form-row"):
                        yield Static("python", classes="row-label")
                        yield Select(
                            [(value, value) for value in PYTHON_VALUES],
                            value=DEFAULT_SETTINGS["python_version"],
                            allow_blank=False,
                            id="python-version",
                        )
                    with Horizontal(classes="form-row"):
                        yield Static("optimize", classes="row-label")
                        yield Select(
                            [(value, value) for value in OPTIMIZATION_VALUES],
                            value=DEFAULT_SETTINGS["optimization"],
                            allow_blank=False,
                            id="optimization",
                        )
                    with Horizontal(classes="form-row"):
                        yield Static("anti-dbg", classes="row-label")
                        yield Select(
                            [(value, value) for value in ANTI_DEBUG_VALUES],
                            value=DEFAULT_SETTINGS["anti_debug"],
                            allow_blank=False,
                            id="anti-debug",
                        )
                    yield Static(
                        escape(PRESET_DESCRIPTIONS["default"]),
                        id="preset-description",
                        classes="summary",
                    )
        with Horizontal(id="action-row"):
            yield Button("protect", variant="primary", id="protect-button")
            yield Button("job lookup", id="open-job")
            yield Button("advanced", id="open-settings")
            yield Button("api key", id="open-api-key")
            yield Button("quit", id="quit-button")

    def on_mount(self) -> None:
        self._refresh_status()
        self._refresh_preset_description()
        self._refresh_module_summary()
        if self.app.config_error:
            self._show_error(self.app.config_error)
        self.query_one("#file-path", Input).focus()

    def _refresh_status(self) -> None:
        self.query_one("#home-status", Static).update(
            connection_markup(self.app.api_key, self.app.base_url)
        )

    def _refresh_module_summary(self) -> None:
        try:
            settings = build_settings(
                preset=self.preset,
                overrides=self.overrides if self.overrides else None,
                explicit=self._core_values(),
            )
        except SettingsError:
            return
        self.query_one("#module-summary", Static).update(settings_summary_markup(settings))

    def _refresh_preset_description(self) -> None:
        lines = [PRESET_DESCRIPTIONS[self.preset]]
        if self.overrides:
            keys = sorted(self.overrides)
            listed = ", ".join(keys[:2])
            extra = f" +{len(keys) - 2}" if len(keys) > 2 else ""
            lines.append(f"overrides: {listed}{extra}")
        self.query_one("#preset-description", Static).update(escape("\n".join(lines)))

    def _show_error(self, message: str) -> None:
        banner = self.query_one("#home-error", Static)
        banner.update(escape(message))
        banner.set_class(not message, "hidden")

    def _core_values(self) -> dict[str, str]:
        return {
            "python_version": str(self.query_one("#python-version", Select).value),
            "optimization": str(self.query_one("#optimization", Select).value),
            "anti_debug": str(self.query_one("#anti-debug", Select).value),
        }

    def _select_preset(self, name: str) -> None:
        if name not in PRESETS:
            return
        self.preset = name
        baseline = build_settings(preset=name)
        self.query_one("#optimization", Select).value = baseline["optimization"]
        self.query_one("#anti-debug", Select).value = baseline["anti_debug"]
        self.overrides = {}
        for preset_name in PRESETS:
            self.query_one(f"#preset-{preset_name}", Button).set_class(
                preset_name == name, "selected"
            )
        self._refresh_preset_description()
        self._refresh_module_summary()

    def _validate_file_input(self, raw: str) -> Path:
        if not raw:
            raise NyamiError("Enter a path to a .py file or pick one from this folder.")
        path = Path(raw).expanduser()
        if not path.exists():
            raise NyamiError(f"File not found: {raw}")
        if not path.is_file():
            raise NyamiError(f"Not a file: {raw}")
        if path.suffix != ".py":
            raise NyamiError(f'Only .py files are supported, got "{path.name}".')
        size = path.stat().st_size
        if size == 0:
            raise NyamiError(f"File is empty: {raw}")
        if size > MAX_FILE_SIZE:
            raise NyamiError(
                f"File is {format_bytes(size)}; the API maximum is 10 MB. Split the project and protect the entry point."
            )
        return path.resolve()

    def _start_build(self) -> None:
        self._show_error("")
        try:
            source = self._validate_file_input(self.query_one("#file-path", Input).value.strip())
        except NyamiError as error:
            self._show_error(error.message)
            return
        if not self.app.api_key:
            self._show_error(
                "no api key. set NYAMI_API_KEY, pass --api-key, or use api key to enter one."
            )
            self._open_connection()
            return
        try:
            settings = build_settings(
                preset=self.preset,
                overrides=self.overrides if self.overrides else None,
                explicit=self._core_values(),
            )
        except SettingsError as error:
            self._show_error(str(error))
            return
        output_raw = self.query_one("#output-path", Input).value.strip()
        request = BuildRequest(
            file_path=str(source),
            output_path=output_raw or None,
            settings=settings,
            api_key=self.app.api_key,
            base_url=self.app.base_url,
        )
        self.app.push_screen(
            BuildScreen(
                request,
                poll_interval=self.app.poll_interval,
                timeout=self.app.timeout,
                client_factory=self.app.client_factory,
            )
        )

    def _open_file_picker(self) -> None:
        self.app.push_screen(FilePickerScreen(), self._file_picker_result)

    def _file_picker_result(self, result: str | None) -> None:
        if result:
            self.query_one("#file-path", Input).value = result
            self._show_error("")

    def _open_connection(self) -> None:
        self.app.push_screen(
            ApiKeyScreen(self.app.api_key, self.app.base_url),
            self._connection_result,
        )

    def _connection_result(self, result: dict[str, str] | None) -> None:
        if not result:
            return
        self.app.api_key = result["api_key"]
        self.app.base_url = result["base_url"]
        self.app.config_error = None
        self._refresh_status()
        self._show_error("")
        self.app.notify("connection updated")

    def _open_settings(self) -> None:
        try:
            effective = build_settings(
                preset=self.preset, overrides=self.overrides if self.overrides else None
            )
        except SettingsError as error:
            self._show_error(str(error))
            return
        self.app.push_screen(
            SettingsScreen(effective, self.preset, self._core_values()),
            self._settings_result,
        )

    def _settings_result(self, edited: dict[str, Any] | None) -> None:
        if edited is None:
            return
        baseline = build_settings(preset=self.preset)
        self.overrides = {
            key: value
            for key, value in edited.items()
            if key not in CORE_KEYS and value != baseline[key]
        }
        self._refresh_preset_description()
        self._refresh_module_summary()
        self._show_error("")

    @on(Select.Changed)
    def _select_changed(self, event: Select.Changed) -> None:
        if event.select.id in ("python-version", "optimization", "anti-debug"):
            self._refresh_module_summary()

    @on(Button.Pressed, ".preset-button")
    def _preset_pressed(self, event: Button.Pressed) -> None:
        button_id = event.button.id or ""
        if button_id.startswith("preset-"):
            self._select_preset(button_id.split("-", 1)[1])

    @on(Input.Submitted, "#file-path")
    def _file_submitted(self) -> None:
        self._start_build()

    @on(Button.Pressed, "#pick-file")
    def _pick_pressed(self) -> None:
        self._open_file_picker()

    @on(Button.Pressed, "#protect-button")
    def _protect_pressed(self) -> None:
        self._start_build()

    @on(Button.Pressed, "#open-settings")
    def _settings_pressed(self) -> None:
        self._open_settings()

    @on(Button.Pressed, "#open-api-key")
    def _api_key_pressed(self) -> None:
        self._open_connection()

    @on(Button.Pressed, "#open-job")
    def _job_pressed(self) -> None:
        self.app.push_screen(JobScreen())

    @on(Button.Pressed, "#quit-button")
    def _quit_pressed(self) -> None:
        self.app.exit()

    def action_quit_app(self) -> None:
        self.app.exit()


class BuildScreen(Screen):
    def __init__(
        self,
        request: BuildRequest,
        poll_interval: float,
        timeout: float,
        client_factory: Callable[..., NyamiClient],
    ) -> None:
        super().__init__(id="build-screen")
        self.request = request
        self.poll_interval = poll_interval
        self.timeout = timeout
        self.client_factory = client_factory
        self._job_id: str | None = None
        self._stage = "upload"
        self._progress = 0.0
        self._finished = False
        self._cancel_requested = False
        self._start_time = time.monotonic()

    def compose(self) -> ComposeResult:
        with Horizontal(classes="topbar"):
            yield Static(brand_markup(), classes="brand")
            yield Static(
                topbar_status_for_job(None, "starting"),
                id="build-topbar-status",
                classes="topbar-status",
            )
        with Vertical(id="build-body"):
            with Vertical(classes="card", id="progress-card"):
                with Horizontal(id="progress-header"):
                    yield LoadingIndicator(id="build-spinner")
                    yield Static("uploading script", id="stage-title", classes="stage-title")
                    yield Static("", id="stage-detail", classes="stage-detail")
                    yield Static("0.0s", id="elapsed", classes="elapsed")
                yield ProgressBar(total=100, show_percentage=True, show_eta=False, id="build-progress")
                yield Static(build_steps_markup("upload", False), id="stage-steps", classes="steps")
            yield Static("", id="build-error", classes="banner error hidden")
            with Vertical(classes="card", id="log-card"):
                yield Static("activity", classes="card-title")
                yield RichLog(id="build-log", max_lines=100, markup=True, wrap=True, auto_scroll=True)
            with Vertical(classes="card hidden", id="result-card"):
                yield Static("build complete", id="result-title", classes="card-title")
                yield Static("", id="result-details", classes="result-details")
        with Horizontal(id="build-actions"):
            yield Button("cancel", variant="error", id="cancel-build")
            yield Button(
                "protect another",
                variant="primary",
                id="protect-another",
                classes="hidden",
            )
            yield Button("back", id="build-back", classes="hidden")
            yield Button("quit", id="quit-build", classes="hidden")

    def on_mount(self) -> None:
        self._start_time = time.monotonic()
        source = Path(self.request.file_path)
        self._log(
            f"[#6f6f6f]connected to[/] [#d4d4d4]{escape(self.request.base_url)}[/]"
        )
        self._log(
            f"[#6f6f6f]file[/] [#d4d4d4]{escape(source.name)}[/] "
            f"[#6f6f6f]({format_bytes(source.stat().st_size)})[/]"
        )
        self._log(
            f"[#6f6f6f]settings[/] [#d4d4d4]optimization={escape(str(self.request.settings['optimization']))}, "
            f"anti_debug={escape(str(self.request.settings['anti_debug']))}, "
            f"python={escape(str(self.request.settings['python_version']))}[/]"
        )
        self.set_interval(0.1, self._tick_elapsed)
        self._run_build()

    def _log(self, markup: str) -> None:
        timestamp = time.strftime("%H:%M:%S")
        self.query_one("#build-log", RichLog).write(f"[#525252]{timestamp}[/]  {markup}")

    def _tick_elapsed(self) -> None:
        if self._finished:
            return
        elapsed = time.monotonic() - self._start_time
        self.query_one("#elapsed", Static).update(format_duration(elapsed))

    def _set_progress(self, percent: float) -> None:
        if percent <= self._progress:
            return
        self._progress = min(100.0, percent)
        self.query_one("#build-progress", ProgressBar).update(progress=self._progress)

    def _set_stage(self, stage: str, title: str, detail: str, percent: float | None = None) -> None:
        self._stage = stage
        self.query_one("#stage-title", Static).update(title)
        self.query_one("#stage-detail", Static).update(escape(detail))
        self.query_one("#stage-steps", Static).update(build_steps_markup(stage, False))
        if percent is not None:
            self._set_progress(percent)
        self.query_one("#build-topbar-status", Static).update(
            topbar_status_for_job(self._job_id, title.lower())
        )

    def _handle_status(self, name: str, payload: dict[str, Any]) -> None:
        if self._finished:
            return
        if name == "submitted":
            job_id = payload.get("jobId")
            if isinstance(job_id, str):
                self._job_id = job_id
            self._set_stage("queue", "queued", f"job {job_id} accepted", 25)
            self._log(f"[#f5f5f5]job submitted[/]  [#8a8a8a]{escape(str(job_id))}[/]")
        elif name == "PENDING":
            self._set_stage("queue", "queued", "waiting for a build worker", 32)
        elif name == "PROCESSING":
            self._set_stage("build", "building artifact", "applying protection pipeline", 58)
            self._log("[#f5f5f5]pipeline running[/]  [#8a8a8a]applying protection stages[/]")
        elif name == "COMPLETED":
            self._set_stage("download", "artifact ready", "preparing download", 80)
        elif name == "DOWNLOADING":
            self._set_stage("download", "downloading artifact", "fetching protected output", 82)
            self._log("[#f5f5f5]download started[/]")
        elif name == "FAILED":
            detail = payload.get("errorMessage") or "the build failed without an error message"
            self._handle_error(str(detail))

    def _handle_download(self, downloaded: int, total: int) -> None:
        if self._finished:
            return
        if total > 0:
            percent = 82 + (downloaded / total) * 16
            detail = f"{format_bytes(downloaded)} / {format_bytes(total)}"
        else:
            percent = 90
            detail = format_bytes(downloaded)
        self._set_progress(min(99.0, percent))
        self.query_one("#stage-title", Static).update("downloading artifact")
        self.query_one("#stage-detail", Static).update(detail)

    def _handle_result(self, result: dict[str, Any]) -> None:
        self._finished = True
        elapsed = time.monotonic() - self._start_time
        self.query_one("#elapsed", Static).update(format_duration(elapsed))
        self.query_one("#build-spinner", LoadingIndicator).add_class("hidden")
        self._job_id = str(result.get("jobId") or self._job_id or "")
        self.query_one("#stage-title", Static).update("build complete")
        self.query_one("#stage-detail", Static).update("protected artifact saved")
        self.query_one("#stage-steps", Static).update(build_steps_markup("done", False))
        self._set_progress(100.0)
        self.query_one("#build-topbar-status", Static).update(
            topbar_status_for_job(self._job_id, "completed")
        )
        self._log(
            f"[#f5f5f5]build complete[/]  [#8a8a8a]{escape(str(result.get('outputPath', '')))}[/]"
        )
        if result.get("sha256"):
            self._log(f"[#6f6f6f]sha-256[/]  [#d4d4d4]{escape(str(result['sha256']))}[/]")
        self.query_one("#result-details", Static).update(result_table(result, elapsed))
        self.query_one("#log-card", Vertical).add_class("hidden")
        self.query_one("#result-card", Vertical).remove_class("hidden")
        self.query_one("#cancel-build", Button).add_class("hidden")
        self.query_one("#protect-another", Button).remove_class("hidden")
        self.query_one("#quit-build", Button).remove_class("hidden")

    def _handle_error(self, message: str) -> None:
        if self._cancel_requested:
            self.app.notify("build cancelled", severity="warning")
            self.app.pop_screen()
            return
        self._finished = True
        elapsed = time.monotonic() - self._start_time
        self.query_one("#elapsed", Static).update(format_duration(elapsed))
        self.query_one("#build-spinner", LoadingIndicator).add_class("hidden")
        self.query_one("#stage-title", Static).update("build failed")
        self.query_one("#stage-detail", Static).update("no artifact was written")
        self.query_one("#stage-steps", Static).update(build_steps_markup(self._stage, True))
        self._log(f"[bold #f5f5f5]build failed[/]  [#d4d4d4]{escape(message)}[/]")
        banner = self.query_one("#build-error", Static)
        banner.update(escape(message))
        banner.remove_class("hidden")
        self.query_one("#build-topbar-status", Static).update(
            topbar_status_for_job(self._job_id, "failed")
        )
        self.query_one("#cancel-build", Button).add_class("hidden")
        self.query_one("#build-back", Button).remove_class("hidden")
        self.query_one("#quit-build", Button).remove_class("hidden")

    @work(thread=True, exclusive=True, group="build", exit_on_error=False)
    def _run_build(self) -> None:
        last_update = [0.0]

        def on_status(name: str, payload: dict[str, Any]) -> None:
            self.app.call_from_thread(self._handle_status, name, payload)

        def on_download(downloaded: int, total: int) -> None:
            now = time.monotonic()
            if now - last_update[0] < 0.05 and (total <= 0 or downloaded < total):
                return
            last_update[0] = now
            self.app.call_from_thread(self._handle_download, downloaded, total)

        def should_cancel() -> bool:
            return self._cancel_requested

        try:
            client = self.client_factory(self.request.api_key, base_url=self.request.base_url)
            result = client.protect(
                self.request.file_path,
                settings=self.request.settings,
                output_path=self.request.output_path,
                poll_interval=self.poll_interval,
                timeout=self.timeout,
                on_status=on_status,
                on_download=on_download,
                should_cancel=should_cancel,
            )
            try:
                result["sha256"] = sha256_file(result["outputPath"])
            except OSError:
                result["sha256"] = None
        except NyamiError as error:
            self.app.call_from_thread(self._handle_error, error.message)
        except Exception as error:
            self.app.call_from_thread(self._handle_error, f"Unexpected error: {error}")
        else:
            self.app.call_from_thread(self._handle_result, result)

    @on(Button.Pressed, "#cancel-build")
    def _cancel_pressed(self) -> None:
        if self._finished or self._cancel_requested:
            return
        self._cancel_requested = True
        button = self.query_one("#cancel-build", Button)
        button.label = "cancelling..."
        button.disabled = True
        self.query_one("#stage-detail", Static).update("cancelling build...")

    @on(Button.Pressed, "#protect-another")
    def _another_pressed(self) -> None:
        self.app.pop_screen()

    @on(Button.Pressed, "#build-back")
    def _back_pressed(self) -> None:
        self.app.pop_screen()

    @on(Button.Pressed, "#quit-build")
    def _quit_pressed(self) -> None:
        self.app.exit()


class JobScreen(Screen):
    BINDINGS = [Binding("escape", "go_back", "back")]

    def __init__(self) -> None:
        super().__init__(id="job-screen")
        self.job: dict[str, Any] | None = None

    def compose(self) -> ComposeResult:
        with Horizontal(classes="topbar"):
            yield Static(brand_markup(), classes="brand")
            yield Static("", id="job-status-line", classes="topbar-status")
        with Vertical(id="job-body"):
            yield Static("", id="job-error", classes="banner error hidden")
            with Horizontal(id="job-input-row"):
                yield Static("job id", classes="row-label")
                yield Input(placeholder="job id", id="job-id-input")
                yield Button("fetch", variant="primary", id="job-fetch")
            yield LoadingIndicator(id="job-spinner", classes="hidden")
            with Vertical(classes="card hidden", id="job-result-card"):
                yield Static("job status", classes="card-title")
                yield Static("", id="job-result", classes="job-result")
            with Horizontal(id="job-output-row", classes="hidden"):
                yield Static("output", classes="row-label")
                yield Input(placeholder="default: <name>.protected.py", id="job-output")
                yield Button("download", variant="success", id="job-download")
            yield Static("", id="job-download-result", classes="banner success hidden")
        with Horizontal(id="job-actions"):
            yield Button("back", id="job-back")

    def on_mount(self) -> None:
        self.query_one("#job-status-line", Static).update(
            connection_markup(self.app.api_key, self.app.base_url)
        )
        self.query_one("#job-id-input", Input).focus()

    def _show_error(self, message: str) -> None:
        banner = self.query_one("#job-error", Static)
        banner.update(escape(message))
        banner.set_class(not message, "hidden")

    def _fetch(self) -> None:
        job_id = self.query_one("#job-id-input", Input).value.strip()
        if not job_id:
            self._show_error("Enter a job ID returned by protect or the API.")
            return
        self._show_error("")
        self.query_one("#job-download-result", Static).add_class("hidden")
        self.query_one("#job-result-card", Vertical).add_class("hidden")
        self.query_one("#job-output-row", Horizontal).add_class("hidden")
        spinner = self.query_one("#job-spinner", LoadingIndicator)
        spinner.remove_class("hidden")
        fetch_button = self.query_one("#job-fetch", Button)
        fetch_button.disabled = True
        self._fetch_worker(job_id)

    @work(thread=True, exclusive=True, group="job", exit_on_error=False)
    def _fetch_worker(self, job_id: str) -> None:
        try:
            client = self.app.make_client()
            job = client.get_job(job_id)
        except NyamiError as error:
            self.app.call_from_thread(self._fetch_failed, error.message)
        except Exception as error:
            self.app.call_from_thread(self._fetch_failed, f"Unexpected error: {error}")
        else:
            self.app.call_from_thread(self._fetch_loaded, job)

    def _fetch_loaded(self, job: dict[str, Any]) -> None:
        self.query_one("#job-spinner", LoadingIndicator).add_class("hidden")
        self.query_one("#job-fetch", Button).disabled = False
        self.job = job
        self.query_one("#job-result", Static).update(job_table(job))
        self.query_one("#job-result-card", Vertical).remove_class("hidden")
        if job.get("status") == "COMPLETED" and job.get("downloadUrl"):
            self.query_one("#job-output-row", Horizontal).remove_class("hidden")

    def _fetch_failed(self, message: str) -> None:
        self.query_one("#job-spinner", LoadingIndicator).add_class("hidden")
        self.query_one("#job-fetch", Button).disabled = False
        self._show_error(message)

    def _download(self) -> None:
        if not self.job:
            self._show_error("fetch a job before downloading.")
            return
        if self.job.get("status") != "COMPLETED":
            self._show_error(
                f"Job {self.job.get('jobId', '')} is {self.job.get('status')}; wait for COMPLETED before downloading."
            )
            return
        download_url = self.job.get("downloadUrl")
        if not isinstance(download_url, str) or not download_url:
            self._show_error(f"Job {self.job.get('jobId', '')} returned no downloadUrl.")
            return
        destination = self.query_one("#job-output", Input).value.strip()
        if not destination:
            source = Path(str(self.job.get("inputFileName") or "artifact.py")).name
            destination = str(Path(source).with_name(f"{Path(source).stem}.protected.py"))
        self._show_error("")
        download_button = self.query_one("#job-download", Button)
        download_button.disabled = True
        spinner = self.query_one("#job-spinner", LoadingIndicator)
        spinner.remove_class("hidden")
        self._download_worker(download_url, destination)

    @work(thread=True, exclusive=True, group="download", exit_on_error=False)
    def _download_worker(self, download_url: str, destination: str) -> None:
        try:
            client = self.app.make_client()
            size = client.download(download_url, destination)
        except NyamiError as error:
            self.app.call_from_thread(self._download_failed, error.message)
        except Exception as error:
            self.app.call_from_thread(self._download_failed, f"Unexpected error: {error}")
        else:
            self.app.call_from_thread(self._download_done, destination, size)

    def _download_done(self, destination: str, size: int) -> None:
        self.query_one("#job-spinner", LoadingIndicator).add_class("hidden")
        self.query_one("#job-download", Button).disabled = False
        banner = self.query_one("#job-download-result", Static)
        banner.update(f"downloaded {escape(destination)} ({format_bytes(size)})")
        banner.remove_class("hidden")

    def _download_failed(self, message: str) -> None:
        self.query_one("#job-spinner", LoadingIndicator).add_class("hidden")
        self.query_one("#job-download", Button).disabled = False
        self._show_error(message)

    @on(Input.Submitted, "#job-id-input")
    def _job_submitted(self) -> None:
        self._fetch()

    @on(Button.Pressed, "#job-fetch")
    def _fetch_pressed(self) -> None:
        self._fetch()

    @on(Button.Pressed, "#job-download")
    def _download_pressed(self) -> None:
        self._download()

    @on(Button.Pressed, "#job-back")
    def _back_pressed(self) -> None:
        self.app.pop_screen()

    def action_go_back(self) -> None:
        self.app.pop_screen()


class NyamiApp(App):
    TITLE = "nyami"
    SUB_TITLE = ""
    CSS = APP_CSS
    ENABLE_COMMAND_PALETTE = False

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        client_factory: Callable[..., NyamiClient] = NyamiClient,
        poll_interval: float = 1.5,
        timeout: float = 900.0,
    ) -> None:
        super().__init__()
        self.config_error = None
        try:
            resolved_key, resolved_base = resolve_credentials(
                api_key, base_url, DEFAULT_BASE_URL
            )
        except ConfigError as error:
            self.config_error = error.message
            resolved_key = api_key or os.environ.get("NYAMI_API_KEY")
            resolved_base = (
                base_url or os.environ.get("NYAMI_BASE_URL") or DEFAULT_BASE_URL
            )
        self.api_key = resolved_key
        self.base_url = resolved_base.rstrip("/")
        self.client_factory = client_factory
        self.poll_interval = poll_interval
        self.timeout = timeout

    def on_mount(self) -> None:
        self.register_theme(MONO_THEME)
        self.theme = "nyami-mono"
        self.push_screen(HomeScreen())

    def make_client(self) -> NyamiClient:
        return self.client_factory(self.api_key, base_url=self.base_url)


def run_tui(
    api_key: str | None = None,
    base_url: str | None = None,
    client_factory: Callable[..., NyamiClient] = NyamiClient,
    poll_interval: float = 1.5,
    timeout: float = 900.0,
) -> None:
    app = NyamiApp(
        api_key=api_key,
        base_url=base_url,
        client_factory=client_factory,
        poll_interval=poll_interval,
        timeout=timeout,
    )
    app.run()
