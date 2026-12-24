"""Device YAML: load with !secret, validate against the schema plus semantic checks, map to build inputs.

Errors and warnings are dicts {level, path, message, line, col}, with 1-based line/col of the YAML node.
"""

import copy
import hashlib
import json
import re
from dataclasses import asdict, dataclass, field

import jsonschema
import yaml

from . import boards as board_presets
from . import chips as chip_db
from .paths import SCHEMA

SECRET_TAG = "!secret"
MANAGED_HOST = (
    "CONFIG_PIN_TO_RCP_", "CONFIG_DEFAULT_PIN_TO_RCP_", "CONFIG_ESP_BR_", "CONFIG_OTBR_",
    "CONFIG_EXAMPLE_WIFI_", "CONFIG_OPENTHREAD_BR_SOFTAP_SETUP", "CONFIG_OPENTHREAD_BR_AUTO_START",
    "CONFIG_APP_PROJECT_VER", "CONFIG_PARTITION_TABLE", "CONFIG_BOOTLOADER_APP_ROLLBACK",
    "CONFIG_ESPTOOLPY_FLASHSIZE", "CONFIG_IDF_TARGET", "CONFIG_RCP_SRC_DIR", "CONFIG_AUTO_UPDATE_RCP",
    "CONFIG_CREATE_OTA_IMAGE_WITH_RCP_FW",
)
MANAGED_RCP = ("CONFIG_OPENTHREAD_UART_", "CONFIG_IDF_TARGET")
DEFAULTS = {"esp_idf": {"version": "recommended"}, "ota": {"mark_valid_after": "60s", "port": 8081},
            "thread": {"auto_start": True}}
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,31}$")
SECRET_NAME_RE = re.compile(r"^[A-Za-z0-9_]+$")


class Secret(str):
    """A value that came from secrets.yaml; remembers its secret name."""

    def __new__(cls, value, name):
        obj = super().__new__(cls, value)
        obj.secret_name = name
        return obj


class ConfigError(Exception):
    def __init__(self, issues):
        super().__init__("; ".join(i["message"] for i in issues))
        self.issues = issues


def issue(level, path, message, marks=None):
    line, col = locate(marks or {}, tuple(path))
    return {"level": level, "path": ".".join(str(p) for p in path), "message": message, "line": line, "col": col}


def locate(marks, path):
    """Mark of the deepest existing node on path."""
    while path:
        if path in marks:
            return marks[path]
        path = path[:-1]
    return marks.get((), (1, 1))


# ---------- YAML loading ----------

def parse_yaml(text):
    """Parse YAML keeping node marks. Returns (data, marks, secret_refs); raises ConfigError on syntax errors.

    secret_refs maps path -> secret name for every !secret value (still unresolved).
    """
    loader = yaml.SafeLoader(text)
    loader.add_constructor(SECRET_TAG, lambda l, n: l.construct_scalar(n))
    try:
        node = loader.get_single_node()
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        line, col = (mark.line + 1, mark.column + 1) if mark else (1, 1)
        raise ConfigError([{"level": "error", "path": "", "message": f"YAML syntax: {getattr(exc, 'problem', exc)}",
                            "line": line, "col": col}]) from None
    finally:
        loader.dispose()
    marks, refs, issues = {}, {}, []
    data = _build(loader, node, (), marks, refs, issues) if node is not None else {}
    if issues:
        raise ConfigError(issues)
    return data, marks, refs


def _build(loader, node, path, marks, refs, issues):
    marks[path] = (node.start_mark.line + 1, node.start_mark.column + 1)
    if isinstance(node, yaml.MappingNode):
        out = {}
        for key_node, value_node in node.value:
            key = loader.construct_object(key_node)
            if key in out:
                issues.append({"level": "error", "path": ".".join(map(str, path + (key,))),
                               "message": f"duplicate key '{key}'", "line": key_node.start_mark.line + 1,
                               "col": key_node.start_mark.column + 1})
            marks[path + (key,)] = (key_node.start_mark.line + 1, key_node.start_mark.column + 1)
            out[key] = _build(loader, value_node, path + (key,), marks, refs, issues)
            marks[path + (key,)] = (key_node.start_mark.line + 1, key_node.start_mark.column + 1)
        return out
    if isinstance(node, yaml.SequenceNode):
        return [_build(loader, n, path + (i,), marks, refs, issues) for i, n in enumerate(node.value)]
    if node.tag == SECRET_TAG:
        refs[path] = loader.construct_scalar(node)
        return Secret("", refs[path])
    return loader.construct_object(node)


