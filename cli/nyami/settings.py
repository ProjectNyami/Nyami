from copy import deepcopy

DEFAULT_SETTINGS = {
    "optimization": "1",
    "python_version": "3.14",
    "anti_debug": "none",
    "anti_debug_native": False,
    "debug": False,
    "wif": False,
    "lite_fobf": True,
    "func_obf": True,
    "var_renaming": True,
    "mixed_format": True,
    "whitebox": True,
    "zip_pyc": False,
    "zip_light": True,
    "drv": False,
    "no_console": False,
    "pyinstaller": False,
    "icon": "",
    "hwid": "",
    "trial_time": "",
    "webhook": "",
    "webhook_provision_secret": "",
    "windows_target": True,
    "rename_public_api": False,
    "kod": False,
    "pytoc": False,
    "lower_io": True,
    "lower_scalar": True,
    "lower_str": True,
    "lower_container": True,
    "lower_service": True,
    "lower_protocol": True,
    "lower_functions": True,
    "lower_import": True,
    "lower_fusion": True,
    "lower_arith": False,
    "lower_truth": False,
    "lower_slice": False,
    "lower_format": False,
    "lower_augassign": False,
}

BOOLEAN_KEYS = {
    "anti_debug_native",
    "debug",
    "wif",
    "lite_fobf",
    "func_obf",
    "var_renaming",
    "mixed_format",
    "whitebox",
    "zip_pyc",
    "zip_light",
    "drv",
    "no_console",
    "pyinstaller",
    "windows_target",
    "rename_public_api",
    "kod",
    "pytoc",
    "lower_io",
    "lower_scalar",
    "lower_str",
    "lower_container",
    "lower_service",
    "lower_protocol",
    "lower_functions",
    "lower_import",
    "lower_fusion",
    "lower_arith",
    "lower_truth",
    "lower_slice",
    "lower_format",
    "lower_augassign",
}

STRING_KEYS = {
    "optimization",
    "python_version",
    "anti_debug",
    "icon",
    "hwid",
    "trial_time",
    "webhook",
    "webhook_provision_secret",
}

OPTIMIZATION_VALUES = ("0", "1", "2")
PYTHON_VALUES = ("3.10", "3.11", "3.12", "3.13", "3.14")
ANTI_DEBUG_VALUES = ("none", "medium", "high", "extreme")

PRESETS = {
    "default": {
        "func_obf": True,
        "lite_fobf": True,
        "var_renaming": True,
        "wif": False,
        "whitebox": True,
        "mixed_format": True,
        "rename_public_api": False,
        "zip_pyc": False,
        "zip_light": True,
        "pytoc": False,
        "anti_debug": "none",
        "anti_debug_native": False,
        "kod": False,
        "drv": False,
        "optimization": "1",
        "lower_io": True,
        "lower_scalar": True,
        "lower_str": True,
        "lower_container": True,
        "lower_service": True,
        "lower_protocol": True,
        "lower_functions": True,
        "lower_import": True,
        "lower_fusion": True,
        "lower_arith": False,
        "lower_truth": False,
        "lower_slice": False,
        "lower_format": False,
        "lower_augassign": False,
    },
    "max": {
        "func_obf": True,
        "lite_fobf": True,
        "var_renaming": True,
        "wif": True,
        "whitebox": True,
        "mixed_format": True,
        "rename_public_api": False,
        "zip_pyc": False,
        "zip_light": True,
        "pytoc": False,
        "anti_debug": "extreme",
        "anti_debug_native": True,
        "kod": True,
        "drv": True,
        "optimization": "2",
        "lower_io": True,
        "lower_scalar": True,
        "lower_str": True,
        "lower_container": True,
        "lower_service": True,
        "lower_protocol": True,
        "lower_functions": True,
        "lower_import": True,
        "lower_fusion": True,
        "lower_arith": True,
        "lower_truth": True,
        "lower_slice": True,
        "lower_format": True,
        "lower_augassign": True,
    },
    "fast": {
        "func_obf": False,
        "lite_fobf": True,
        "var_renaming": True,
        "wif": False,
        "whitebox": False,
        "mixed_format": False,
        "rename_public_api": False,
        "zip_pyc": False,
        "zip_light": True,
        "pytoc": False,
        "anti_debug": "none",
        "anti_debug_native": False,
        "kod": False,
        "drv": False,
        "optimization": "1",
        "lower_io": True,
        "lower_scalar": True,
        "lower_str": True,
        "lower_container": True,
        "lower_service": True,
        "lower_protocol": True,
        "lower_functions": True,
        "lower_import": True,
        "lower_fusion": True,
        "lower_arith": False,
        "lower_truth": False,
        "lower_slice": False,
        "lower_format": False,
        "lower_augassign": False,
    },
}

