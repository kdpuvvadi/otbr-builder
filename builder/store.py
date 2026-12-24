"""Files under /config: one <name>.yaml per device and a shared secrets.yaml."""

import json
import os
import re
import threading

from .config import NAME_RE, SECRET_NAME_RE, load_secrets
from . import paths

CONFIG = paths.CONFIG
SECRETS_FILE = "secrets.yaml"
_lock = threading.Lock()


@paths.on_configure
def _paths_changed():
    global CONFIG
    CONFIG = paths.CONFIG


def config_dir():
    CONFIG.mkdir(parents=True, exist_ok=True)
    return CONFIG


def device_path(name):
    if not NAME_RE.match(name or ""):
        raise ValueError(f"invalid device name {name!r}")
    return config_dir() / f"{name}.yaml"


def device_names():
    return sorted(p.stem for p in config_dir().glob("*.yaml") if p.name != SECRETS_FILE and NAME_RE.match(p.stem))


def read_device(name):
    path = device_path(name)
    return path.read_text() if path.exists() else None


def write_device(name, text):
    path = device_path(name)
    _atomic_write(path, text, 0o644)


def delete_device(name):
    device_path(name).unlink(missing_ok=True)


def secrets_path():
    return config_dir() / SECRETS_FILE


def secrets_text():
    path = secrets_path()
    return path.read_text() if path.exists() else ""


def secrets():
    return load_secrets(secrets_text())


def write_secrets_text(text):
    load_secrets(text)  # raises ConfigError if invalid
    _atomic_write(secrets_path(), text, 0o600)


def update_secrets(updates):
    """Set top-level secrets, keeping other lines and comments. A None value removes the key."""
    with _lock:
        lines = secrets_text().splitlines()
        for name, value in updates.items():
            if not SECRET_NAME_RE.match(name):
                raise ValueError(f"invalid secret name {name!r}")
            pattern = re.compile(rf"^{re.escape(name)}\s*:")
            idx = next((i for i, line in enumerate(lines) if pattern.match(line)), None)
            new = None if value is None else f"{name}: {json.dumps(str(value))}"
            if idx is None and new:
                lines.append(new)
            elif idx is not None and new:
                lines[idx] = new
            elif idx is not None:
                del lines[idx]
        write_secrets_text("\n".join(lines) + "\n" if lines else "")


def masked_secrets():
    return [{"name": k, "length": len(str(v)), "set": v not in (None, "")} for k, v in secrets().items()]


def _atomic_write(path, text, mode):
    tmp = path.with_suffix(path.suffix + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.chmod(tmp, mode)
    tmp.replace(path)
