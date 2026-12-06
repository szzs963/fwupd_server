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
from fwserver.config import ConfigError, ServerConfig, TypeConfig, load  # noqa: E402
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


def check_data(payload: bytes, md5: str, length: int = 5000, chunk: int = 512):
  """Check a data message the way the device does; return (index, data)."""
  return protocol.check_data(payload, md5, chunk, length)


class ProtocolTest(unittest.TestCase):
  def test_data_layout(self):
    md5 = "818e50eb6b9a5fb24e96f5f216ecd0b0"
    data = b"\x0d\x0a\x00abc"
    p = protocol.data_payload(md5, 2, 512, data)
    # the CRC covers the same bytes as the 1st version's binary header
    crc = crc32_mpeg2(data, crc32_mpeg2(bytes.fromhex(md5) + struct.pack("<IH", 1024, 6)))
    self.assertEqual(p, f"p=2 img=818e50eb i=2 crc={crc:08x} d=DQoAYWJj".encode())
    self.assertEqual(check_data(p, md5, 1030), (2, data))
    for bad in (p.replace(b"i=2", b"i=1"),            # offset in the CRC
                p.replace(b"img=818e50eb", b"img=818e50ec"),
                p.replace(b"DQoAYWJj", b"DQoAYWJk"),
                p.replace(b"p=2", b"p=1")):
      with self.assertRaises(protocol.ProtocolError):
        check_data(bad, md5, 1030)
    with self.assertRaises(protocol.ProtocolError):  # length: not the last chunk
      check_data(p, md5, 2000)

  def test_info(self):
    self.assertEqual(protocol.info_payload("0.1.0", "ab" * 16, 76440, 512),
                     b"p=2 v=0.1.0 md5=" + b"ab" * 16 + b" len=76440 chunk=512")

  def test_req(self):
    r = protocol.parse_req(b"p=2 id=192.168.48.71 md5=" + b"0f" * 16
                           + b" chunk=512 from=16 miss=0501")
    self.assertEqual((r.device_id, r.first), ("192.168.48.71", 16))
    self.assertEqual(r.missing_indexes(30), [16, 18, 24])
    self.assertEqual(r.missing_indexes(24), [16, 18])

  def test_req_errors(self):
    good = {"p": "2", "id": "a", "md5": "0f" * 16, "chunk": "512", "from": "0", "miss": "ff"}
    for key, bad in (("p", "1"), ("id", "a/c"), ("md5", "0F" * 16), ("chunk", "x"),
                     ("from", "-1"), ("from", "01"), ("miss", "f"), ("miss", "FF"),
                     ("miss", "00" * 65)):
      f = dict(good, **{key: bad})
      text = " ".join(f"{k}={v}" for k, v in f.items()).encode()
      with self.assertRaises(protocol.ProtocolError, msg=f"{key}={bad}"):
        protocol.parse_req(text)
    fields = [f"{k}={v}" for k, v in good.items()]
    for text in (" ".join(fields[:-1]),                       # missing field
                 " ".join(fields[:3] + fields[4:] + [fields[3]]),  # order
                 " ".join(fields[1:]),                         # no p
                 " ".join(fields + ["x=1"]),                   # unknown field
                 " ".join(fields) + " "):
      with self.assertRaises(protocol.ProtocolError, msg=text):
        protocol.parse_req(text.encode())
    self.assertEqual(protocol.parse_req(" ".join(fields).encode()).missing, b"\xff")

  def test_status(self):
    s = protocol.parse_status("fw/rtumio/rtumio-1/status", b"p=2 st=dl md5=ab got=10 len=20")
    self.assertEqual((s.device_id, s.state, s.fields), ("rtumio-1", "dl",
                     {"md5": "ab", "got": "10", "len": "20"}))
    with self.assertRaises(protocol.ProtocolError):
      protocol.parse_status("fw/rtumio/status", b"p=2 st=run")
    with self.assertRaises(protocol.ProtocolError):
      protocol.parse_status("fw/rtumio/rtumio-1/status", b"st=run")
    s = protocol.parse_status("mg/fw/rtumio/10.0.0.5/status", b"p=2 st=run")
    self.assertEqual((s.device_id, s.state), ("10.0.0.5", "run"))


