"""Tests for the serial transport: the FWU lines, the host side, the config, a pty port.

Run from the project root:  python3 -B -m unittest discover -s tests
"""

import os
import pty
import sys
import tempfile
import termios
import tty
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fwserver import protocol  # noqa: E402
from fwserver.config import ConfigError, ServerConfig, TypeConfig, load  # noqa: E402
from fwserver.core import ServerCore  # noqa: E402
from fwserver.crc import crc32_mpeg2  # noqa: E402
from fwserver.serial import (SerialError, Timing, build_line, open_port,  # noqa: E402
                             parse_line, write_all)
from fwserver import config as config_mod  # noqa: E402
from test_server import put_image  # noqa: E402

TYPE = "sdaq"
ID = "sdaq-0001"
CHUNK = 256
LENGTH = 5000


def line(kind, content=b""):
  return build_line(kind, content)[:-2]  # without CR LF, as on_line gets it


class LineTest(unittest.TestCase):
  def test_build(self):
    raw = build_line("poll")
    self.assertEqual(raw, b"FWU poll*%08x\r\n" % crc32_mpeg2(b"FWU poll"))
    raw = build_line("id", b"sdaq-0001")
    self.assertTrue(raw.startswith(b"FWU id sdaq-0001*"))
    self.assertTrue(raw.endswith(b"\r\n"))

  def test_parse(self):
    self.assertEqual(parse_line(line("ok")), ("ok", b""))
    self.assertEqual(parse_line(line("status", b"p=2 st=run")), ("status", b"p=2 st=run"))

  def test_dropped(self):
    good = line("ok")
    for bad in (b"---", b"> ", b"", b"FWU ok", good[:-1] + b"0" if good[-1:] != b"0" else
                good[:-1] + b"1",
                good.upper(),                   # upper case hex is not the format
                line("poll"),                   # the host's own kind (an echo)
                line("info", b"p=2 v=1"),
                line("req"),                    # req without content
                line("ok", b"x"),               # ok with content
                b"xFWU ok*" + good[-7:]):
      self.assertIsNone(parse_line(bad), bad)