ALL_KEYS = set(DEFAULT_SETTINGS)


class SettingsError(ValueError):
    pass


def _coerce_boolean(key, value):
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in ("true", "1", "yes", "on"):
            return True
        if normalized in ("false", "0", "no", "off"):
            return False
    raise SettingsError(
        f'Setting "{key}" expects a boolean (true or false), got {value!r}.'
    )


def _coerce_string(key, value):
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (str, int, float)):
        return str(value)
    raise SettingsError(f'Setting "{key}" expects a string value, got {value!r}.')


def _validate_choice(key, value):
    if key == "optimization" and value not in OPTIMIZATION_VALUES:
        raise SettingsError(
            f'Invalid optimization "{value}". Valid values are {", ".join(OPTIMIZATION_VALUES)}.'
        )
    if key == "python_version" and value not in PYTHON_VALUES:
        raise SettingsError(
            f'Invalid python_version "{value}". Valid values are {", ".join(PYTHON_VALUES)}.'
        )
    if key == "anti_debug":
        normalized = value.strip().lower()
        legacy = {"-m": "medium", "-hg": "high", "-e": "extreme"}
        normalized = legacy.get(normalized, normalized)
        if normalized not in ANTI_DEBUG_VALUES:
            raise SettingsError(
                f'Invalid anti_debug "{value}". Valid values are {", ".join(ANTI_DEBUG_VALUES)}.'
            )
        return normalized
    return value


def apply_settings(settings, values):
    if not isinstance(values, dict):
        raise SettingsError("Settings must be a JSON object.")
    for key, raw in values.items():
        if key not in ALL_KEYS:
            raise SettingsError(
                f'Unknown setting "{key}". See https://www.nyami.cc/docs/settings for valid keys.'
            )
        if key in BOOLEAN_KEYS:
            settings[key] = _coerce_boolean(key, raw)
        else:
            coerced = _coerce_string(key, raw)
            settings[key] = _validate_choice(key, coerced)
    return settings


def build_settings(preset=None, settings_file_values=None, overrides=None, explicit=None):
    settings = deepcopy(DEFAULT_SETTINGS)
    if preset is not None:
        if preset not in PRESETS:
            raise SettingsError(
                f'Unknown preset "{preset}". Valid presets are {", ".join(PRESETS)}.'
            )
        settings.update(deepcopy(PRESETS[preset]))
    if settings_file_values is not None:
        apply_settings(settings, settings_file_values)
    if overrides:
        apply_settings(settings, overrides)
    if explicit:
        cleaned = {key: value for key, value in explicit.items() if value is not None}
        apply_settings(settings, cleaned)
    if settings["zip_pyc"] and settings["zip_light"]:
        raise SettingsError(
            "zip_pyc and zip_light cannot both be enabled. Set one of them to false."
        )
    if settings["webhook"] and len(settings["webhook_provision_secret"]) < 16:
        raise SettingsError(
            "A webhook URL requires webhook_provision_secret of at least 16 characters."
        )
    return settings
