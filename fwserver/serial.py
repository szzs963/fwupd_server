"""The host side of the serial transport: the server talks to one device on a serial line.

The line protocol is owned by the device side: /media/wrkvol/Projects/fwupd/docs/
protokoll_serial.md (fwupd D-006). The server takes the role of the relay (fwupd
src/relay/fwupd_relay.c), without MQTT: it asks (id, info, data, poll), the device
answers every question with one line (ok, busy, noid, req, status). DECISIONS.md D-012.

    FWU <kind>[ <content>]*<crc>\r\n

The line logic (SerialLink) has no I/O: it gets the received lines and the time, and
writes through a callback, so it is testable without a port. open_port() opens a tty
with the standard library (termios), Linux only.
"""

import errno
import fcntl
import logging
import os
import termios
import tty
from dataclasses import dataclass, field
from typing import Callable

from .crc import crc32_mpeg2

log = logging.getLogger("fwserver")

TAG = b"FWU "
KINDS_IN = ("ok", "busy", "noid", "req", "status")  # device -> host
LINE_MAX = 2048  # longer received lines are dropped (a 1024 B data line is ~1450 chars)


class SerialError(Exception):
  """The serial port can not be opened or configured."""


@dataclass(frozen=True)
class Timing:
  """The host's times (protokoll_serial.md "Idok es alapertekek"), seconds."""
  t_resp: float = 0.5
  n_retry: int = 3
  t_busy: float = 0.2
  t_busy_max: float = 10.0
  t_reboot_max: float = 60.0
  t_poll: float = 1.0


def build_line(kind: str, content: bytes = b"") -> bytes:
  """FWU <kind>[ <content>]*<crc>\\r\\n; the CRC covers 'F' .. the byte before '*'."""
  body = TAG + kind.encode("ascii") + (b" " + content if content else b"")
  return body + b"*%08x\r\n" % crc32_mpeg2(body)


def parse_line(line: bytes) -> tuple | None:
  """(kind, content) of a device line (CR LF stripped), None if it is to be dropped.

  Dropped (protokoll_serial.md "CLI-s port"): without 'FWU ', bad CRC, not a device
  kind (console text, an echo of the host's own line). A prompt left on the line before
  the answer ("> FWU ok*...") is skipped: the line is taken from its last 'FWU ', the
  CRC covers the rest.
  """
  start = line.rfind(TAG)
  if start < 0:
    return None
  line = line[start:]
  if len(line) < 13 or line[-9:-8] != b"*":
    return None
  body, crc = line[:-9], line[-8:]
  try:
    if int(crc, 16) != crc32_mpeg2(body) or crc != crc.lower():
      return None
  except ValueError:
    return None
  kind, _, content = body[len(TAG):].partition(b" ")
  try:
    kind = kind.decode("ascii")
  except UnicodeDecodeError:
    return None
  if kind not in KINDS_IN or (kind in ("req", "status")) != bool(content):
    return None
  return kind, content


@dataclass
class Question:
  kind: str
  line: bytes
  sent_at: float
  index: int = -1          # data: the chunk index
  retries: int = 0
  busy_at: float | None = None  # waiting T_BUSY after a busy


@dataclass
class LinkStats:
  lines: int = 0
  replies: int = 0
  timeouts: int = 0
  busy: int = 0
  noid: int = 0
  dropped: int = 0
  lost: int = 0


class Host:
  """What the link needs from the server (implemented by ServerCore)."""

  def serial_info(self, link: "SerialLink") -> bytes | None:
    """The current v2 info of the link's type, None without an image."""
    raise NotImplementedError

  def serial_data(self, link: "SerialLink", index: int) -> bytes | None:
    """The v2 data message of one chunk of the current image."""
    raise NotImplementedError

  def serial_req(self, link: "SerialLink", content: bytes, now: float) -> list:
    """A v2 req from the device: the missing chunk indexes to send (may be empty)."""
    raise NotImplementedError

  def serial_status(self, link: "SerialLink", content: bytes, now: float) -> None:
    """A v2 status from the device."""
    raise NotImplementedError


