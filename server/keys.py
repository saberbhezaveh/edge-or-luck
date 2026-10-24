"""The signing key, and the only two things done with it.

Ed25519, and the public key is published. The alternative was a shared secret
that only we can check, and it fails the test this whole product is built on:
a buyer holding a sheet would have to come to us and take our word that it is
ours. With a public key they can check it without us, and they can still check
it if we are gone.

The private key is never written to a file by this code, never logged, never
put in a response and never carried in a sheet. It arrives as an environment
variable holding the 32 raw bytes as hex and is turned into a key object once.
"""
import os
from typing import Optional

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization as _ser
from cryptography.hazmat.primitives.asymmetric.ed25519 import (Ed25519PrivateKey,
                                                               Ed25519PublicKey)

from server.canonical import canonical_bytes

#: Where the server looks. Nothing else in the repository reads this name.
ENV = "SHEET_SIGNING_KEY"

RAW = 32          # an Ed25519 private key is 32 bytes, definitionally


class NoKey(Exception):
    """There is no signing key, so nothing can be signed. Not a default."""


def key_from_hex(text: str) -> Ed25519PrivateKey:
    try:
        raw = bytes.fromhex(str(text).strip())
    except ValueError:
        raise NoKey("the signing key is not hexadecimal")
    if len(raw) != RAW:
        raise NoKey("a signing key is {} bytes; this one is {}".format(RAW, len(raw)))
    return Ed25519PrivateKey.from_private_bytes(raw)


def key_from_environment(environ: Optional[dict] = None) -> Ed25519PrivateKey:
    environ = os.environ if environ is None else environ
    text = environ.get(ENV)
    if not text:
        raise NoKey(
            "there is no {} in the environment, so there is no signing key. "
            "This is not something to generate on the spot: a sheet signed by "
            "a key that exists for one run of the server can never be checked "
            "again".format(ENV))
    return key_from_hex(text)


def public_hex(key) -> str:
    """The half that goes on the verification page."""
    public = key.public_key() if isinstance(key, Ed25519PrivateKey) else key
    return public.public_bytes(_ser.Encoding.Raw, _ser.PublicFormat.Raw).hex()


def sign(key: Ed25519PrivateKey, payload) -> str:
    return key.sign(canonical_bytes(payload)).hex()


def verify(public: str, payload, signature: str) -> bool:
    """True only if these exact bytes were signed by that exact key."""
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(public)).verify(
            bytes.fromhex(signature), canonical_bytes(payload))
    except (InvalidSignature, ValueError):
        return False
    return True


__all__ = ["ENV", "NoKey", "key_from_hex", "key_from_environment",
           "public_hex", "sign", "verify"]
