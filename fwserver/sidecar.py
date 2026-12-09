"""The sidecar file (.toml) next to each image in the firmware store.

Format: docs/firmware_tar.md.  Written by tools/fw_pack.py, read and
checked by the server.
"""

import re
import tomllib
from datetime import datetime
from pathlib import Path

from .image import ImageError, check_image

FORMAT = 1

# Built-in device types (topic branch names) and the largest image each accepts: the
# MasterGood devices. Another project adds its own types in config.toml ([type.<name>]
# max_size) and the fw_pack --max-size option; these are only the defaults.
# rtucms (RTUC_MASTER, ESP32) is not covered yet: fw_mqtt.md.
APPSTORE_SIZE = 256 * 1024
DEVICE_TYPES = {
  "rtumio": APPSTORE_SIZE,
  "rtumsw": APPSTORE_SIZE,
  "rtucsl": APPSTORE_SIZE,
  # WAN card (STM32F407VE), updated through its host (szzs_sys_mqtt_protocol D-005):
  # its app area is 0x3c000 (szzs_sw_eth_ksz8863_wan CMakeLists.txt LENGTH_OF_APPROM)
  "ethwan": 0x3C000,
  # LAN card (STM32F407VE), directly over UDP (fwupd D-008): its app area is 0x3c000
  # (szzs_sw_eth_ksz8863_lan CMakeLists.txt LENGTH_OF_APPROM)
  "ethlan": 0x3C000,
}

# SemVer 2.0.0: X.Y.Z, optional pre-release (-dev) and build metadata (+unknown);
# a release (tag checked by fw_pack) is plain X.Y.Z (DECISIONS.md D-007).
# The charset is safe as a directory name and as a space separated 'info' field.
RELEASE_RE = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
_IDENTS = r"[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*"
VERSION_RE = re.compile(RELEASE_RE.pattern + rf"(?:-{_IDENTS})?(?:\+{_IDENTS})?")
# the device stores 'info' v= in a fixed buffer: fwupd fwupdVER_MAX = 47 chars
# (fwupd 04587cd; 23 up to fwupd 0.2.0), DECISIONS.md D-008
VERSION_MAX = 47
# a type name is a topic level and a directory name (szzs_sys_mqtt_protocol docs/mqtt.md 3.1)
TYPE_RE = re.compile(r"[a-z0-9]{1,16}")
COMMIT_RE = re.compile(r"[0-9a-f]{40}")
NAME_RE = re.compile(r"[A-Za-z0-9_.-]+")
# the image file name: only in the store and in the sidecar 'file', never on the wire;
# '+' allowed, it comes with SemVer build metadata (B_0.0.1-dev+proba1_app.bin)
FILE_NAME_RE = re.compile(r"[A-Za-z0-9_+-][A-Za-z0-9_.+-]*")
MD5_RE = re.compile(r"[0-9a-f]{32}")
# [signature] (DECISIONS.md D-005): pure Ed25519 over the whole image file
SIG_ALG = "ed25519"
SIG_RE = re.compile(r"[0-9a-f]{128}")
KEY_ID_RE = re.compile(r"[0-9a-f]{16}")


class SidecarError(Exception):
  """The sidecar file or its image is not valid."""


def type_max_size(dev_type: str, max_size: int | None = None) -> int:
  """The largest image of a type: max_size if given, else the built-in table."""
  if not TYPE_RE.fullmatch(dev_type):
    raise SidecarError(f"ervenytelen eszkoztipus-nev ([a-z0-9], 1-16): {dev_type!r}")
  if max_size is not None:
    if max_size <= 0:
      raise SidecarError(f"{dev_type}: a max_size pozitiv kell")
    return max_size
  if dev_type not in DEVICE_TYPES:
    raise SidecarError(
      f"ismeretlen eszkoztipus: {dev_type!r} "
      f"(beepitett: {', '.join(sorted(DEVICE_TYPES))}; mas tipushoz max_size kell)")
  return DEVICE_TYPES[dev_type]


def check_fields(dev_type: str, version: str, project: str, commit: str,
                 released: datetime) -> None:
  if not TYPE_RE.fullmatch(dev_type):
    raise SidecarError(f"ervenytelen eszkoztipus-nev ([a-z0-9], 1-16): {dev_type!r}")
  if len(version) > VERSION_MAX or not VERSION_RE.fullmatch(version):
    raise SidecarError(f"a verzio nem SemVer alaku (X.Y.Z[-pre][+build]): {version!r}")
  if not NAME_RE.fullmatch(project):
    raise SidecarError(f"ervenytelen projektnev: {project!r}")
  if not COMMIT_RE.fullmatch(commit):
    raise SidecarError(f"a commit nem teljes, kisbetus hash: {commit!r}")
  if released.tzinfo is None:
    raise SidecarError("a kiadas idejebol hianyzik az eltolas (idozona)")