def resolve_secrets(data, refs, secrets, marks):
    """Replace !secret values in place; returns issues for missing secrets."""
    issues = []
    for path, name in refs.items():
        if name not in secrets:
            issues.append(issue("error", path, f"secret '{name}' is not defined in secrets.yaml", marks))
            value = ""
        else:
            value = secrets[name]
        if not isinstance(value, str):
            value = str(value)
        parent = data
        for key in path[:-1]:
            parent = parent[key]
        parent[path[-1]] = Secret(value, name)
    return issues


def load_secrets(text):
    if not text or not text.strip():
        return {}
    data = yaml.safe_load(text)
    if not isinstance(data, dict):
        raise ConfigError([{"level": "error", "path": "", "message": "secrets.yaml must be a mapping",
                            "line": 1, "col": 1}])
    return {str(k): v for k, v in data.items()}


# ---------- schema ----------

def load_schema():
    """The schema with x-generated enums filled in."""
    schema = json.loads(SCHEMA.read_text())
    sizes = sorted({s for c in chip_db.hosts() for s in c.flash_sizes}, key=lambda s: int(s[:-2]))
    generated = {
        "boards": sorted(board_presets.load_all()),
        "host_chips": [c.id for c in chip_db.hosts()],
        "rcp_chips": [c.id for c in chip_db.rcps()],
        "flash_sizes": sizes,
        "baud_rates": list(chip_db.BAUD_RATES),
    }
    for definition in schema["$defs"].values():
        if "x-generated" in definition:
            definition["enum"] = generated[definition["x-generated"]]
    return schema


def schema_issues(data, marks, schema):
    validator = jsonschema.Draft202012Validator(schema)
    out = []
    for err in sorted(validator.iter_errors(data), key=lambda e: list(map(str, e.absolute_path))):
        out.extend(_explain(err, marks, schema))
    # The same message can come from several oneOf branches.
    seen, unique = set(), []
    for i in out:
        key = (i["path"], i["message"])
        if key not in seen:
            seen.add(key)
            unique.append(i)
    return unique


def _explain(err, marks, schema):
    path = tuple(err.absolute_path)
    if err.validator == "additionalProperties" and isinstance(err.instance, dict):
        allowed = set(err.schema.get("properties", {}))
        extras = [k for k in err.instance if k not in allowed]
        return [issue("error", path + (k,), f"unknown key '{k}'" + (f" (expected one of: {', '.join(sorted(allowed))})"
                                                                    if allowed else ""), marks) for k in extras]
    if err.validator == "oneOf" and path == ("board",):
        boards = schema["$defs"]["boardId"]["enum"]
        if isinstance(err.instance, str):
            return [issue("error", path, f"unknown board '{err.instance}'; presets: {', '.join(boards)}", marks)]
        if isinstance(err.instance, dict):
            sub = [e for e in err.context if e.relative_schema_path and e.relative_schema_path[0] == 1]
            if sub:
                return [x for e in sub for x in _explain(e, marks, schema)]
        return [issue("error", path, "board must be a preset id or a mapping with 'type: custom'", marks)]
    if err.validator == "required":
        missing = [m for m in err.validator_value if m not in (err.instance or {})]
        return [issue("error", path, f"missing required key '{m}'", marks) for m in missing]
    if err.validator == "enum":
        return [issue("error", path, f"{err.instance!r} is not one of: {', '.join(map(str, err.validator_value))}",
                      marks)]
    if err.validator == "pattern" and "propertyNames" in err.schema_path:
        return [issue("error", path + (err.instance,),
                      f"invalid sdkconfig key {err.instance!r}: must look like CONFIG_NAME", marks)]
    if err.validator == "pattern":
        hint = err.schema.get("description", f"must match {err.validator_value}")
        shown = "<secret>" if isinstance(err.instance, Secret) else repr(err.instance)
        return [issue("error", path, f"invalid value {shown}: {hint}", marks)]
    if err.validator == "type":
        names = {"object": "a mapping (indented keys)", "string": "text", "integer": "a whole number",
                 "boolean": "true or false", "null": "nothing", "array": "a list"}
        want = err.validator_value if isinstance(err.validator_value, list) else [err.validator_value]
        got = "nothing" if err.instance is None else repr(err.instance)
        return [issue("error", path, f"expected {' or '.join(names.get(w, w) for w in want)}, got {got}", marks)]
    if err.validator == "const" and path[-1:] == ("type",):
        return [issue("error", path, "board type must be 'custom' (or use a preset id string)", marks)]
    return [issue("error", path, err.message, marks)]


