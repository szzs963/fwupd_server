"""Server configuration: <data>/config.toml (DECISIONS.md D-003).

The file holds the broker password: never print or log its content.
Template: config.example.toml.
"""

import ipaddress
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from .protocol import CHUNK_SIZES, DEVICE_ID_RE
from .serial import BAUDS, Timing
from .sidecar import DEVICE_TYPES, TYPE_RE


class ConfigError(Exception):
  """The configuration file is missing or invalid."""


@dataclass(frozen=True)
class BrokerConfig:
  host: str
  port: int = 1883
  username: str = ""
  password: str = ""
  client_id: str = "fw_server"
  keepalive: int = 60
  tls: bool = False
  ca_file: str = ""

  def __repr__(self) -> str:
    # keep the password out of tracebacks and logs
    return (f"BrokerConfig(host={self.host!r}, port={self.port}, "
            f"username={self.username!r}, client_id={self.client_id!r})")


def valid_topic_prefix(prefix: str) -> bool:
  """One or more topic levels ('fw', 'mg/fw'): no empty level, no wildcard.

  The MasterGood root is mg/fw (szzs_sys_mqtt_protocol DECISIONS.md D-006).
  """
  return isinstance(prefix, str) and all(
    lvl and "+" not in lvl and "#" not in lvl for lvl in prefix.split("/"))


@dataclass(frozen=True)
class ServerConfig:
  topic_prefix: str = "fw"
  info_interval: float = 60.0    # s, announcement period
  chunk: int = 512               # data bytes per chunk
  chunk_interval: float = 0.15   # s between two chunks of one device type
  idle_timeout: float = 30.0     # s without req after the queue ran empty
  stuck_timeout: float = 120.0   # s of 'dl' without progress before a warning
  reboot_timeout: float = 120.0  # s to wait for 'run' after 'reboot'
  # the served device types; empty: the built-in ones and those with [type.<t>] max_size
  device_types: list = field(default_factory=list)


TRANSPORTS = ("mqtt", "udp", "serial")
UDP_CHUNK_MAX = 1024  # a data datagram must fit 1472 bytes (fwupd protokoll_udp.md, D-008)


@dataclass(frozen=True)
class TypeConfig:
  """Per device type transfer settings: [type.<type>], defaults from [server]."""
  chunk: int = 512
  chunk_interval: float = 0.15
  # mqtt: topics on the broker; udp: FWU datagrams ([udp]); serial: FWU lines ([serial.<n>])
  transport: str = "mqtt"
  # the largest image; 0: the built-in table (sidecar.DEVICE_TYPES); a type outside the
  # table (another project's device) must give it
  max_size: int = 0


@dataclass(frozen=True)
class UdpConfig:
  """[udp]: the UDP input (fwupd D-008); without the section there is no UDP."""
  host: str
  port: int
  allow: tuple = ()  # source networks (ipaddress.ip_network); empty: any source
  # only datagrams sent from the server's own port (the MasterGood LAN card sends P -> P,
  # fwupd D-008); off by default: behind NAT the source port changes
  require_src_port: bool = False

  def allowed(self, ip: str, port: int) -> bool:
    if self.require_src_port and port != self.port:
      return False
    if not self.allow:
      return True
    try:
      addr = ipaddress.ip_address(ip)
    except ValueError:
      return False
    return any(addr in net for net in self.allow)


@dataclass(frozen=True)
class SerialConfig:
  """[serial.<name>]: one device on one serial line (fwupd D-006; DECISIONS.md D-012)."""
  name: str
  port: str          # e.g. /dev/ttyUSB0, /dev/serial/by-id/...
  dev_type: str      # a [type.<t>] with transport = "serial"
  device_id: str     # sent in the 'id' line; the device has no id of its own
  baud: int = 115200
  timing: Timing = Timing()


@dataclass(frozen=True)
class Config:
  broker: BrokerConfig | None  # None: no MQTT (only udp and serial types)
  server: ServerConfig
  types: dict = field(default_factory=dict)  # type -> TypeConfig, only the configured ones
  udp: UdpConfig | None = None
  serial: tuple = ()  # SerialConfig

  def type_config(self, dev_type: str) -> TypeConfig:
    return self.types.get(dev_type) or TypeConfig(self.server.chunk,
                                                  self.server.chunk_interval,
                                                  max_size=DEVICE_TYPES.get(dev_type, 0))

  def device_types(self) -> tuple:
    """The served types: [server] device_types, else the built-in and the configured ones.

    Without a broker the built-in MQTT types are not served by default.
    """
    if self.server.device_types:
      return tuple(self.server.device_types)
    types = tuple(DEVICE_TYPES) + tuple(t for t in self.types if t not in DEVICE_TYPES)
    if self.broker is None:
      types = tuple(t for t in types if self.type_config(t).transport != "mqtt")
    return types


