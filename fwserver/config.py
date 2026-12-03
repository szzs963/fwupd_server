"""Server configuration: <data>/config.toml (DECISIONS.md D-003).

The file holds the broker password: never print or log its content.
Template: config.example.toml.
"""

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from .protocol import CHUNK_SIZES
from .sidecar import DEVICE_TYPES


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


@dataclass(frozen=True)
class ServerConfig:
  topic_prefix: str = "fw"
  info_interval: float = 60.0    # s, announcement period
  chunk: int = 512               # data bytes per chunk
  chunk_interval: float = 0.15   # s between two chunks of one device type
  idle_timeout: float = 30.0     # s without req after the queue ran empty
  stuck_timeout: float = 120.0   # s of 'dl' without progress before a warning
  reboot_timeout: float = 120.0  # s to wait for 'run' after 'reboot'


@dataclass(frozen=True)
class TypeConfig:
  """Per device type transfer settings: [type.<type>], defaults from [server]."""
  chunk: int = 512
  chunk_interval: float = 0.15


@dataclass(frozen=True)
class Config:
  broker: BrokerConfig
  server: ServerConfig
  types: dict = field(default_factory=dict)  # type -> TypeConfig, only the configured ones

  def type_config(self, dev_type: str) -> TypeConfig:
    return self.types.get(dev_type) or TypeConfig(self.server.chunk,
                                                  self.server.chunk_interval)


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
  unknown = set(raw) - {"broker", "server", "type"}
  if unknown:
    raise ConfigError(f"{path}: ismeretlen szakasz: {', '.join(sorted(unknown))}")
  try:
    broker = _section(raw, "broker", BrokerConfig, required=("host",))
    server = _section(raw, "server", ServerConfig)
    types = _types(raw.get("type", {}), server)
  except ConfigError as e:
    raise ConfigError(f"{path}: {e}") from e
  for name, tc in [("server", server)] + [(f"type.{t}", c) for t, c in types.items()]:
    if tc.chunk not in CHUNK_SIZES:
      raise ConfigError(f"{path}: [{name}] chunk: {CHUNK_SIZES} egyike kell")
    if tc.chunk_interval <= 0:
      raise ConfigError(f"{path}: [{name}] chunk_interval: pozitiv kell")
  if not 0 < broker.port < 65536:
    raise ConfigError(f"{path}: [broker] port: hibas")
  if not server.topic_prefix or any(c in server.topic_prefix for c in "/+#"):
    raise ConfigError(f"{path}: [server] topic_prefix: hibas")
  for key in ("info_interval", "chunk_interval", "idle_timeout", "stuck_timeout",
              "reboot_timeout"):
    if getattr(server, key) <= 0:
      raise ConfigError(f"{path}: [server] {key}: pozitiv kell")
  return Config(broker, server, types)


def _types(raw: dict, server: ServerConfig) -> dict:
  if not isinstance(raw, dict):
    raise ConfigError("[type]: nem tablazat")
  types = {}
  for dev_type, sec in raw.items():
    name = f"type.{dev_type}"
    if dev_type not in DEVICE_TYPES:
      raise ConfigError(f"[{name}]: ismeretlen eszkoztipus ({', '.join(DEVICE_TYPES)})")
    if not isinstance(sec, dict):
      raise ConfigError(f"[{name}]: nem tablazat")
    merged = {"chunk": server.chunk, "chunk_interval": server.chunk_interval, **sec}
    types[dev_type] = _section({name: merged}, name, TypeConfig)
  return types
