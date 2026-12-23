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
