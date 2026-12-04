"""End-to-end trial of the server on the real broker, without a device.

Starts the server (python -m fwserver) with a separate topic prefix and a
synthetic image in a temporary store, then plays one device the way
/media/wrkvol/Projects/fwupd/docs/protokoll.md (p=2) describes it: info -> req
(window) -> data (CRC and MD5 checked, some chunks dropped on purpose so that they
have to be requested again) -> verify -> status reboot/run.  Passes if the image
is complete and the server log reports the update.

The image is synthetic on purpose: a real image carries the broker
password, and anyone subscribed to the data topic receives it.

    ~/.venvs/szzs_sw_fw_server/bin/python -B tools/fw_e2e.py [--data DIR]
"""

import argparse
import os
import queue
import signal
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import paho.mqtt.client as mqtt  # noqa: E402

from fwserver import protocol  # noqa: E402
from fwserver.config import ConfigError, load  # noqa: E402
from fwserver.image import check_image, make_test_image  # noqa: E402
from fwserver.sidecar import render  # noqa: E402
from fwserver.sign import PUBLIC_KEY_FILE, key_id, public_hex, sign  # noqa: E402

DEV_TYPE = "rtumio"
VERSION = "0.0.1"


def parse_args(argv):
  p = argparse.ArgumentParser(description="A szerver probaja a valodi brokeren, eszkoz "
                                          "nelkul, mesterseges keppel.")
  p.add_argument("--data", type=Path, default=ROOT / "data",
                 help="adatgyoker a config.toml-lal (alapertek: ./data)")
  p.add_argument("--prefix", default="fwtest", help="topic-elotag (alapertek: fwtest)")
  p.add_argument("--size", type=int, default=20000, help="a kep merete, bajt")
  p.add_argument("--drop", type=int, default=5,
                 help="az elso korben minden N. darabot eldobja (0: semmit)")
  p.add_argument("--timeout", type=float, default=120.0, help="s")
  return p.parse_args(argv)


def make_root(base: Path, config: Path, size: int) -> tuple:
  """A temporary data root: the config.toml linked (not copied: it holds the password),
  a throwaway Ed25519 key pair, and a store with a synthetic image signed by it."""
  from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
  root = base / "data"
  (root / "keys").mkdir(parents=True)
  (root / "config.toml").symlink_to(config.resolve())
  key = Ed25519PrivateKey.generate()
  (root / "keys" / PUBLIC_KEY_FILE).write_text(public_hex(key.public_key()) + "\n")
  data, md5 = make_test_image(length=size, seed=int(time.time()) & 0xFF)
  store = base / "store"
  vdir = store / DEV_TYPE / VERSION
  vdir.mkdir(parents=True)
  (vdir / "e2e_app.bin").write_bytes(data)
  (vdir / "e2e_app.toml").write_text(
    render(DEV_TYPE, VERSION, "e2e_app.bin", len(data), md5, "e2e", "0" * 40,
           datetime.now(timezone.utc).replace(microsecond=0),
           key_id=key_id(key.public_key()), sig=sign(key, data)), encoding="utf-8")
  (store / DEV_TYPE / "current").write_text(VERSION + "\n")
  return root, store, data, md5


