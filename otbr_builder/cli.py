"""The ``esp-otbr-builder`` command."""
import argparse
import os
import sys
from pathlib import Path

from . import paths


class CliError(Exception):
    """A problem the user can fix; shown as one line, exit code 1."""


def echo(line=""):
    print(line, flush=True)


# ---------- helpers ----------

def open_project(file, need_device=True):
    from . import project
    try:
        found = project.load(file)
    except project.ProjectError as exc:
        raise CliError(str(exc)) from None
    for issue in found.issues:
        if issue["level"] != "info":
            print(project.describe_issue(found, issue), file=sys.stderr, flush=True)
    if need_device and found.device is None:
        raise CliError(f"{found.path.name} has errors; fix them first (esp-otbr-builder validate {file})")
    return found


def warn_about_long_paths():
    # ESP-IDF's build paths come close to the 260 character limit of Windows.
    if os.name == "nt" and len(str(paths.DATA)) > 60:
        print(f"warning: {paths.DATA} is a long folder for ESP-IDF on Windows. If the build fails with path errors, "
              f"set OTBR_HOME to a short folder such as C:\\otbr", file=sys.stderr, flush=True)


def ensure_build(found, mode, rebuild_rcp=False, clean=False, force=False):
    """The newest build of this config's current content: the last one when nothing changed, else a new one."""
    from . import build
    root = found.root
    if not (rebuild_rcp or clean or force):
        meta = build.reusable_build(root, found.device)
        if meta:
            echo(f"== Reusing build {meta['id']} ({meta['version']}): the config and the sources are unchanged "
                 f"(--force builds again)")
            return meta
    warn_about_long_paths()
    root.mkdir(parents=True, exist_ok=True)
    meta = build.prepare_build(root, found.device, mode, rebuild_rcp, clean)
    echo(f"== Building {meta['version']} into {root / meta['id']}")
    meta = build.run_build(root, meta, on_line=echo)
    build.prune_builds(root)
    if meta["status"] != "success":
        raise CliError(f"the build failed ({meta.get('error')}); the log is {root / meta['id'] / build.BUILD_LOG_FILE}")
    echo(f"== Built {meta['version']}: {meta.get('size', 0)} byte OTA image in {root / meta['id']}")
    return meta


# ---------- commands ----------

def cmd_wizard(args):
    from . import project, wizard
    from .config import NAME_RE
    file = args.file.resolve()
    if file.suffix != ".yaml":
        raise CliError("the file name must end in .yaml, for example living-room.yaml")
    if not NAME_RE.match(file.stem):
        raise CliError(f"'{file.stem}' is not a valid device name: use lower-case letters, digits and '-', up to 32 "
                       f"characters, for example living-room.yaml")
    if file.exists():
        raise CliError(f"{file} already exists; edit it, or pick another name")
    paths.configure(config=file.parent)
    code = wizard.cli(file.stem)
    if code == 0:
        echo(f"\nNext: esp-otbr-builder validate {args.file}\n      esp-otbr-builder flash {args.file}   "
             f"(first time over USB)\n      secrets are in {file.parent / project.SECRETS_FILE}; keep that file private")
    return code


def cmd_validate(args):
    found = open_project(args.file, need_device=False)
    if found.device is None:
        echo(f"{found.path.name}: {len(found.errors)} error(s)")
        return 1
    d = found.device
    echo(f"{found.path.name}: valid ({d.board.title}, ESP-IDF {d.idf_version}, OTA to {d.address or 'no address set'})")
    return 0


def cmd_build(args):
    found = open_project(args.file)
    ensure_build(found, "download", args.rebuild_rcp, args.clean, args.force)
    return 0


def cmd_flash(args):
    from . import build, ota, usb
    found = open_project(args.file)
    device = found.device
    if args.ota:
        key = args.key or device.ota_key
        if key and not ota.KEY_RE.match(key):
            raise CliError("the OTA key is invalid (32 to 128 letters, digits, '-' and '_')")
        try:
            target = ota.normalize_url(device.address)
        except ValueError as exc:
            raise CliError(f"otbr.address: {exc}") from None
        if not target:
            raise CliError("set otbr.address in the config to install over the network")
    meta = ensure_build(found, "ota" if args.ota else "usb", args.rebuild_rcp, args.clean, args.force)
    directory = found.root / meta["id"]
    if args.ota:
        try:
            outcome = ota.install(target, key, directory / build.OTA_IMAGE, meta["version"], echo)
        except ota.OtaError as exc:
            raise CliError(str(exc)) from None
        echo(f"== {outcome}")
        if not outcome.startswith("Done"):
            return 1
        build.mark_deployed(found.root, meta["id"])
        return 0
    try:
        port = usb.pick_port(args.device)
        usb.flash(device.board.host_chip, build.flash_parts(found.root, meta["id"]), directory, echo, port, args.baud)
    except usb.UsbError as exc:
        raise CliError(str(exc)) from None
    build.mark_deployed(found.root, meta["id"])
    echo(f"== Flashed {meta['version']} to {port}. Wi-Fi settings on the board are kept.")
    return 0


