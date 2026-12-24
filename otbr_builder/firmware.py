"""Build one device: the RCP (ot_rcp for the configured radio chip) and the border router host firmware.

Runs the same on Linux, macOS and Windows. It is a program of its own (``python -m otbr_builder.firmware``), so the
dashboard and the command line run it as a child process and stream its output.

    python -m otbr_builder.firmware <inputs.json> <out_dir> [--rebuild-rcp] [--clean] [--sources DIR] [--data DIR] [--idf-root DIR]

inputs.json comes from config.build_inputs(); <out_dir>/ota_token holds the OTA key.
This module does not import the rest of the package.
"""
import argparse
import fnmatch
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

WINDOWS = os.name == "nt"
DEFAULT_ASSETS = "dl.espressif.com/github_assets"
# Build outputs inside the synced tree: they survive the sync, so builds stay incremental.
KEEP = ("examples/*/build", "examples/*/managed_components", "examples/*/sdkconfig", "examples/*/sdkconfig.old",
        "examples/*/dependencies.lock", "examples/*/sdkconfig.builder", "examples/*/version.txt")


PROGRESS_RE = re.compile(r"^\s*\d+(\.\d+)?%\s*$")


class BuildError(Exception):
    pass


def log(message):
    print(f"== {message}", flush=True)


# ---------- files ----------

def read_text(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def write_text(path, text):
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def put(path, content, mode=0o644):
    """Write a file only when its content changes, so its mtime does not trigger a rebuild. True if it changed."""
    path = Path(path)
    data = content.encode() if isinstance(content, str) else content
    if path.is_file() and path.read_bytes() == data:
        return False
    tmp = path.with_name(path.name + ".tmp")
    tmp.touch(mode=mode)
    tmp.write_bytes(data)
    os.replace(tmp, path)
    return True


def rmtree(path):
    """Remove a tree, also read-only files (as Windows leaves behind) and a missing path."""
    def onerror(func, p, _exc):
        os.chmod(p, stat.S_IWRITE)
        func(p)
    if os.path.lexists(path):
        shutil.rmtree(path, onerror=onerror)


def remove(path):
    """Remove a file, symlink or directory tree; a missing path is fine."""
    path = Path(path)
    if path.is_dir() and not path.is_symlink():
        rmtree(path)
    elif path.is_symlink():
        path.unlink()
    elif path.exists():
        path.chmod(stat.S_IWRITE | stat.S_IREAD)
        path.unlink()


def long_path(path):
    """On Windows the extended-length prefix lifts the 260 character limit for the calls that take it."""
    path = os.path.abspath(path)
    return "\\\\?\\" + path if WINDOWS and not path.startswith("\\\\?\\") else path


def sync_tree(src, dst, keep=()):
    """Make dst the same as src, like ``rsync -a --delete``: only files whose size or mtime differ are copied.

    Paths in dst matching a ``keep`` pattern (relative, forward slashes) are neither copied over nor deleted.
    """
    src, dst = Path(src), Path(dst)

    def kept(rel):
        return any(fnmatch.fnmatch(rel, pattern) for pattern in keep)

    dst.mkdir(parents=True, exist_ok=True)
    seen = set()
    for root, dirs, files in os.walk(src):
        rel_root = Path(root).relative_to(src)
        dirs[:] = [d for d in dirs if not kept((rel_root / d).as_posix())]
        for name in dirs:
            if (dst / rel_root / name).is_symlink() or (dst / rel_root / name).is_file():
                remove(dst / rel_root / name)
            (dst / rel_root / name).mkdir(parents=True, exist_ok=True)
            seen.add((rel_root / name).as_posix())
        for name in files:
            rel = (rel_root / name).as_posix()
            if kept(rel):
                continue
            seen.add(rel)
            source, target = Path(root) / name, dst / rel_root / name
            if target.is_symlink() or target.is_dir():
                remove(target)
            if target.exists():
                a, b = source.stat(), target.stat()
                if a.st_size == b.st_size and int(a.st_mtime) == int(b.st_mtime):
                    continue
            shutil.copy2(source, target)
    for root, dirs, files in os.walk(dst):
        rel_root = Path(root).relative_to(dst)
        for name in list(dirs) + files:
            rel = (rel_root / name).as_posix()
            if kept(rel):
                dirs[:] = [d for d in dirs if d != name]
            elif rel not in seen:
                remove(Path(root) / name)
                dirs[:] = [d for d in dirs if d != name]


# ---------- downloads ----------

def download(url, target):
    last = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=60) as response, open(target, "wb") as out:
                shutil.copyfileobj(response, out)
            return
        except OSError as exc:  # URLError and HTTPError are OSErrors
            last = exc
            time.sleep(2 * (attempt + 1))
    raise BuildError(f"could not download {url}: {last}")


