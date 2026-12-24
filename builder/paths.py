import os
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
REPO = Path(os.environ.get("OTBR_REPO", PACKAGE.parent))
DATA = Path(os.environ.get("OTBR_DATA", "/data"))
CONFIG = Path(os.environ.get("OTBR_CONFIG", "/config"))
IDF_ROOT = Path(os.environ.get("OTBR_IDF_ROOT", "/opt/esp/idf"))
BOARDS = PACKAGE / "boards"
SCHEMA = PACKAGE / "schema" / "otbr.schema.json"
IDF_FILE = REPO / "firmware" / "idf.yaml"
VERSION = (REPO / "VERSION").read_text().strip() if (REPO / "VERSION").is_file() else "dev"

_listeners = []


def on_configure(listener):
    """Register a function to call after configure(), for modules that derive constants from these folders."""
    _listeners.append(listener)
    return listener


def configure(config=None, data=None, idf_root=None):
    """Use other folders than the defaults (which come from the environment) from now on."""
    global CONFIG, DATA, IDF_ROOT
    if config is not None:
        CONFIG = Path(config)
    if data is not None:
        DATA = Path(data)
    if idf_root is not None:
        IDF_ROOT = Path(idf_root)
    for listener in _listeners:
        listener()