# ---------- resolved config ----------

@dataclass
class Board:
    id: str  # preset id or "custom"
    title: str
    upstream_board: str  # dev_kit | standalone
    host_chip: str
    flash_size: str
    rcp_chip: str
    reset_pin: int
    boot_pin: int
    host_tx_pin: int
    host_rx_pin: int
    rcp_tx_pin: int | None
    rcp_rx_pin: int | None
    baud_rate: int


@dataclass
class Device:
    name: str
    address: str
    board: Board
    idf_version: str  # resolved tag, e.g. v6.1.1
    idf_requested: str  # as written: recommended or a tag
    sdkconfig: dict
    rcp_sdkconfig: dict
    wifi_ssid: str
    wifi_password: str
    ota_key: str
    ota_key_secret: str | None
    mark_valid_after_s: int
    ota_port: int
    auto_start: bool
    warnings: list = field(default_factory=list)
    improv: bool = True

    def summary(self):
        d = asdict(self)
        d.pop("wifi_password")
        d.pop("ota_key")
        d["ota_key_sha256"] = hashlib.sha256(self.ota_key.encode()).hexdigest() if self.ota_key else None
        return d


def merge(base, over):
    out = copy.deepcopy(base)
    for k, v in over.items():
        out[k] = merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def resolve_board(spec, marks):
    """Board dataclass from a preset id or custom block, plus issues."""
    if isinstance(spec, str):
        preset = board_presets.get(spec)
        hw, title, upstream, board_id = board_presets.hardware(preset), preset["title"], preset["upstream_board"], spec
    else:
        base = board_presets.get(spec["base"]) if spec.get("base") else None
        hw = merge(board_presets.hardware(base) if base else {}, {k: spec[k] for k in ("host", "rcp", "uart") if k in spec})
        title = f"Custom ({base['title']})" if base else "Custom board"
        upstream, board_id = "standalone", "custom"
    host, rcp, uart = hw.get("host", {}), hw.get("rcp", {}), hw.get("uart", {})
    issues = []
    for section, key in (("host", "chip"), ("host", "flash_size"), ("rcp", "chip"), ("rcp", "reset_pin"),
                         ("rcp", "boot_pin"), ("uart", "host_tx_pin"), ("uart", "host_rx_pin")):
        if hw.get(section, {}).get(key) is None:
            issues.append(issue("error", ("board", section, key), f"missing board.{section}.{key}", marks))
    if issues:
        return None, issues
    return Board(
        id=board_id, title=title, upstream_board=upstream,
        host_chip=host["chip"], flash_size=host["flash_size"], rcp_chip=rcp["chip"],
        reset_pin=rcp["reset_pin"], boot_pin=rcp["boot_pin"],
        host_tx_pin=uart["host_tx_pin"], host_rx_pin=uart["host_rx_pin"],
        rcp_tx_pin=uart.get("rcp_tx_pin"), rcp_rx_pin=uart.get("rcp_rx_pin"),
        baud_rate=uart.get("baud_rate", chip_db.DEFAULT_BAUD),
    ), []


