"""fw_server: firmware distribution over MQTT, UDP ([udp]) and serial lines ([serial.<n>]).

Run from the project root with the venv's Python (README.md):

    ~/.venvs/fwupd_server/bin/python -B -m fwserver [--data DIR]
"""

import argparse
import dataclasses
import logging
import logging.handlers
import os
import queue
import signal
import socket
import sys
import threading
import time
from pathlib import Path

from . import __version__
from .config import ConfigError, load, valid_topic_prefix
from .core import ServerCore
from .serial import SerialError, open_port, write_all
from .sign import PUBLIC_KEY_FILE, SignError, load_public, verify

DEFAULT_DATA = Path(__file__).resolve().parent.parent / "data"
log = logging.getLogger("fwserver")


def parse_args(argv):
  p = argparse.ArgumentParser(prog="fwserver",
                              description="Firmware-szerver MQTT-n, UDP-n es soros vonalon (README.md).")
  p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
  p.add_argument("--data", type=Path, default=DEFAULT_DATA,
                 help=f"az adatgyoker (alapertek: {DEFAULT_DATA})")
  p.add_argument("--debug", action="store_true", help="reszletes naplo")
  # overrides for trials next to a running server (tools/fw_e2e.py)
  p.add_argument("--store", type=Path, help="firmware-tar (alapertek: <adatgyoker>/firmware)")
  p.add_argument("--prefix", help="topic-elotag (felulirja a config.toml-et)")
  p.add_argument("--client-id", help="MQTT kliensazonosito (felulirja a config.toml-et)")
  p.add_argument("--flip-byte", type=lambda v: int(v, 0), metavar="OFFSET",
                 help="csak proba: a kuldott kep e bajtjat atbillenti, a bejelentett md5 "
                 "az eredeti marad (az eszkoznek el kell vetnie)")
  return p.parse_args(argv)


def setup_logging(data: Path, debug: bool) -> None:
  fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(message)s")
  root = logging.getLogger()
  root.setLevel(logging.DEBUG if debug else logging.INFO)
  console = logging.StreamHandler()
  console.setFormatter(fmt)
  root.addHandler(console)
  (data / "log").mkdir(exist_ok=True)
  logfile = logging.handlers.RotatingFileHandler(
    data / "log" / "fw_server.log", maxBytes=1_000_000, backupCount=5, encoding="utf-8")
  logfile.setFormatter(fmt)
  root.addHandler(logfile)
  logging.getLogger("paho").setLevel(logging.WARNING)


def make_client(cfg, inbox: queue.Queue, subscriptions: list, stopping: list):
  import paho.mqtt.client as mqtt  # external dependency, README.md

  client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=cfg.client_id,
                       protocol=mqtt.MQTTv311)
  if cfg.username:
    client.username_pw_set(cfg.username, cfg.password)
  if cfg.tls:
    client.tls_set(ca_certs=cfg.ca_file or None)
  client.reconnect_delay_set(1, 60)

  def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code.is_failure:
      log.error("a broker elutasitotta a kapcsolodast: %s", reason_code)
      return
    log.info("kapcsolodva: %s:%d", cfg.host, cfg.port)
    client.subscribe(subscriptions)

  def on_disconnect(client, userdata, flags, reason_code, properties):
    if stopping:
      log.info("kapcsolat lezarva")
    else:
      log.warning("a kapcsolat megszakadt (%s); ujrakapcsolodas", reason_code)

  def on_subscribe(client, userdata, mid, reason_codes, properties):
    bad = [f"{t} ({rc})" for (t, _), rc in zip(subscriptions, reason_codes) if rc.is_failure]
    if bad:
      log.error("a broker elutasitotta a feliratkozast: %s", ", ".join(bad))
    else:
      log.info("feliratkozva: %d topic", len(reason_codes))

  def on_connect_fail(client, userdata):
    log.warning("nem sikerult kapcsolodni: %s:%d; ujraprobalas", cfg.host, cfg.port)

  def on_message(client, userdata, msg):
    inbox.put(("mqtt", msg.topic, msg.payload))

  client.on_connect = on_connect
  client.on_disconnect = on_disconnect
  client.on_connect_fail = on_connect_fail
  client.on_subscribe = on_subscribe
  client.on_message = on_message
  return client


def open_udp(udp, inbox: queue.Queue, stopping: list):
  """Bind the UDP socket; a reader thread puts ("udp", datagram, addr) into the inbox."""
  family = socket.AF_INET6 if ":" in udp.host else socket.AF_INET
  sock = socket.socket(family, socket.SOCK_DGRAM)
  sock.bind((udp.host, udp.port))
  sock.settimeout(0.5)

  def reader():
    while not stopping:
      try:
        datagram, addr = sock.recvfrom(2048)
      except socket.timeout:
        continue
      except OSError as e:
        if not stopping:
          log.error("udp: olvasasi hiba: %s", e)
          time.sleep(1.0)
        continue
      inbox.put(("udp", datagram, addr))

  threading.Thread(target=reader, name="udp", daemon=True).start()
  return sock


# Ctrl-C: the device CLI drops a half typed line, so the first FWU line is not
# spoiled by what was on the line before (fwupd, posta 20261209-120627-23b5)
CLI_CANCEL = b"\x03"


def open_serial(sc, inbox: queue.Queue, stopping: list) -> int:
  """Open [serial.<name>]; a reader thread puts ("serial", name, bytes) into the inbox."""
  fd = open_port(sc.port, sc.baud)
  write_all(fd, CLI_CANCEL)

  def reader():
    while not stopping:
      try:
        data = os.read(fd, 4096)  # VTIME: returns empty after 0.1 s of silence
      except OSError as e:
        if not stopping:
          log.error("soros %s: olvasasi hiba: %s", sc.name, e)
          time.sleep(1.0)
        continue
      if data:
        inbox.put(("serial", sc.name, data))

  threading.Thread(target=reader, name=f"serial-{sc.name}", daemon=True).start()
  return fd


