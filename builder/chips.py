"""Chip facts used by validation, the wizard and the build: GPIOs, roles and ESP-IDF support."""

from dataclasses import dataclass, field

import yaml

from .paths import IDF_FILE


@dataclass(frozen=True)
class Chip:
    id: str
    title: str
    role: str  # "host" (Wi-Fi SoC running the border router) or "rcp" (802.15.4 radio)
    gpios: frozenset
    strapping: frozenset = frozenset()
    flash: frozenset = frozenset()  # SPI flash / PSRAM; unusable
    psram: frozenset = frozenset()  # octal PSRAM on some modules; warn
    usb: frozenset = frozenset()
    console: frozenset = frozenset()  # UART0 console / ROM download pins
    uart0_tx: int | None = None
    uart0_rx: int | None = None
    flash_sizes: tuple = ()
    verified: bool = True
    notes: list = field(default_factory=list)


def _r(a, b):
    return frozenset(range(a, b + 1))


CHIPS = {c.id: c for c in [
    Chip("esp32s3", "ESP32-S3", "host", _r(0, 21) | _r(26, 48),
         strapping=frozenset({0, 3, 45, 46}), flash=_r(26, 32), psram=_r(33, 37),
         usb=frozenset({19, 20}), console=frozenset({43, 44}), uart0_tx=43, uart0_rx=44,
         flash_sizes=("8MB", "16MB")),
    Chip("esp32h2", "ESP32-H2", "rcp", _r(0, 27),
         strapping=frozenset({2, 3, 8, 9, 25}), flash=_r(15, 21), usb=frozenset({26, 27}),
         uart0_tx=24, uart0_rx=23),
    Chip("esp32c6", "ESP32-C6", "rcp", _r(0, 30),
         strapping=frozenset({4, 5, 8, 9, 15}), flash=_r(24, 30), usb=frozenset({12, 13}),
         uart0_tx=16, uart0_rx=17),
    Chip("esp32c5", "ESP32-C5", "rcp", _r(0, 28),
         strapping=frozenset({2, 7, 25, 26, 27, 28}), flash=_r(16, 22), usb=frozenset({13, 14}),
         uart0_tx=11, uart0_rx=12),
    Chip("esp32s31", "ESP32-S31", "rcp", _r(0, 60), verified=False,
         notes=["GPIO table not verified against the datasheet; only the range is checked."]),
]}

# ot_rcp's Kconfig limits OPENTHREAD_UART_RX_PIN / TX_PIN to this range.
OT_RCP_PIN_MAX = 25
BAUD_RATES = (115200, 230400, 460800, 921600)
DEFAULT_BAUD = 460800


def hosts():
    return [c for c in CHIPS.values() if c.role == "host"]


def rcps():
    return [c for c in CHIPS.values() if c.role == "rcp"]


def parse_version(v):
    """'v6.1.1' -> (6, 1, 1); 'v5.5' -> (5, 5, 0)."""
    parts = [int(p) for p in v.lstrip("v").split(".")]
    return tuple(parts + [0] * (3 - len(parts)))


def idf_info():
    data = yaml.safe_load(IDF_FILE.read_text())
    return {"recommended": data["recommended"], "minimum": data["minimum"], "chips": data.get("chips", {})}


def chip_min_idf(chip_id):
    return idf_info()["chips"].get(chip_id)


def pin_label(chip, pin):
    """Dropdown label: 'GPIO8 (strapping)'."""
    tags = []
    if pin in chip.strapping:
        tags.append("strapping")
    if pin in chip.usb:
        tags.append("USB")
    if pin in chip.psram:
        tags.append("PSRAM")
    if pin in chip.console:
        tags.append("console")
    return f"GPIO{pin}" + (f" ({', '.join(tags)})" if tags else "")


def usable_pins(chip):
    return sorted(chip.gpios - chip.flash)


def to_json(chip):
    return {
        "id": chip.id, "title": chip.title, "role": chip.role,
        "pins": [{"pin": p, "label": pin_label(chip, p),
                  "warn": p in chip.strapping | chip.usb | chip.psram | chip.console}
                 for p in usable_pins(chip)],
        "uart0_tx": chip.uart0_tx, "uart0_rx": chip.uart0_rx,
        "flash_sizes": list(chip.flash_sizes), "min_idf": chip_min_idf(chip.id),
        "verified": chip.verified, "notes": chip.notes,
    }
