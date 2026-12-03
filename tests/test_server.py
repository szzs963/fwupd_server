"""Tests for the CRC, the protocol messages, the configuration and the server core.

Run from the project root:  python3 -B -m unittest discover -s tests
"""

import hashlib
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fwserver import protocol  # noqa: E402
from fwserver.config import ConfigError, ServerConfig, load  # noqa: E402
from fwserver.core import ServerCore  # noqa: E402
from fwserver.crc import crc32_mpeg2  # noqa: E402
from fwserver.sidecar import render  # noqa: E402
from test_image import make_image  # noqa: E402

from datetime import datetime  # noqa: E402


class CrcTest(unittest.TestCase):
  def test_check_value(self):
    self.assertEqual(crc32_mpeg2(b"123456789"), 0x0376E6E7)

  def test_continuation(self):
    data = bytes(range(256)) * 3
    self.assertEqual(crc32_mpeg2(data[100:], crc32_mpeg2(data[:100])), crc32_mpeg2(data))

  def test_bitwise_reference(self):
    # mysc ulMylibCalcCrc32(), bit by bit
    def ref(buf, c=0xFFFFFFFF):
      for b in buf:
        c ^= b << 24
        for _ in range(8):
          c = ((c << 1) ^ 0x04C11DB7) & 0xFFFFFFFF if c & 0x80000000 else (c << 1) & 0xFFFFFFFF
      return c
    data = bytes((i * 37) & 0xFF for i in range(1000))
    self.assertEqual(crc32_mpeg2(data), ref(data))


def check_data(payload: bytes):
  """Parse a data message the way the device does; return (md5, offset, data)."""
  md5, offset, length, crc = struct.unpack_from("<16sIHI", payload)
  data = payload[26:]
  assert len(data) == length
  assert crc == crc32_mpeg2(data, crc32_mpeg2(payload[:22]))
  return md5.hex(), offset, data


class ProtocolTest(unittest.TestCase):
  def test_data_layout(self):
    md5 = "818e50eb6b9a5fb24e96f5f216ecd0b0"
    p = protocol.data_payload(md5, 1024, b"\x0d\x0a\x00abc")
    self.assertEqual(len(p), 26 + 6)
    self.assertEqual(p[:16], bytes.fromhex(md5))
    self.assertEqual(p[16:20], b"\x00\x04\x00\x00")
    self.assertEqual(p[20:22], b"\x06\x00")
    self.assertEqual(check_data(p), (md5, 1024, b"\x0d\x0a\x00abc"))

  def test_info(self):
    self.assertEqual(protocol.info_payload("0.1.0", "ab" * 16, 76440, 512),
                     b"v=0.1.0 md5=" + b"ab" * 16 + b" len=76440 chunk=512")

  def test_req(self):
    r = protocol.parse_req(b"id=rtumio-3434 md5=" + b"0f" * 16 + b" chunk=512 miss=0501")
    self.assertEqual(r.client_id, "rtumio-3434")
    self.assertEqual(r.missing_indexes(10), [0, 2, 8])
    self.assertEqual(r.missing_indexes(8), [0, 2])

  def test_req_errors(self):
    good = {"id": "a", "md5": "0f" * 16, "chunk": "512", "miss": "ff"}
    for key, bad in (("id", "a b/c"), ("md5", "0F" * 16), ("chunk", "x"), ("miss", "f"),
                     ("miss", "FF")):
      f = dict(good, **{key: bad})
      text = " ".join(f"{k}={v}" for k, v in f.items()).encode()
      with self.assertRaises(protocol.ProtocolError, msg=f"{key}={bad}"):
        protocol.parse_req(text)
    with self.assertRaises(protocol.ProtocolError):
      protocol.parse_req(b"id=a md5=" + b"0f" * 16 + b" chunk=512")

  def test_status(self):
    s = protocol.parse_status("fw/rtumio/rtumio-1/status", b"st=dl md5=ab got=10 len=20")
    self.assertEqual((s.client_id, s.state, s.fields["got"]), ("rtumio-1", "dl", "10"))
    with self.assertRaises(protocol.ProtocolError):
      protocol.parse_status("fw/rtumio/status", b"st=run")


