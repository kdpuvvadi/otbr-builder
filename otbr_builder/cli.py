"""The ``esp-otbr-builder`` command."""
import argparse
import os
import sys
from pathlib import Path

from . import paths


def dashboard(args):
    paths.configure(config=args.config, data=args.data, idf_root=args.idf_root)
    paths.CONFIG.mkdir(parents=True, exist_ok=True)
    print(f"Dashboard: http://{'localhost' if args.host in ('0.0.0.0', '::') else args.host}:{args.port}  "
          f"(configs in {paths.CONFIG}, caches in {paths.DATA})", flush=True)
    from . import app  # Flask and its dependencies load only for the dashboard
    app.main(host=args.host, port=args.port)
    return 0


def version(_args):
    print(paths.VERSION)
    return 0


def parser():
    top = argparse.ArgumentParser(prog="esp-otbr-builder",
                                  description="Build, flash and update ESP Thread Border Router firmware.")
    top.add_argument("--version", action="version", version=f"esp-otbr-builder {paths.VERSION}")
    commands = top.add_subparsers(dest="command", metavar="COMMAND")

    dash = commands.add_parser("dashboard", help="run the web dashboard",
                               description="Run the web dashboard for the device configs in CONFIG_DIR.")
    dash.add_argument("config", metavar="CONFIG_DIR", type=Path,
                      help="folder with otbr.yaml-style device configs and secrets.yaml")
    dash.add_argument("--data", type=Path, help="folder for builds and caches (default: OTBR_DATA or the cache folder)")
    dash.add_argument("--idf-root", type=Path, help="folder for ESP-IDF releases (default: OTBR_IDF_ROOT or the cache folder)")
    dash.add_argument("--host", default="0.0.0.0", help="address to listen on (default: all)")
    dash.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8090")), help="port (default: 8090)")
    dash.set_defaults(run=dashboard)

    ver = commands.add_parser("version", help="print the version")
    ver.set_defaults(run=version)
    return top


def main(argv=None):
    top = parser()
    args = top.parse_args(argv)
    if not getattr(args, "run", None):
        top.print_help()
        return 2
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