class FrameTest(unittest.TestCase):
  def test_parse(self):
    f = protocol.parse_frame(b"FWU poll ethlan/10.0.0.5")
    self.assertEqual((f.kind, f.dev_type, f.device_id, f.content), ("poll", "ethlan",
                     "10.0.0.5", b""))
    f = protocol.parse_frame(b"FWU status ethlan/10.0.0.5 p=2 st=run hw=MG-A")
    self.assertEqual(f.content, b"p=2 st=run hw=MG-A")
    for bad in (b"FWU poll ethlan/10.0.0.5 p=2", b"FWU req ethlan/10.0.0.5",
                b"FWU info ethlan/x p=2", b"FWX poll ethlan/x", b"FWU poll ethlan",
                b"FWU poll ethlan/", b"FWU poll ethlan/a b", b"FWU poll /x",
                b"FWU poll ethlan/\xe1"):
      with self.assertRaises(protocol.ProtocolError, msg=bad):
        protocol.parse_frame(bad)

  def test_build(self):
    self.assertEqual(protocol.frame("info", "ethlan", "10.0.0.5", b"p=2 v=1"),
                     b"FWU info ethlan/10.0.0.5 p=2 v=1")
    self.assertEqual(protocol.frame("poll", "ethlan", "x"), b"FWU poll ethlan/x")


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

  def test_topic_prefix(self):
    base = '[broker]\nhost = "h"\n[server]\ntopic_prefix = '
    self.assertEqual(load(self.write(base + '"mg/fw"\n')).server.topic_prefix, "mg/fw")
    for bad in ('""', '"/fw"', '"fw/"', '"mg//fw"', '"fw/+"', '"fw/#"', '"f#"'):
      with self.assertRaises(ConfigError, msg=bad):
        load(self.write(base + bad + "\n"))

  def test_custom_types(self):
    # another project's device types (not in the built-in table)
    base = '[broker]\nhost = "h"\n'
    with self.assertRaises(ConfigError):  # not built-in: max_size is required
      load(self.write(base + '[type.xysens]\nchunk = 256\n'))
    for bad in ('[type.XY]\nmax_size = 1000\n', '[type.xy-1]\nmax_size = 1000\n',
                '[type.xysens]\nmax_size = 0\n',
                '[server]\ndevice_types = ["nope"]\n',
                '[server]\ndevice_types = ["rtumio", "rtumio"]\n',
                '[server]\ndevice_types = "rtumio"\n'):
      with self.assertRaises(ConfigError, msg=bad):
        load(self.write(base + bad))
    cfg = load(self.write(base + '[type.xysens]\nmax_size = 0x20000\n'))
    self.assertEqual(cfg.type_config("xysens").max_size, 0x20000)
    self.assertEqual(cfg.type_config("rtumio").max_size, 256 * 1024)  # built-in default
    self.assertEqual(cfg.device_types()[-1], "xysens")
    self.assertIn("rtumio", cfg.device_types())
    cfg = load(self.write(base + '[server]\ndevice_types = ["xysens"]\n'
                          '[type.xysens]\nmax_size = 4096\n'))
    self.assertEqual(cfg.device_types(), ("xysens",))
    cfg = load(self.write(base + '[type.ethwan]\nmax_size = 1000\n'))  # built-in, overridden
    self.assertEqual(cfg.type_config("ethwan").max_size, 1000)

  def test_type_sections(self):
    cfg = load(self.write('[broker]\nhost = "h"\n[server]\nchunk = 256\n'
                          '[type.rtumio]\nchunk = 32\n[type.rtumsw]\nchunk_interval = 1\n'))
    self.assertEqual(cfg.type_config("rtumio").chunk, 32)
    self.assertEqual(cfg.type_config("rtumio").chunk_interval, 0.15)
    self.assertEqual((cfg.type_config("rtumsw").chunk, cfg.type_config("rtumsw").chunk_interval),
                     (256, 1.0))
    self.assertEqual(cfg.type_config("rtucsl").chunk, 256)  # not configured: [server]
    for text in ('[type.foo]\nchunk = 32\n', '[type.rtumio]\nchunk = 2048\n',
                 '[type.rtumio]\nchunk = 48\n', '[type.rtumio]\nidle_timeout = 1\n',
                 '[type.rtumio]\nchunk_interval = 0\n', 'type = 1\n'):
      with self.assertRaises(ConfigError, msg=text):
        load(self.write('[broker]\nhost = "h"\n' + text))

  def test_type_chunk_used(self):
    tmp = tempfile.TemporaryDirectory()
    self.addCleanup(tmp.cleanup)
    store = Path(tmp.name)
    data, md5 = put_image(store, "0.1.0", 1000)
    (store / "rtumio" / "current").write_text("0.1.0\n")
    net = FakeNet()
    core = ServerCore(ServerConfig(), store, net.publish, dev_types=("rtumio",),
                      types={"rtumio": TypeConfig(32, 0.01)})
    with self.assertLogs("fwserver", "INFO"):
      core.tick(0.0)
      self.assertEqual(net.take("info"), [protocol.info_payload("0.1.0", md5, 1000, 32)])
      core.on_message("fw/rtumio/req", f"p=2 id=a md5={md5} chunk=32 from=29 miss=05"
                      .encode(), 0.0)
      for t in (0.0, 0.01):
        core.tick(t)
    got = [protocol.check_data(d, md5, 32, 1000) for d in net.take("data")]
    self.assertEqual(got, [(29, data[928:960]), (31, data[992:1000])])

  def test_udp(self):
    base = '[broker]\nhost = "h"\n'
    cfg = load(self.write(base))
    self.assertIsNone(cfg.udp)
    self.assertEqual(cfg.type_config("ethlan").transport, "mqtt")
    cfg = load(self.write(base + '[udp]\nbind = "0.0.0.0:47100"\nallow = ["10.0.0.0/8"]\n'
                          '[type.ethlan]\ntransport = "udp"\nchunk = 1024\n'))
    self.assertEqual((cfg.udp.host, cfg.udp.port), ("0.0.0.0", 47100))
    self.assertEqual(cfg.type_config("ethlan").transport, "udp")
    self.assertTrue(cfg.udp.allowed("10.1.2.3", 5000))
    self.assertFalse(cfg.udp.allowed("192.168.1.1", 5000))
    self.assertFalse(cfg.udp.allowed("nem-ip", 5000))
    cfg = load(self.write(base + '[udp]\nbind = "127.0.0.1:47100"\nrequire_src_port = true\n'))
    self.assertTrue(cfg.udp.allowed("1.2.3.4", 47100))
    self.assertFalse(cfg.udp.allowed("1.2.3.4", 47101))
    for text in ('[type.ethlan]\ntransport = "udp"\n',            # no [udp]
                 '[type.ethlan]\ntransport = "tcp"\n',
                 '[udp]\nbind = "47100"\n', '[udp]\nbind = "h:0"\n', '[udp]\nport = 1\n',
                 '[udp]\nbind = "h:1"\nallow = ["10.0.0.300/8"]\n',
                 '[udp]\nbind = "h:1"\nrequire_src_port = 1\n'):
      with self.assertRaises(ConfigError, msg=text):
        load(self.write(base + text))

  def test_int_for_float(self):
    cfg = load(self.write('[broker]\nhost = "h"\n[server]\ninfo_interval = 10\n'))
    self.assertEqual(cfg.server.info_interval, 10.0)


