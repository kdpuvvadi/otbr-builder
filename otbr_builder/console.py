"""Terminal output for the command line: colours for ESP-IDF log levels, the same ones the dashboard uses."""
import os
import re
import sys

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
LEVEL_RE = re.compile(r"^([EWIDV]) ?\(")
RESET = "\x1b[0m"
RED, YELLOW, DIM, BOLD = "\x1b[31m", "\x1b[33m", "\x1b[2m", "\x1b[1m"
LEVEL_COLOR = {"E": RED, "W": YELLOW, "I": "", "D": DIM, "V": DIM}


def supports_color(stream=None):
    stream = stream or sys.stdout
    if os.environ.get("NO_COLOR") or not hasattr(stream, "isatty") or not stream.isatty():
        return False
    if os.name == "nt":
        os.system("")  # turns on ANSI escape handling in the Windows console
    return True


def log_line(line, color=True):
    """One router or serial log line, coloured by its ESP-IDF level (E, W, I, D, V) when ``color`` is set."""
    line = ANSI_RE.sub("", line).rstrip("\r\n")
    if not color:
        return line
    match = LEVEL_RE.match(line)
    if match:
        paint = LEVEL_COLOR[match.group(1)]
    elif line.startswith("--- "):
        paint = BOLD
    else:
        paint = DIM
    return f"{paint}{line}{RESET}" if paint else line


class LineSplitter:
    """Turns chunks of text into whole lines; a trailing partial line waits for the next chunk."""

    def __init__(self):
        self.partial = ""

    def feed(self, text):
        parts = (self.partial + text.replace("\r", "")).split("\n")
        self.partial = parts.pop()
        return parts
