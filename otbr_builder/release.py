"""Release images: one generic firmware per board preset, flashed from the browser installer.

A release image has no Wi-Fi details and no OTA key. It boots into Wi-Fi setup (SoftAP portal and Improv serial)
and takes updates from anyone on the network until it is adopted (esp-otbr-builder adopt).

    python -m otbr_builder.release --list
    python -m otbr_builder.release --board esp-thread-br-v1.2 --out dist/firmware
    python -m otbr_builder.release --out dist/firmware --index index.json
"""
import argparse
import dataclasses
import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import boards, build, config, paths

NAME = "otbr"


class ReleaseError(Exception):
    pass


def slug(board_id):
    """Board id as used in file names and URLs: esp32s3-devkitc+esp32h2-devkitm -> esp32s3-devkitc-esp32h2-devkitm."""
    return re.sub(r"[^a-z0-9.-]+", "-", board_id.lower())


def chip_family(chip):
    """ESP Web Tools' name of a chip: esp32s3 -> ESP32-S3, esp32 -> ESP32."""
    rest = chip.lower().removeprefix("esp32")
    return "ESP32" + (f"-{rest.upper()}" if rest else "")


def generic_device(board_id):
    """The device of a release image: the board preset, recommended ESP-IDF, no Wi-Fi, no OTA key."""
    device, issues = config.validate(f"otbr: {{name: {NAME}}}\nboard: {board_id}\n")
    if device is None:
        raise ReleaseError("; ".join(f"{i['path']}: {i['message']}" for i in issues if i["level"] == "error"))
    # Improv reports the SoftAP name (ESP-ThreadBR-XXXX), which tells boards apart, instead of "otbr".
    return dataclasses.replace(device, sdkconfig={**device.sdkconfig, "CONFIG_OTBR_DEVICE_NAME": ""})


def manifest(title, chip, version, image):
    return {
        "name": f"OpenThread Border Router ({title})",
        "version": version,
        "new_install_prompt_erase": True,
        "new_install_improv_wait_time": 15,
        "builds": [{"chipFamily": chip_family(chip), "parts": [{"path": image, "offset": 0}]}],
    }


def merge_command(chip, parts, build_dir, image):
    command = [sys.executable, "-m", "esptool", "--chip", chip, "merge-bin", "-o", str(image)]
    for part in parts:
        command += [hex(part["offset"]), str(build_dir / part["path"])]
    return command


def package(board_id, device, build_dir, out, version, run=subprocess.run):
    """Merge a finished build into one image at offset 0 and write manifest.json and board.json next to it."""
    board = device.board
    parts = json.loads((build_dir / build.FLASH_PARTS_FILE).read_text())
    if not parts:
        raise ReleaseError(f"{build_dir} has no flash parts")
    folder = Path(out) / slug(board_id)
    folder.mkdir(parents=True, exist_ok=True)
    image = folder / f"{NAME}-{slug(board_id)}-{version}.bin"
    if run(merge_command(board.host_chip, parts, build_dir, image)).returncode:
        raise ReleaseError("esptool merge-bin failed")
    (folder / "manifest.json").write_text(json.dumps(manifest(board.title, board.host_chip, version, image.name),
                                                     indent=2) + "\n")
    info = {
        "board": board_id, "slug": slug(board_id), "title": board.title, "host_chip": board.host_chip,
        "rcp_chip": board.rcp_chip, "version": version, "idf_version": device.idf_version, "file": image.name,
        "size": image.stat().st_size, "sha256": hashlib.sha256(image.read_bytes()).hexdigest(),
    }
    (folder / "board.json").write_text(json.dumps(info, indent=2) + "\n")
    return info


def update_index(index, folder, version, date, dev=False):
    """Put the release in ``folder`` (one <board>/board.json each) at the top of the installer's index.

    The index lists releases newest first; manifest paths are relative to the index. A dev build replaces
    ``index["dev"]`` instead and lives under dev/, overwritten by the next one.
    """
    infos = sorted((json.loads(p.read_text()) for p in Path(folder).glob("*/board.json")), key=lambda i: i["board"])
    if not infos:
        raise ReleaseError(f"no board.json under {folder}")
    entry = {
        "version": version, "idf": infos[0]["idf_version"], "date": date,
        "boards": [{"id": i["board"], "title": i["title"], "chip": i["host_chip"],
                    "manifest": f"{'dev' if dev else version}/{i['slug']}/manifest.json"} for i in infos],
    }
    if dev:
        return {**index, "dev": entry}
    releases = [r for r in index.get("releases", []) if r.get("version") != version]
    return {**index, "releases": [entry, *releases]}


def build_release(board_id, out, version=paths.VERSION):
    device = generic_device(board_id)
    root = paths.DATA / "release" / slug(board_id)
    root.mkdir(parents=True, exist_ok=True)
    meta = build.prepare_build(root, device, "release")
    print(f"== Building {meta['version']} for {board_id}", flush=True)
    meta = build.run_build(root, meta, on_line=lambda line: print(line, flush=True))
    if meta["status"] != "success":
        raise ReleaseError(f"the build failed ({meta.get('error')})")
    info = package(board_id, device, root / meta["id"], out, version)
    build.prune_builds(root)
    print(f"== {info['file']}: {info['size']} bytes, sha256 {info['sha256']}", flush=True)
    return info


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m otbr_builder.release", description=__doc__.splitlines()[0])
    parser.add_argument("--list", action="store_true", help="print the board ids as a JSON list and exit")
    parser.add_argument("--board", help="board preset to build")
    parser.add_argument("--out", type=Path, default=Path("dist/firmware"), help="folder for <board>/ (default: %(default)s)")
    parser.add_argument("--version", default=paths.VERSION, help="version in the file names (default: %(default)s)")
    parser.add_argument("--index", type=Path, help="add the images in --out to this index.json (created if missing)")
    parser.add_argument("--dev", action="store_true", help="with --index: list the images as the dev build")
    args = parser.parse_args(argv)
    if args.list:
        print(json.dumps(sorted(boards.load_all())))
        return 0
    if args.index:
        index = json.loads(args.index.read_text()) if args.index.is_file() else {}
        try:
            index = update_index(index, args.out, args.version, datetime.now(timezone.utc).date().isoformat(),
                                 args.dev)
        except ReleaseError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        args.index.write_text(json.dumps(index, indent=2) + "\n")
        return 0
    if args.board not in boards.load_all():
        parser.error(f"--board must be one of: {', '.join(sorted(boards.load_all()))}")
    try:
        build_release(args.board, args.out, args.version)
    except ReleaseError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
