"""End-to-end trial of the server on the real broker, without a device.

Starts the server (python -m fwserver) with a separate topic prefix and a
synthetic image in a temporary store, then plays one device the way
../szzs_sw_rtum_io/docs/fw_mqtt.md describes it: info -> req -> data
(CRC and MD5 checked, some chunks dropped on purpose so that they have to
be requested again) -> verify -> status reboot/run.  Passes if the image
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
from fwserver.crc import crc32_mpeg2  # noqa: E402
from fwserver.image import check_image, make_test_image  # noqa: E402
from fwserver.sidecar import render  # noqa: E402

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


def make_store(base: Path, size: int) -> tuple:
  data, md5 = make_test_image(length=size, seed=int(time.time()) & 0xFF)
  vdir = base / DEV_TYPE / VERSION
  vdir.mkdir(parents=True)
  (vdir / "e2e_app.bin").write_bytes(data)
  (vdir / "e2e_app.toml").write_text(
    render(DEV_TYPE, VERSION, "e2e_app.bin", len(data), md5, "e2e", "0" * 40,
           datetime.now(timezone.utc).replace(microsecond=0)), encoding="utf-8")
  (base / DEV_TYPE / "current").write_text(VERSION + "\n")
  return data, md5


class ServerProcess:
  def __init__(self, args, store: Path, tag: str):
    self.lines = []
    self.proc = subprocess.Popen(
      [sys.executable, "-B", "-m", "fwserver", "--data", str(args.data), "--store",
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
    self.client_id = f"{DEV_TYPE}-e2e{tag}"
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
    self.have = set()
    self.dropped = set()
    self.stats = {"data": 0, "crc_bad": 0, "foreign": 0, "dropped": 0, "dup": 0, "req": 0}

  def t(self, name: str) -> str:
    return protocol.topic(self.prefix, DEV_TYPE, name)

  def status(self, text: str):
    text = "st=" + text
    self.c.publish(protocol.status_topic(self.prefix, DEV_TYPE, self.client_id),
                   text.encode(), qos=0)
    print(f"  eszkoz | status {text}")

  def req(self):
    bits = bytearray((self.count + 7) // 8)
    for i in range(self.count):
      if i not in self.have:
        bits[i >> 3] |= 1 << (i & 7)
    self.c.publish(self.t("req"), f"id={self.client_id} md5={self.md5} chunk={self.chunk} "
                   f"miss={bits.hex()}".encode(), qos=1)
    self.stats["req"] += 1
    print(f"  eszkoz | req: {self.count - len(self.have)} darab hianyzik")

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
    md5, offset, length, crc = protocol.DATA_HEADER.unpack_from(payload)
    body = payload[protocol.DATA_HEADER.size:]
    if length != len(body) or crc != crc32_mpeg2(body, crc32_mpeg2(payload[:22])):
      self.stats["crc_bad"] += 1
      return
    if md5.hex() != self.md5 or offset % self.chunk or offset + length > self.length:
      self.stats["foreign"] += 1
      return
    idx = offset // self.chunk
    if self.args.drop and idx % self.args.drop == 0 and idx not in self.dropped:
      self.dropped.add(idx)  # simulated loss, first time only
      self.stats["dropped"] += 1
      return
    if idx in self.have:
      self.stats["dup"] += 1
      return
    self.image[offset:offset + length] = body
    self.have.add(idx)

  def run(self, server: ServerProcess) -> bool:
    deadline = time.monotonic() + self.args.timeout
    next_req = next_dl = 0.0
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
          if now >= next_req and next_req:
            self.req()
          if now >= next_dl:
            got = sum(min(self.chunk, self.length - i * self.chunk) for i in self.have)
            self.status(f"dl md5={self.md5} got={got} len={self.length} "
                        f"miss={self.count - len(self.have)}")
            next_dl = now + 5.0
          if now >= next_req:
            next_req = now + 3.0  # the device uses 10 s; shorter for the trial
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
    data, md5 = make_store(Path(tmp), args.size)
    print(f"fw_e2e: mesterseges kep: {len(data)} B, md5={md5}, elotag: {args.prefix}")
    server = ServerProcess(args, Path(tmp), tag)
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
