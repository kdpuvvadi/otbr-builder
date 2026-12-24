"""A device config file on disk, as the command line uses it.

Layout, like ESPHome:

    living-room.yaml                       the device config
    secrets.yaml                           beside it; shared by every config in the folder
    .esp-otbr-builder/living-room/<id>/    builds of that config (firmware images, logs)
"""
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from . import config, idf_releases

STATE_DIR = ".esp-otbr-builder"
SECRETS_FILE = "secrets.yaml"


class ProjectError(Exception):
    """The config cannot be used; the message says why."""


@dataclass
class Project:
    path: Path
    text: str
    device: object  # config.Device, or None when the config has errors
    issues: list = field(default_factory=list)

    @property
    def root(self):
        """Where this config's builds live."""
        return self.path.parent / STATE_DIR / self.path.stem

    @property
    def errors(self):
        return [i for i in self.issues if i["level"] == "error"]


def load(path, releases=None):
    """Read and validate a config file with the secrets.yaml beside it.

    ``releases`` is the set of ESP-IDF releases that may be used (None: look them up, as the dashboard does).
    Raises ProjectError when the file is missing or its secrets are unreadable. A config with errors is returned
    as a Project whose ``device`` is None, so the caller can show every issue.
    """
    path = Path(path).resolve()
    if not path.is_file():
        raise ProjectError(f"{path} does not exist")
    if path.suffix != ".yaml":
        raise ProjectError(f"{path.name}: the file name must end in .yaml")
    text = path.read_text(encoding="utf-8")
    secrets_path = path.parent / SECRETS_FILE
    try:
        secrets = config.load_secrets(secrets_path.read_text(encoding="utf-8")) if secrets_path.is_file() else {}
    except config.ConfigError as exc:
        raise ProjectError(f"{secrets_path}: " + "; ".join(i["message"] for i in exc.issues)) from None
    except yaml.YAMLError as exc:
        raise ProjectError(f"{secrets_path} is not valid YAML: {str(exc).splitlines()[0]}") from None
    if releases is None:
        found = idf_releases.releases()
        releases = set(found) if found else None
    device, issues = config.validate(text, secrets, releases)
    if device and device.name != path.stem:
        issues.append({"level": "error", "path": "otbr.name", "line": 2, "col": 1,
                       "message": f"otbr.name '{device.name}' must match the file name '{path.stem}'"})
        device = None
    return Project(path, text, device, issues)


def describe_issue(project, issue):
    """'living-room.yaml:7:3: error: message', the form editors and CI logs understand."""
    return f"{project.path.name}:{issue['line']}:{issue.get('col', 1)}: {issue['level']}: {issue['message']}"