class ConfigTest(unittest.TestCase):
  def write(self, text):
    tmp = tempfile.TemporaryDirectory()
    self.addCleanup(tmp.cleanup)
    p = Path(tmp.name) / "config.toml"
    p.write_text(text, encoding="utf-8")
    return p

  def test_example_parses(self):
    cfg = load(ROOT / "config.example.toml")
    self.assertEqual(cfg.server.chunk, 512)
    self.assertEqual(cfg.broker.port, 1883)

  def test_password_not_in_repr(self):
    cfg = load(self.write('[broker]\nhost = "h"\npassword = "titok123"\n'))
    self.assertNotIn("titok123", repr(cfg))

  def test_errors(self):
    for text in ('[broker]\nport = 1\n',                       # no host
                 '[broker]\nhost = "h"\nfoo = 1\n',            # unknown key
                 '[broker]\nhost = "h"\n[server]\nchunk = 300\n',
                 '[broker]\nhost = "h"\n[server]\nchunk = "512"\n',
                 '[broker]\nhost = "h"\n[server]\nchunk_interval = 0\n',
                 '[broker]\nhost = "h"\n[other]\n'):
      with self.assertRaises(ConfigError, msg=text):
        load(self.write(text))
    with self.assertRaises(ConfigError):
      load(Path("/nonexistent/config.toml"))

  def test_int_for_float(self):
    cfg = load(self.write('[broker]\nhost = "h"\n[server]\ninfo_interval = 10\n'))
    self.assertEqual(cfg.server.info_interval, 10.0)


def put_image(store: Path, version: str, length: int, salt: int = 0):
  """Place a synthetic rtumio image into the store, like fw_pack does."""
  data, md5 = make_image(length=length)
  data = bytearray(data)
  if salt:
    # change the program body after the table, then fix the table MD5
    data[0x400] ^= salt
    data[0x188 + 12:0x188 + 28] = bytes(16)
    md5 = hashlib.md5(data).hexdigest()
    data[0x188 + 12:0x188 + 28] = bytes.fromhex(md5)[::-1]
  vdir = store / "rtumio" / version
  vdir.mkdir(parents=True)
  (vdir / "t_app.bin").write_bytes(data)
  (vdir / "t_app.toml").write_text(
    render("rtumio", version, "t_app.bin", len(data), md5, "p", "a" * 40,
           datetime.fromisoformat("2026-12-02T14:45:00+01:00")), encoding="utf-8")
  return bytes(data), md5


class FakeNet:
  def __init__(self):
    self.sent = []
    self.up = True

  def publish(self, topic, payload, qos):
    if not self.up:
      return False
    self.sent.append((topic, payload, qos))
    return True

  def take(self, name):
    out = [p for t, p, q in self.sent if t == f"fw/rtumio/{name}"]
    self.sent = [m for m in self.sent if m[0] != f"fw/rtumio/{name}"]
    return out


