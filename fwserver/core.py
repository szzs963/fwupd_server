"""The server logic, without MQTT I/O (testable with a fake publisher and clock).

The behaviour follows /media/wrkvol/Projects/fwupd/docs/protokoll.md, "A szerver menete":
- per device type one current image (<type>/current), announced on 'info'
  every info_interval seconds;
- a 'req' for the current image adds the missing chunks of its window to a pending
  set; the set is sent round robin by index, one chunk every chunk_interval (both the
  chunk size and the pace are per device type, [type.<type>]);
- 'status' messages are logged; stuck downloads and reboots without a
  following 'run' are reported.
Several server instances on one type branch are not guarded against (D-003).
"""

import logging
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Callable

from . import protocol
from .config import ServerConfig, TypeConfig
from .protocol import ProtocolError
from .sidecar import DEVICE_TYPES
from .store import Image, StoreError, current_version, load_image

log = logging.getLogger("fwserver")

INFO_RETRY = 1.0  # s, retry of an announcement that could not be sent

# publish(topic, payload, qos) -> True if handed to the broker connection
Publish = Callable[[str, bytes, int], bool]


@dataclass
class TypeState:
  dev_type: str
  chunk: int = 512
  chunk_interval: float = 0.15
  image: Image | None = None
  problem: str | None = None      # last store problem, logged once
  pending: set = field(default_factory=set)
  cursor: int = 0
  next_info: float = 0.0
  next_send: float = 0.0
  last_req: float | None = None
  emptied: float | None = None    # when the last pending chunk went out
  serving: bool = False


@dataclass
class Device:
  state: str = ""
  md5: str = ""
  run_md5: str = ""
  got: int = -1
  last_progress: float = 0.0
  stuck_warned: bool = False
  reboot_md5: str = ""
  reboot_at: float | None = None
  hw: str = ""
  dl_md5: str = ""  # the image the device was last seen downloading


