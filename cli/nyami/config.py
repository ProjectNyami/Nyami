import json
import os
import sys
import tempfile
from pathlib import Path


class ConfigError(Exception):
    def __init__(self, message):
        super().__init__(message)
        self.message = message


def config_path():
    override = os.environ.get("NYAMI_CONFIG_FILE")
    if override:
        return Path(override).expanduser()
    if os.name == "nt":
        base = os.environ.get("APPDATA")
        if base:
            return Path(base) / "nyami" / "config.json"
    elif sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "nyami" / "config.json"
    else:
        base = os.environ.get("XDG_CONFIG_HOME")
        if base:
            return Path(base) / "nyami" / "config.json"
    return Path.home() / ".config" / "nyami" / "config.json"


def load_credentials():
    path = config_path()
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    except OSError as error:
        raise ConfigError(
            f'Cannot read saved credentials at "{path}": {error.strerror or error}. '
            "Check file permissions or delete the file."
        ) from error
    try:
        data = json.loads(text)
    except ValueError as error:
        raise ConfigError(
            f'Saved credentials at "{path}" are not valid JSON. '
            "Delete the file or save your key again from the TUI."
        ) from error
    if not isinstance(data, dict):
        raise ConfigError(
            f'Saved credentials at "{path}" must contain a JSON object. '
            "Delete the file or save your key again from the TUI."
        )
    result = {}
    api_key = data.get("api_key")
    if isinstance(api_key, str) and api_key.strip():
        result["api_key"] = api_key.strip()
    base_url = data.get("base_url")
    if isinstance(base_url, str) and base_url.strip():
        result["base_url"] = base_url.strip().rstrip("/")
    return result


def save_credentials(api_key, base_url):
    if not isinstance(api_key, str) or not api_key.strip():
        raise ConfigError("Cannot save an empty API key.")
    if not isinstance(base_url, str) or not base_url.strip():
        raise ConfigError("Cannot save an empty base URL.")
    path = config_path()
    payload = {
        "api_key": api_key.strip(),
        "base_url": base_url.strip().rstrip("/"),
    }
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix="config.", suffix=".tmp", dir=str(path.parent))
    except OSError as error:
        raise ConfigError(
            f'Cannot create saved credentials at "{path}": {error.strerror or error}.'
        ) from error
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True)
            handle.write("\n")
        if os.name != "nt":
            os.chmod(tmp_name, 0o600)
        os.replace(tmp_name, path)
    except OSError as error:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise ConfigError(
            f'Cannot save credentials to "{path}": {error.strerror or error}.'
        ) from error


def clear_credentials():
    path = config_path()
    try:
        path.unlink()
    except FileNotFoundError:
        return
    except OSError as error:
        raise ConfigError(
            f'Cannot remove saved credentials at "{path}": {error.strerror or error}.'
        ) from error


def resolve_credentials(api_key=None, base_url=None, default_base_url=""):
    saved = load_credentials()
    resolved_key = api_key or os.environ.get("NYAMI_API_KEY") or saved.get("api_key")
    resolved_base = (
        base_url
        or os.environ.get("NYAMI_BASE_URL")
        or saved.get("base_url")
        or default_base_url
    )
    return resolved_key, resolved_base.rstrip("/")
