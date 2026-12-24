"""Config generator: a list of questions (shared by the web modal and the CLI) that produces device YAML.

    docker compose exec otbr-builder python -m otbr_builder.wizard
"""

import getpass
import json
import re
import secrets as pysecrets
import sys
from dataclasses import dataclass
from typing import Any, Callable

from . import boards as board_presets
from . import chips as chip_db
from . import config, idf_releases, store

KEY_RE = re.compile(r"^[A-Za-z0-9_-]{32,128}$")
DURATION_RE = re.compile(r"^\d+(s|m|h)$")
PIN_FIELDS = ("reset_pin", "boot_pin", "host_tx_pin", "host_rx_pin")
DIY_DEFAULTS = {"reset_pin": 7, "boot_pin": 8, "host_tx_pin": 5, "host_rx_pin": 4}


@dataclass
class Context:
    existing: set
    secrets: dict
    releases: list | None  # None: offline, only the recommended version is offered


@dataclass
class Question:
    id: str
    prompt: str
    type: str  # text | secret | select | bool | choice | duration
    step: str
    default: Any = None
    choices: Callable | None = None  # (answers, ctx) -> [{value, label, warn?, disabled?, description?}]
    when: Callable | None = None  # (answers, ctx) -> bool
    validate: Callable | None = None  # (value, answers, ctx) -> error message or None
    optional: bool = False
    help: str = ""


def slug(answers):
    return (answers.get("name") or "device").replace("-", "_")


def is_custom(a, _ctx=None):
    return a.get("board") == "custom"


def host_chip(a):
    if is_custom(a):
        return chip_db.CHIPS.get(a.get("host_chip") or "esp32s3")
    return chip_db.CHIPS[board_presets.get(a["board"])["host"]["chip"]] if a.get("board") else None


def rcp_chip(a):
    if is_custom(a):
        return chip_db.CHIPS.get(a.get("rcp_chip") or "esp32h2")
    return chip_db.CHIPS[board_presets.get(a["board"])["rcp"]["chip"]] if a.get("board") else None


def ota_secret(a):
    return f"{slug(a)}_ota_key"


def wifi_secrets(a):
    return f"{slug(a)}_wifi_ssid", f"{slug(a)}_wifi_password"


# ---------- choices ----------

def board_choices(_a, _ctx):
    out = [{"value": b["id"], "label": b["title"], "description": b.get("description", "")}
           for b in board_presets.load_all().values()]
    return out + [{"value": "custom", "label": "DIY / custom", "description": "Pick the chips and wire the pins yourself."}]


def host_chip_choices(_a, _ctx):
    return [{"value": c.id, "label": c.title} for c in chip_db.hosts()]


def flash_choices(a, _ctx):
    return [{"value": s, "label": s} for s in host_chip(a).flash_sizes]


def rcp_chip_choices(_a, _ctx):
    return [{"value": c.id, "label": f"{c.title} (ESP-IDF {chip_db.chip_min_idf(c.id)}+)"
             + ("" if c.verified else " - preliminary pin table"), "warn": not c.verified}
            for c in chip_db.rcps()]


def host_pin_choices(field):
    def choices(a, _ctx):
        chip = host_chip(a)
        taken = {a.get(f): f for f in PIN_FIELDS if f != field and a.get(f) is not None}
        return [{"value": p, "label": chip_db.pin_label(chip, p) + (f" - used by {taken[p]}" if p in taken else ""),
                 "warn": p in chip.strapping | chip.usb | chip.psram | chip.console, "disabled": p in taken}
                for p in chip_db.usable_pins(chip)]
    return choices


def rcp_uart_mode_choices(a, _ctx):
    chip = rcp_chip(a)
    default = (f"UART0 default (TX GPIO{chip.uart0_tx}, RX GPIO{chip.uart0_rx})" if chip.uart0_tx is not None
               else "Chip default UART0 pins")
    return [{"value": "default", "label": default},
            {"value": "custom", "label": "Custom pins (the host can no longer update the RCP)", "warn": True}]