def check_file_name(file_name: str) -> None:
  """Check the image file name the way the sidecar and the store need it."""
  if not FILE_NAME_RE.fullmatch(file_name):
    raise SidecarError(
      f"ervenytelen kepfajl-nev (betu, szam, '_', '.', '+', '-'; nem kezdodhet ponttal): "
      f"{file_name!r}")


def render(dev_type: str, version: str, file_name: str, length: int,
           md5: str, project: str, commit: str, released: datetime,
           key_id: str = "", sig: str = "") -> str:
  """Return the sidecar text.  All values must be checked already.

  Without sig the [signature] table is left out (unsigned image).
  """
  check_file_name(file_name)
  if not MD5_RE.fullmatch(md5):
    raise SidecarError(f"ervenytelen MD5: {md5!r}")
  if sig and (not SIG_RE.fullmatch(sig) or not KEY_ID_RE.fullmatch(key_id)):
    raise SidecarError("ervenytelen alairas vagy kulcsazonosito")
  signature = (
    "\n"
    "[signature]\n"
    f'alg = "{SIG_ALG}"\n'
    f'key = "{key_id}"\n'
    f'sig = "{sig}"\n'
  ) if sig else ""
  return (
    f"format  = {FORMAT}\n"
    "\n"
    "[firmware]\n"
    f'type    = "{dev_type}"\n'
    f'version = "{version}"\n'
    f'file    = "{file_name}"\n'
    f"len     = {length}\n"
    f'md5     = "{md5}"\n'
    "\n"
    "[source]\n"
    f'project  = "{project}"\n'
    f'commit   = "{commit}"\n'
    f"released = {released.isoformat()}\n"
    + signature
  )


def load(toml_path: Path, max_size: int | None = None) -> dict:
  """Load a sidecar and check it against its directory and image.

  The store layout is <store>/<type>/<version>/<file> + <stem>.toml.
  max_size: the largest image of the type; None: the built-in table.
  Returns the parsed sidecar.
  """
  try:
    with open(toml_path, "rb") as f:
      sc = tomllib.load(f)
  except (OSError, tomllib.TOMLDecodeError) as e:
    raise SidecarError(f"{toml_path}: nem olvashato: {e}") from e
  if sc.get("format") != FORMAT:
    raise SidecarError(f"{toml_path}: ismeretlen format: {sc.get('format')!r}")
  try:
    fw = sc["firmware"]
    src = sc["source"]
    dev_type, version, file_name = fw["type"], fw["version"], fw["file"]
    length, md5 = fw["len"], fw["md5"]
    check_fields(dev_type, version, src["project"], src["commit"],
                 src["released"])
    size = type_max_size(dev_type, max_size)
    if "signature" in sc:
      s = sc["signature"]
      if (s["alg"] != SIG_ALG or not KEY_ID_RE.fullmatch(s["key"])
          or not SIG_RE.fullmatch(s["sig"])):
        raise SidecarError("hibas [signature]: alg/key/sig")
  except (KeyError, TypeError, AttributeError) as e:
    raise SidecarError(f"{toml_path}: hianyzo vagy hibas mezo: {e}") from e
  except SidecarError as e:
    raise SidecarError(f"{toml_path}: {e}") from e
  vdir = toml_path.parent
  if vdir.name != version or vdir.parent.name != dev_type:
    raise SidecarError(
      f"{toml_path}: a tipus/verzio ({dev_type}/{version}) nem egyezik "
      f"a konyvtarral ({vdir.parent.name}/{vdir.name})")
  if not FILE_NAME_RE.fullmatch(file_name) or Path(file_name).stem != toml_path.stem:
    raise SidecarError(f"{toml_path}: a kepfajl neve nem illik hozza: {file_name!r}")
  try:
    data = (vdir / file_name).read_bytes()
    info = check_image(data, size)
  except OSError as e:
    raise SidecarError(f"{toml_path}: a kep nem olvashato: {e}") from e
  except ImageError as e:
    raise SidecarError(f"{vdir / file_name}: {e}") from e
  if info.prg_length != length or info.md5 != md5:
    raise SidecarError(
      f"{toml_path}: a len/md5 ({length}, {md5}) nem egyezik a kepbol "
      f"szamolttal ({info.prg_length}, {info.md5})")
  return sc