def board_pin_issues(board, spec, marks):
    custom = isinstance(spec, dict)

    def where(section, key):
        return ("board", section, key) if custom else ("board",)

    out = []
    host = chip_db.CHIPS[board.host_chip]
    rcp = chip_db.CHIPS[board.rcp_chip]
    if host.role != "host":
        out.append(issue("error", where("host", "chip"), f"{host.title} cannot be the border router host", marks))
    if rcp.role != "rcp":
        out.append(issue("error", where("rcp", "chip"), f"{rcp.title} has no 802.15.4 radio", marks))
    if board.flash_size not in host.flash_sizes:
        out.append(issue("error", where("host", "flash_size"),
                         f"flash size {board.flash_size} not supported on {host.title} (use {', '.join(host.flash_sizes)})",
                         marks))

    def check(chip, pins, side):
        used = {}
        for (section, key), pin in pins:
            if pin is None:
                continue
            loc = where(section, key)
            label = f"{section}.{key}"
            if pin not in chip.gpios:
                out.append(issue("error", loc, f"{label}: GPIO{pin} does not exist on {chip.title}", marks))
                continue
            if pin in chip.flash:
                out.append(issue("error", loc, f"{label}: GPIO{pin} is used by SPI flash on {chip.title}", marks))
            if pin in used:
                out.append(issue("error", loc, f"{label}: GPIO{pin} is already used by {used[pin]}", marks))
            used[pin] = label
            for kind, group in (("a strapping pin", chip.strapping), ("a USB pin", chip.usb),
                                ("used by octal PSRAM on some modules", chip.psram),
                                ("the UART0 console", chip.console)):
                if pin in group:
                    out.append(issue("warning", loc, f"{label}: GPIO{pin} on {chip.title} is {kind}", marks))
            if side == "rcp" and pin > chip_db.OT_RCP_PIN_MAX:
                out.append(issue("error", loc, f"{label}: ot_rcp only accepts RCP UART pins 0-{chip_db.OT_RCP_PIN_MAX}",
                                 marks))

    check(host, [(("rcp", "reset_pin"), board.reset_pin), (("rcp", "boot_pin"), board.boot_pin),
                 (("uart", "host_tx_pin"), board.host_tx_pin), (("uart", "host_rx_pin"), board.host_rx_pin)], "host")
    check(rcp, [(("uart", "rcp_tx_pin"), board.rcp_tx_pin), (("uart", "rcp_rx_pin"), board.rcp_rx_pin)], "rcp")
    if (board.rcp_tx_pin is None) != (board.rcp_rx_pin is None):
        out.append(issue("error", where("uart", "rcp_tx_pin"), "set both rcp_tx_pin and rcp_rx_pin, or neither", marks))
    custom_pins = board.rcp_tx_pin is not None and (board.rcp_tx_pin, board.rcp_rx_pin) != (rcp.uart0_tx, rcp.uart0_rx)
    if custom_pins and rcp.uart0_tx is not None:
        out.append(issue("warning", where("uart", "rcp_tx_pin"),
                         f"the host updates the RCP through its ROM bootloader on UART0 (TX GPIO{rcp.uart0_tx}, "
                         f"RX GPIO{rcp.uart0_rx}); with other pins RCP updates from the host fail", marks))
    if rcp.id in ("esp32c5", "esp32s31"):
        out.append(issue("warning", where("rcp", "chip"),
                         f"RCP updates from the host for {rcp.title} rely on esp-serial-flasher support for that chip; "
                         "if the build fails there, flash the RCP over USB", marks))
    if not rcp.verified:
        out.extend(issue("warning", where("rcp", "chip"), f"{rcp.title}: {note}", marks) for note in rcp.notes)
    return out


def idf_issues(requested, resolved, board, marks, releases):
    info = chip_db.idf_info()
    path = ("esp_idf", "version")
    out = []
    v = chip_db.parse_version(resolved)
    if v < chip_db.parse_version(info["minimum"]):
        out.append(issue("error", path, f"ESP-IDF {resolved} is older than the minimum {info['minimum']} for this firmware",
                         marks))
    for chip_id in (board.host_chip, board.rcp_chip):
        need = info["chips"].get(chip_id)
        if need and v < chip_db.parse_version(need):
            out.append(issue("error", path, f"{chip_db.CHIPS[chip_id].title} needs ESP-IDF {need} or newer", marks))
    if releases is not None and requested != "recommended" and resolved not in releases:
        out.append(issue("error", path, f"{resolved} is not an ESP-IDF release", marks))
    return out


def format_sdkconfig_value(value):
    if isinstance(value, bool):
        return None if not value else "y"
    if isinstance(value, int):
        return str(value)
    if re.fullmatch(r"0x[0-9a-fA-F]+", value):
        return value
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def sdkconfig_line(key, value):
    formatted = format_sdkconfig_value(value)
    return f"# {key} is not set" if formatted is None else f"{key}={formatted}"


def sdkconfig_issues(overrides, managed, path, marks):
    return [issue("warning", path + (k,), f"{k} is managed by the builder; this override may break the build or "
                                          "the device", marks)
            for k in overrides if k.startswith(managed)]


def parse_duration(text):
    n, unit = int(text[:-1]), text[-1]
    return n * {"s": 1, "m": 60, "h": 3600}[unit]