def cmd_logs(args):
    from . import console, ota, usb
    color = console.supports_color() and not args.no_color
    splitter = console.LineSplitter()

    def write(text):
        for line in splitter.feed(text):
            if line.strip():
                echo(console.log_line(line, color))

    def note(text):
        echo(console.log_line(f"--- {text}", color))

    try:
        if args.device:
            note(f"reading {args.device} (Ctrl-C to stop)")
            usb.read_serial(args.device, write, args.baud)
            return 0
        if not args.file:
            raise CliError("name a config file to read the router log over the network, or a port with --device")
        device = open_project(args.file).device
        try:
            url = ota.normalize_url(device.address)
        except ValueError as exc:
            raise CliError(f"otbr.address: {exc}") from None
        if not url:
            raise CliError("set otbr.address in the config, or read the serial console with --device")
        note(f"following {url}/log (Ctrl-C to stop)")
        ota.follow_log(url, device.ota_key, write, note)
    except ota.OtaError as exc:
        hint = "; read the serial console instead with --device PORT" if exc.kind == "unsupported" else ""
        raise CliError(f"{exc}{hint}") from None
    except usb.UsbError as exc:
        raise CliError(str(exc)) from None
    except KeyboardInterrupt:
        echo()
        return 0
    return 0


def cmd_adopt(args):
    from . import ota
    device = open_project(args.file).device
    if not device.ota_key:
        raise CliError("set ota.key in the config first (keep it in secrets.yaml: !secret <name>)")
    try:
        target = ota.normalize_url(device.address)
    except ValueError as exc:
        raise CliError(f"otbr.address: {exc}") from None
    if not target:
        raise CliError("set otbr.address in the config to the router's IP or hostname")
    try:
        echo(f"{device.name}: {ota.adopt(target, device.ota_key, args.key or '')}")
    except ota.OtaError as exc:
        hint = " (--key)" if exc.kind == "unauthorized" else ""
        raise CliError(f"{exc}{hint}") from None
    return 0


def cmd_dashboard(args):
    paths.configure(config=args.config, data=args.data, idf_root=args.idf_root)
    paths.CONFIG.mkdir(parents=True, exist_ok=True)
    echo(f"Dashboard: http://{'localhost' if args.host in ('0.0.0.0', '::') else args.host}:{args.port}  "
         f"(configs in {paths.CONFIG}, caches in {paths.DATA})")
    from . import app  # Flask and its dependencies load only for the dashboard
    app.main(host=args.host, port=args.port)
    return 0


def cmd_version(_args):
    echo(paths.VERSION)
    return 0


# ---------- argument parsing ----------

def add_build_options(sub):
    sub.add_argument("--rebuild-rcp", action="store_true", help="build the RCP firmware again instead of using the cache")
    sub.add_argument("--clean", action="store_true", help="start from a clean build folder (slow)")
    sub.add_argument("--force", action="store_true", help="build again even when nothing changed since the last build")


def parser():
    top = argparse.ArgumentParser(prog="esp-otbr-builder",
                                  description="Build, flash and update ESP Thread Border Router firmware from a "
                                              "YAML file.")
    top.add_argument("--version", action="version", version=f"esp-otbr-builder {paths.VERSION}")
    commands = top.add_subparsers(dest="command", metavar="COMMAND")

    def command(name, func, help, **kwargs):
        sub = commands.add_parser(name, help=help, description=help, **kwargs)
        sub.set_defaults(run=func)
        return sub

    sub = command("wizard", cmd_wizard, "ask a few questions and write a device config")
    sub.add_argument("file", type=Path, help="the config to create, for example living-room.yaml")

    sub = command("validate", cmd_validate, "check a device config")
    sub.add_argument("file", type=Path, help="the config to check")

    sub = command("build", cmd_build, "build the firmware for a device config")
    sub.add_argument("file", type=Path, help="the config to build")
    add_build_options(sub)

    sub = command("flash", cmd_flash, "build if needed, then install over USB or over the network")
    sub.add_argument("file", type=Path, help="the config to install")
    target = sub.add_mutually_exclusive_group()
    target.add_argument("--ota", action="store_true", help="install over the network (otbr.address) instead of USB")
    target.add_argument("--device", metavar="PORT", help="USB serial port, for example COM3 or /dev/ttyUSB0 "
                                                          "(default: the only ESP board found)")
    sub.add_argument("--key", help="with --ota: the OTA key the router runs now, when it differs from the config")
    sub.add_argument("--baud", type=int, default=460800, help="with USB: flashing speed (default 460800)")
    add_build_options(sub)

    sub = command("logs", cmd_logs, "show the router's log over the network, or its serial console")
    sub.add_argument("file", type=Path, nargs="?", help="the config of the router to follow")
    sub.add_argument("--device", metavar="PORT", help="read this USB serial port instead of the network")
    sub.add_argument("--baud", type=int, default=115200, help="with --device: serial speed (default 115200)")
    sub.add_argument("--no-color", action="store_true", help="plain text")

    sub = command("adopt", cmd_adopt, "lock a router flashed without a key (from the browser) with the config's ota.key")
    sub.add_argument("file", type=Path, help="the router's config, with otbr.address and ota.key")
    sub.add_argument("--key", help="the key the router uses now, to replace it with ota.key")

    sub = command("dashboard", cmd_dashboard, "run the web dashboard for the configs in a folder")
    sub.add_argument("config", metavar="CONFIG_DIR", type=Path,
                     help="folder with device configs and secrets.yaml")
    sub.add_argument("--data", type=Path, help="folder for builds and caches (default: OTBR_DATA or the cache folder)")
    sub.add_argument("--idf-root", type=Path,
                     help="folder for ESP-IDF releases (default: OTBR_IDF_ROOT or the cache folder)")
    sub.add_argument("--host", default="0.0.0.0", help="address to listen on (default: all)")
    sub.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8090")), help="port (default: 8090)")

    command("version", cmd_version, "print the version")
    return top


def main(argv=None):
    top = parser()
    args = top.parse_args(argv)
    if not getattr(args, "run", None):
        top.print_help()
        return 2
    try:
        return args.run(args)
    except CliError as exc:
        print(f"error: {exc}", file=sys.stderr, flush=True)
        return 1
    except KeyboardInterrupt:
        print(file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
