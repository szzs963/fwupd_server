"""Tests for the Ed25519 signature: fwserver.sign, the sidecar, the store and fw_pack."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402

from fwserver import protocol  # noqa: E402
from fwserver.sidecar import SidecarError, load  # noqa: E402
from fwserver.sign import (SignError, key_id, load_private, load_public,  # noqa: E402
                           public_hex, sign, verify)
from fwserver.store import StoreError, load_image  # noqa: E402
from test_image import git, make_image  # noqa: E402

# RFC 8032 7.1, TEST 2: pure Ed25519, the device must agree with this
RFC_SECRET = "4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb"
RFC_PUBLIC = "3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c"
RFC_MSG = "72"
RFC_SIG = ("92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da"
           "085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00")


class SignTest(unittest.TestCase):
  def setUp(self):
    self.tmp = tempfile.TemporaryDirectory()
    t = Path(self.tmp.name)
    self.priv = Ed25519PrivateKey.generate()
    self.key_file = t / "k.pem"
    self.key_file.write_bytes(self.priv.private_bytes(
      serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
      serialization.NoEncryption()))
    self.pub_file = t / "k.hex"
    self.pub_file.write_text(public_hex(self.priv.public_key()) + "\n")
    self.t = t

  def tearDown(self):
    self.tmp.cleanup()

  def test_rfc8032_vector(self):
    priv = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(RFC_SECRET))
    self.assertEqual(public_hex(priv.public_key()), RFC_PUBLIC)
    self.assertEqual(sign(priv, bytes.fromhex(RFC_MSG)), RFC_SIG)

  def test_roundtrip_and_tamper(self):
    data, _ = make_image()
    sig = sign(load_private(self.key_file), data)
    pub = load_public(self.pub_file)
    verify(pub, data, sig)
    bad = bytearray(data)
    bad[0xA000 % len(bad)] ^= 0xFF
    with self.assertRaises(SignError):
      verify(pub, bytes(bad), sig)
    with self.assertRaises(SignError):
      verify(pub, data, sig[:-2])

  def test_bad_public_key_file(self):
    self.pub_file.write_text("xyz\n")
    with self.assertRaises(SignError):
      load_public(self.pub_file)

  def test_info_payload(self):
    self.assertEqual(protocol.info_payload("0.1.0", "ab" * 16, 10, 512, "cd" * 64),
                     f"p=2 v=0.1.0 md5={'ab' * 16} len=10 chunk=512 sig={'cd' * 64}".encode())

  # --- fw_pack and the store ----------------------------------------------

  def pack(self, *extra, version="0.1.0"):
    repo = self.t / "szzs_sw_test"
    if not repo.exists():
      repo.mkdir()
      git(repo, "init", "-q")
      git(repo, "commit", "-q", "--allow-empty", "-m", "x")
    self.data, self.md5 = make_image()
    bin_file = self.t / "test_app.bin"
    bin_file.write_bytes(self.data)
    self.store = self.t / "store"
    self.store.mkdir(exist_ok=True)
    return subprocess.run(
      [sys.executable, "-B", str(ROOT / "tools/fw_pack.py"), "--type", "rtumio",
       "--version", version, "--bin", str(bin_file), "--out", str(self.store),
       "--repo", str(repo), "--no-tag-check", *extra],
      capture_output=True, text=True)

  def checker(self):
    pub = load_public(self.pub_file)
    return lambda d, s: verify(pub, d, s)

  def test_signed_pack_loads(self):
    r = self.pack("--key", str(self.key_file))
    self.assertEqual(r.returncode, 0, r.stderr)
    sc = load(self.store / "rtumio/0.1.0/test_app.toml")
    self.assertEqual(sc["signature"]["alg"], "ed25519")
    self.assertEqual(sc["signature"]["key"], key_id(self.priv.public_key()))
    img = load_image(self.store, "rtumio", "0.1.0", self.checker())
    self.assertEqual(img.sig, sc["signature"]["sig"])
    verify(self.priv.public_key(), self.data, img.sig)

  def test_unsigned_refused_with_key(self):
    r = self.pack()
    self.assertEqual(r.returncode, 0, r.stderr)
    self.assertEqual(load_image(self.store, "rtumio", "0.1.0").sig, "")
    with self.assertRaisesRegex(StoreError, "nincs alairva"):
      load_image(self.store, "rtumio", "0.1.0", self.checker())

  def test_other_key_refused(self):
    r = self.pack("--key", str(self.key_file))
    self.assertEqual(r.returncode, 0, r.stderr)
    self.pub_file.write_text(public_hex(Ed25519PrivateKey.generate().public_key()))
    with self.assertRaisesRegex(StoreError, "nem ervenyes"):
      load_image(self.store, "rtumio", "0.1.0", self.checker())

  def test_malformed_signature_table(self):
    r = self.pack("--key", str(self.key_file))
    self.assertEqual(r.returncode, 0, r.stderr)
    toml = self.store / "rtumio/0.1.0/test_app.toml"
    toml.write_text(toml.read_text().replace('alg = "ed25519"', 'alg = "rsa"'))
    with self.assertRaises(SidecarError):
      load(toml)

  def test_bad_key_file(self):
    self.key_file.write_text("not a key\n")
    r = self.pack("--key", str(self.key_file))
    self.assertNotEqual(r.returncode, 0)
    self.assertIn("titkos kulcs nem toltheto be", r.stderr)
    self.assertNotIn("not a key", r.stderr)


if __name__ == "__main__":
  unittest.main()
