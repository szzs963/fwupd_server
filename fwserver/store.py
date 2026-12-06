"""The firmware store: <data>/firmware/<type>/current + <version>/ (docs/firmware_tar.md)."""

from dataclasses import dataclass
from pathlib import Path

from .image import ImageError, check_image
from .sidecar import SidecarError, load, type_max_size


class StoreError(Exception):
  """The announced image of a device type cannot be used."""


@dataclass(frozen=True)
class Image:
  dev_type: str
  version: str
  md5: str
  data: bytes
  sig: str = ""  # hex Ed25519 signature, "" if unsigned


def current_version(store: Path, dev_type: str) -> str | None:
  """The version selected in <type>/current, or None if there is no such file."""
  path = store / dev_type / "current"
  try:
    text = path.read_text(encoding="ascii")
  except FileNotFoundError:
    return None
  except (OSError, UnicodeDecodeError) as e:
    raise StoreError(f"{path}: nem olvashato: {e}") from e
  lines = text.split()
  if len(lines) != 1:
    raise StoreError(f"{path}: pontosan egy verzio kell benne")
  return lines[0]


def load_image(store: Path, dev_type: str, version: str, verify_sig=None,
               max_size: int | None = None) -> Image:
  """Load and check <type>/<version>.

  verify_sig(data, sig) raises on a bad signature; when it is given, an
  unsigned image is refused too (DECISIONS.md D-005).
  max_size: the largest image of the type; None: the built-in table.
  """
  vdir = store / dev_type / version
  tomls = sorted(vdir.glob("*.toml"))
  if len(tomls) != 1:
    raise StoreError(f"{vdir}: pontosan egy .toml kell benne (van: {len(tomls)})")
  try:
    size = type_max_size(dev_type, max_size)
    sc = load(tomls[0], size)
  except SidecarError as e:
    raise StoreError(str(e)) from e
  fw = sc["firmware"]
  # check the bytes actually served, not only the file load() has read
  try:
    data = (vdir / fw["file"]).read_bytes()
    info = check_image(data, size)
  except (OSError, ImageError) as e:
    raise StoreError(f"{vdir}: {e}") from e
  if info.md5 != fw["md5"]:
    raise StoreError(f"{vdir}: a kep betoltes kozben megvaltozott")
  sig = sc.get("signature", {}).get("sig", "")
  if verify_sig is not None:
    if not sig:
      raise StoreError(f"{vdir}: a kep nincs alairva")
    try:
      verify_sig(data, sig)
    except ValueError as e:
      raise StoreError(f"{vdir}: {e}") from e
  return Image(dev_type, fw["version"], fw["md5"], data, sig)