def _section(raw: dict, name: str, cls, required=()):
  sec = raw.get(name, {})
  if not isinstance(sec, dict):
    raise ConfigError(f"[{name}]: nem tablazat")
  known = set(cls.__dataclass_fields__)
  unknown = set(sec) - known
  if unknown:
    raise ConfigError(f"[{name}]: ismeretlen kulcs: {', '.join(sorted(unknown))}")
  missing = [k for k in required if k not in sec]
  if missing:
    raise ConfigError(f"[{name}]: hianyzo kulcs: {', '.join(missing)}")
  for key, value in sec.items():
    want = cls.__dataclass_fields__[key].type
    want = {"str": str, "int": int, "float": float, "bool": bool}.get(want, want)
    if want is float and isinstance(value, int) and not isinstance(value, bool):
      value = float(value)
      sec = dict(sec, **{key: value})
    if not isinstance(value, want) or (want is int and isinstance(value, bool)):
      raise ConfigError(f"[{name}] {key}: {want.__name__} kell")
  return cls(**sec)


def load(path: Path) -> Config:
  try:
    with open(path, "rb") as f:
      raw = tomllib.load(f)
  except FileNotFoundError as e:
    raise ConfigError(f"nincs konfiguracio: {path} (minta: config.example.toml)") from e
  except (OSError, tomllib.TOMLDecodeError) as e:
    raise ConfigError(f"{path}: nem olvashato: {e}") from e
  unknown = set(raw) - {"broker", "server", "type", "udp", "serial"}
  if unknown:
    raise ConfigError(f"{path}: ismeretlen szakasz: {', '.join(sorted(unknown))}")
  try:
    broker = (_section(raw, "broker", BrokerConfig, required=("host",))
              if "broker" in raw else None)
    server = _section(raw, "server", ServerConfig)
    types = _types(raw.get("type", {}), server)
    udp = _udp(raw["udp"]) if "udp" in raw else None
    serial = _serial(raw.get("serial", {}), types)
  except ConfigError as e:
    raise ConfigError(f"{path}: {e}") from e
  for name, tc in [("server", server)] + [(f"type.{t}", c) for t, c in types.items()]:
    if tc.chunk not in CHUNK_SIZES:
      raise ConfigError(f"{path}: [{name}] chunk: {CHUNK_SIZES} egyike kell")
    if tc.chunk_interval <= 0:
      raise ConfigError(f"{path}: [{name}] chunk_interval: pozitiv kell")
  for t, tc in types.items():
    if tc.transport not in TRANSPORTS:
      raise ConfigError(f"{path}: [type.{t}] transport: {' vagy '.join(TRANSPORTS)} kell")
    if tc.transport == "udp":
      if udp is None:
        raise ConfigError(f"{path}: [type.{t}] transport = udp, de nincs [udp] szakasz")
      if tc.chunk > UDP_CHUNK_MAX:
        raise ConfigError(f"{path}: [type.{t}] chunk: UDP-n legfeljebb {UDP_CHUNK_MAX}")
    if tc.transport == "serial" and not any(sc.dev_type == t for sc in serial):
      raise ConfigError(f"{path}: [type.{t}] transport = serial, de nincs hozza "
                        f"[serial.<nev>] type = \"{t}\"")
  if broker is not None and not 0 < broker.port < 65536:
    raise ConfigError(f"{path}: [broker] port: hibas")
  if not valid_topic_prefix(server.topic_prefix):
    raise ConfigError(f"{path}: [server] topic_prefix: hibas")
  for key in ("info_interval", "chunk_interval", "idle_timeout", "stuck_timeout",
              "reboot_timeout"):
    if getattr(server, key) <= 0:
      raise ConfigError(f"{path}: [server] {key}: pozitiv kell")
  for t in server.device_types:
    if not isinstance(t, str) or (t not in DEVICE_TYPES and t not in types):
      raise ConfigError(f"{path}: [server] device_types: {t!r}: sem beepitett, sem "
                        f"[type.{t}] max_size-zal megadott tipus")
  if len(set(server.device_types)) != len(server.device_types):
    raise ConfigError(f"{path}: [server] device_types: ismetlodo tipus")
  cfg = Config(broker, server, types, udp, serial)
  if broker is None:
    mqtt = [t for t in cfg.device_types() if cfg.type_config(t).transport == "mqtt"]
    if mqtt:
      raise ConfigError(f"{path}: nincs [broker], de MQTT-s tipus is van: {', '.join(mqtt)}")
    if not cfg.device_types():
      raise ConfigError(f"{path}: nincs [broker], es nincs UDP-s vagy soros tipus sem")
  return cfg