@dataclass
class SerialLink:
  """One device on one serial line; the host side of protokoll_serial.md "Menet"."""
  name: str            # the [serial.<name>] section
  dev_type: str
  device_id: str
  write: Callable[[bytes], bool]
  host: Host
  timing: Timing = field(default_factory=Timing)

  def __post_init__(self):
    self.q: Question | None = None
    self.patience_from: float | None = None  # after erase, verify, busy (T_BUSY_MAX)
    self.no_limit = False                    # after reboot: T_REBOOT_MAX
    self.need_id = False
    self.lost = False
    self.info_due = False
    self.last_poll: float | None = None
    self.pending: set = set()
    self.cursor = 0
    self.want_data = False
    self.state = ""                          # the device's last st=
    self.stats = LinkStats()
    self.rx = bytearray()
    self.rx_over = False

  @property
  def label(self) -> str:
    return f"{self.dev_type}/{self.device_id}"

  # --- the server side ---------------------------------------------------

  def announce(self) -> None:
    """A new announcement (every info_interval, and on an image change)."""
    self.info_due = True

  def drop_pending(self) -> None:
    """The image changed: the chunks of the old one are not sent."""
    self.pending.clear()
    self.want_data = False

  # --- received bytes ----------------------------------------------------

  def feed(self, data: bytes, now: float) -> None:
    """Bytes read from the port; complete lines are handled."""
    for b in data:
      if b == 0x0A:
        line = bytes(self.rx)
        if line.endswith(b"\r"):
          line = line[:-1]
        if self.rx_over:
          self.stats.dropped += 1
        else:
          self.on_line(line, now)
        self.rx.clear()
        self.rx_over = False
      elif len(self.rx) < LINE_MAX:
        self.rx.append(b)
      else:
        self.rx_over = True

  def on_line(self, line: bytes, now: float) -> None:
    parsed = parse_line(line)
    if parsed is None:
      if TAG in line:
        log.debug("%s: eldobott sor: %r", self.label, line[:120])
      self.stats.dropped += 1
      return
    if self.q is None:
      log.debug("%s: keretlen valasz, eldobva: %r", self.label, line[:120])
      self.stats.dropped += 1
      return
    kind, content = parsed
    log.debug("%s: rx %s", self.label, line[:300].decode("ascii", "replace"))
    self.stats.replies += 1
    if self.lost:
      log.info("%s: az eszkoz ujra valaszol", self.label)
    self.lost = False
    q = self.q
    if kind == "busy":
      self.stats.busy += 1
      q.busy_at = now
      self._patience(now)
      return  # the question stays out: repeated after T_BUSY
    # every other answer closes the question and the patience
    if q.kind == "data":
      self.pending.discard(q.index)
    self.q = None
    self.patience_from, self.no_limit = None, False
    if kind == "noid":
      self.stats.noid += 1
      if not self.need_id:
        log.info("%s: noid: (ujra)indult, id kell", self.label)
      self.need_id = True
      self.state = ""
    elif kind == "ok":
      if q.kind == "id":
        self.info_due = True
    elif kind == "status":
      self._on_status(content, now)
      self.host.serial_status(self, content, now)
      if q.kind == "id":
        self.info_due = True
    elif kind == "req":
      self.want_data = True
      self.pending.update(self.host.serial_req(self, content, now))

  def _on_status(self, content: bytes, now: float) -> None:
    """The device state decides on the data and the patience (fwupd_relay.c prvvOnStatus)."""
    st = ""
    for item in content.split(b" "):
      if item.startswith(b"st="):
        st = item[3:].decode("ascii", "replace")
        break
    self.state = st
    if st in ("erase", "dl"):
      self.want_data = True
      if st == "erase":
        self._patience(now)
    else:
      # run, verify, bad, reboot: no more chunks
      self.want_data = False
      self.pending.clear()
      if st == "verify":
        self._patience(now)
      elif st == "reboot":
        self._patience(now, no_limit=True)

  def _patience(self, now: float, no_limit: bool = False) -> None:
    if self.patience_from is None:
      self.patience_from = now
    if no_limit:
      self.no_limit = True

  # --- time driven -------------------------------------------------------

  def tick(self, now: float) -> None:
    if self.q is not None:
      self._await(now)
      return
    if self.need_id:
      self._ask("id", self.device_id.encode("ascii"), now)
      self.need_id = False
      return
    if self.info_due and not self.lost:
      info = self.host.serial_info(self)
      self.info_due = False
      if info is not None:
        self._ask("info", info, now)
        return
    if self.pending and self.want_data and not self.lost:
      later = [i for i in self.pending if i >= self.cursor]
      idx = min(later) if later else min(self.pending)
      payload = self.host.serial_data(self, idx)
      if payload is None:
        self.pending.discard(idx)
        return
      self.cursor = idx + 1
      self._ask("data", payload, now, idx)
      return
    if self.last_poll is None or now - self.last_poll >= self.timing.t_poll:
      self.last_poll = now
      self._ask("poll", b"", now)

  def _await(self, now: float) -> None:
    q, t = self.q, self.timing
    if q.busy_at is not None:
      # an answered busy is not a timeout; a silence after the repeat is (patience)
      if now - q.busy_at >= t.t_busy:
        q.busy_at = None
        self._resend(now)
      return
    if now - q.sent_at < t.t_resp:
      return
    self.stats.timeouts += 1
    if self.patience_from is not None:
      limit = t.t_reboot_max if self.no_limit else t.t_busy_max
      if now - self.patience_from > limit:
        self._lose("reboot" if self.no_limit else "turelem", now)
      else:
        self._resend(now)
      return
    q.retries += 1
    if q.retries > t.n_retry:
      self._lose(q.kind, now)
    else:
      self._resend(now)

  def _lose(self, why: str, now: float) -> None:
    if not self.lost:
      self.stats.lost += 1
      log.warning("%s: az eszkoz nem valaszol (%s, utolso allapot: %s); poll %.0f s-onkent",
                  self.label, why, self.state or "-", self.timing.t_poll)
    self.lost = True
    self.q = None
    self.patience_from, self.no_limit = None, False
    self.pending.clear()
    self.want_data = False
    self.last_poll = now

  def _ask(self, kind: str, content: bytes, now: float, index: int = -1) -> None:
    line = build_line(kind, content)
    self.q = Question(kind, line, now, index)
    self.stats.lines += 1
    log.debug("%s: tx %s", self.label, line[:300].decode("ascii", "replace").rstrip())
    self.write(line)

  def _resend(self, now: float) -> None:
    self.q.sent_at = now
    self.write(self.q.line)

  def next_deadline(self, now: float) -> float:
    """The earliest time tick() has something to do."""
    q, t = self.q, self.timing
    if q is not None:
      if q.busy_at is not None:
        return q.busy_at + t.t_busy
      return q.sent_at + t.t_resp
    if self.need_id or (self.info_due and not self.lost) or (self.pending and self.want_data
                                                             and not self.lost):
      return now
    return (self.last_poll or now) + t.t_poll


