import os
from pathlib import Path

import platformdirs

PACKAGE = Path(__file__).resolve().parent
# The pinned esp-thread-br ref and patch, the ESP-IDF versions and the router's OTA component. Part of the package.
SOURCES = PACKAGE / "sources"
BOARDS = PACKAGE / "boards"
SCHEMA = PACKAGE / "schema" / "otbr.schema.json"
IDF_FILE = SOURCES / "idf.yaml"


def _version():
    # In the wheel VERSION sits inside the package; in a checkout it is next to it.
    for path in (PACKAGE / "VERSION", PACKAGE.parent / "VERSION"):
        if path.is_file():
            return path.read_text().strip()
    return "dev"


VERSION = _version()


def home():
    """The folder for caches shared by every config: ESP-IDF, toolchains, RCP builds, esp-thread-br sources."""
    return Path(os.environ.get("OTBR_HOME") or platformdirs.user_cache_dir("esp-otbr-builder", appauthor=False,
                                                                           opinion=False))


DATA = Path(os.environ.get("OTBR_DATA") or home())
CONFIG = Path(os.environ.get("OTBR_CONFIG", "/config"))
IDF_ROOT = Path(os.environ.get("OTBR_IDF_ROOT") or home() / "idf")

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