class CoreTest(unittest.TestCase):
  def setUp(self):
    self.tmp = tempfile.TemporaryDirectory()
    self.store = Path(self.tmp.name)
    self.data, self.md5 = put_image(self.store, "0.1.0", 5000)
    (self.store / "rtumio" / "current").write_text("0.1.0\n")
    self.net = FakeNet()
    self.cfg = ServerConfig()
    self.core = ServerCore(self.cfg, self.store, self.net.publish, dev_types=("rtumio",))

  def tearDown(self):
    self.tmp.cleanup()

  def req(self, missing, md5=None, chunk=512, now=0.0, client="rtumio-1"):
    n = protocol.n_chunks(len(self.data), 512)
    bits = bytearray((n + 7) // 8)
    for i in missing:
      bits[i >> 3] |= 1 << (i & 7)
    self.core.on_message("fw/rtumio/req", f"id={client} md5={md5 or self.md5} "
                         f"chunk={chunk} miss={bits.hex()}".encode(), now)

  def run_for(self, start, seconds, step=0.05):
    t = start
    while t < start + seconds:
      self.core.tick(t)
      t += step
    return t

  def test_info(self):
    with self.assertLogs("fwserver", "INFO"):
      self.core.tick(0.0)
    info = self.net.take("info")
    self.assertEqual(info, [protocol.info_payload("0.1.0", self.md5, 5000, 512)])
    self.core.tick(30.0)
    self.assertEqual(self.net.take("info"), [])
    self.core.tick(60.0)
    self.assertEqual(len(self.net.take("info")), 1)

  def test_info_retried_until_connected(self):
    self.net.up = False
    self.core.tick(0.0)
    self.net.up = True
    self.core.tick(0.5)
    self.assertEqual(self.net.take("info"), [])
    self.core.tick(1.0)
    self.assertEqual(len(self.net.take("info")), 1)
    self.core.tick(2.0)
    self.assertEqual(self.net.take("info"), [])

  def test_full_download(self):
    self.core.tick(0.0)
    n = protocol.n_chunks(len(self.data), 512)
    self.req(range(n), now=0.1)
    self.run_for(0.1, 3.0)
    image = bytearray(len(self.data))
    chunks = [check_data(p) for p in self.net.take("data")]
    self.assertEqual([c[1] for c in chunks], [i * 512 for i in range(n)])
    for md5, offset, data in chunks:
      self.assertEqual(md5, self.md5)
      image[offset:offset + len(data)] = data
    self.assertEqual(bytes(image), self.data)
    self.assertEqual(len(chunks[-1][2]), 5000 - 9 * 512)

  def test_flip_byte(self):
    self.core = ServerCore(self.cfg, self.store, self.net.publish, dev_types=("rtumio",),
                           flip_byte=0x800)
    with self.assertLogs("fwserver", "WARNING"):
      self.core.tick(0.0)
    self.assertEqual(self.net.take("info"), [protocol.info_payload("0.1.0", self.md5, 5000, 512)])
    self.req([4], now=0.1)
    self.run_for(0.1, 1.0)
    md5, offset, data = check_data(self.net.take("data")[0])  # the chunk crc is valid
    self.assertEqual((md5, offset), (self.md5, 0x800))
    self.assertEqual(data[0], self.data[0x800] ^ 0xFF)
    self.assertEqual(data[1:], self.data[0x801:0xA00])

  def test_pace(self):
    self.core.tick(0.0)
    self.req(range(10), now=0.0)
    self.run_for(0.0, 0.70, step=0.01)  # 0.00, 0.15, ..., 0.60
    self.assertEqual(len(self.net.take("data")), 5)

  def test_round_robin_and_merge(self):
    self.core.tick(0.0)
    self.req([1, 5, 8], now=0.0)
    self.core.tick(0.0)        # sends 1, cursor -> 2
    self.req([0, 3], now=0.0)  # a second device
    self.run_for(0.15, 1.0)
    offsets = [check_data(p)[1] // 512 for p in self.net.take("data")]
    self.assertEqual(offsets, [1, 3, 5, 8, 0])

  def test_dropped_requests(self):
    self.core.tick(0.0)
    with self.assertLogs("fwserver", "INFO") as cm:
      self.req([0], md5="0" * 32)
      self.req([0], chunk=256)
      self.core.on_message("fw/rtumio/req", f"id=x md5={self.md5} chunk=512 miss=ffff00"
                           .encode(), 0.0)
      self.core.on_message("fw/rtumio/req", b"garbage", 0.0)
    self.assertEqual(len(cm.output), 4)
    self.run_for(0.0, 1.0)
    self.assertEqual(self.net.take("data"), [])

  def test_not_sent_while_offline(self):
    self.core.tick(0.0)
    self.req([0, 1], now=0.0)
    self.net.up = False
    self.run_for(0.0, 1.0)
    self.net.up = True
    self.run_for(1.0, 1.0)
    self.assertEqual(len(self.net.take("data")), 2)

  def test_serving_ends(self):
    self.core.tick(0.0)
    self.req([0], now=0.0)
    with self.assertLogs("fwserver", "INFO") as cm:
      self.run_for(0.0, 31.0, step=0.5)
    self.assertTrue(any("kuldes vege" in m for m in cm.output))
    self.assertFalse(self.core.types["rtumio"].serving)

  def test_current_changes(self):
    self.core.tick(0.0)
    self.req([0, 1, 2], now=0.0)
    data2, md5_2 = put_image(self.store, "0.2.0", 3000, salt=0x5A)
    (self.store / "rtumio" / "current").write_text("0.2.0\n")
    self.net.take("info")
    with self.assertLogs("fwserver", "INFO") as cm:
      self.core.tick(60.0)
    self.assertTrue(any("aktualis kep: v=0.2.0" in m for m in cm.output))
    self.assertTrue(any("INFO" in m and "kepvaltas: 0.1.0 -> 0.2.0" in m for m in cm.output))
    self.assertFalse(any("WARNING" in m for m in cm.output))
    self.assertEqual(self.net.take("info"), [protocol.info_payload("0.2.0", md5_2, 3000, 512)])
    self.assertFalse(self.core.types["rtumio"].pending)  # old requests dropped

  def test_current_missing_or_bad(self):
    (self.store / "rtumio" / "current").unlink()
    with self.assertLogs("fwserver", "INFO"):
      self.core.tick(0.0)
    self.assertEqual(self.net.take("info"), [])
    (self.store / "rtumio" / "current").write_text("9.9.9\n")
    with self.assertLogs("fwserver", "WARNING"):
      self.core.tick(60.0)
    self.assertEqual(self.net.take("info"), [])

  def test_tampered_image_rejected(self):
    p = self.store / "rtumio" / "0.1.0" / "t_app.bin"
    b = bytearray(p.read_bytes())
    b[0x400] ^= 1
    p.write_bytes(b)
    with self.assertLogs("fwserver", "WARNING"):
      self.core.tick(0.0)
    self.assertEqual(self.net.take("info"), [])

  def status(self, text, now, client="rtumio-1"):
    self.core.on_message(f"fw/rtumio/{client}/status", text.encode(), now)

  def test_update_reported(self):
    with self.assertLogs("fwserver", "INFO") as cm:
      self.status("st=run v=0.0.9 md5=" + "1" * 32, 0.0)
      self.status("st=erase md5=" + self.md5, 1.0)
      self.status(f"st=dl md5={self.md5} got=512 len=5000 miss=9", 5.0)
      self.status(f"st=verify md5={self.md5}", 9.0)
      self.status(f"st=reboot md5={self.md5}", 10.0)
      self.status(f"st=run v=0.1.0 md5={self.md5}", 20.0)
      self.core.tick(200.0)
    self.assertTrue(any("FRISSITVE " + "1" * 32 + " -> " + self.md5 in m for m in cm.output))
    self.assertFalse(any("ERROR" in m for m in cm.output))

  def test_stuck_and_lost(self):
    self.status(f"st=dl md5={self.md5} got=512 len=5000 miss=9", 0.0, client="a")
    self.status(f"st=reboot md5={self.md5}", 0.0, client="b")
    with self.assertLogs("fwserver", "WARNING") as cm:
      self.core.tick(150.0)
      self.core.tick(160.0)  # each reported once
    self.assertEqual(len(cm.output), 2)
    self.assertIn("beragadt", cm.output[0])
    self.assertIn("SWD", cm.output[1])


if __name__ == "__main__":
  unittest.main()