BAUDS = {9600: termios.B9600, 19200: termios.B19200, 38400: termios.B38400,
         57600: termios.B57600, 115200: termios.B115200, 230400: termios.B230400,
         460800: termios.B460800, 921600: termios.B921600}


def open_port(path: str, baud: int) -> int:
  """Open a tty raw, 8N1, no flow control, exclusively; return the file descriptor.

  The port must not be used by anyone else while the server runs (a console typed
  into during an erase corrupts the CLI line; protokoll_serial.md "CLI-s port").
  """
  if baud not in BAUDS:
    raise SerialError(f"{path}: nem tamogatott sebesseg: {baud}")
  try:
    fd = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
  except OSError as e:
    raise SerialError(f"{path}: nem nyithato meg: {e.strerror}") from e
  try:
    fcntl.ioctl(fd, termios.TIOCEXCL)
    tty.setraw(fd)
    attr = termios.tcgetattr(fd)
    attr[2] = (attr[2] & ~(termios.CSTOPB | termios.PARENB | termios.CRTSCTS)) \
      | termios.CLOCAL | termios.CREAD
    attr[0] &= ~(termios.IXON | termios.IXOFF | termios.IXANY)
    attr[4] = attr[5] = BAUDS[baud]
    attr[6][termios.VMIN] = 0
    attr[6][termios.VTIME] = 1  # read() returns after 0.1 s without bytes
    termios.tcsetattr(fd, termios.TCSANOW, attr)
    termios.tcflush(fd, termios.TCIOFLUSH)
    # blocking from here: the reader thread waits in read(), VTIME bounds the wait
    os.set_blocking(fd, True)
  except (OSError, termios.error) as e:
    os.close(fd)
    if isinstance(e, OSError) and e.errno == errno.ENOTTY:
      raise SerialError(f"{path}: nem soros port") from e
    raise SerialError(f"{path}: nem allithato be: {e}") from e
  return fd


def write_all(fd: int, data: bytes) -> bool:
  """Write the whole line and wait until it left (T_RESP counts from then)."""
  try:
    view = memoryview(data)
    while view:
      n = os.write(fd, view)
      view = view[n:]
    termios.tcdrain(fd)
  except (OSError, termios.error) as e:
    log.warning("soros: irasi hiba: %s", e)
    return False
  return True