def validate(text, secrets=None, releases=None, raise_on_error=False):
    """Validate device YAML. Returns (device or None, issues). releases: set of known IDF tags, None to skip."""
    try:
        data, marks, refs = parse_yaml(text)
    except ConfigError as exc:
        return None, exc.issues
    if not isinstance(data, dict):
        return None, [issue("error", (), "config must be a mapping", marks)]
    issues = resolve_secrets(data, refs, secrets or {}, marks)
    missing = {i["path"] for i in issues}
    schema = load_schema()
    issues += [i for i in schema_issues(data, marks, schema) if i["path"] not in missing]
    if any(i["level"] == "error" for i in issues):
        return _done(None, issues, raise_on_error)

    cfg = merge(DEFAULTS, data)
    board, board_errs = resolve_board(cfg["board"], marks)
    issues += board_errs
    if board is None:
        return _done(None, issues, raise_on_error)
    issues += board_pin_issues(board, cfg["board"], marks)

    requested = cfg["esp_idf"].get("version", "recommended")
    resolved = chip_db.idf_info()["recommended"] if requested == "recommended" else requested
    issues += idf_issues(requested, resolved, board, marks, releases)
    issues += sdkconfig_issues(cfg["esp_idf"].get("sdkconfig", {}), MANAGED_HOST, ("esp_idf", "sdkconfig"), marks)
    issues += sdkconfig_issues(cfg["esp_idf"].get("rcp_sdkconfig", {}), MANAGED_RCP, ("esp_idf", "rcp_sdkconfig"), marks)

    wifi = cfg.get("wifi") or {}
    ssid, password = wifi.get("ssid", ""), wifi.get("password", "")
    if ssid and len(ssid.encode()) > 32:
        issues.append(issue("error", ("wifi", "ssid"), "SSID must be at most 32 bytes", marks))
    if password and not 8 <= len(password.encode()) <= 63:
        issues.append(issue("error", ("wifi", "password"), "WPA2 password must be 8-63 characters (or omit it for an "
                                                            "open network)", marks))
    if password and not isinstance(password, Secret):
        issues.append(issue("warning", ("wifi", "password"), "keep the Wi-Fi password in secrets.yaml (!secret)", marks))
    if password and not ssid:
        issues.append(issue("error", ("wifi", "password"), "a Wi-Fi password needs wifi.ssid", marks))
    improv = bool(wifi.get("improv", True))
    if not ssid:
        setup = "its SoftAP setup portal and Improv serial" if improv else "its SoftAP setup portal"
        issues.append(issue("info", ("wifi",), f"no Wi-Fi configured: the router opens {setup}", marks))

    ota = cfg.get("ota") or {}
    key = ota.get("key", "")
    if not key:
        issues.append(issue("warning", ("ota",), "no ota.key: anyone on your network can install firmware on this "
                                                 "router", marks))
    elif not isinstance(key, Secret):
        issues.append(issue("warning", ("ota", "key"), "keep the OTA key in secrets.yaml (!secret)", marks))
    if any(i["level"] == "error" for i in issues):
        return _done(None, issues, raise_on_error)

    device = Device(
        name=cfg["otbr"]["name"], address=cfg["otbr"].get("address", ""), board=board,
        idf_version=resolved, idf_requested=requested,
        sdkconfig=dict(cfg["esp_idf"].get("sdkconfig", {})), rcp_sdkconfig=dict(cfg["esp_idf"].get("rcp_sdkconfig", {})),
        wifi_ssid=str(ssid), wifi_password=str(password), ota_key=str(key),
        ota_key_secret=getattr(key, "secret_name", None),
        mark_valid_after_s=parse_duration(ota.get("mark_valid_after", "60s")), ota_port=ota.get("port", 8081),
        auto_start=bool(cfg["thread"].get("auto_start", True)),
        warnings=[i for i in issues if i["level"] != "error"],
        improv=improv,
    )
    return device, issues


def _done(device, issues, raise_on_error):
    if raise_on_error and any(i["level"] == "error" for i in issues):
        raise ConfigError([i for i in issues if i["level"] == "error"])
    return device, issues


# ---------- build inputs ----------

RCP_TARGET_KCONFIG = {"esp32h2": "ESP32H2", "esp32c6": "ESP32C6", "esp32c5": "ESP32C5", "esp32s31": "ESP32S31"}