class ServerProcess:
  def __init__(self, args, root: Path, store: Path, tag: str):
    self.lines = []
    self.proc = subprocess.Popen(
      [sys.executable, "-B", "-m", "fwserver", "--data", str(root), "--store",
       str(store), "--prefix", args.prefix, "--client-id", f"fw_server_e2e-{tag}"],
      cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    threading.Thread(target=self._read, daemon=True).start()

  def _read(self):
    for line in self.proc.stdout:
      self.lines.append(line.rstrip("\n"))
      print(f"  szerver| {line.rstrip()}")

  def has(self, text: str) -> bool:
    return any(text in line for line in self.lines)

  def stop(self):
    if self.proc.poll() is None:
      self.proc.send_signal(signal.SIGINT)
      try:
        self.proc.wait(timeout=10)
      except subprocess.TimeoutExpired:
        self.proc.kill()


class Device:
  """The device side of fw_mqtt.md, reduced to what the trial needs."""

  def __init__(self, args, cfg, tag: str):
    self.args = args
    self.prefix = args.prefix
    self.device_id = f"{DEV_TYPE}-e2e{tag}"
    self.inbox = queue.Queue()
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"fw_e2e_dev-{tag}",
                    protocol=mqtt.MQTTv311)
    if cfg.username:
      c.username_pw_set(cfg.username, cfg.password)
    if cfg.tls:
      c.tls_set(ca_certs=cfg.ca_file or None)
    c.on_connect = lambda cl, *_: cl.subscribe(self.t("info"), 0)
    c.on_message = lambda cl, ud, msg: self.inbox.put((msg.topic, msg.payload))
    self.c = c
    c.connect_async(cfg.host, cfg.port, keepalive=cfg.keepalive)
    c.loop_start()
    self.state = "idle"
    self.md5 = ""
    self.length = self.chunk = self.count = 0
    self.image = None
    self.progress = self.last_req = 0.0
    self.have = set()
    self.window = set()
    self.dropped = set()
    self.stats = {"data": 0, "crc_bad": 0, "foreign": 0, "dropped": 0, "dup": 0, "req": 0}

  def t(self, name: str) -> str:
    return protocol.topic(self.prefix, DEV_TYPE, name)

  def status(self, text: str):
    text = f"p={protocol.VERSION} st=" + text
    self.c.publish(protocol.status_topic(self.prefix, DEV_TYPE, self.device_id),
                   text.encode(), qos=0)
    print(f"  eszkoz | status {text}")

  def req(self):
    """One window from the first missing chunk, at most WIN_BYTES_MAX bytes of bitmap."""
    first = min(i for i in range(self.count) if i not in self.have)
    span = min(protocol.WIN_BYTES_MAX * 8, self.count - first)
    bits = bytearray((span + 7) // 8)
    self.window = set()
    for b in range(span):
      if first + b not in self.have:
        bits[b >> 3] |= 1 << (b & 7)
        self.window.add(first + b)
    self.c.publish(self.t("req"), f"p={protocol.VERSION} id={self.device_id} md5={self.md5} "
                   f"chunk={self.chunk} from={first} miss={bits.hex()}".encode(), qos=1)
    self.stats["req"] += 1
    self.last_req = time.monotonic()
    print(f"  eszkoz | req: from={first}, {len(self.window)} darab az ablakban, "
          f"{self.count - len(self.have)} hianyzik")

  def on_info(self, payload: bytes):
    f = protocol.parse_kv(payload)
    if self.state != "idle" or f.get("md5") == self.md5:
      return
    self.md5, self.length, self.chunk = f["md5"], int(f["len"]), int(f["chunk"])
    self.count = protocol.n_chunks(self.length, self.chunk)
    self.image = bytearray(self.length)
    print(f"  eszkoz | info: v={f.get('v')} md5={self.md5} len={self.length} "
          f"chunk={self.chunk}")
    self.status(f"erase md5={self.md5}")
    self.c.subscribe(self.t("data"), 0)
    time.sleep(0.5)  # the subscription has to be in place before the req
    self.state = "dl"
    self.req()

  def on_data(self, payload: bytes):
    self.stats["data"] += 1
    if not payload.startswith(f"p={protocol.VERSION} img={self.md5[:8]} ".encode()):
      self.stats["foreign"] += 1
      return
    try:
      idx, body = protocol.check_data(payload, self.md5, self.chunk, self.length)
    except protocol.ProtocolError:
      self.stats["crc_bad"] += 1
      return
    offset = idx * self.chunk
    if self.args.drop and idx % self.args.drop == 0 and idx not in self.dropped:
      self.dropped.add(idx)  # simulated loss, first time only
      self.stats["dropped"] += 1
      return
    if idx in self.have:
      self.stats["dup"] += 1
      return
    self.image[offset:offset + len(body)] = body
    self.have.add(idx)
    self.progress = time.monotonic()

  def run(self, server: ServerProcess) -> bool:
    deadline = time.monotonic() + self.args.timeout
    next_dl = 0.0
    while time.monotonic() < deadline:
      try:
        topic, payload = self.inbox.get(timeout=0.2)
        if topic == self.t("info"):
          self.on_info(payload)
        elif topic == self.t("data") and self.state == "dl":
          self.on_data(payload)
      except queue.Empty:
        pass
      now = time.monotonic()
      if self.state == "dl":
        if len(self.have) == self.count:
          self.c.unsubscribe(self.t("data"))
          self.state = "verify"
          self.status(f"verify md5={self.md5}")
          info = check_image(bytes(self.image), 256 * 1024)
          if info.md5 != self.md5:
            self.status(f"bad md5={self.md5} why=md5")
            return False
          self.status(f"reboot md5={self.md5}")
          time.sleep(1.0)
          self.status(f"run v={VERSION} md5={self.md5}")
          self.state = "done"
          deadline = min(deadline, now + 5.0)
        else:
          # a new window when this one is complete, or no progress for a while
          # the device uses 10 s without progress; shorter for the trial
          if self.window <= self.have or now - max(self.progress, self.last_req) >= 3.0:
            self.req()
          if now >= next_dl:
            got = sum(min(self.chunk, self.length - i * self.chunk) for i in self.have)
            self.status(f"dl md5={self.md5} got={got} len={self.length} "
                        f"miss={self.count - len(self.have)}")
            next_dl = now + 5.0
      if self.state == "done" and server.has("FRISSITVE"):
        return True
    return False

  def close(self):
    self.c.disconnect()
    self.c.loop_stop()


def main(argv=None) -> int:
  args = parse_args(argv)
  try:
    cfg = load(args.data / "config.toml")
  except ConfigError as e:
    print(f"fw_e2e: hiba: {e}", file=sys.stderr)
    return 1
  tag = str(os.getpid())
  with tempfile.TemporaryDirectory(prefix="fw_e2e.") as tmp:
    root, store, data, md5 = make_root(Path(tmp), args.data / "config.toml", args.size)
    print(f"fw_e2e: mesterseges kep: {len(data)} B, md5={md5}, elotag: {args.prefix}")
    server = ServerProcess(args, root, store, tag)
    dev = Device(args, cfg.broker, tag)
    t0 = time.monotonic()
    try:
      ok = dev.run(server)
    finally:
      dev.close()
      server.stop()
    ok = ok and bytes(dev.image or b"") == data
  print(f"fw_e2e: {'SIKERES' if ok else 'SIKERTELEN'} ({time.monotonic() - t0:.1f} s); "
        + ", ".join(f"{k}={v}" for k, v in dev.stats.items()))
  return 0 if ok else 1


if __name__ == "__main__":
  sys.exit(main())
