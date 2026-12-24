"""Board presets: builder/boards/<id>.yaml with the same fields as a custom board."""

import copy

import yaml

from ..paths import BOARDS

META_KEYS = ("title", "description", "docs_url", "upstream_board")


def load_all():
    boards = {}
    for path in sorted(BOARDS.glob("*.yaml")):
        data = yaml.safe_load(path.read_text())
        data["id"] = path.stem
        boards[path.stem] = data
    return boards


def get(board_id):
    return copy.deepcopy(load_all().get(board_id))


def hardware(board):
    """Only the host/rcp/uart parts, as used in a device's custom board block."""
    return {k: copy.deepcopy(board[k]) for k in ("host", "rcp", "uart")}
