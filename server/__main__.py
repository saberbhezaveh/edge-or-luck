"""Run the server.

    SHEET_SIGNING_KEY=<64 hex characters> python -m server --port 8111

There is no default key and there will not be one. A key invented at start-up
signs reports that can never be checked again, and nothing would go wrong
until somebody tried to check one.

    python -m server --new-key        # prints a key, signs nothing, stores nothing
"""
import argparse
import os
import secrets
import sys
from pathlib import Path

from server.app import serve
from server.keys import ENV, NoKey, key_from_environment, public_hex
from server.store import Store
from server.tokens import Tokens

#: Beside the other things this repository keeps and does not commit.
ROOT = Path(__file__).resolve().parents[1]
SHEETS = ROOT / "data" / "sheets"
#: Fingerprints, not tokens. See server/tokens.py.
MINTED = ROOT / "data" / "tokens"


def main(argv=None) -> int:
    parse = argparse.ArgumentParser(prog="python -m server")
    parse.add_argument("--host", default="127.0.0.1")
    parse.add_argument("--port", type=int, default=8111)
    parse.add_argument("--store", default=str(SHEETS))
    parse.add_argument("--tokens", default=str(MINTED))
    parse.add_argument("--new-token", metavar="NOTE", nargs="?", const="",
                       help="mint one token, print it once, and exit")
    parse.add_argument("--base", default=None,
                       help="the address this server is reached at, for the "
                            "copyable check-it-yourself command")
    parse.add_argument("--new-key", action="store_true",
                       help="print a fresh signing key and exit")
    args = parse.parse_args(argv)

    if args.new_token is not None:
        # Printed once, to a terminal. What is kept is its fingerprint, so
        # this is the only moment the token exists anywhere we can see.
        print(Tokens(args.tokens).mint(args.new_token or None))
        return 0

    if args.new_key:
        # To a terminal, once, so it can be put somewhere safe. Nothing here
        # writes it to a file, and nothing reads it back from one.
        print(secrets.token_hex(32))
        return 0

    try:
        key = key_from_environment()
    except NoKey as missing:
        print("{}\n\nMake one with: python -m server --new-key".format(missing),
              file=sys.stderr)
        return 2

    httpd = serve(key, Store(args.store), Tokens(args.tokens),
                  args.host, args.port, base=args.base)
    host, port = httpd.server_address[0], httpd.server_address[1]
    print("serving on http://{}:{}  public key {}".format(host, port, public_hex(key)))
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
