"""Tests for fwserver.image, fwserver.sidecar and tools/fw_pack.py.

Run from the project root:  python3 -B -m unittest discover -s tests
"""

import hashlib
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fwserver.image import ImageError, check_image  # noqa: E402
from fwserver.image import make_test_image as make_image  # noqa: E402
from fwserver.sidecar import SidecarError, load  # noqa: E402

class ImageTest(unittest.TestCase):
  def test_valid(self):
    data, md5 = make_image()
    info = check_image(data, 256 * 1024)
    self.assertEqual(info.table_offset, 0x188)
    self.assertEqual(info.prg_length, len(data))
    self.assertEqual(info.md5, md5)
    self.assertNotEqual(md5, hashlib.md5(data).hexdigest())

  def test_no_table(self):
    with self.assertRaises(ImageError):
      check_image(bytes(4096), 256 * 1024)

  def test_table_beyond_search(self):
    data, _ = make_image(table_at=0x1F0)  # table would end past 0x200
    with self.assertRaises(ImageError):
      check_image(data, 256 * 1024)

  def test_length_mismatch(self):
    data, _ = make_image()
    with self.assertRaises(ImageError):
      check_image(data + b"\0", 256 * 1024)

  def test_bad_md5(self):
    data, _ = make_image(md5_ok=False)
    with self.assertRaises(ImageError):
      check_image(data, 256 * 1024)

  def test_too_long(self):
    data, _ = make_image()
    with self.assertRaises(ImageError):
      check_image(data, len(data) - 1)

  def test_real_rtum_io_image(self):
    """The build checked by hand on 2026-12-02 (fw_mqtt.md)."""
    p = Path("/media/wrkvol/Projects/satrax/MasterGoodProject/szzs_sw_rtum_io/build/bin/"
             "rtum_io_app.bin")
    if not p.exists():
      self.skipTest(f"nincs meg: {p}")
    data = p.read_bytes()
    if hashlib.md5(data).hexdigest() != "d601265607594ced8f2397204bcb57ee":
      self.skipTest("a rtum_io build azota valtozott")
    info = check_image(data, 256 * 1024)
    self.assertEqual(info.md5, "818e50eb6b9a5fb24e96f5f216ecd0b0")


def git(repo, *args):
  env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
             GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t",
             GIT_COMMITTER_DATE="2026-12-02T14:45:00+01:00",
             GIT_AUTHOR_DATE="2026-12-02T14:45:00+01:00")
  return subprocess.run(["git", "-C", str(repo), *args], check=True,
                        capture_output=True, text=True, env=env).stdout.strip()