def rcp_pin_choices(field):
    other = "rcp_rx_pin" if field == "rcp_tx_pin" else "rcp_tx_pin"

    def choices(a, _ctx):
        chip = rcp_chip(a)
        return [{"value": p, "label": chip_db.pin_label(chip, p), "disabled": p == a.get(other),
                 "warn": p in chip.strapping | chip.usb}
                for p in chip_db.usable_pins(chip) if p <= chip_db.OT_RCP_PIN_MAX]
    return choices


def baud_choices(_a, _ctx):
    return [{"value": b, "label": f"{b}" + (" (default)" if b == chip_db.DEFAULT_BAUD else "")}
            for b in chip_db.BAUD_RATES]


def idf_choices(a, ctx):
    info = chip_db.idf_info()
    chips = [c.id for c in (host_chip(a), rcp_chip(a)) if c]
    floor = max([chip_db.parse_version(info["minimum"])]
                + [chip_db.parse_version(chip_db.chip_min_idf(c)) for c in chips if chip_db.chip_min_idf(c)])
    out = [{"value": "recommended", "label": f"recommended ({info['recommended']})"}]
    tags = ctx.releases if ctx.releases is not None else [info["recommended"]]
    out += [{"value": t, "label": t} for t in tags if chip_db.parse_version(t) >= floor]
    return out


def ota_mode_choices(a, ctx):
    out = []
    if ota_secret(a) in ctx.secrets:
        out.append({"value": "existing", "label": f"Keep existing ({ota_secret(a)})"})
    out += [{"value": "generate", "label": "Generate"}, {"value": "paste", "label": "Paste"}]
    return out


# ---------- validators ----------

def v_name(value, _a, ctx):
    if not config.NAME_RE.match(value or ""):
        return "use lowercase letters, digits and dashes (max 32, starting with a letter or digit)"
    if value in ctx.existing:
        return f"a device named {value} already exists"
    return None


def v_address(value, _a, _ctx):
    if value and not re.fullmatch(r"[A-Za-z0-9.:\[\]-]+", value):
        return "expected an IP address or hostname, optionally with :port"
    return None


def v_ssid(value, _a, _ctx):
    if not value or len(value.encode()) > 32:
        return "SSID must be 1-32 bytes"
    return None


def v_password(value, _a, _ctx):
    if value and not 8 <= len(value.encode()) <= 63:
        return "WPA2 password must be 8-63 characters (leave empty for an open network)"
    return None


def v_key(value, _a, _ctx):
    return None if KEY_RE.match(value or "") else "OTA key must be 32-128 characters of A-Z, a-z, 0-9, _ or -"


def v_duration(value, _a, _ctx):
    return None if DURATION_RE.match(str(value)) else "use a number with s, m or h (e.g. 60s)"


def default_pin(field):
    def default(a, _ctx):
        chip = host_chip(a)
        taken = {a.get(f) for f in PIN_FIELDS if f != field}
        want = DIY_DEFAULTS[field]
        if want in chip_db.usable_pins(chip) and want not in taken:
            return want
        return next(p for p in chip_db.usable_pins(chip) if p not in taken)
    return default


def default_rcp_pin(field):
    def default(a, _ctx):
        chip = rcp_chip(a)
        want = chip.uart0_tx if field == "rcp_tx_pin" else chip.uart0_rx
        pins = [p for p in chip_db.usable_pins(chip) if p <= chip_db.OT_RCP_PIN_MAX]
        return want if want in pins else pins[0 if field == "rcp_tx_pin" else 1]
    return default


def custom_rcp_pins(a, ctx):
    return is_custom(a) and a.get("rcp_uart") == "custom"


def wifi_on(a, _ctx):
    return not a.get("wifi_skip")