def unzip(archive, dest):
    """Extract a zip keeping the permission bits and symlinks (the scripts in ESP-IDF must stay executable)."""
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            target = Path(long_path(Path(dest) / info.filename))
            mode = info.external_attr >> 16
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            if stat.S_ISLNK(mode) and not WINDOWS:
                target.unlink(missing_ok=True)
                os.symlink(z.read(info).decode(), target)
                continue
            with z.open(info) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out)
            if mode & 0o111 and not WINDOWS:
                target.chmod(mode & 0o777)


def untar_stripped(url, dest):
    """Download a .tar.gz and extract it to dest without its top-level directory."""
    with tempfile.NamedTemporaryFile(suffix=".tar.gz", delete=False) as tmp:
        pass
    try:
        download(url, tmp.name)
        with tarfile.open(tmp.name, "r:gz") as tar:
            def members():
                for member in tar:
                    parts = member.name.split("/", 1)
                    if len(parts) < 2 or not parts[1] or member.name.startswith("pax_global_header"):
                        continue
                    # The extended-length prefix on Windows accepts backslashes only.
                    member.name = parts[1].replace("/", os.sep)
                    yield member
            kwargs = {"filter": "data"} if hasattr(tarfile, "data_filter") else {}
            tar.extractall(long_path(dest), members=members(), **kwargs)
    finally:
        os.unlink(tmp.name)


# ---------- running things ----------