class FwPackTest(unittest.TestCase):
  def setUp(self):
    self.tmp = tempfile.TemporaryDirectory()
    t = Path(self.tmp.name)
    self.repo = t / "szzs_sw_test"
    self.store = t / "store"
    self.store.mkdir()
    self.repo.mkdir()
    git(self.repo, "init", "-q")
    git(self.repo, "commit", "-q", "--allow-empty", "-m", "x")
    git(self.repo, "tag", "-a", "v0.1.0", "-m", "0.1.0")
    self.data, self.md5 = make_image()
    self.bin = t / "test_app.bin"
    self.bin.write_bytes(self.data)

  def tearDown(self):
    self.tmp.cleanup()

  def run_pack(self, *extra, version="0.1.0"):
    return subprocess.run(
      [sys.executable, "-B", str(ROOT / "tools/fw_pack.py"),
       "--type", "rtumio", "--version", version, "--bin", str(self.bin),
       "--out", str(self.store), "--repo", str(self.repo), *extra],
      capture_output=True, text=True)

  def test_pack(self):
    r = self.run_pack()
    self.assertEqual(r.returncode, 0, r.stderr)
    vdir = self.store / "rtumio/0.1.0"
    self.assertEqual(sorted(p.name for p in vdir.iterdir()),
                     ["test_app.bin", "test_app.toml"])
    sc = load(vdir / "test_app.toml")
    self.assertEqual(sc["firmware"]["md5"], self.md5)
    self.assertEqual(sc["source"]["project"], "szzs_sw_test")
    self.assertEqual(sc["source"]["released"].isoformat(),
                     "2026-12-02T14:45:00+01:00")
    self.assertEqual([p.name for p in (self.store / "rtumio").iterdir()],
                     ["0.1.0"])  # no temp dir, no current

  def test_no_overwrite(self):
    self.assertEqual(self.run_pack().returncode, 0)
    r = self.run_pack()
    self.assertNotEqual(r.returncode, 0)
    self.assertIn("mar letezik", r.stderr)

  def test_tag_missing(self):
    r = self.run_pack(version="0.2.0")
    self.assertNotEqual(r.returncode, 0)
    self.assertIn("nincs v0.2.0 tag", r.stderr)
    self.assertFalse((self.store / "rtumio/0.2.0").exists())

  def test_dev_version(self):
    r = self.run_pack(version="0.0.2-dev+unknown")
    self.assertNotEqual(r.returncode, 0)
    self.assertIn("--no-tag-check", r.stderr)
    r = self.run_pack("--no-tag-check", version="0.0.2-dev+unknown")
    self.assertEqual(r.returncode, 0, r.stderr)
    self.assertTrue((self.store / "rtumio/0.0.2-dev+unknown/test_app.toml").exists())
    for bad in ("0.0.2-", "0.0.2-dev+", "0.0.2 dev", "0.0.2-de/v", "01.0.0"):
      r = self.run_pack("--no-tag-check", version=bad)
      self.assertNotEqual(r.returncode, 0, bad)
      self.assertIn("SemVer", r.stderr)
    longest = "1.0.0-" + "a" * 41
    self.assertEqual(len(longest), 47)
    r = self.run_pack("--no-tag-check", version=longest)
    self.assertEqual(r.returncode, 0, r.stderr)
    r = self.run_pack("--no-tag-check", version=longest + "a")
    self.assertNotEqual(r.returncode, 0)
    self.assertIn("SemVer", r.stderr)

  def test_bad_image_rejected(self):
    self.bin.write_bytes(self.data + b"\0")
    r = self.run_pack()
    self.assertNotEqual(r.returncode, 0)
    self.assertFalse((self.store / "rtumio/0.1.0").exists())

  def test_dirty_checkout(self):
    (self.repo / "f").write_text("x")
    git(self.repo, "add", "f")
    r = self.run_pack()
    self.assertNotEqual(r.returncode, 0)
    self.assertIn("nem tiszta", r.stderr)
    self.assertEqual(self.run_pack("--no-tag-check").returncode, 0)

  def test_file_name(self):
    # '+' comes with SemVer build metadata in the file name (2026-12-09, mbmc)
    plus = self.bin.with_name("B_0.0.1-dev+proba1_app.bin")
    self.bin.rename(plus)
    self.bin = plus
    r = self.run_pack("--no-tag-check", version="0.0.1-dev+proba1")
    self.assertEqual(r.returncode, 0, r.stderr)
    vdir = self.store / "rtumio/0.0.1-dev+proba1"
    sc = load(vdir / "B_0.0.1-dev+proba1_app.toml")
    self.assertEqual(sc["firmware"]["file"], "B_0.0.1-dev+proba1_app.bin")
    # a bad name: a clear message, before anything is created in the store
    for bad in ("a b_app.bin", ".hidden_app.bin", "a#_app.bin"):
      bad_bin = self.bin.with_name(bad)
      self.bin.rename(bad_bin)
      self.bin = bad_bin
      r = self.run_pack(version="0.1.0")
      self.assertNotEqual(r.returncode, 0, bad)
      self.assertIn("kepfajl-nev", r.stderr)
      self.assertNotIn("MD5", r.stderr)
      self.assertFalse((self.store / "rtumio/0.1.0").exists())
    self.assertEqual([p.name for p in (self.store / "rtumio").iterdir()],
                     ["0.0.1-dev+proba1"])

  def test_released_needs_offset(self):
    r = self.run_pack("--released", "2026-12-02T14:45:00")
    self.assertNotEqual(r.returncode, 0)
    self.assertIn("eltolas", r.stderr)

  def test_custom_type(self):
    # another project's type: --max-size is required, and the image must fit
    base = [sys.executable, "-B", str(ROOT / "tools/fw_pack.py"), "--type", "xysens",
            "--version", "0.1.0", "--bin", str(self.bin), "--out", str(self.store),
            "--repo", str(self.repo)]
    r = subprocess.run(base + ["--max-size", "0x400"], capture_output=True, text=True)
    self.assertNotEqual(r.returncode, 0, r.stderr)
    r = subprocess.run(base + ["--max-size", "0x20000"], capture_output=True, text=True)
    self.assertEqual(r.returncode, 0, r.stderr)
    toml = self.store / "xysens/0.1.0/test_app.toml"
    self.assertEqual(load(toml, 0x20000)["firmware"]["type"], "xysens")
    with self.assertRaises(SidecarError):  # unknown type without a size
      load(toml)

  def test_unknown_type(self):
    r = subprocess.run(
      [sys.executable, "-B", str(ROOT / "tools/fw_pack.py"),
       "--type", "rtucms", "--version", "0.1.0", "--bin", str(self.bin),
       "--out", str(self.store), "--repo", str(self.repo)],
      capture_output=True, text=True)
    self.assertNotEqual(r.returncode, 0)
    self.assertIn("ismeretlen eszkoztipus", r.stderr)


class SidecarTest(unittest.TestCase):
  def test_tampered_md5(self):
    with tempfile.TemporaryDirectory() as t:
      vdir = Path(t) / "rtumio/0.1.0"
      vdir.mkdir(parents=True)
      data, md5 = make_image()
      (vdir / "a_app.bin").write_bytes(data)
      bad = "0" * 32
      (vdir / "a_app.toml").write_text(
        'format = 1\n[firmware]\ntype = "rtumio"\nversion = "0.1.0"\n'
        f'file = "a_app.bin"\nlen = {len(data)}\nmd5 = "{bad}"\n'
        '[source]\nproject = "p"\ncommit = "' + "a" * 40 + '"\n'
        "released = 2026-12-02T14:45:00+01:00\n", encoding="utf-8")
      with self.assertRaises(SidecarError):
        load(vdir / "a_app.toml")


if __name__ == "__main__":
  unittest.main()
