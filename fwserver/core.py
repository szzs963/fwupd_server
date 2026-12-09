"""The server logic, without MQTT I/O (testable with a fake publisher and clock).

The behaviour follows /media/wrkvol/Projects/fwupd/docs/protokoll_mqtt.md, "A szerver menete":
- per device type one current image (<type>/current), announced on 'info'
  every info_interval seconds;
- a 'req' for the current image adds the missing chunks of its window to a pending
  set; the set is sent round robin by index, one chunk every chunk_interval (both the
  chunk size and the pace are per device type, [type.<type>]);
- 'status' messages are logged; stuck downloads and reboots without a
  following 'run' are reported.
A type with transport "udp" (fwupd D-008) is not announced on MQTT: a device polls, the
'info' and the 'data' go to the sender's address, with a pending set and pace per
device. A type with transport "serial" (fwupd D-006, DECISIONS.md D-012) has one device per
serial line; the server is the relay there (serial.SerialLink): it asks, the device answers.
Several server instances on one type branch are not guarded against (D-003).
"""

import ipaddress
import logging
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Callable

from . import protocol
from .config import ServerConfig, TypeConfig
from .protocol import ProtocolError
from .serial import SerialLink
from .sidecar import DEVICE_TYPES
from .store import Image, StoreError, current_version, load_image

log = logging.getLogger("fwserver")

INFO_RETRY = 1.0  # s, retry of an announcement that could not be sent
# s: a datagram usually arrives twice (the LAN card is PRP-lite, fwupd D-008); an
# 'info' to the same device is sent once within this time
UDP_DUP_WINDOW = 1.0

# publish(topic, payload, qos) -> True if handed to the broker connection
Publish = Callable[[str, bytes, int], bool]
# send_udp(datagram, (ip, port)) -> True if handed to the socket
SendUdp = Callable[[bytes, tuple], bool]
# write_serial(name of the [serial.<name>] section, line) -> True if written
WriteSerial = Callable[[str, bytes], bool]


@dataclass
class Sender:
  """The chunks to send to one destination: the MQTT data topic of a type (shared by
  all its devices), or one UDP device."""
  pending: set = field(default_factory=set)
  cursor: int = 0
  next_send: float = 0.0
  last_req: float | None = None
  emptied: float | None = None    # when the last pending chunk went out
  serving: bool = False


@dataclass
class UdpPeer:
  addr: tuple                     # (ip, port) of the last datagram: the replies go here
  sender: Sender = field(default_factory=Sender)
  last_info: float | None = None  # duplicate filter
  ip_warned: str = ""             # source ip already reported as not matching the id


@dataclass
class TypeState:
  dev_type: str
  chunk: int = 512
  chunk_interval: float = 0.15
  transport: str = "mqtt"
  max_size: int = 0               # the largest image; 0: the built-in table
  image: Image | None = None
  problem: str | None = None      # last store problem, logged once
  next_info: float = 0.0
  mqtt: Sender = field(default_factory=Sender)
  peers: dict = field(default_factory=dict)  # udp: device id -> UdpPeer
  links: dict = field(default_factory=dict)  # serial: [serial.<name>] -> SerialLink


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
  # polled since the reboot status: alive, but the new image is confirmed only by st=run
  # (the bootloader may have fallen back to the old one; fwupd protokoll.md "status")
  alive_after_reboot: bool = False
  hw: str = ""
  dl_md5: str = ""  # the image the device was last seen downloading