def run(args) -> int:
  data = args.data.resolve()
  if not data.is_dir():
    print(f"fwserver: hiba: nincs adatgyoker: {data}", file=sys.stderr)
    return 1
  try:
    cfg = load(data / "config.toml")
  except ConfigError as e:
    print(f"fwserver: hiba: {e}", file=sys.stderr)
    return 1
  if args.prefix:
    if not valid_topic_prefix(args.prefix):
      print(f"fwserver: hiba: hibas topic-elotag: {args.prefix}", file=sys.stderr)
      return 1
    cfg = dataclasses.replace(cfg, server=dataclasses.replace(cfg.server,
                                                             topic_prefix=args.prefix))
  if args.client_id and cfg.broker is not None:
    cfg = dataclasses.replace(cfg, broker=dataclasses.replace(cfg.broker,
                                                             client_id=args.client_id))
  store = (args.store or data / "firmware").resolve()
  # with a public key every image must be signed (DECISIONS.md D-005)
  key_path = data / "keys" / PUBLIC_KEY_FILE
  verify_sig = None
  if key_path.exists():
    try:
      key = load_public(key_path)
    except SignError as e:
      print(f"fwserver: hiba: {e}", file=sys.stderr)
      return 1
    verify_sig = lambda d, s: verify(key, d, s)  # noqa: E731
  setup_logging(data, args.debug)
  log.info("alairas-ellenorzes: %s", key_path if verify_sig else "nincs (nincs nyilvanos kulcs)")

  inbox = queue.Queue()
  holder = {}

  stop = []
  udp_sock = None
  if cfg.udp is not None:
    try:
      udp_sock = open_udp(cfg.udp, inbox, stop)
    except OSError as e:
      log.error("udp: nem nyithato meg: %s:%d: %s", cfg.udp.host, cfg.udp.port, e)
      return 1
    log.info("udp: %s:%d, engedelyezett forras: %s%s", cfg.udp.host, cfg.udp.port,
             ", ".join(str(n) for n in cfg.udp.allow) or "barmi",
             ", csak a szerver portjarol" if cfg.udp.require_src_port else "")

  def send_udp(datagram: bytes, addr: tuple) -> bool:
    try:
      udp_sock.sendto(datagram, addr)
    except OSError as e:
      log.warning("udp: kuldesi hiba %s:%d: %s", addr[0], addr[1], e)
      return False
    return True

  serial_fds = {}
  for sc in cfg.serial:
    if sc.dev_type not in cfg.device_types():
      continue
    try:
      serial_fds[sc.name] = open_serial(sc, inbox, stop)
    except SerialError as e:
      log.error("soros %s: %s", sc.name, e)
      stop.append(1)
      for fd in serial_fds.values():
        os.close(fd)
      return 1
    log.info("soros %s: %s %d baud, %s/%s", sc.name, sc.port, sc.baud, sc.dev_type,
             sc.device_id)

  def write_serial(name: str, line: bytes) -> bool:
    return write_all(serial_fds[name], line)

  def publish(topic: str, payload: bytes, qos: int) -> bool:
    client = holder.get("client")
    if client is None or not client.is_connected():
      return False
    return client.publish(topic, payload, qos=qos, retain=False).rc == 0

  udp_types = [t for t, tc in cfg.types.items() if tc.transport == "udp"]
  core = ServerCore(cfg.server, store, publish, dev_types=cfg.device_types(), types=cfg.types,
                    flip_byte=args.flip_byte,
                    verify_sig=verify_sig, send_udp=send_udp if udp_sock else None,
                    udp_allowed=cfg.udp.allowed if cfg.udp else None,
                    serial=cfg.serial, write_serial=write_serial)
  if udp_types:
    log.info("UDP-s tipusok (MQTT-n nincs bejelentes): %s", ", ".join(udp_types))
  client = None
  if cfg.broker is not None:
    client = make_client(cfg.broker, inbox, core.subscriptions(), stop)
    holder["client"] = client

  signal.signal(signal.SIGINT, lambda *_: stop.append(1))
  signal.signal(signal.SIGTERM, lambda *_: stop.append(1))

  broker = (f"{cfg.broker.host}:{cfg.broker.port}" if cfg.broker is not None
            else "nincs (csak UDP / soros)")
  log.info("fw_server %s indul; adatgyoker: %s, tar: %s, broker: %s, elotag: %s",
           __version__, data, store, broker, cfg.server.topic_prefix)
  if client is not None:
    client.connect_async(cfg.broker.host, cfg.broker.port, keepalive=cfg.broker.keepalive)
    client.loop_start()
  try:
    while not stop:
      now = time.monotonic()
      core.tick(now)
      now = time.monotonic()
      timeout = min(max(core.next_deadline(now) - now, 0.0), 1.0)
      try:
        source, a, b = inbox.get(timeout=timeout)
      except queue.Empty:
        continue
      if source == "mqtt":
        core.on_message(a, b, time.monotonic())
      elif source == "udp":
        core.on_datagram(a, b, time.monotonic())
      else:
        core.on_serial(a, b, time.monotonic())
  finally:
    stop.append(1)
    log.info("fw_server leall")
    if client is not None:
      client.disconnect()
      client.loop_stop()
    if udp_sock is not None:
      udp_sock.close()
    for fd in serial_fds.values():
      os.close(fd)
  return 0


def main(argv=None) -> int:
  return run(parse_args(argv))


if __name__ == "__main__":
  sys.exit(main())