def run(command, env, cwd=None, extra_env=None):
    env = {**env, **(extra_env or {})}
    printable = " ".join(str(c) for c in command)
    try:
        proc = subprocess.Popen([str(c) for c in command], env=env, cwd=cwd, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    except OSError as exc:
        raise BuildError(f"could not run {printable}: {exc}") from None
    for line in proc.stdout:
        # Download progress would print one line per percent point into the build log.
        if not PROGRESS_RE.match(line):
            print(line, end="", flush=True)
    if proc.wait():
        raise BuildError(f"{printable} exited with {proc.returncode}")


def capture(command, env, cwd=None):
    try:
        return subprocess.run([str(c) for c in command], env=env, cwd=cwd, check=True, capture_output=True,
                              text=True).stdout
    except (subprocess.CalledProcessError, OSError) as exc:
        raise BuildError(f"{' '.join(str(c) for c in command)} failed: {exc}") from None


# ---------- ESP-IDF ----------

class Idf:
    """One ESP-IDF release: downloaded, with its tools installed, and the environment idf.py needs."""

    def __init__(self, root, version, chips, tools_path=None):
        self.version = version
        self.chips = list(dict.fromkeys(chips))
        self.root = Path(root)
        self.path = self.root / f"esp-idf-{version}"
        self.tools_path = Path(tools_path or os.environ.get("IDF_TOOLS_PATH") or self.root.parent / "tools")
        self.env = {**os.environ, "IDF_PATH": str(self.path), "IDF_TOOLS_PATH": str(self.tools_path)}
        # build.py sets PYTHONPATH so this script finds its package. When installed, that is the builder's whole
        # site-packages, whose newer packages would shadow the ones IDF pins in its own environment.
        self.env.pop("PYTHONPATH", None)
        # The interpreter for idf.py comes from the Python environment IDF installs.
        self.python = None

    def install(self):
        marker, targets = self.path / ".otbr-installed", self.path / ".otbr-targets"
        if not marker.is_file():
            rmtree(self.path)
            self.root.mkdir(parents=True, exist_ok=True)
            log(f"Downloading ESP-IDF {self.version}")
            assets = os.environ.get("IDF_GITHUB_ASSETS", DEFAULT_ASSETS)
            with tempfile.TemporaryDirectory() as tmp:
                archive = Path(tmp) / "esp-idf.zip"
                download(f"https://{assets}/espressif/esp-idf/releases/download/{self.version}/"
                         f"esp-idf-{self.version}.zip", archive)
                unzip(archive, self.root)
            # Without .git, IDF reads its version from version.txt.
            if not (self.path / "version.txt").is_file():
                write_text(self.path / "version.txt", self.version + "\n")
            marker.touch()
            targets.touch()
        targets.touch()
        installed = set(read_text(targets).split())
        missing = [c for c in self.chips if c not in installed]
        self.tools_path.mkdir(parents=True, exist_ok=True)
        if missing:
            log(f"Installing ESP-IDF {self.version} tools for {' '.join(missing)} (first use only)")
            self.idf_tools("install", "--targets", ",".join(missing))
            self.idf_tools("install-python-env")
            write_text(targets, "".join(f"{c}\n" for c in sorted(installed | set(missing))))
        # cmake and ninja are install-on-request on Linux; this is a no-op once present.
        self.idf_tools("install", "cmake", "ninja")
        self.activate()
        # A kept Python environment (the image's /opt/esp volume) can miss packages or hold some outside IDF's
        # constraints, for example one set up while PYTHONPATH leaked in. idf.py then refuses to start.
        if not self.python_env_ok():
            log(f"ESP-IDF {self.version}'s Python packages don't match its requirements; reinstalling them")
            self.idf_tools("install-python-env")
            if not self.python_env_ok():
                self.idf_tools("install-python-env", "--reinstall")

    def python_env_ok(self):
        command = [self.python, self.path / "tools" / "idf_tools.py", "check-python-dependencies"]
        return subprocess.run([str(c) for c in command], env=self.env, cwd=self.path,
                              capture_output=True).returncode == 0

    def idf_tools(self, *args, capture_output=False):
        command = [sys.executable, self.path / "tools" / "idf_tools.py", *args]
        return capture(command, self.env, self.path) if capture_output else run(command, self.env, self.path)

    def activate(self):
        """What export.sh does: the tool directories on PATH and the variables idf.py reads."""
        out = self.idf_tools("export", "--format", "key-value", capture_output=True)
        env = dict(self.env)
        for line in out.splitlines():
            if "=" not in line:
                continue
            key, value = line.split("=", 1)
            env[key] = value.replace("$PATH", env.get("PATH", "")).replace("%PATH%", env.get("PATH", ""))
        self.env = env
        venv = env.get("IDF_PYTHON_ENV_PATH")
        if not venv:
            raise BuildError("ESP-IDF did not report its Python environment; is install-python-env done?")
        self.python = Path(venv) / ("Scripts/python.exe" if WINDOWS else "bin/python")
        if not self.python.is_file():
            raise BuildError(f"ESP-IDF Python environment is missing: {self.python}")
        env.pop("PYTHONHOME", None)

    def idf_py(self, *args, cwd=None, extra_env=None):
        run([self.python, self.path / "tools" / "idf.py", *args], self.env, cwd, extra_env)


# ---------- the build ----------

def set_rcp_baud(rcp_dir, baud):
    """ot_rcp hardcodes the Spinel baud rate; the host side reads CONFIG_OTBR_RCP_UART_BAUD."""
    header = Path(rcp_dir) / "main" / "esp_ot_config.h"
    text = read_text(header)
    text = re.sub(r"(\.baud_rate *= *)460800", lambda m: f"{m.group(1)}{baud}", text)
    write_text(header, text)
    if not re.search(rf"baud_rate *= *{baud}", text):
        raise BuildError("could not set RCP baud rate")


def build_rcp(idf, inputs, rcp_dir, rebuild):
    chip, key, baud = inputs["rcp_chip"], inputs["rcp_cache_key"], inputs["rcp_baud"]
    if not rebuild and (rcp_dir / "build" / "esp_ot_rcp.bin").is_file():
        log(f"Reusing cached RCP build {chip}-{key} (tick 'Rebuild RCP' to force)")
        return
    log(f"Building RCP for {chip} ({baud} baud, cache {key})")
    rmtree(rcp_dir)
    rcp_dir.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(idf.path / "examples" / "openthread" / "ot_rcp", rcp_dir)
    # dependencies.lock holds paths relative to the IDF tree, which break in the copy.
    for name in ("build", "sdkconfig", "dependencies.lock", "managed_components"):
        remove(rcp_dir / name)
    set_rcp_baud(rcp_dir, baud)
    defaults = rcp_dir / "sdkconfig.defaults"
    lines = "".join(f"{line}\n" for line in inputs["rcp_sdkconfig"])
    write_text(defaults, read_text(defaults) + "\n# Builder settings\n" + lines)
    idf.idf_py("-C", rcp_dir, "set-target", chip)
    idf.idf_py("-C", rcp_dir, "build")


def apply_patch(patch_file, root):
    try:
        import patch_ng
    except ImportError:
        raise BuildError("the patch-ng package is needed to build: pip install patch-ng") from None
    patch_set = patch_ng.fromfile(str(patch_file))
    # For git patches patch-ng has already dropped the a/ and b/ prefixes.
    strip = 0 if patch_set and patch_set.type == "git" else 1
    if not patch_set or not patch_set.apply(strip=strip, root=str(root)):
        raise BuildError(f"could not apply {Path(patch_file).name}")


def fetch_sources(sources, data):
    """esp-thread-br at the pinned ref with esp-thread-br.patch applied. Returns its directory."""
    ref = read_text(sources / "esp-thread-br.ref").strip()
    src_root = Path(data) / "src"
    src = src_root / f"esp-thread-br-{ref}"
    if not src.is_dir():
        log(f"Downloading esp-thread-br {ref}")
        src_root.mkdir(parents=True, exist_ok=True)
        tmp = Path(str(src) + ".tmp")
        rmtree(tmp)
        tmp.mkdir()
        untar_stripped(f"https://codeload.github.com/espressif/esp-thread-br/tar.gz/{ref}", tmp)
        os.replace(tmp, src)
    # Patched once per (ref, patch) so synced files keep their mtimes and ninja only rebuilds what changed.
    patch_file = sources / "esp-thread-br.patch"
    patched = Path(f"{src}-p{hashlib.sha256(patch_file.read_bytes()).hexdigest()[:12]}")
    if not patched.is_dir():
        log("Applying esp-thread-br.patch")
        tmp = Path(str(patched) + ".tmp")
        rmtree(tmp)
        shutil.copytree(src, tmp)
        apply_patch(patch_file, tmp)
        os.replace(tmp, patched)
        for old in src_root.glob("esp-thread-br-*-p*"):
            if old != patched and not old.name.endswith(".tmp"):
                rmtree(old)
    return patched


def build_host(idf, inputs, out, rebuild_clean, sources, data, rcp_dir, patched):
    device, idf_ver, chip = inputs["device"], inputs["idf_version"], inputs["host_chip"]
    work = Path(data) / "work" / f"{device}-{idf_ver}"
    br = work / "esp-thread-br" / "examples" / "basic_thread_border_router"
    log(f"Syncing sources into {work}")
    (work / "components").mkdir(parents=True, exist_ok=True)
    (work / "secrets").mkdir(parents=True, exist_ok=True)
    os.chmod(work / "secrets", 0o700)
    sync_tree(patched, work / "esp-thread-br", keep=KEEP)
    for component in sorted((sources / "components").iterdir()):
        if component.is_dir():
            sync_tree(component, work / "components" / component.name)
    # Kept between builds (the same key is in secrets.yaml): recreating it would force a CMake reconfigure.
    put(work / "secrets" / "ota_token", (out / "ota_token").read_bytes(), 0o600)
    if rebuild_clean:
        log("Clean build: removing build cache and managed components")
        for name in ("build", "managed_components"):
            rmtree(br / name)
        (br / "dependencies.lock").unlink(missing_ok=True)

    # The version lives in version.txt, not sdkconfig: a new sdkconfig.h would recompile every file.
    put(br / "version.txt", inputs["project_ver"] + "\n")
    # as_posix(): CMake wants forward slashes, and a backslash would be an escape in the .builder file.
    builder_config = f'CONFIG_RCP_SRC_DIR="{(rcp_dir / "build").as_posix()}"\n' + "".join(
        f"{line}\n" for line in inputs["host_sdkconfig"])
    changed = put(br / "sdkconfig.builder", builder_config, 0o600)
    sdkconfig = br / "sdkconfig"
    if changed or not sdkconfig.is_file() or (br / "sdkconfig.defaults").stat().st_mtime > sdkconfig.stat().st_mtime:
        # Defaults only apply to options missing from sdkconfig, so regenerate it when they change.
        sdkconfig.unlink(missing_ok=True)
    args = ["-C", br, "-D", "SDKCONFIG_DEFAULTS=sdkconfig.defaults;sdkconfig.builder"]

    # IDF's openthread component compiles the CMake configure time into every file (OPENTHREAD_BUILD_DATETIME), and
    # version.txt changes force a configure on each build. Pinning SOURCE_DATE_EPOCH to the last config change for
    # the configure step keeps that define stable; compiles still see real time, so the app's build date is right.
    pinned = {"SOURCE_DATE_EPOCH": str(int((br / "sdkconfig.builder").stat().st_mtime))}
    log(f"Building border router for {chip}")
    cache = br / "build" / "CMakeCache.txt"
    if not cache.is_file() or f"IDF_TARGET:STRING={chip}" not in read_text(cache).splitlines():
        idf.idf_py(*args, "set-target", chip, extra_env=pinned)
    idf.idf_py(*args, "reconfigure", extra_env=pinned)
    idf.idf_py(*args, "build")
    return br


def publish(br, out):
    shutil.copy(br / "build" / "ota_with_rcp_image", out)
    # The published sdkconfig must not carry the Wi-Fi password.
    redacted = re.sub(r"^CONFIG_EXAMPLE_WIFI_PASSWORD=.*$", 'CONFIG_EXAMPLE_WIFI_PASSWORD="<redacted>"',
                      read_text(br / "sdkconfig"), flags=re.M)
    write_text(out / "sdkconfig", redacted)
    # Full-flash parts for USB flashing (ESP Web Tools). NVS at 0x9000 is not among them.
    build = br / "build"
    args = json.loads(read_text(build / "flasher_args.json"))
    parts = []
    for offset, rel in sorted(args["flash_files"].items(), key=lambda kv: int(kv[0], 16)):
        name = Path(rel).name
        shutil.copy(build / rel, out / name)
        parts.append({"path": name, "offset": int(offset, 16)})
    write_text(out / "flash_parts.json", json.dumps(parts, indent=2))
    log("Flash parts: " + ", ".join(f"{p['path']}@{p['offset']:#x}" for p in parts))
    log(f"BUILD_OK {(out / 'ota_with_rcp_image').stat().st_size} byte OTA image")


def build(inputs, out, sources, data, idf_root, rebuild_rcp=False, clean=False, tools_path=None):
    """Build the firmware described by ``inputs`` (a dict from config.build_inputs()) into the directory ``out``."""
    out, sources, data = Path(out), Path(sources), Path(data)
    idf = Idf(idf_root, inputs["idf_version"], [inputs["host_chip"], inputs["rcp_chip"]], tools_path)
    idf.install()
    idf.idf_py("--version")
    rcp_dir = data / "rcp" / f"{inputs['rcp_chip']}-{inputs['rcp_cache_key']}" / "ot_rcp"
    build_rcp(idf, inputs, rcp_dir, rebuild_rcp)
    patched = fetch_sources(sources, data)
    br = build_host(idf, inputs, out, clean, sources, data, rcp_dir, patched)
    publish(br, out)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m otbr_builder.firmware", description=__doc__.split("\n\n")[0])
    parser.add_argument("inputs", help="build inputs (JSON)")
    parser.add_argument("out", help="directory for the result; holds ota_token")
    parser.add_argument("--rebuild-rcp", action="store_true", help="build the RCP even if a cached build exists")
    parser.add_argument("--clean", action="store_true", help="remove the build cache and managed components first")
    parser.add_argument("--sources", default=str(Path(__file__).resolve().parent / "sources"),
                        help="folder with esp-thread-br.ref, esp-thread-br.patch and components/ (default: the packaged one)")
    parser.add_argument("--data", default=os.environ.get("OTBR_DATA"), help="folder for sources and build caches")
    parser.add_argument("--idf-root", default=os.environ.get("OTBR_IDF_ROOT"), help="folder for ESP-IDF releases")
    args = parser.parse_args(argv)
    missing = [name for name in ("data", "idf_root") if not getattr(args, name)]
    if missing:
        parser.error("missing " + ", ".join("--" + name.replace("_", "-") for name in missing))
    try:
        build(json.loads(read_text(args.inputs)), args.out, args.sources, args.data, args.idf_root,
              args.rebuild_rcp, args.clean)
    except BuildError as exc:
        print(f"== BUILD_FAILED {exc}", flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