class FakeDevice:
  """The device side of protokoll_serial.md, enough for the host: one answer per line."""

  def __init__(self, md5_run, test):
    self.md5_run = md5_run
    self.test = test
    self.has_id = False
    self.out = []           # outgoing messages (kind, content)
    self.img = None         # (md5, len, chunk)
    self.got = {}
    self.busy_left = 0      # answers 'busy' this many times (erase)
    self.silent_until = -1.0
    self.reboot_after = None
    self.lines_in = []
    self.reply_delay = 0.02
    self.echo = False

  def receive(self, raw: bytes, now: float):
    """A line from the host; returns (time, bytes) to feed back, or None."""
    self.test.assertTrue(raw.endswith(b"\r\n"))
    if now < self.silent_until:
      return None
    parsed = raw[:-2]
    body, crc = parsed[:-9], parsed[-8:]
    self.test.assertEqual(int(crc, 16), crc32_mpeg2(body))
    kind, _, content = body[4:].partition(b" ")
    kind = kind.decode()
    self.lines_in.append(kind)
    if self.reboot_after is not None:
      # rebooting: silent, then noid
      self.has_id = False
      self.reboot_after = None
      self.silent_until = now + 3.0
      return None
    if self.busy_left:
      self.busy_left -= 1
      return self.answer("busy", b"", now, raw)
    if not self.has_id and kind != "id":
      return self.answer("noid", b"", now, raw)
    if kind == "id":
      self.test.assertEqual(content.decode(), ID)
      self.has_id = True
      return self.answer("status", f"p=2 st=run v=0.0.9 md5={self.md5_run}".encode(), now,
                         raw)
    if kind == "info":
      f = protocol.parse_kv(content)
      if f["md5"] != self.md5_run and self.img is None:
        self.img = (f["md5"], int(f["len"]), int(f["chunk"]))
        self.busy_left = 3
        n = protocol.n_chunks(self.img[1], self.img[2])
        miss = bytearray((n + 7) // 8)
        for i in range(n):
          miss[i >> 3] |= 1 << (i & 7)
        self.out.append(("status", f"p=2 st=dl md5={self.img[0]} got=0".encode()))
        self.out.append(("req", f"p=2 id={ID} md5={self.img[0]} chunk={self.img[2]} "
                                f"from=0 miss={miss.hex()}".encode()))
        return self.answer("status", f"p=2 st=erase md5={self.img[0]}".encode(), now, raw)
    if kind == "data":
      md5, length, chunk = self.img
      i, data = protocol.check_data(content, md5, chunk, length)
      self.got[i] = data
      if len(self.got) == protocol.n_chunks(length, chunk):
        self.out.append(("status", f"p=2 st=verify md5={md5}".encode()))
        self.out.append(("status", f"p=2 st=reboot md5={md5}".encode()))
    if self.out:
      k, c = self.out.pop(0)
      if k == "status" and c.startswith(b"p=2 st=reboot"):
        self.reboot_after = now
        self.md5_run = self.img[0]
        self.img = None
      return self.answer(k, c, now, raw)
    return self.answer("ok", b"", now, raw)

  def answer(self, kind, content, now, raw):
    noise = b"---\r\n> " if not self.echo else raw
    return now + self.reply_delay, noise + build_line(kind, content) + b"\r\n> "


class SerialCoreTest(unittest.TestCase):
  def setUp(self):
    self.tmp = tempfile.TemporaryDirectory()
    self.store = Path(self.tmp.name)
    self.data, self.md5 = put_image(self.store, "0.1.0", LENGTH, dev_type=TYPE)
    (self.store / TYPE / "current").write_text("0.1.0\n")
    self.written = []
    sc = config_mod.SerialConfig("s1", "/dev/null", TYPE, ID)
    self.core = ServerCore(ServerConfig(), self.store, lambda *a: self.fail("mqtt"),
                           dev_types=(TYPE,),
                           types={TYPE: TypeConfig(CHUNK, 0.15, "serial", 0x20000)},
                           serial=(sc,), write_serial=self.write)
    self.dev = FakeDevice("ab" * 16, self)
    self.pending = []  # (time, bytes) to feed
    self.now = 0.0

  def tearDown(self):
    self.tmp.cleanup()

  def write(self, name, raw):
    self.assertEqual(name, "s1")
    self.written.append(raw)
    r = self.dev.receive(raw, self.now)
    if r is not None:
      self.pending.append(r)
    return True

  def run_for(self, seconds, step=0.01):
    end = self.now + seconds
    while self.now < end:
      due = [p for p in self.pending if p[0] <= self.now]
      self.pending = [p for p in self.pending if p[0] > self.now]
      for _, raw in due:
        # split in two reads: a line may arrive in pieces
        self.core.on_serial("s1", raw[:7], self.now)
        self.core.on_serial("s1", raw[7:], self.now)
      self.core.tick(self.now)
      self.now += step

  def test_full_update(self):
    with self.assertLogs("fwserver", "INFO") as cm:
      self.run_for(20.0)
    text = "\n".join(cm.output)
    self.assertIn("noid", text)
    self.assertIn("kuldes indul", text)
    self.assertIn(f"{TYPE}/{ID}: FRISSITVE", text)
    n = protocol.n_chunks(LENGTH, CHUNK)
    self.assertEqual(b"".join(self.dev.got[i] for i in range(n)), self.data)
    link = self.core.links["s1"]
    self.assertGreaterEqual(link.stats.busy, 3)
    self.assertEqual(link.state, "run")
    # the first announcement gets noid, then id -> status, then the stored info again
    self.assertEqual(self.dev.lines_in[:3], ["info", "id", "info"])
    # every chunk once: no lost chunk, nothing repeated (no timeouts while in sync)
    self.assertEqual(self.dev.lines_in.count("data"), n)

  def test_echo_ignored(self):
    self.dev.echo = True
    with self.assertLogs("fwserver", "INFO") as cm:
      self.run_for(20.0)
    self.assertIn("FRISSITVE", "\n".join(cm.output))

  def test_no_image_no_info(self):
    (self.store / TYPE / "current").unlink()
    with self.assertLogs("fwserver", "INFO"):
      self.run_for(5.0)
    self.assertNotIn("info", self.dev.lines_in)
    self.assertIn("id", self.dev.lines_in)

  def test_silent_device_lost_then_back(self):
    self.dev.silent_until = 1e9
    with self.assertLogs("fwserver", "WARNING") as cm:
      self.run_for(3.0)
    self.assertIn("nem valaszol", "\n".join(cm.output))
    link = self.core.links["s1"]
    self.assertTrue(link.lost)
    # poll 4 times (1 + N_RETRY) before lost, then every T_POLL
    self.assertEqual(self.dev.lines_in, [])
    polls = len(self.written)
    self.assertGreaterEqual(polls, 4)
    self.dev.silent_until = -1
    with self.assertLogs("fwserver", "INFO") as cm:
      self.run_for(20.0)
    self.assertIn("ujra valaszol", "\n".join(cm.output))
    self.assertIn("FRISSITVE", "\n".join(cm.output))

  def test_retry_on_lost_reply(self):
    with self.assertLogs("fwserver", "INFO"):
      self.run_for(2.0)
    # one reply lost: the host repeats after T_RESP, the device answers the repeat
    self.dev.silent_until = self.now + 0.3
    before = len(self.written)
    with self.assertLogs("fwserver", "INFO") as cm:
      self.run_for(20.0)
    self.assertGreater(len(self.written), before)
    self.assertIn("FRISSITVE", "\n".join(cm.output))

  def test_unsolicited_and_garbage_dropped(self):
    link = self.core.links["s1"]
    self.core.on_serial("s1", b"hello\r\n" + build_line("ok"), 0.0)
    self.assertEqual(link.stats.replies, 0)
    self.assertEqual(link.stats.dropped, 2)
    self.core.on_serial("s1", b"x" * 5000 + b"\r\n", 0.0)  # too long
    self.assertEqual(link.stats.dropped, 3)

  def test_req_wrong_id_or_image(self):
    link = self.core.links["s1"]
    with self.assertLogs("fwserver", "INFO"):
      self.core.tick(0.0)
    other = "cd" * 16
    with self.assertLogs("fwserver", "INFO") as cm:
      got = self.core.serial_req(link, f"p=2 id=x md5={self.md5} chunk=256 from=0 "
                                 "miss=ff".encode(), 0.0)
      self.assertEqual(got, [])
      link.info_due = False
      got = self.core.serial_req(link, f"p=2 id={ID} md5={other} chunk=256 from=0 "
                                 "miss=ff".encode(), 0.0)
      self.assertEqual(got, [])
    self.assertTrue(link.info_due)
    self.assertIn("nem a port", "\n".join(cm.output))
    got = self.core.serial_req(link, f"p=2 id={ID} md5={self.md5} chunk=256 from=0 "
                               "miss=05".encode(), 0.0)
    self.assertEqual(got, [0, 2])

  def test_image_change_drops_pending(self):
    link = self.core.links["s1"]
    with self.assertLogs("fwserver", "INFO"):
      self.core.tick(0.0)
    link.pending.update({1, 2, 3})
    link.want_data = True
    put_image(self.store, "0.2.0", LENGTH, salt=1, dev_type=TYPE)
    (self.store / TYPE / "current").write_text("0.2.0\n")
    with self.assertLogs("fwserver", "INFO"):
      self.core.tick(61.0)
    self.assertEqual(link.pending, set())
    self.assertTrue(link.info_due)

  def test_needs_writer_and_port(self):
    types = {TYPE: TypeConfig(CHUNK, 0.15, "serial", 0x20000)}
    sc = config_mod.SerialConfig("s1", "/dev/null", TYPE, ID)
    with self.assertRaises(ValueError):
      ServerCore(ServerConfig(), self.store, None, dev_types=(TYPE,), types=types,
                 serial=(sc,))
    with self.assertRaises(ValueError):
      ServerCore(ServerConfig(), self.store, None, dev_types=(TYPE,), types=types)


class SerialConfigTest(unittest.TestCase):
  BASE = ('[type.sdaq]\ntransport = "serial"\nmax_size = 0x20000\nchunk = 256\n'
          '[serial.a]\nport = "/dev/ttyUSB0"\ntype = "sdaq"\nid = "sdaq-0001"\n')

  def write(self, text):
    tmp = tempfile.TemporaryDirectory()
    self.addCleanup(tmp.cleanup)
    p = Path(tmp.name) / "config.toml"
    p.write_text(text, encoding="utf-8")
    return p

  def test_no_broker(self):
    cfg = load(self.write(self.BASE + 't_busy_max = 20\nbaud = 230400\n'))
    self.assertIsNone(cfg.broker)
    self.assertEqual(cfg.device_types(), ("sdaq",))
    sc = cfg.serial[0]
    self.assertEqual((sc.name, sc.port, sc.dev_type, sc.device_id, sc.baud),
                     ("a", "/dev/ttyUSB0", "sdaq", "sdaq-0001", 230400))
    self.assertEqual(sc.timing, Timing(t_busy_max=20.0))

  def test_with_broker(self):
    cfg = load(self.write('[broker]\nhost = "h"\n' + self.BASE))
    self.assertIn("rtumio", cfg.device_types())
    self.assertIn("sdaq", cfg.device_types())

  def test_errors(self):
    base = '[type.sdaq]\ntransport = "serial"\nmax_size = 0x20000\n'
    port = '[serial.a]\nport = "/dev/ttyUSB0"\ntype = "sdaq"\nid = "sdaq-0001"\n'
    for text in (base,                                              # no port
                 port,                                              # no type
                 base + port + 'baud = 1234\n',
                 base + port + 't_resp = 0\n',
                 base + port + 'n_retry = 1.5\n',
                 base + port + 'foo = 1\n',
                 base + port.replace('"sdaq-0001"', '"a b"'),
                 base + port + port.replace("[serial.a]", "[serial.b]"),  # same port
                 base + port + port.replace("[serial.a]", "[serial.b]").replace("USB0", "USB1"),
                 '[server]\ndevice_types = ["rtumio"]\n',           # mqtt without broker
                 '',                                                # nothing to serve
                 base + '[serial.a]\nport = "/dev/ttyUSB0"\ntype = "rtumio"\nid = "x"\n'):
      with self.assertRaises(ConfigError, msg=text):
        load(self.write(text))


class PtyTest(unittest.TestCase):
  def test_open_write_read(self):
    master, slave = pty.openpty()
    self.addCleanup(os.close, master)
    name = os.ttyname(slave)
    os.close(slave)
    # master and slave share one termios: open_port's settings must come last
    tty.setraw(master)
    fd = open_port(name, 115200)
    self.addCleanup(os.close, fd)
    attr = termios.tcgetattr(fd)
    self.assertEqual(attr[4], termios.B115200)
    self.assertTrue(write_all(fd, build_line("poll")))
    self.assertEqual(os.read(master, 100), build_line("poll"))
    os.write(master, b"FWU ok*xx\r\n")
    self.assertEqual(os.read(fd, 100), b"FWU ok*xx\r\n")
    self.assertEqual(os.read(fd, 100), b"")  # VTIME: no blocking forever

  def test_errors(self):
    with self.assertRaises(SerialError):
      open_port("/nonexistent/tty", 115200)
    with tempfile.NamedTemporaryFile() as f:
      with self.assertRaises(SerialError):
        open_port(f.name, 115200)
    with self.assertRaises(SerialError):
      open_port("/dev/null", 1234)


if __name__ == "__main__":
  unittest.main()
