"""Run the server.

    SHEET_SIGNING_KEY=<64 hex characters> python -m server --port 8111

There is no default key and there will not be one. A key invented at start-up
signs reports that can never be checked again, and nothing would go wrong
until somebody tried to check one.

    python -m server --new-key        # prints a key, signs nothing, stores nothing

The B2B door is a different server and is started separately, BECAUSE IT HAS NO
SIGNING KEY AND MUST NOT BE GIVEN ONE (`ppb`, docs/batch-api-decision.md):

    python -m server --batch --port 8112
    python -m server --new-api-key "a prop firm"    # printed once, never again
"""
import argparse
import os
import secrets
import sys
from pathlib import Path

from server.apikeys import Keys
from server.app import serve
from server.batch_api import serve as serve_batch
from server.keys import ENV, NoKey, key_from_environment, public_hex
from server.store import Store
from server.tokens import Tokens

#: Beside the other things this repository keeps and does not commit.
ROOT = Path(__file__).resolve().parents[1]
SHEETS = ROOT / "data" / "sheets"
#: Fingerprints, not tokens. See server/tokens.py.
MINTED = ROOT / "data" / "tokens"
#: Fingerprints, not keys. See server/apikeys.py.
API_KEYS = ROOT / "data" / "api_keys"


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
    parse.add_argument("--api-keys", default=str(API_KEYS))
    parse.add_argument("--new-api-key", metavar="LABEL",
                       help="mint one API key for the batch door, print it "
                            "once, and exit")
    parse.add_argument("--batch", action="store_true",
                       help="serve the keyed batch door, which has no signing "
                            "key and cannot issue a report")
    args = parse.parse_args(argv)

    if args.new_api_key:
        # Printed once, to a terminal. What is kept is its fingerprint, so this
        # is the only moment the key exists anywhere we can see it.
        print(Keys(args.api_keys).mint(args.new_api_key))
        return 0

    if args.batch:
        # No signing key is read, not even if one is in the environment: this
        # door cannot sign, and starting it must not depend on the secret that
        # would let it.
        httpd = serve_batch(Keys(args.api_keys), args.host, args.port)
        host, port = httpd.server_address[0], httpd.server_address[1]
        print("batch door on http://{}:{}  (no signing key; POST /batch)"
              .format(host, port))
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            httpd.server_close()
        return 0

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
