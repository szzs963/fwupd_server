"""Put a released firmware image into the firmware store.

Creates <out>/<type>/<version>/ with the image and its sidecar (.toml),
see docs/firmware_tar.md.  Called by the release of a firmware project,
after the tag, from a clean checkout of the tag:

    python3 -B <fw_server>/tools/fw_pack.py --type rtumio --version 0.1.0 \\
        --bin build/bin/rtum_io_app.bin --out <store>

It does not touch <type>/current: selecting the announced version is a
separate, manual step (DECISIONS.md D-002).
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fwserver.image import ImageError, check_image  # noqa: E402
from fwserver.sidecar import (DEVICE_TYPES, RELEASE_RE, SidecarError,  # noqa: E402
                              check_file_name, check_fields, load, render,
                              type_max_size)
from fwserver.sign import (SignError, key_id, load_private, sign,  # noqa: E402
                           verify)


class PackError(Exception):
  pass


def git(repo: Path, *args: str) -> str:
  try:
    r = subprocess.run(["git", "-C", str(repo), *args], check=True,
                       capture_output=True, text=True)
  except FileNotFoundError as e:
    raise PackError("a git nem talalhato") from e
  except subprocess.CalledProcessError as e:
    raise PackError(f"git {' '.join(args)}: {e.stderr.strip()}") from e
  return r.stdout.strip()


def parse_args(argv):
  p = argparse.ArgumentParser(
    description="Kiadott firmware-kep elhelyezese a firmware-tarban "
                "(docs/firmware_tar.md).")
  p.add_argument("--type", required=True, dest="dev_type",
                 help=f"eszkoztipus (beepitett: {', '.join(sorted(DEVICE_TYPES))}; "
                      "mas tipushoz --max-size kell)")
  p.add_argument("--max-size", type=lambda s: int(s, 0),
                 help="a tipus legnagyobb kepe bajtban (pl. 0x3c000); a beepitett "
                      "tipusoknal elhagyhato, egyezzen a szerver [type.<tipus>] max_size-aval")
  p.add_argument("--version", required=True, help="a verzio: kiadas X.Y.Z, proba X.Y.Z-pre+build")
  p.add_argument("--bin", required=True, type=Path,
                 help="az app-kep, pl. build/bin/rtum_io_app.bin")
  p.add_argument("--out", required=True, type=Path,
                 help="a firmware-tar gyokere (leteznie kell)")
  p.add_argument("--repo", type=Path, default=Path("."),
                 help="a firmware-projekt git-repoja (alapertek: .)")
  p.add_argument("--project",
                 help="a projekt neve (alapertek: a repo konyvtarneve)")
  p.add_argument("--commit",
                 help="a kiadasi commit (alapertek: a repo HEAD-je)")
  p.add_argument("--released",
                 help="a kiadas ideje eltolassal, ISO 8601 "
                      "(alapertek: a commit ideje)")
  p.add_argument("--no-tag-check", action="store_true",
                 help="ne ellenorizze, hogy a commiton van-e vX.Y.Z tag, "
                      "es hogy tiszta-e a checkout (csak probahoz)")
  p.add_argument("--key", type=Path,
                 help="Ed25519 titkos kulcs (PKCS8 PEM); megadva a kepet alairja "
                      "(DECISIONS.md D-005), nelkule alairatlan kep keszul")
  return p.parse_args(argv)


def collect(a) -> dict:
  """Resolve and check all sidecar fields."""
  repo = a.repo
  commit = git(repo, "rev-parse", "--verify", (a.commit or "HEAD") + "^{commit}")
  project = a.project or Path(git(repo, "rev-parse", "--show-toplevel")).name
  released_text = a.released or git(repo, "show", "-s", "--format=%cI", commit)
  try:
    released = datetime.fromisoformat(released_text)
  except ValueError as e:
    raise PackError(f"a kiadas ideje nem ISO 8601: {released_text!r}") from e
  check_fields(a.dev_type, a.version, project, commit, released)
  # the store keeps the input file name: check it before anything is created
  check_file_name(a.bin.name)
  a.size = type_max_size(a.dev_type, a.max_size)
  if not a.no_tag_check:
    # a development version (0.0.2-dev, 0.1.0+abc) is only for tests (D-007)
    if not RELEASE_RE.fullmatch(a.version):
      raise PackError(f"a {a.version} nem kiadasi verzio (X.Y.Z); "
                      "fejlesztoi verzio csak --no-tag-check-kel csomagolhato")
    tags = git(repo, "tag", "--points-at", commit).split()
    if f"v{a.version}" not in tags:
      raise PackError(
        f"a {commit[:12]} commiton nincs v{a.version} tag "
        f"(van: {', '.join(tags) or 'semmi'})")
    # The image must be built from a clean checkout of the tag.
    if git(repo, "rev-parse", "HEAD") != commit:
      raise PackError("a repo HEAD-je nem a kiadasi commit; "
                      "a kepet a tag tiszta checkoutjabol kell forditani")
    if git(repo, "status", "--porcelain", "--untracked-files=no"):
      raise PackError("a repo munkakonyvtara nem tiszta; "
                      "a kepet a tag tiszta checkoutjabol kell forditani")
  return dict(project=project, commit=commit, released=released)


def pack(a) -> Path:
  fields = collect(a)
  try:
    data = a.bin.read_bytes()
  except OSError as e:
    raise PackError(f"a kep nem olvashato: {e}") from e
  try:
    info = check_image(data, a.size)
  except ImageError as e:
    raise PackError(f"{a.bin}: {e}") from e

  key, sig = "", ""
  if a.key is not None:
    try:
      private = load_private(a.key)
      sig = sign(private, data)
      # check the signature with the public half, the way the server will
      verify(private.public_key(), data, sig)
    except SignError as e:
      raise PackError(str(e)) from e
    key = key_id(private.public_key())

  if not a.out.is_dir():
    raise PackError(f"a firmware-tar nem letezik: {a.out}")
  type_dir = a.out / a.dev_type
  final = type_dir / a.version
  if final.exists():
    raise PackError(f"mar letezik, kiadas utan nem valtozhat: {final}")
  type_dir.mkdir(exist_ok=True)

  file_name = a.bin.name
  text = render(a.dev_type, a.version, file_name, info.prg_length, info.md5,
                key_id=key, sig=sig, **fields)
  # Build <tmp>/<type>/<version> next to the final directory, check it
  # the way the server will, then rename it into place: the store never
  # holds a half written or unchecked version directory.
  tmp = Path(tempfile.mkdtemp(prefix=f".{a.version}.", dir=type_dir))
  try:
    vdir = tmp / a.dev_type / a.version
    vdir.mkdir(parents=True)
    shutil.copyfile(a.bin, vdir / file_name)
    toml_path = vdir / (Path(file_name).stem + ".toml")
    toml_path.write_text(text, encoding="utf-8")
    try:
      load(toml_path, a.size)
    except SidecarError as e:
      raise PackError(f"az elkeszult konyvtar ellenorzese nem sikerult: {e}") from e
    os.rename(vdir, final)
  finally:
    shutil.rmtree(tmp, ignore_errors=True)
  return final


def main(argv=None) -> int:
  a = parse_args(argv)
  try:
    final = pack(a)
  except (PackError, SidecarError) as e:
    print(f"fw_pack: hiba: {e}", file=sys.stderr)
    return 1
  print(f"fw_pack: kesz: {final}"
        + (" (alairva)" if a.key is not None else " (ALAIRATLAN)"))
  print(f"  A bejelenteshez: echo {a.version} > {final.parent / 'current'}")
  return 0


if __name__ == "__main__":
  sys.exit(main())
