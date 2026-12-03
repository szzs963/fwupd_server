"""Ed25519 signature of the firmware image (DECISIONS.md D-005).

The device side (rtum_io fwmqtt.c, its D-009) verifies pure Ed25519
(RFC 8032) over the whole image file, without pre-hashing.  The public
key is 32 bytes, stored as 64 lowercase hex digits; the signature is 64
bytes, 128 lowercase hex digits.
"""

import re
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (Ed25519PrivateKey,
                                                               Ed25519PublicKey)

from .sidecar import SIG_RE

PUBLIC_KEY_FILE = "fw_ed25519_public.hex"  # in <data root>/keys/


class SignError(ValueError):
  """A key cannot be loaded or a signature is not valid."""


def load_private(path: Path) -> Ed25519PrivateKey:
  """Load a PKCS8 PEM private key (never logged or printed)."""
  try:
    key = serialization.load_pem_private_key(path.read_bytes(), password=None)
  except (OSError, ValueError, TypeError) as e:
    raise SignError(f"{path}: a titkos kulcs nem toltheto be ({type(e).__name__})") from e
  if not isinstance(key, Ed25519PrivateKey):
    raise SignError(f"{path}: nem Ed25519 kulcs")
  return key


def public_from_hex(text: str) -> Ed25519PublicKey:
  text = text.strip()
  if not re.fullmatch(r"[0-9a-f]{64}", text):
    raise SignError("a nyilvanos kulcs nem 64 kisbetus hexa")
  return Ed25519PublicKey.from_public_bytes(bytes.fromhex(text))


def load_public(path: Path) -> Ed25519PublicKey:
  try:
    text = path.read_text(encoding="ascii")
  except (OSError, UnicodeDecodeError) as e:
    raise SignError(f"{path}: nem olvashato: {e}") from e
  try:
    return public_from_hex(text)
  except SignError as e:
    raise SignError(f"{path}: {e}") from e


def public_hex(key: Ed25519PublicKey) -> str:
  return key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()


def key_id(key: Ed25519PublicKey) -> str:
  """Short key identifier for the sidecar: the first 8 bytes of the public key."""
  return public_hex(key)[:16]


def sign(key: Ed25519PrivateKey, data: bytes) -> str:
  return key.sign(data).hex()


def verify(key: Ed25519PublicKey, data: bytes, sig: str) -> None:
  if not SIG_RE.fullmatch(sig):
    raise SignError("az alairas nem 128 kisbetus hexa")
  try:
    key.verify(bytes.fromhex(sig), data)
  except InvalidSignature as e:
    raise SignError("az alairas nem ervenyes") from e