def _types(raw: dict, server: ServerConfig) -> dict:
  if not isinstance(raw, dict):
    raise ConfigError("[type]: nem tablazat")
  types = {}
  for dev_type, sec in raw.items():
    name = f"type.{dev_type}"
    if not TYPE_RE.fullmatch(dev_type):
      raise ConfigError(f"[{name}]: ervenytelen tipusnev ([a-z0-9], 1-16)")
    if not isinstance(sec, dict):
      raise ConfigError(f"[{name}]: nem tablazat")
    merged = {"chunk": server.chunk, "chunk_interval": server.chunk_interval,
              "transport": "mqtt", "max_size": DEVICE_TYPES.get(dev_type, 0), **sec}
    tc = _section({name: merged}, name, TypeConfig)
    if tc.max_size <= 0:
      raise ConfigError(f"[{name}]: nem beepitett tipus (beepitett: "
                        f"{', '.join(DEVICE_TYPES)}): max_size kell (a legnagyobb kep, bajt)")
    types[dev_type] = tc
  return types


def _udp(sec) -> UdpConfig:
  """[udp] bind = "host:port", allow = ["10.0.0.0/8", ...]."""
  if not isinstance(sec, dict):
    raise ConfigError("[udp]: nem tablazat")
  unknown = set(sec) - {"bind", "allow", "require_src_port"}
  if unknown:
    raise ConfigError(f"[udp]: ismeretlen kulcs: {', '.join(sorted(unknown))}")
  bind = sec.get("bind")
  if not isinstance(bind, str):
    raise ConfigError("[udp] bind: \"cim:port\" kell")
  host, sep, port = bind.rpartition(":")
  if not sep or not host or not port.isdigit() or not 0 < int(port) < 65536:
    raise ConfigError(f"[udp] bind: hibas: {bind!r} (\"cim:port\" kell)")
  allow = sec.get("allow", [])
  if not isinstance(allow, list) or not all(isinstance(a, str) for a in allow):
    raise ConfigError("[udp] allow: halozatok listaja kell (pl. [\"10.0.0.0/8\"])")
  try:
    nets = tuple(ipaddress.ip_network(a) for a in allow)
  except ValueError as e:
    raise ConfigError(f"[udp] allow: hibas halozat: {e}") from e
  same_port = sec.get("require_src_port", False)
  if not isinstance(same_port, bool):
    raise ConfigError("[udp] require_src_port: bool kell")
  return UdpConfig(host, int(port), nets, same_port)


_TIMING_KEYS = {"t_resp": float, "n_retry": int, "t_busy": float, "t_busy_max": float,
                "t_reboot_max": float, "t_poll": float}


def _serial(raw, types: dict) -> tuple:
  """[serial.<name>] port = "/dev/ttyUSB0", type = "sdaq", id = "...", baud, times."""
  if not isinstance(raw, dict):
    raise ConfigError("[serial]: nem tablazat")
  out = []
  for name, sec in raw.items():
    where = f"[serial.{name}]"
    if not isinstance(sec, dict):
      raise ConfigError(f"{where}: nem tablazat")
    unknown = set(sec) - {"port", "type", "id", "baud"} - set(_TIMING_KEYS)
    if unknown:
      raise ConfigError(f"{where}: ismeretlen kulcs: {', '.join(sorted(unknown))}")
    for key in ("port", "type", "id"):
      if not isinstance(sec.get(key), str) or not sec[key]:
        raise ConfigError(f"{where} {key}: szoveg kell")
    dev_type, device_id = sec["type"], sec["id"]
    if dev_type not in types or types[dev_type].transport != "serial":
      raise ConfigError(f"{where} type: {dev_type!r}: nincs [type.{dev_type}] "
                        f"transport = \"serial\"")
    if not DEVICE_ID_RE.fullmatch(device_id):
      raise ConfigError(f"{where} id: hibas eszkozazonosito: {device_id!r}")
    baud = sec.get("baud", 115200)
    if isinstance(baud, bool) or baud not in BAUDS:
      raise ConfigError(f"{where} baud: {', '.join(str(b) for b in BAUDS)} egyike kell")
    times = {}
    for key, want in _TIMING_KEYS.items():
      if key not in sec:
        continue
      value = sec[key]
      if want is float and isinstance(value, int) and not isinstance(value, bool):
        value = float(value)
      if not isinstance(value, want) or isinstance(value, bool) or value <= 0:
        raise ConfigError(f"{where} {key}: pozitiv {want.__name__} kell")
      times[key] = value
    out.append(SerialConfig(name, sec["port"], dev_type, device_id, baud, Timing(**times)))
  for a in range(len(out)):
    for b in range(a):
      if out[a].port == out[b].port:
        raise ConfigError(f"[serial.{out[a].name}] port: mar a [serial.{out[b].name}] hasznalja")
      if (out[a].dev_type, out[a].device_id) == (out[b].dev_type, out[b].device_id):
        raise ConfigError(f"[serial.{out[a].name}] id: mar a [serial.{out[b].name}] hasznalja")
  return tuple(out)