QUESTIONS = [
    Question("name", "Device name", "text", "device", validate=v_name,
             help="Lowercase letters, digits and dashes; also the config file name."),
    Question("address", "Router address (IP or hostname)", "text", "device", default="", optional=True,
             validate=v_address, help="Leave empty to fill in later."),
    Question("board", "Board", "select", "board", default="esp-thread-br-v1.2", choices=board_choices),
    Question("host_chip", "Host chip (Wi-Fi SoC)", "select", "board", default="esp32s3", choices=host_chip_choices,
             when=is_custom),
    Question("flash_size", "Host flash size", "select", "board", default="8MB", choices=flash_choices, when=is_custom),
    Question("rcp_chip", "Radio co-processor chip", "select", "board", default="esp32h2", choices=rcp_chip_choices,
             when=is_custom),
    Question("reset_pin", "Host GPIO wired to RCP EN (reset)", "select", "pins", default=default_pin("reset_pin"),
             choices=host_pin_choices("reset_pin"), when=is_custom),
    Question("boot_pin", "Host GPIO wired to RCP boot strap", "select", "pins", default=default_pin("boot_pin"),
             choices=host_pin_choices("boot_pin"), when=is_custom),
    Question("host_tx_pin", "Host UART TX (to RCP RX)", "select", "pins", default=default_pin("host_tx_pin"),
             choices=host_pin_choices("host_tx_pin"), when=is_custom),
    Question("host_rx_pin", "Host UART RX (from RCP TX)", "select", "pins", default=default_pin("host_rx_pin"),
             choices=host_pin_choices("host_rx_pin"), when=is_custom),
    Question("rcp_uart", "RCP UART pins", "choice", "pins", default="default", choices=rcp_uart_mode_choices,
             when=is_custom),
    Question("rcp_tx_pin", "RCP TX pin (on the RCP)", "select", "pins", default=default_rcp_pin("rcp_tx_pin"),
             choices=rcp_pin_choices("rcp_tx_pin"), when=custom_rcp_pins),
    Question("rcp_rx_pin", "RCP RX pin (on the RCP)", "select", "pins", default=default_rcp_pin("rcp_rx_pin"),
             choices=rcp_pin_choices("rcp_rx_pin"), when=custom_rcp_pins),
    Question("baud_rate", "Spinel UART baud rate", "select", "pins", default=chip_db.DEFAULT_BAUD,
             choices=baud_choices, when=is_custom),
    Question("idf_version", "ESP-IDF version", "select", "firmware", default="recommended", choices=idf_choices),
    Question("wifi_skip", "Skip Wi-Fi (use the SoftAP setup portal)", "bool", "network", default=False),
    Question("wifi_ssid", "Wi-Fi SSID", "text", "network", validate=v_ssid, when=wifi_on),
    Question("wifi_password", "Wi-Fi password", "secret", "network", default="", optional=True,
             validate=v_password, when=wifi_on),
    Question("ota_mode", "OTA key", "choice", "ota",
             default=lambda a, ctx: "existing" if ota_secret(a) in ctx.secrets else "generate",
             choices=ota_mode_choices),
    Question("ota_key", "Paste OTA key", "secret", "ota", validate=v_key, when=lambda a, c: a.get("ota_mode") == "paste"),
    Question("auto_start", "Start Thread automatically on boot", "bool", "thread", default=True),
    Question("mark_valid_after", "Mark new firmware valid after", "duration", "thread", default="60s",
             validate=v_duration),
]
BY_ID = {q.id: q for q in QUESTIONS}


def default_for(q, a, ctx):
    return q.default(a, ctx) if callable(q.default) else q.default


def visible(answers, ctx):
    """Visible questions in order, with answers/defaults filled in (an answer that is no longer valid is reset)."""
    a, out = {}, []
    for q in QUESTIONS:
        if q.when and not q.when(a, ctx):
            continue
        choices = q.choices(a, ctx) if q.choices else None
        value = answers.get(q.id, None)
        note = None
        if choices is not None and value is not None:
            ok = {c["value"] for c in choices if not c.get("disabled")}
            if value not in ok:
                note = f"previous choice {value!r} is no longer available"
                value = None
        if value is None:
            value = default_for(q, a, ctx)
        a[q.id] = value
        out.append({"id": q.id, "prompt": q.prompt, "type": q.type, "step": q.step, "value": value,
                    "choices": choices, "optional": q.optional, "help": q.help, "note": note,
                    "answered": q.id in answers and note is None})
    return out, a