class ServerCore:
  def __init__(self, cfg: ServerConfig, store: Path, publish: Publish,
               dev_types=tuple(DEVICE_TYPES), flip_byte: int | None = None,
               verify_sig: Callable[[bytes, str], None] | None = None,
               types: dict | None = None):
    self.cfg = cfg
    # checks the image signature; None: unsigned images are announced too
    self.verify_sig = verify_sig
    # test only: invert this byte of the sent data, the announced md5 stays the original,
    # so the device must reject the image (bad why=md5)
    self.flip_byte = flip_byte
    self.store = store
    self.publish = publish
    # chunk and pace per type: types[t] (config [type.<t>]), else the [server] values
    types = types or {}
    self.types = {}
    for t in dev_types:
      tc = types.get(t) or TypeConfig(cfg.chunk, cfg.chunk_interval)
      self.types[t] = TypeState(t, tc.chunk, tc.chunk_interval)
    self.devices = {}  # (type, device id) -> Device

  # --- topics ----------------------------------------------------------

  def subscriptions(self) -> list:
    """(topic, qos) pairs the MQTT layer has to subscribe to."""
    p = self.cfg.topic_prefix
    subs = []
    for t in self.types:
      subs.append((protocol.topic(p, t, "req"), 1))
      subs.append((protocol.status_topic(p, t), 0))
    return subs

  # --- images ----------------------------------------------------------

  def _set_problem(self, ts: TypeState, text: str | None, level=logging.WARNING) -> None:
    if text != ts.problem:
      if text:
        log.log(level, "%s: nincs bejelentheto kep: %s", ts.dev_type, text)
      ts.problem = text

  def _drop_image(self, ts: TypeState) -> None:
    """Stop announcing: there is no announceable image any more."""
    if ts.image is not None:
      log.warning("%s: a bejelentes leall (volt: %s md5=%s)", ts.dev_type,
                  ts.image.version, ts.image.md5)
    self._clear_image(ts)

  def _clear_image(self, ts: TypeState) -> None:
    ts.image = None
    ts.pending.clear()
    ts.serving = False

  def refresh(self, ts: TypeState) -> None:
    """Follow <type>/current; called before every announcement."""
    try:
      version = current_version(self.store, ts.dev_type)
    except StoreError as e:
      self._drop_image(ts)
      self._set_problem(ts, str(e))
      return
    if version is None:
      self._drop_image(ts)
      # a type without a release is normal, not a fault
      self._set_problem(ts, f"nincs {self.store / ts.dev_type / 'current'}", logging.INFO)
      return
    if ts.image is not None and ts.image.version == version:
      return
    try:
      image = load_image(self.store, ts.dev_type, version, self.verify_sig)
    except (StoreError, OSError) as e:
      self._drop_image(ts)
      self._set_problem(ts, str(e))
      return
    if self.flip_byte is not None and self.flip_byte < len(image.data):
      data = bytearray(image.data)
      data[self.flip_byte] ^= 0xFF
      image = replace(image, data=bytes(data))
      log.warning("%s: PROBA: a kuldott adat %#x. bajtja atbillentve, a bejelentett md5 "
                  "az eredeti", ts.dev_type, self.flip_byte)
    if ts.image is not None:
      log.info("%s: kepvaltas: %s -> %s, a folyo kuldes leall", ts.dev_type,
               ts.image.version, image.version)
    self._clear_image(ts)
    ts.image = image
    ts.cursor = 0
    self._set_problem(ts, None)
    log.info("%s: aktualis kep: v=%s md5=%s len=%d chunk=%d", ts.dev_type, image.version,
             image.md5, len(image.data), ts.chunk)

  # --- incoming ----------------------------------------------------------

  def on_message(self, topic_name: str, payload: bytes, now: float) -> None:
    parts = topic_name.split("/")
    if len(parts) < 3 or parts[0] != self.cfg.topic_prefix or parts[1] not in self.types:
      log.debug("ismeretlen topic: %s", topic_name)
      return
    ts = self.types[parts[1]]
    try:
      if len(parts) == 3 and parts[2] == "req":
        self._on_req(ts, protocol.parse_req(payload), now)
      elif len(parts) == 4 and parts[3] == "status":
        self._on_status(ts, protocol.parse_status(topic_name, payload), now)
      else:
        log.debug("nem kezelt topic: %s", topic_name)
    except ProtocolError as e:
      log.warning("%s: hibas uzenet (%s): %s", topic_name, e, payload[:120])

  def _on_req(self, ts: TypeState, req: protocol.Request, now: float) -> None:
    img = ts.image
    if img is None:
      log.info("%s: req %s-tol, de nincs bejelentett kep", ts.dev_type, req.device_id)
      return
    if req.md5 != img.md5:
      log.info("%s: req %s-tol mas kepre (md5=%s), eldobva", ts.dev_type,
               req.device_id, req.md5)
      return
    if req.chunk != ts.chunk:
      log.warning("%s: req %s-tol chunk=%d, a szervere %d, eldobva", ts.dev_type,
                  req.device_id, req.chunk, ts.chunk)
      return
    count = protocol.n_chunks(len(img.data), ts.chunk)
    # the window must start inside the image, and its last byte must hold a chunk of it
    # (bits after the last chunk are ignored)
    if req.first >= count or req.first + 8 * (len(req.missing) - 1) >= count:
      log.warning("%s: req %s-tol: az ablak (from=%d, %d bajt) a kepen kivul (%d darab), "
                  "eldobva", ts.dev_type, req.device_id, req.first, len(req.missing), count)
      return
    missing = req.missing_indexes(count)
    ts.pending.update(missing)
    ts.last_req = now
    log.debug("%s: req %s: from=%d, %d darab hianyzik", ts.dev_type, req.device_id,
              req.first, len(missing))
    if not ts.serving and ts.pending:
      ts.serving = True
      ts.next_send = now
      log.info("%s: kuldes indul (%s keri, %d darab)", ts.dev_type, req.device_id,
               len(missing))

  def _on_status(self, ts: TypeState, st: protocol.Status, now: float) -> None:
    dev = self.devices.setdefault((ts.dev_type, st.device_id), Device())
    md5 = st.fields.get("md5", "")
    name = f"{ts.dev_type}/{st.device_id}"
    changed = st.state != dev.state or md5 != dev.md5
    hw = st.fields.get("hw", "")
    if hw and hw != dev.hw:
      # same device id (topic), new hardware id: the board was swapped
      if dev.hw:
        log.warning("%s: HARDVERCSERE hw=%s -> %s", name, dev.hw, hw)
      else:
        log.info("%s: hw=%s", name, hw)
      dev.hw = hw
    if changed:
      dev.last_progress = now
      dev.stuck_warned = False
    if st.state == "run":
      if dev.reboot_md5:
        if md5 == dev.reboot_md5:
          log.info("%s: FRISSITVE %s -> %s (v=%s)", name, dev.run_md5 or "?", md5,
                   st.fields.get("v", "?"))
        else:
          log.error("%s: ujraindulas utan mas md5-tel fut: %s (vart: %s)", name, md5,
                    dev.reboot_md5)
        dev.reboot_md5, dev.reboot_at = "", None
      elif dev.dl_md5:
        # no 'reboot' status, e.g. ethwan: its host is offline while the card restarts
        if md5 == dev.dl_md5:
          log.info("%s: FRISSITVE %s -> %s (v=%s)", name, dev.run_md5 or "?", md5,
                   st.fields.get("v", "?"))
        else:
          log.warning("%s: a letoltes utan a regi keppel fut: %s (letoltott: %s)", name,
                      md5, dev.dl_md5)
      elif changed:
        log.info("%s: fut v=%s md5=%s", name, st.fields.get("v", "?"), md5)
      dev.run_md5, dev.dl_md5 = md5, ""
    elif st.state == "dl":
      dev.dl_md5 = md5
      got = st.fields.get("got", "")
      got = int(got) if got.isdigit() else -1
      if got != dev.got:
        dev.got = got
        dev.last_progress = now
        dev.stuck_warned = False
      log.debug("%s: dl md5=%s got=%s len=%s miss=%s", name, md5, st.fields.get("got"),
                st.fields.get("len"), st.fields.get("miss"))
      if changed:
        log.info("%s: letoltes md5=%s", name, md5)
    elif st.state == "reboot":
      dev.reboot_md5, dev.reboot_at, dev.dl_md5 = md5, now, ""
      log.info("%s: ujraindul az uj keppel (md5=%s)", name, md5)
    elif st.state == "bad":
      log.warning("%s: hibas kep md5=%s why=%s", name, md5, st.fields.get("why", "?"))
    elif changed:
      log.info("%s: %s md5=%s", name, st.state, md5)
    dev.state, dev.md5 = st.state, md5

  # --- time driven -----------------------------------------------------

  def tick(self, now: float) -> None:
    for ts in self.types.values():
      if now >= ts.next_info:
        self.refresh(ts)
        ts.next_info = now + self.cfg.info_interval
        if ts.image is not None:
          img = ts.image
          if not self.publish(protocol.topic(self.cfg.topic_prefix, ts.dev_type, "info"),
                              protocol.info_payload(img.version, img.md5, len(img.data),
                                                    ts.chunk, img.sig), 0):
            # not connected (e.g. at start): do not wait a whole period
            ts.next_info = now + INFO_RETRY
      self._send(ts, now)
      # idle counts from the later of the last req and the last chunk sent: sending a
      # big window can take longer than idle_timeout, and the device asks again only
      # after the window is complete
      if ts.serving and not ts.pending and ts.last_req is not None:
        idle_since = max(ts.last_req, ts.emptied or 0.0)
        if now - idle_since >= self.cfg.idle_timeout:
          ts.serving = False
          log.info("%s: kuldes vege (%.0f s ota nincs req)", ts.dev_type, now - idle_since)
    self._supervise(now)

  def _send(self, ts: TypeState, now: float) -> None:
    if not ts.pending or ts.image is None or now < ts.next_send:
      return
    later = [i for i in ts.pending if i >= ts.cursor]
    idx = min(later) if later else min(ts.pending)
    chunk = ts.chunk
    offset = idx * chunk
    payload = protocol.data_payload(ts.image.md5, idx, chunk,
                                    ts.image.data[offset:offset + chunk])
    if self.publish(protocol.topic(self.cfg.topic_prefix, ts.dev_type, "data"), payload, 0):
      ts.pending.discard(idx)
      ts.cursor = idx + 1
      if not ts.pending:
        ts.emptied = now
    # no catching up after a pause: the pace protects the devices' buffers
    ts.next_send = max(ts.next_send + ts.chunk_interval, now)
    if ts.next_send <= now:
      ts.next_send = now + ts.chunk_interval

  def _supervise(self, now: float) -> None:
    for (dev_type, device_id), dev in self.devices.items():
      name = f"{dev_type}/{device_id}"
      if (dev.state in ("erase", "dl", "verify") and not dev.stuck_warned
          and now - dev.last_progress >= self.cfg.stuck_timeout):
        dev.stuck_warned = True
        log.warning("%s: beragadt: %.0f s ota nincs elorehaladas (%s, got=%d)", name,
                    now - dev.last_progress, dev.state, dev.got)
      if dev.reboot_at is not None and now - dev.reboot_at >= self.cfg.reboot_timeout:
        log.error("%s: %.0f s-mal az ujraindulas utan sem jelentkezett (md5=%s); "
                  "lehet, hogy csak SWD-vel javithato", name, now - dev.reboot_at,
                  dev.reboot_md5)
        dev.reboot_at = None

  def next_deadline(self) -> float:
    """The earliest time tick() has something to do."""
    times = [ts.next_info for ts in self.types.values()]
    times += [ts.next_send for ts in self.types.values() if ts.pending]
    return min(times)