def host_sdkconfig(device):
    b = device.board
    lines = [
        "# Board",
        f"CONFIG_ESPTOOLPY_FLASHSIZE_{b.flash_size}=y",
        "CONFIG_ESP_BR_BOARD_DEV_KIT=y" if b.upstream_board == "dev_kit" else "CONFIG_ESP_BR_BOARD_STANDALONE=y",
        # Upstream names pins from the RCP's side: PIN_TO_RCP_TX is the host pin wired to the RCP's TX.
        f"CONFIG_PIN_TO_RCP_TX={b.host_rx_pin}",
        f"CONFIG_PIN_TO_RCP_RX={b.host_tx_pin}",
        f"CONFIG_DEFAULT_PIN_TO_RCP_TX={b.host_rx_pin}",
        f"CONFIG_DEFAULT_PIN_TO_RCP_RX={b.host_tx_pin}",
        f"CONFIG_DEFAULT_PIN_TO_RCP_RESET={b.reset_pin}",
        f"CONFIG_DEFAULT_PIN_TO_RCP_BOOT={b.boot_pin}",
        "CONFIG_ESP_BR_C6_TARGET=y" if b.rcp_chip == "esp32c6" else "CONFIG_ESP_BR_H2_TARGET=y",
        f"CONFIG_OTBR_RCP_TARGET_{RCP_TARGET_KCONFIG[b.rcp_chip]}=y",
        f"CONFIG_OTBR_RCP_UART_BAUD={b.baud_rate}",
        "# Device",
        sdkconfig_line("CONFIG_OPENTHREAD_BR_AUTO_START", device.auto_start),
        f"CONFIG_OTBR_OTA_MARK_VALID_DELAY_S={device.mark_valid_after_s}",
        f"CONFIG_OTBR_OTA_PORT={device.ota_port}",
    ]
    if device.wifi_ssid:
        lines += ["# CONFIG_OPENTHREAD_BR_SOFTAP_SETUP is not set",
                  sdkconfig_line("CONFIG_EXAMPLE_WIFI_SSID", device.wifi_ssid),
                  sdkconfig_line("CONFIG_EXAMPLE_WIFI_PASSWORD", device.wifi_password)]
    else:
        lines += ["CONFIG_OPENTHREAD_BR_SOFTAP_SETUP=y", sdkconfig_line("CONFIG_OTBR_IMPROV", device.improv),
                  sdkconfig_line("CONFIG_OTBR_DEVICE_NAME", device.name)]
    if device.sdkconfig:
        lines.append("# esp_idf.sdkconfig")
        lines += [sdkconfig_line(k, v) for k, v in device.sdkconfig.items()]
    return lines


def rcp_sdkconfig(device):
    b = device.board
    lines = []
    if b.rcp_tx_pin is not None:
        lines += ["CONFIG_OPENTHREAD_UART_PIN_MANUAL=y",
                  f"CONFIG_OPENTHREAD_UART_TX_PIN={b.rcp_tx_pin}",
                  f"CONFIG_OPENTHREAD_UART_RX_PIN={b.rcp_rx_pin}"]
    if device.rcp_sdkconfig:
        lines.append("# esp_idf.rcp_sdkconfig")
        lines += [sdkconfig_line(k, v) for k, v in device.rcp_sdkconfig.items()]
    return lines


def _digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def build_inputs(device, project_ver, etbr_ref, sources=""):
    """Everything firmware.py needs. Holds the Wi-Fi password: write it 0600 and delete after the build.

    sources: digest of the firmware sources (patch, components, build script). The fingerprint covers
    everything that changes the image except the version, so an unchanged config can reuse its last build.
    """
    rcp_lines = rcp_sdkconfig(device)
    rcp_key = _digest({"idf": device.idf_version, "chip": device.board.rcp_chip, "baud": device.board.baud_rate,
                       "sdkconfig": rcp_lines, "ref": etbr_ref})[:16]
    inputs = {
        "device": device.name,
        "idf_version": device.idf_version,
        "host_chip": device.board.host_chip,
        "rcp_chip": device.board.rcp_chip,
        "rcp_baud": device.board.baud_rate,
        "rcp_cache_key": rcp_key,
        "host_sdkconfig": host_sdkconfig(device),
        "rcp_sdkconfig": rcp_lines,
    }
    inputs["fingerprint"] = _digest({**inputs, "ref": etbr_ref, "sources": sources,
                                     "key": hashlib.sha256(device.ota_key.encode()).hexdigest()})[:24]
    inputs["project_ver"] = project_ver
    return inputs


def redacted_inputs(inputs):
    out = copy.deepcopy(inputs)
    out["host_sdkconfig"] = [re.sub(r'^(CONFIG_EXAMPLE_WIFI_PASSWORD=).*', r'\1"<redacted>"', line)
                             for line in out["host_sdkconfig"]]
    return out