def check(answers, ctx, only=None):
    """Errors per question id for the visible questions (or just `only`)."""
    _, a = visible(answers, ctx)
    errs = {}
    for qid, value in a.items():
        if only and qid not in only:
            continue
        q = BY_ID[qid]
        if value in (None, "") and not q.optional:
            errs[qid] = "required"
        elif q.validate and value not in (None, ""):
            msg = q.validate(value, a, ctx)
            if msg:
                errs[qid] = msg
    return errs, a


def generate(answers, ctx):
    """(yaml_text, secret_updates, generated_key). Raises ValueError with per-question errors."""
    errs, a = check(answers, ctx)
    if errs:
        raise ValueError(json.dumps(errs))
    updates, generated = {}, None
    lines = ["# Generated by the OTBR builder wizard; edit freely.", "otbr:", f"  name: {a['name']}"]
    if a.get("address"):
        lines.append(f"  address: {a['address']}")
    if is_custom(a):
        lines += ["board:", "  type: custom",
                  "  host:", f"    chip: {a['host_chip']}", f"    flash_size: {a['flash_size']}",
                  "  rcp:", f"    chip: {a['rcp_chip']}",
                  f"    reset_pin: {a['reset_pin']}    # host GPIO -> RCP EN",
                  f"    boot_pin: {a['boot_pin']}    # host GPIO -> RCP boot strap",
                  "  uart:",
                  f"    host_tx_pin: {a['host_tx_pin']}    # host TX -> RCP RX",
                  f"    host_rx_pin: {a['host_rx_pin']}    # host RX <- RCP TX"]
        if a.get("rcp_uart") == "custom":
            lines += [f"    rcp_tx_pin: {a['rcp_tx_pin']}", f"    rcp_rx_pin: {a['rcp_rx_pin']}"]
        lines.append(f"    baud_rate: {a['baud_rate']}")
    else:
        lines.append(f"board: {a['board']}")
    lines += ["esp_idf:", f"  version: {a['idf_version']}",
              "  sdkconfig: {}       # host overrides, e.g. CONFIG_LWIP_MAX_SOCKETS: 16",
              "  rcp_sdkconfig: {}   # RCP (ot_rcp) overrides"]
    if not a.get("wifi_skip"):
        ssid_name, pw_name = wifi_secrets(a)
        updates[ssid_name] = a["wifi_ssid"]
        lines += ["wifi:", f"  ssid: !secret {ssid_name}"]
        if a.get("wifi_password"):
            updates[pw_name] = a["wifi_password"]
            lines.append(f"  password: !secret {pw_name}")
    else:
        lines.append("# no wifi block: the router opens its SoftAP setup portal")
    if a["ota_mode"] == "generate":
        generated = pysecrets.token_hex(32)
        updates[ota_secret(a)] = generated
    elif a["ota_mode"] == "paste":
        updates[ota_secret(a)] = a["ota_key"]
    lines += ["ota:", f"  key: !secret {ota_secret(a)}", f"  mark_valid_after: {a['mark_valid_after']}",
              "thread:", f"  auto_start: {'true' if a['auto_start'] else 'false'}"]
    return "\n".join(lines) + "\n", updates, generated


def preview(answers, ctx):
    """Generated YAML plus its validation, without writing anything. A generated key is only made by finish()."""
    text, updates, _ = generate(answers, ctx)
    merged = {**ctx.secrets, **updates}
    _, issues = config.validate(text, merged, set(ctx.releases) if ctx.releases else None)
    return {"yaml": text, "issues": issues,
            "secrets": {k: {"length": len(str(v)), "overwrites": k in ctx.secrets} for k, v in updates.items()}}