def put_image(store: Path, version: str, length: int, salt: int = 0, dev_type="rtumio"):
  """Place a synthetic image into the store, like fw_pack does."""
  data, md5 = make_image(length=length)
  data = bytearray(data)
  if salt:
    # change the program body after the table, then fix the table MD5
    data[0x400] ^= salt
    data[0x188 + 12:0x188 + 28] = bytes(16)
    md5 = hashlib.md5(data).hexdigest()
    data[0x188 + 12:0x188 + 28] = bytes.fromhex(md5)[::-1]
  vdir = store / dev_type / version
  vdir.mkdir(parents=True)
  (vdir / "t_app.bin").write_bytes(data)
  (vdir / "t_app.toml").write_text(
    render(dev_type, version, "t_app.bin", len(data), md5, "p", "a" * 40,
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

  def take(self, name, prefix="fw"):
    out = [p for t, p, q in self.sent if t == f"{prefix}/rtumio/{name}"]
    self.sent = [m for m in self.sent if m[0] != f"{prefix}/rtumio/{name}"]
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

  def req(self, missing, md5=None, chunk=512, now=0.0, client="rtumio-1", first=None):
    """One window from 'first' (default: the first missing chunk) to the image end."""
    n = protocol.n_chunks(len(self.data), chunk)
    first = min(missing) if first is None else first
    bits = bytearray((n - first + 7) // 8)
    for i in missing:
      bits[(i - first) >> 3] |= 1 << ((i - first) & 7)
    self.core.on_message("fw/rtumio/req", f"p=2 id={client} md5={md5 or self.md5} "
                         f"chunk={chunk} from={first} miss={bits.hex()}".encode(), now)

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

  def test_multilevel_prefix(self):
    # MasterGood root (szzs_sys_mqtt_protocol D-006)
    core = ServerCore(ServerConfig(topic_prefix="mg/fw"), self.store, self.net.publish,
                      dev_types=("rtumio",))
    self.assertEqual(sorted(t for t, q in core.subscriptions()),
                     ["mg/fw/rtumio/+/status", "mg/fw/rtumio/req"])
    with self.assertLogs("fwserver", "INFO"):
      core.tick(0.0)
    self.assertEqual(len(self.net.take("info", "mg/fw")), 1)
    n = protocol.n_chunks(len(self.data), 512)
    req = f"p=2 id=a md5={self.md5} chunk=512 from={n - 1} miss=01".encode()
    core.on_message("fw/rtumio/req", req, 0.0)        # old root: ignored
    core.on_message("mg/fwx/rtumio/req", req, 0.0)    # not a level boundary: ignored
    core.tick(0.2)
    self.assertEqual(self.net.take("data", "mg/fw"), [])
    with self.assertLogs("fwserver", "INFO"):
      core.on_message("mg/fw/rtumio/req", req, 0.3)
      core.tick(0.5)
    self.assertEqual(len(self.net.take("data", "mg/fw")), 1)
    with self.assertLogs("fwserver", "INFO") as cm:
      core.on_message("mg/fw/rtumio/10.0.0.5/status", f"p=2 st=run md5={self.md5}".encode(),
                      1.0)
    self.assertTrue(any("10.0.0.5" in m for m in cm.output))

  def test_custom_type(self):
    # a type outside the built-in table, with its own size limit and prefix
    put_image(self.store, "1.0.0", 3000, dev_type="xysens")
    (self.store / "xysens" / "current").write_text("1.0.0\n")
    net = FakeNet()
    core = ServerCore(ServerConfig(topic_prefix="xy/fw"), self.store, net.publish,
                      dev_types=("xysens",), types={"xysens": TypeConfig(512, 0.15,
                                                                         max_size=4096)})
    with self.assertLogs("fwserver", "INFO"):
      core.tick(0.0)
    self.assertEqual([t for t, p, q in net.sent], ["xy/fw/xysens/info"])
    # the same image over a smaller limit is refused
    net = FakeNet()
    core = ServerCore(ServerConfig(), self.store, net.publish, dev_types=("xysens",),
                      types={"xysens": TypeConfig(512, 0.15, max_size=2048)})
    with self.assertLogs("fwserver", "WARNING"):
      core.tick(0.0)
    self.assertEqual(net.sent, [])
    with self.assertRaises(ValueError):  # not built-in, no size
      ServerCore(ServerConfig(), self.store, net.publish, dev_types=("xysens",))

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
    chunks = [check_data(p, self.md5) for p in self.net.take("data")]
    self.assertEqual([c[0] for c in chunks], list(range(n)))
    for idx, data in chunks:
      image[idx * 512:idx * 512 + len(data)] = data
    self.assertEqual(bytes(image), self.data)
    self.assertEqual(len(chunks[-1][1]), 5000 - 9 * 512)

  def test_flip_byte(self):
    self.core = ServerCore(self.cfg, self.store, self.net.publish, dev_types=("rtumio",),
                           flip_byte=0x800)
    with self.assertLogs("fwserver", "WARNING"):
      self.core.tick(0.0)
    self.assertEqual(self.net.take("info"), [protocol.info_payload("0.1.0", self.md5, 5000, 512)])
    self.req([4], now=0.1)
    self.run_for(0.1, 1.0)
    idx, data = check_data(self.net.take("data")[0], self.md5)  # the chunk crc is valid
    self.assertEqual(idx, 4)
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
    indexes = [check_data(p, self.md5)[0] for p in self.net.take("data")]
    self.assertEqual(indexes, [1, 3, 5, 8, 0])

  def test_dropped_requests(self):
    self.core.tick(0.0)
    with self.assertLogs("fwserver", "INFO") as cm:
      self.req([0], md5="0" * 32)
      self.req([0], chunk=256)
      self.req([2], first=2)  # fine: ends inside the image
      # from= after the last chunk (n = 10), a whole bitmap byte after the last chunk
      for first, miss in ((10, "01"), (0, "ffff00"), (0, "ff" * 64), (3, "ffff")):
        self.core.on_message("fw/rtumio/req", f"p=2 id=x md5={self.md5} chunk=512 "
                             f"from={first} miss={miss}".encode(), 0.0)
      self.core.on_message("fw/rtumio/req", b"garbage", 0.0)
    self.assertEqual(len(cm.output), 8)  # 7 dropped + "kuldes indul"
    self.assertEqual(self.core.types["rtumio"].mqtt.pending, {2})
    self.run_for(0.0, 1.0)
    self.assertEqual([check_data(d, self.md5)[0] for d in self.net.take("data")], [2])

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
    self.assertFalse(self.core.types["rtumio"].mqtt.serving)

  def test_serving_ends_after_last_chunk(self):
    self.core = ServerCore(ServerConfig(chunk_interval=5.0), self.store, self.net.publish,
                           dev_types=("rtumio",))
    self.core.tick(0.0)
    self.req(range(10), now=0.0)  # 10 chunks: the last goes out at 45 s
    self.run_for(0.0, 70.0, step=0.5)
    self.assertTrue(self.core.types["rtumio"].mqtt.serving)  # 30 s after the req, but not idle
    with self.assertLogs("fwserver", "INFO") as cm:
      self.run_for(70.0, 10.0, step=0.5)
    self.assertTrue(any("kuldes vege (30 s" in m for m in cm.output))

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
    self.assertFalse(self.core.types["rtumio"].mqtt.pending)  # old requests dropped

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
      self.status("p=2 st=run v=0.0.9 md5=" + "1" * 32, 0.0)
      self.status("p=2 st=erase md5=" + self.md5, 1.0)
      self.status(f"p=2 st=dl md5={self.md5} got=512 len=5000 miss=9", 5.0)
      self.status(f"p=2 st=verify md5={self.md5}", 9.0)
      self.status(f"p=2 st=reboot md5={self.md5}", 10.0)
      self.status(f"p=2 st=run v=0.1.0 md5={self.md5}", 20.0)
      self.core.tick(200.0)
    self.assertTrue(any("FRISSITVE " + "1" * 32 + " -> " + self.md5 in m for m in cm.output))
    self.assertFalse(any("ERROR" in m for m in cm.output))

  def test_update_without_reboot_status(self):
    # ethwan: no 'erase' / 'reboot' status, success is the 'run' with the new md5
    with self.assertLogs("fwserver", "INFO") as cm:
      self.status("p=2 st=run v=0.0.9 md5=" + "1" * 32, 0.0)
      self.status(f"p=2 st=dl md5={self.md5} got=512 len=5000 miss=9", 5.0)
      self.status(f"p=2 st=run v=0.1.0 md5={self.md5}", 60.0)
    self.assertTrue(any("FRISSITVE " + "1" * 32 + " -> " + self.md5 in m for m in cm.output))
    with self.assertLogs("fwserver", "WARNING") as cm:
      self.status(f"p=2 st=dl md5={self.md5} got=512 len=5000 miss=9", 70.0, client="b")
      self.status("p=2 st=run v=0.0.9 md5=" + "1" * 32, 90.0, client="b")
    self.assertTrue(any("regi keppel fut" in m for m in cm.output))

  def test_status_logged_raw(self):
    # a repeated st=run is no state change, but it is logged at DEBUG
    text = "p=2 st=run v=0.0.9 md5=" + "1" * 32
    with self.assertLogs("fwserver", "DEBUG") as cm:
      self.status(text, 0.0)
      self.status(text, 0.005)
    self.assertEqual(sum(f"mqtt rx fw/rtumio/rtumio-1/status {text}" in m for m in cm.output), 2)

  def test_hw_logged_and_swap_warned(self):
    with self.assertLogs("fwserver", "INFO") as cm:
      self.status("p=2 st=run hw=MG-AAAA v=0.0.9 md5=" + "1" * 32, 0.0)
      self.status("p=2 st=run hw=MG-AAAA v=0.0.9 md5=" + "1" * 32, 1.0)
    self.assertEqual(sum("hw=MG-AAAA" in m for m in cm.output), 1)
    with self.assertLogs("fwserver", "WARNING") as cm:
      self.status("p=2 st=run hw=MG-BBBB v=0.0.9 md5=" + "1" * 32, 2.0)
    self.assertTrue(any("HARDVERCSERE hw=MG-AAAA -> MG-BBBB" in m for m in cm.output))

  def test_stuck_and_lost(self):
    self.status(f"p=2 st=dl md5={self.md5} got=512 len=5000 miss=9", 0.0, client="a")
    self.status(f"p=2 st=reboot md5={self.md5}", 0.0, client="b")
    with self.assertLogs("fwserver", "WARNING") as cm:
      self.core.tick(150.0)
      self.core.tick(160.0)  # each reported once
    self.assertEqual(len(cm.output), 2)
    self.assertIn("beragadt", cm.output[0])
    self.assertIn("SWD", cm.output[1])


class FakeUdp:
  def __init__(self):
    self.sent = []
    self.up = True

  def send(self, datagram, addr):
    if not self.up:
      return False
    self.sent.append((addr, datagram))
    return True

  def take(self, kind):
    head = f"FWU {kind} ".encode()
    out = [(a, d) for a, d in self.sent if d.startswith(head)]
    self.sent = [m for m in self.sent if not m[1].startswith(head)]
    return out


class UdpCoreTest(unittest.TestCase):
  ID = "10.0.0.5"
  ADDR = ("10.0.0.5", 47100)

  def setUp(self):
    self.tmp = tempfile.TemporaryDirectory()
    self.store = Path(self.tmp.name)
    self.data, self.md5 = put_image(self.store, "0.1.0", 5000, dev_type="ethlan")
    (self.store / "ethlan" / "current").write_text("0.1.0\n")
    self.net = FakeNet()
    self.udp = FakeUdp()
    self.core = ServerCore(ServerConfig(), self.store, self.net.publish,
                           dev_types=("rtumio", "ethlan"),
                           types={"ethlan": TypeConfig(1024, 0.005, "udp")},
                           send_udp=self.udp.send)
    with self.assertLogs("fwserver", "INFO"):
      self.core.tick(0.0)

  def tearDown(self):
    self.tmp.cleanup()

  def dg(self, text, now=0.0, addr=None):
    self.core.on_datagram(text.encode(), addr or self.ADDR, now)

  def req_text(self, missing, md5=None, device_id=None, frame_id=None):
    first = min(missing)
    bits = bytearray((5 - first + 7) // 8)
    for i in missing:
      bits[(i - first) >> 3] |= 1 << ((i - first) & 7)
    return (f"FWU req ethlan/{frame_id or self.ID} p=2 id={device_id or self.ID} "
            f"md5={md5 or self.md5} chunk=1024 from={first} miss={bits.hex()}")

  def run_for(self, start, seconds, step=0.001):
    t = start
    while t < start + seconds:
      self.core.tick(t)
      t += step
    return t

  def test_no_mqtt(self):
    self.assertEqual([t for t, _, _ in self.net.sent if "ethlan" in t], [])
    self.assertNotIn(("fw/ethlan/req", 1), self.core.subscriptions())
    self.assertIn(("fw/rtumio/req", 1), self.core.subscriptions())
    self.core.on_message("fw/ethlan/req", self.req_text([0]).split(" ", 3)[3].encode(), 0.0)
    self.run_for(0.0, 0.1)
    self.assertEqual(self.net.sent, [])
    self.assertEqual(self.udp.sent, [])

  def test_poll_answered_once(self):
    with self.assertLogs("fwserver", "INFO"):
      self.dg(f"FWU poll ethlan/{self.ID}", 1.0)
    self.dg(f"FWU poll ethlan/{self.ID}", 1.001)  # the PRP duplicate
    info = protocol.info_payload("0.1.0", self.md5, 5000, 1024)
    self.assertEqual(self.udp.take("info"),
                     [(self.ADDR, f"FWU info ethlan/{self.ID} ".encode() + info)])
    self.dg(f"FWU poll ethlan/{self.ID}", 61.0)
    self.assertEqual(len(self.udp.take("info")), 1)

  def test_poll_without_image(self):
    (self.store / "ethlan" / "current").unlink()
    with self.assertLogs("fwserver", "INFO"):
      self.core.tick(60.0)
      self.dg(f"FWU poll ethlan/{self.ID}", 60.0)
    self.assertEqual(self.udp.sent, [])

  def test_download_to_sender(self):
    with self.assertLogs("fwserver", "INFO") as cm:
      self.dg(self.req_text(range(5)), 0.0)
      self.dg(self.req_text(range(5)), 0.0)  # duplicate: no second copy
    self.assertTrue(any("kuldes indul" in m for m in cm.output))
    self.run_for(0.0, 0.1)
    sent = self.udp.take("data")
    self.assertEqual({a for a, _ in sent}, {self.ADDR})
    head = f"FWU data ethlan/{self.ID} ".encode()
    chunks = [protocol.check_data(d[len(head):], self.md5, 1024, 5000) for _, d in sent]
    self.assertEqual([i for i, _ in chunks], [0, 1, 2, 3, 4])
    self.assertEqual(b"".join(d for _, d in chunks), self.data)
    self.assertTrue(all(len(d) <= protocol.UDP_MAX for _, d in sent))

  def test_pace_and_separate_devices(self):
    other = ("10.0.0.6", 47100)
    with self.assertLogs("fwserver", "INFO"):
      self.dg(self.req_text(range(5)), 0.0)
      self.dg(self.req_text([0, 1], device_id="10.0.0.6", frame_id="10.0.0.6"), 0.0, other)
    self.run_for(0.0, 0.012)  # 0, 5, 10 ms: 3 chunks to each
    sent = self.udp.take("data")
    self.assertEqual(sum(a == self.ADDR for a, _ in sent), 3)
    self.assertEqual(sum(a == other for a, _ in sent), 2)

  def test_reply_to_latest_address(self):
    new = ("10.0.0.5", 50000)
    with self.assertLogs("fwserver", "INFO") as cm:
      self.dg(self.req_text([0]), 0.0)
      self.dg(self.req_text([1]), 0.0, new)
    self.assertTrue(any("uj cim" in m for m in cm.output))
    self.run_for(0.0, 0.02)
    self.assertEqual({a for a, _ in self.udp.take("data")}, {new})

  def test_stale_req_gets_info(self):
    with self.assertLogs("fwserver", "INFO"):
      self.dg(self.req_text([0], md5="0" * 32), 0.0)
      self.dg(self.req_text([0], md5="0" * 32), 0.0)
    self.assertEqual(len(self.udp.take("info")), 1)
    self.run_for(0.0, 0.02)
    self.assertEqual(self.udp.take("data"), [])

  def test_dropped(self):
    with self.assertLogs("fwserver", "WARNING") as cm:
      self.dg(self.req_text([0], device_id="10.0.0.9"), 0.0)     # id= is not the frame id
      self.dg("FWU req ethlan/10.0.0.5 garbage", 0.0)
      self.dg("FWU hello ethlan/10.0.0.5", 0.0)
    self.assertEqual(len(cm.output), 3)
    self.dg("FWU poll rtumio/10.0.0.5", 0.0)                    # not an udp type
    self.run_for(0.0, 0.02)
    self.assertEqual(self.udp.sent, [])

  def test_too_long_not_sent(self):
    long_id = "a" * 64
    with self.assertLogs("fwserver", "WARNING") as cm:
      self.dg(self.req_text([0], device_id=long_id, frame_id=long_id), 0.0, ("10.0.0.7", 1))
    self.assertTrue(any("datagram" in m and "1472" in m for m in cm.output))
    self.run_for(0.0, 0.02)
    self.assertEqual(self.udp.take("data"), [])

  def test_source_check_and_allow(self):
    with self.assertLogs("fwserver", "WARNING") as cm:
      self.dg(f"FWU poll ethlan/{self.ID}", 0.0, ("10.0.0.99", 47100))
      self.dg(f"FWU poll ethlan/{self.ID}", 5.0, ("10.0.0.99", 47100))
    self.assertEqual(sum("forrascim" in m for m in cm.output), 1)
    self.assertEqual(len(self.udp.take("info")), 2)  # logged, not dropped
    self.core.udp_allowed = lambda ip, port: port == 47100
    with self.assertLogs("fwserver", "WARNING"):
      self.dg(f"FWU poll ethlan/{self.ID}", 10.0, ("10.0.0.5", 5000))
    self.dg(f"FWU poll ethlan/{self.ID}", 20.0, ("10.0.0.5", 5000))  # logged once
    self.assertEqual(self.udp.sent, [])

  def test_status_and_end(self):
    with self.assertLogs("fwserver", "INFO") as cm:
      self.dg(f"FWU status ethlan/{self.ID} p=2 st=run hw=MG-A v=0.0.9 md5={'1' * 32}", 0.0)
      self.dg(self.req_text([0]), 0.0)
      self.run_for(0.0, 0.02)
      self.dg(f"FWU status ethlan/{self.ID} p=2 st=dl hw=MG-A md5={self.md5} got=5000 "
              f"len=5000 miss=0", 1.0)
      self.core.tick(31.0)
      self.dg(f"FWU status ethlan/{self.ID} p=2 st=run hw=MG-A v=0.1.0 md5={self.md5}", 40.0)
    self.assertTrue(any("ethlan/10.0.0.5: kuldes vege" in m for m in cm.output))
    self.assertTrue(any("ethlan/10.0.0.5: FRISSITVE" in m for m in cm.output))
    with self.assertLogs("fwserver", "INFO") as cm:
      self.dg(f"FWU status ethlan/{self.ID} p=2 st=reboot hw=MG-A md5={self.md5}", 50.0)
      self.dg(f"FWU status ethlan/{self.ID} p=2 st=reboot hw=MG-A md5={self.md5}", 50.0)
    self.assertEqual(sum("ujraindul" in m for m in cm.output), 1)

  def test_image_change_drops_pending(self):
    with self.assertLogs("fwserver", "INFO"):
      self.dg(self.req_text(range(5)), 0.0)
      put_image(self.store, "0.2.0", 3000, salt=0x5A, dev_type="ethlan")
      (self.store / "ethlan" / "current").write_text("0.2.0\n")
      self.core.tick(60.0)
    self.assertFalse(self.core.types["ethlan"].peers[self.ID].sender.pending)

  def test_poll_after_reboot_is_alive_not_confirmed(self):
    # ethlan pad 2026-12-05: the card polled after the reboot, but sent no st=run
    with self.assertLogs("fwserver", "INFO") as cm:
      self.dg(f"FWU status ethlan/{self.ID} p=2 st=reboot hw=MG-A md5={self.md5}", 10.0)
      self.dg(f"FWU poll ethlan/{self.ID}", 20.0)
      self.dg(f"FWU poll ethlan/{self.ID}", 80.0)
    self.assertEqual(sum("nincs megerositve, st=run-ra var" in m for m in cm.output), 1)
    with self.assertLogs("fwserver", "WARNING") as cm:
      self.core.tick(200.0)
      self.core.tick(210.0)
    self.assertEqual(len(cm.output), 1)
    self.assertIn("WARNING", cm.output[0])
    self.assertIn("nincs megerositve", cm.output[0])
    with self.assertLogs("fwserver", "INFO") as cm:  # a late st=run still confirms
      self.dg(f"FWU status ethlan/{self.ID} p=2 st=run hw=MG-A v=0.1.0 md5={self.md5}", 220.0)
    self.assertTrue(any("FRISSITVE" in m for m in cm.output))

  def test_no_poll_after_reboot_is_error(self):
    with self.assertLogs("fwserver", "INFO"):
      self.dg(f"FWU status ethlan/{self.ID} p=2 st=reboot hw=MG-A md5={self.md5}", 10.0)
    with self.assertLogs("fwserver", "ERROR") as cm:
      self.core.tick(200.0)
    self.assertIn("SWD", cm.output[0])

  def test_datagram_logged_raw(self):
    with self.assertLogs("fwserver", "DEBUG") as cm:
      self.dg(f"FWU poll ethlan/{self.ID}", 1.0)
    raw = f"FWU poll ethlan/{self.ID}".encode().hex()
    self.assertTrue(any(raw in m for m in cm.output))
    self.assertTrue(any(f"ethlan/{self.ID}: info v=0.1.0" in m for m in cm.output))


class VersionTest(unittest.TestCase):
  def test_version_option(self):
    import contextlib
    import io
    import fwserver
    from fwserver.__main__ import parse_args
    self.assertRegex(fwserver.__version__, r"^\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?$")
    out = io.StringIO()
    with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as cm:
      parse_args(["--version"])
    self.assertEqual(cm.exception.code, 0)
    self.assertEqual(out.getvalue().strip(), f"fwserver {fwserver.__version__}")


if __name__ == "__main__":
  unittest.main()
