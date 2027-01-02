"""``redaktion``: start the local editorial workplace.

    open-intelligence redaktion --workspace fall-altersvorsorge --actor NAME [--store DIR] [--port N] [--no-browser]
                                [--export-dir DIR] [--manage-releases]

Binds to 127.0.0.1 only and prints the start address with a one-time random token; the browser opens it
unless ``--no-browser``. Whoever has that address works with the authority of the operator who started
the Redaktion; it is not a multi-user application. Stop it with Ctrl+C.
"""

import argparse
import os
import secrets
import socket
import sys
import webbrowser

from open_intelligence import cli_common

HOST = "127.0.0.1"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="open-intelligence redaktion", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    cli_common.add_common(parser, json=False)
    parser.add_argument("--port", type=int, default=0, help="port on 127.0.0.1 (default: a free one)")
    parser.add_argument("--no-browser", action="store_true", help="only print the address")
    parser.add_argument("--export-dir", help="folder for released exports (default: 'exporte' next to the store)")
    parser.add_argument("--manage-releases", action="store_true", dest="manage_releases",
                        help="also offer the management of research releases (it names the other workspaces of "
                             "the store as possible targets); without it the Redaktion only searches")
    return parser


def _key(given: str = "OI_MODEL_KEY_FD", of: str = "the model") -> str | None:
    """The key ``of`` the model, the Bundestag or the Lobbyregister a starter hands over through a pipe, or None if there is none. ``given`` names
    the open file descriptor, never the key; read once. Nothing of what was read is named in an error."""
    descriptor = os.environ.pop(given, None)
    if descriptor is None:
        return None
    try:
        with open(int(descriptor), "rb") as handle:
            raw = handle.read(1001)
        key = raw.decode("ascii").strip()
    except (OSError, ValueError):
        raise ValueError(f"the key of {of} cannot be read from the given file descriptor") from None
    if len(raw) > 1000 or not key.isprintable():
        raise ValueError(f"what was given as the key of {of} is none")
    return key or None


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((HOST, 0))
        return sock.getsockname()[1]


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        import uvicorn
        from open_intelligence.redaktion.app import Config, create_app
    except ImportError as error:
        print(f"error: the Redaktion needs its dependency group (uv sync --group redaktion): {error}", file=sys.stderr)
        return cli_common.USAGE
    try:
        cli_common.context(args.store, args.workspace)  # fails now, not at the first request
        config = Config(args.store, args.workspace, args.actor, secrets.token_urlsafe(32), export_dir=args.export_dir,
                        manage_releases=args.manage_releases, model_key=_key(), dip_key=_key("OI_DIP_KEY_FD", "the Bundestag"),
                        register_key=_key("OI_REGISTER_KEY_FD", "the Lobbyregister"))
    except Exception as error:  # noqa: BLE001 - a usage error of any kind is reported, not a traceback
        print(f"error: {error}", file=sys.stderr)
        return cli_common.USAGE
    port = args.port or _free_port()
    address = f"http://{HOST}:{port}/?token={config.token}"
    print(f"Redaktion für {args.workspace or 'den öffentlichen Bereich'} als {config.actor}: {address}", flush=True)
    print("Nur auf diesem Rechner erreichbar; beenden mit Strg+C.", flush=True)
    if not args.no_browser:
        webbrowser.open(address)
    uvicorn.run(create_app(config), host=HOST, port=port, log_level="warning", server_header=False,
                proxy_headers=False)
    return cli_common.OK