def finish(answers, ctx):
    """Validate and write /config/<name>.yaml plus secrets. Returns preview dict (with the generated key once)."""
    text, updates, generated = generate(answers, ctx)
    merged = {**ctx.secrets, **updates}
    _, issues = config.validate(text, merged, set(ctx.releases) if ctx.releases else None)
    if any(i["level"] == "error" for i in issues):
        raise config.ConfigError([i for i in issues if i["level"] == "error"])
    store.update_secrets(updates)
    store.write_device(answers["name"], text)
    return {"name": answers["name"], "yaml": text, "issues": issues, "generated_key": generated}


def current_context():
    return Context(existing=set(store.device_names()), secrets=store.secrets(), releases=idf_releases.releases())


# ---------- CLI ----------

def _ask(q, ctx):
    label = q["prompt"]
    if q["note"]:
        print(f"  ({q['note']})")
    if q["type"] in ("select", "choice"):
        enabled = [c for c in q["choices"] if not c.get("disabled")]
        print(f"\n{label}:")
        for i, c in enumerate(q["choices"], 1):
            mark = "*" if c["value"] == q["value"] else " "
            extra = " [unavailable]" if c.get("disabled") else (" !" if c.get("warn") else "")
            print(f"  {mark}{i:2}. {c['label']}{extra}")
        while True:
            raw = input(f"Choose 1-{len(q['choices'])} [Enter = *]: ").strip()
            if not raw:
                return q["value"]
            if raw.isdigit() and 1 <= int(raw) <= len(q["choices"]) and q["choices"][int(raw) - 1] in enabled:
                return q["choices"][int(raw) - 1]["value"]
            print("  invalid choice")
    if q["type"] == "bool":
        d = "Y/n" if q["value"] else "y/N"
        raw = input(f"\n{label} [{d}]: ").strip().lower()
        return q["value"] if not raw else raw in ("y", "yes", "1", "true")
    if q["type"] == "secret":
        raw = getpass.getpass(f"\n{label}{' (optional)' if q['optional'] else ''}: ")
        return raw if raw else q["value"]
    shown = f" [{q['value']}]" if q["value"] not in (None, "") else ""
    raw = input(f"\n{label}{shown}: ").strip()
    return raw if raw else q["value"]


def cli(name=None):
    """Ask the questions in the terminal and write the config to the config folder. ``name`` skips the first one."""
    ctx = current_context()
    answers = {}
    print("OTBR device wizard - answers are checked as you go. Ctrl-C to abort.")
    if name:
        errs, _ = check({"name": name}, ctx, only={"name"})
        if errs:
            print(f"  ! {errs['name']}")
            return 1
        answers["name"] = name
    while True:
        qs, _ = visible(answers, ctx)
        pending = next((q for q in qs if not q["answered"]), None)
        if pending is None:
            break
        while True:
            value = _ask(pending, ctx)
            trial = {**answers, pending["id"]: value}
            errs, _ = check(trial, ctx, only={pending["id"]})
            if not errs:
                answers = trial
                break
            print(f"  ! {errs[pending['id']]}")
    result = preview(answers, ctx)
    print("\n----- generated config -----\n" + result["yaml"] + "----------------------------")
    for i in result["issues"]:
        print(f"  {i['level']}: line {i['line']}: {i['message']}")
    for name, info in result["secrets"].items():
        print(f"  secret {name} ({info['length']} chars){' - overwrites existing' if info['overwrites'] else ''}")
    if input("\nWrite this config? [Y/n]: ").strip().lower() in ("n", "no"):
        print("Not written.")
        return 1
    done = finish(answers, ctx)
    print(f"Wrote {store.device_path(done['name'])}")
    if done["generated_key"]:
        print(f"Generated OTA key (stored in secrets.yaml as {ota_secret(answers)}):\n  {done['generated_key']}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(cli())
    except KeyboardInterrupt:
        print("\nAborted.")
        sys.exit(130)