class ServerCore:
  def __init__(self, cfg: ServerConfig, store: Path, publish: Publish,
               dev_types=tuple(DEVICE_TYPES), flip_byte: int | None = None,
               verify_sig: Callable[[bytes, str], None] | None = None,
               types: dict | None = None, send_udp: SendUdp | None = None,
               udp_allowed: Callable[[str, int], bool] | None = None,
               serial: tuple = (), write_serial: WriteSerial | None = None):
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
      max_size = tc.max_size or DEVICE_TYPES.get(t, 0)
      if max_size <= 0:
        raise ValueError(f"{t}: nem beepitett tipus, max_size kell")
      self.types[t] = TypeState(t, tc.chunk, tc.chunk_interval, tc.transport, max_size)
      if tc.transport == "udp" and send_udp is None:
        raise ValueError(f"{t}: UDP-s tipus, de nincs UDP-kimenet")
    self.send_udp = send_udp
    self.links = {}  # [serial.<name>] -> SerialLink
    for sc in serial:
      ts = self.types.get(sc.dev_type)
      if ts is None or ts.transport != "serial":
        continue  # not served
      if write_serial is None:
        raise ValueError(f"{sc.dev_type}: soros tipus, de nincs soros kimenet")
      link = SerialLink(sc.name, sc.dev_type, sc.device_id,
                        lambda line, n=sc.name: write_serial(n, line), self, sc.timing)
      ts.links[sc.name] = self.links[sc.name] = link
    for t, ts in self.types.items():
      if ts.transport == "serial" and not ts.links:
        raise ValueError(f"{t}: soros tipus, de nincs hozza soros port")
    self.udp_allowed = udp_allowed or (lambda ip, port: True)
    self.denied = set()  # source (ip, port) pairs not allowed, logged once
    self.devices = {}  # (type, device id) -> Device

  # --- topics ----------------------------------------------------------

  def subscriptions(self) -> list:
    """(topic, qos) pairs the MQTT layer has to subscribe to."""
    p = self.cfg.topic_prefix
    subs = []
    for t, ts in self.types.items():
      if ts.transport != "mqtt":
        continue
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
    ts.mqtt = Sender()
    for peer in ts.peers.values():
      peer.sender = Sender()
    for link in ts.links.values():
      link.drop_pending()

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
      image = load_image(self.store, ts.dev_type, version, self.verify_sig, ts.max_size)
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
    self._set_problem(ts, None)
    log.info("%s: aktualis kep: v=%s md5=%s len=%d chunk=%d", ts.dev_type, image.version,
             image.md5, len(image.data), ts.chunk)

  # --- incoming ----------------------------------------------------------

  def on_message(self, topic_name: str, payload: bytes, now: float) -> None:
    # the prefix may have several levels (mg/fw); parts: <type>/req or <type>/<id>/status
    head = self.cfg.topic_prefix + "/"
    parts = topic_name[len(head):].split("/") if topic_name.startswith(head) else []
    if len(parts) < 2 or parts[0] not in self.types:
      log.debug("ismeretlen topic: %s", topic_name)
      return
    ts = self.types[parts[0]]
    if ts.transport != "mqtt":
      log.debug("UDP-s tipus MQTT-n: %s", topic_name)
      return
    try:
      if len(parts) == 2 and parts[1] == "req":
        req = protocol.parse_req(payload)
        missing = self._check_req(ts, req, req.device_id)
        if missing is not None:
          self._add(ts.mqtt, missing, now, f"{ts.dev_type}: kuldes indul ({req.device_id} "
                    f"keri, {len(missing)} darab)")
      elif len(parts) == 3 and parts[2] == "status":
        # every status, also a repeated one (e.g. two st=run after boot), for the pad tests
        log.debug("mqtt rx %s %s", topic_name, payload[:300].decode("ascii", "replace"))
        self._on_status(ts, protocol.parse_status(topic_name, payload), now)
      else:
        log.debug("nem kezelt topic: %s", topic_name)
    except ProtocolError as e:
      log.warning("%s: hibas uzenet (%s): %s", topic_name, e, payload[:120])

  def _check_req(self, ts: TypeState, req: protocol.Request, who: str) -> list | None:
    """The missing chunk indexes of a valid req for the current image, else None (logged)."""
    img = ts.image
    if img is None:
      log.info("%s: req %s-tol, de nincs bejelentett kep", ts.dev_type, who)
      return None
    if req.md5 != img.md5:
      log.info("%s: req %s-tol mas kepre (md5=%s), eldobva", ts.dev_type, who, req.md5)
      return None
    if req.chunk != ts.chunk:
      log.warning("%s: req %s-tol chunk=%d, a szervere %d, eldobva", ts.dev_type,
                  who, req.chunk, ts.chunk)
      return None
    count = protocol.n_chunks(len(img.data), ts.chunk)
    # the window must start inside the image, and its last byte must hold a chunk of it
    # (bits after the last chunk are ignored)
    if req.first >= count or req.first + 8 * (len(req.missing) - 1) >= count:
      log.warning("%s: req %s-tol: az ablak (from=%d, %d bajt) a kepen kivul (%d darab), "
                  "eldobva", ts.dev_type, who, req.first, len(req.missing), count)
      return None
    missing = req.missing_indexes(count)
    log.debug("%s: req %s: from=%d, %d darab hianyzik", ts.dev_type, who, req.first,
              len(missing))
    return missing

  def _add(self, sender: Sender, missing: list, now: float, start_text: str) -> None:
    sender.pending.update(missing)
    sender.last_req = now
    if not sender.serving and sender.pending:
      sender.serving = True
      sender.next_send = now
      log.info("%s", start_text)

  # --- incoming over UDP (fwupd D-008) -------------------------------------

  def on_datagram(self, datagram: bytes, addr: tuple, now: float) -> None:
    ip, port = addr[0], addr[1]
    if not self.udp_allowed(ip, port):
      if (ip, port) not in self.denied:
        self.denied.add((ip, port))
        log.warning("udp %s:%d: nem engedelyezett forras ([udp] allow, require_src_port), "
                    "eldobva", ip, port)
      return
    log.debug("udp rx %s:%d %s", ip, port, datagram.hex())
    try:
      fr = protocol.parse_frame(datagram)
    except ProtocolError as e:
      log.warning("udp %s:%d: hibas keret (%s): %s", ip, port, e, datagram[:120])
      return
    ts = self.types.get(fr.dev_type)
    if ts is None or ts.transport != "udp":
      log.debug("udp %s:%d: nem UDP-s tipus: %s", ip, port, fr.dev_type)
      return
    name = f"{ts.dev_type}/{fr.device_id}"
    peer = ts.peers.get(fr.device_id)
    if peer is None:
      peer = ts.peers[fr.device_id] = UdpPeer(addr)
      log.info("%s: udp %s:%d", name, ip, port)
    elif peer.addr != addr:
      log.info("%s: uj cim: udp %s:%d (volt: %s:%d)", name, ip, port, *peer.addr[:2])
      peer.addr = addr
    self._check_source(peer, fr.device_id, ip, name)
    try:
      if fr.kind == "poll":
        self._udp_poll(ts, peer, fr.device_id, now)
      elif fr.kind == "req":
        self._udp_req(ts, peer, fr.device_id, protocol.parse_req(fr.content), now)
      else:
        self._on_status(ts, protocol.parse_status_payload(fr.device_id, fr.content), now)
    except ProtocolError as e:
      log.warning("%s: hibas %s (%s): %s", name, fr.kind, e, fr.content[:120])

  def _check_source(self, peer: UdpPeer, device_id: str, ip: str, name: str) -> None:
    """An id that is an ip address (ethlan: the fixed ip) should be the source address."""
    try:
      id_ip = ipaddress.ip_address(device_id)
    except ValueError:
      return
    if id_ip != ipaddress.ip_address(ip) and peer.ip_warned != ip:
      peer.ip_warned = ip
      log.warning("%s: a forrascim (%s) nem az azonosito (NAT vagy hibas beallitas?)",
                  name, ip)

  def _udp_poll(self, ts: TypeState, peer: UdpPeer, device_id: str, now: float) -> None:
    name = f"{ts.dev_type}/{device_id}"
    log.debug("%s: poll", name)
    dev = self.devices.get((ts.dev_type, device_id))
    if dev is not None and dev.reboot_at is not None and not dev.alive_after_reboot:
      dev.alive_after_reboot = True
      log.info("%s: el (poll) az ujraindulas utan; az uj kep (md5=%s) meg nincs megerositve, "
               "st=run-ra var", name, dev.reboot_md5)
    self._udp_info(ts, peer, device_id, now)

  def _udp_info(self, ts: TypeState, peer: UdpPeer, device_id: str, now: float) -> None:
    img = ts.image
    if img is None:
      return  # no image: no answer (fwupd D-008)
    if peer.last_info is not None and now - peer.last_info < UDP_DUP_WINDOW:
      return
    payload = protocol.info_payload(img.version, img.md5, len(img.data), ts.chunk, img.sig)
    if self._udp_out(ts, device_id, peer.addr, "info", payload):
      peer.last_info = now
      log.debug("%s/%s: info v=%s md5=%s", ts.dev_type, device_id, img.version, img.md5)

  def _udp_req(self, ts: TypeState, peer: UdpPeer, device_id: str, req: protocol.Request,
               now: float) -> None:
    name = f"{ts.dev_type}/{device_id}"
    if req.device_id != device_id:
      log.warning("%s: a req id=%s mezoje nem a keret azonositoja, eldobva", name,
                  req.device_id)
      return
    if ts.image is not None and req.md5 != ts.image.md5:
      # no poll while downloading: the device learns of the new image from this info
      log.info("%s: req mas kepre (md5=%s): info az aktualissal", name, req.md5)
      self._udp_info(ts, peer, device_id, now)
      return
    missing = self._check_req(ts, req, name)
    if missing is None:
      return
    size = self._data_frame_max(ts, device_id)
    if size > protocol.UDP_MAX:
      log.warning("%s: a data datagram %d B lenne (legfeljebb %d), a req eldobva", name,
                  size, protocol.UDP_MAX)
      return
    self._add(peer.sender, missing, now, f"{name}: kuldes indul (udp {peer.addr[0]}:"
              f"{peer.addr[1]}, {len(missing)} darab)")

  def _data_frame_max(self, ts: TypeState, device_id: str) -> int:
    """The length of the longest data datagram: a full chunk with the largest index."""
    last = protocol.n_chunks(len(ts.image.data), ts.chunk) - 1
    payload = protocol.data_payload(ts.image.md5, last, ts.chunk, bytes(ts.chunk))
    return len(protocol.frame("data", ts.dev_type, device_id, payload))

  def _udp_out(self, ts: TypeState, device_id: str, addr: tuple, kind: str,
               payload: bytes) -> bool:
    datagram = protocol.frame(kind, ts.dev_type, device_id, payload)
    if len(datagram) > protocol.UDP_MAX:
      # data is checked at the req already; dropped, not retried
      log.error("%s/%s: %s datagram %d B, nem kuldom", ts.dev_type, device_id, kind,
                len(datagram))
      return True
    return self.send_udp(datagram, addr)

  # --- serial lines (fwupd D-006; serial.Host) ----------------------------

  def on_serial(self, name: str, data: bytes, now: float) -> None:
    """Bytes read from the port of [serial.<name>]."""
    link = self.links.get(name)
    if link is not None:
      link.feed(data, now)

  def serial_info(self, link: SerialLink) -> bytes | None:
    ts = self.types[link.dev_type]
    img = ts.image
    if img is None:
      return None
    log.debug("%s: info v=%s md5=%s", link.label, img.version, img.md5)
    return protocol.info_payload(img.version, img.md5, len(img.data), ts.chunk, img.sig)

  def serial_data(self, link: SerialLink, index: int) -> bytes | None:
    ts = self.types[link.dev_type]
    img = ts.image
    if img is None or index >= protocol.n_chunks(len(img.data), ts.chunk):
      return None
    offset = index * ts.chunk
    return protocol.data_payload(img.md5, index, ts.chunk, img.data[offset:offset + ts.chunk])

  def serial_req(self, link: SerialLink, content: bytes, now: float) -> list:
    ts = self.types[link.dev_type]
    try:
      req = protocol.parse_req(content)
    except ProtocolError as e:
      log.warning("%s: hibas req (%s): %s", link.label, e, content[:120])
      return []
    if req.device_id != link.device_id:
      log.warning("%s: a req id=%s mezoje nem a port eszkozazonositoja, eldobva", link.label,
                  req.device_id)
      return []
    if ts.image is not None and req.md5 != ts.image.md5:
      log.info("%s: req mas kepre (md5=%s): info az aktualissal", link.label, req.md5)
      link.announce()
      return []
    missing = self._check_req(ts, req, link.label)
    if missing is None:
      return []
    if not link.pending and missing:
      log.info("%s: kuldes indul (soros %s, %d darab)", link.label, link.name, len(missing))
    return missing

  def serial_status(self, link: SerialLink, content: bytes, now: float) -> None:
    ts = self.types[link.dev_type]
    try:
      st = protocol.parse_status_payload(link.device_id, content)
    except ProtocolError as e:
      log.warning("%s: hibas status (%s): %s", link.label, e, content[:120])
      return
    self._on_status(ts, st, now)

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
        dev.reboot_md5, dev.reboot_at, dev.alive_after_reboot = "", None, False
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
      if changed:  # a repeated status (UDP: PRP duplicate) does not restart the wait
        dev.reboot_md5, dev.reboot_at, dev.dl_md5 = md5, now, ""
        dev.alive_after_reboot = False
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
        if ts.image is not None and ts.transport == "serial":
          for link in ts.links.values():
            link.announce()
        if ts.image is not None and ts.transport == "mqtt":
          img = ts.image
          if not self.publish(protocol.topic(self.cfg.topic_prefix, ts.dev_type, "info"),
                              protocol.info_payload(img.version, img.md5, len(img.data),
                                                    ts.chunk, img.sig), 0):
            # not connected (e.g. at start): do not wait a whole period
            ts.next_info = now + INFO_RETRY
      if ts.transport == "mqtt":
        topic = protocol.topic(self.cfg.topic_prefix, ts.dev_type, "data")
        self._send(ts, ts.mqtt, now, lambda p: self.publish(topic, p, 0))
        self._idle(ts.mqtt, now, ts.dev_type)
      elif ts.transport == "serial":
        for link in ts.links.values():
          link.tick(now)
      else:
        for device_id, peer in ts.peers.items():
          self._send(ts, peer.sender, now, lambda p: self._udp_out(ts, device_id, peer.addr,
                                                                   "data", p))
          self._idle(peer.sender, now, f"{ts.dev_type}/{device_id}")
    self._supervise(now)

  def _idle(self, sender: Sender, now: float, name: str) -> None:
    # idle counts from the later of the last req and the last chunk sent: sending a
    # big window can take longer than idle_timeout, and the device asks again only
    # after the window is complete
    if sender.serving and not sender.pending and sender.last_req is not None:
      idle_since = max(sender.last_req, sender.emptied or 0.0)
      if now - idle_since >= self.cfg.idle_timeout:
        sender.serving = False
        log.info("%s: kuldes vege (%.0f s ota nincs req)", name, now - idle_since)

  def _send(self, ts: TypeState, sender: Sender, now: float,
            out: Callable[[bytes], bool]) -> None:
    if not sender.pending or ts.image is None or now < sender.next_send:
      return
    later = [i for i in sender.pending if i >= sender.cursor]
    idx = min(later) if later else min(sender.pending)
    chunk = ts.chunk
    offset = idx * chunk
    payload = protocol.data_payload(ts.image.md5, idx, chunk,
                                    ts.image.data[offset:offset + chunk])
    if out(payload):
      sender.pending.discard(idx)
      sender.cursor = idx + 1
      if not sender.pending:
        sender.emptied = now
    # no catching up after a pause: the pace protects the devices' buffers
    sender.next_send = max(sender.next_send + ts.chunk_interval, now)
    if sender.next_send <= now:
      sender.next_send = now + ts.chunk_interval

  def _supervise(self, now: float) -> None:
    for (dev_type, device_id), dev in self.devices.items():
      name = f"{dev_type}/{device_id}"
      if (dev.state in ("erase", "dl", "verify") and not dev.stuck_warned
          and now - dev.last_progress >= self.cfg.stuck_timeout):
        dev.stuck_warned = True
        log.warning("%s: beragadt: %.0f s ota nincs elorehaladas (%s, got=%d)", name,
                    now - dev.last_progress, dev.state, dev.got)
      if (dev.reboot_at is not None and dev.alive_after_reboot
          and now - dev.reboot_at >= self.cfg.reboot_timeout):
        # reboot_md5 stays: a late st=run still gives FRISSITVE
        log.warning("%s: %.0f s-mal az ujraindulas utan el (poll), de st=run nem jott: az uj "
                    "kep (md5=%s) nincs megerositve", name, now - dev.reboot_at, dev.reboot_md5)
        dev.reboot_at = None
      elif dev.reboot_at is not None and now - dev.reboot_at >= self.cfg.reboot_timeout:
        log.error("%s: %.0f s-mal az ujraindulas utan sem jelentkezett (md5=%s); "
                  "lehet, hogy csak SWD-vel javithato", name, now - dev.reboot_at,
                  dev.reboot_md5)
        dev.reboot_at = None

  def next_deadline(self, now: float) -> float:
    """The earliest time tick() has something to do."""
    times = [ts.next_info for ts in self.types.values()]
    times += [link.next_deadline(now) for link in self.links.values()]
    for ts in self.types.values():
      senders = [ts.mqtt] + [peer.sender for peer in ts.peers.values()]
      times += [s.next_send for s in senders if s.pending]
    return min(times)
