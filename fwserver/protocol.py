"""Messages of the firmware update protocol.

The protocol is owned by the device side: ../szzs_sw_rtum_io/docs/fw_mqtt.md.
Text messages are space separated key=value pairs, hex is lower case.
"""

import re
import struct
from dataclasses import dataclass

from .crc import crc32_mpeg2

CHUNK_SIZES = (256, 512, 1024)
DATA_HEADER = struct.Struct("<16sIHI")  # md5, offset, length, crc
DATA_HEADER_CRC_SPAN = 22               # the CRC covers header bytes 0..21 + data

MD5_RE = re.compile(r"[0-9a-f]{32}")
HEX_RE = re.compile(r"(?:[0-9a-f]{2})*")
CLIENT_ID_RE = re.compile(r"[A-Za-z0-9_.-]{1,64}")


class ProtocolError(Exception):
  """A received message is malformed."""


def topic(prefix: str, dev_type: str, name: str) -> str:
  return f"{prefix}/{dev_type}/{name}"


def status_topic(prefix: str, dev_type: str, client_id: str = "+") -> str:
  return f"{prefix}/{dev_type}/{client_id}/status"


def parse_kv(payload: bytes) -> dict:
  """Parse 'k1=v1 k2=v2'; the last value wins on repeated keys."""
  try:
    text = payload.decode("ascii")
  except UnicodeDecodeError as e:
    raise ProtocolError("nem ASCII szoveg") from e
  fields = {}
  for item in text.split():
    key, sep, value = item.partition("=")
    if not sep or not key:
      raise ProtocolError(f"hibas mezo: {item!r}")
    fields[key] = value
  return fields


def n_chunks(length: int, chunk: int) -> int:
  return (length + chunk - 1) // chunk


def info_payload(version: str, md5: str, length: int, chunk: int, sig: str = "") -> bytes:
  text = f"v={version} md5={md5} len={length} chunk={chunk}"
  if sig:
    text += f" sig={sig}"  # 2nd phase, Ed25519 (DECISIONS.md D-005)
  return text.encode("ascii")


@dataclass(frozen=True)
class Request:
  client_id: str
  md5: str
  chunk: int
  missing: bytes  # bitmap, bit 0 of byte 0 = chunk 0

  def missing_indexes(self, count: int) -> list:
    """Indexes of the missing chunks below count (later bits are ignored)."""
    out = []
    for i in range(min(count, len(self.missing) * 8)):
      if self.missing[i >> 3] & (1 << (i & 7)):
        out.append(i)
    return out


def parse_req(payload: bytes) -> Request:
  f = parse_kv(payload)
  try:
    client_id, md5, chunk, miss = f["id"], f["md5"], f["chunk"], f["miss"]
  except KeyError as e:
    raise ProtocolError(f"hianyzo mezo: {e.args[0]}") from e
  if not CLIENT_ID_RE.fullmatch(client_id):
    raise ProtocolError(f"hibas id: {client_id!r}")
  if not MD5_RE.fullmatch(md5):
    raise ProtocolError(f"hibas md5: {md5!r}")
  if not chunk.isdigit():
    raise ProtocolError(f"hibas chunk: {chunk!r}")
  if not HEX_RE.fullmatch(miss):
    raise ProtocolError("hibas miss: nem paros hosszu kisbetus hexa")
  return Request(client_id, md5, int(chunk), bytes.fromhex(miss))


def data_payload(md5: str, offset: int, data: bytes) -> bytes:
  """One data message: 26-byte header, then the data."""
  head = DATA_HEADER.pack(bytes.fromhex(md5), offset, len(data), 0)
  crc = crc32_mpeg2(data, crc32_mpeg2(head[:DATA_HEADER_CRC_SPAN]))
  return head[:DATA_HEADER_CRC_SPAN] + struct.pack("<I", crc) + data


@dataclass(frozen=True)
class Status:
  client_id: str
  state: str
  fields: dict


def parse_status(topic_name: str, payload: bytes) -> Status:
  """topic_name is <prefix>/<type>/<client id>/status."""
  parts = topic_name.split("/")
  if len(parts) != 4 or parts[3] != "status" or not CLIENT_ID_RE.fullmatch(parts[2]):
    raise ProtocolError(f"hibas status topic: {topic_name!r}")
  f = parse_kv(payload)
  state = f.pop("st", None)
  if not state:
    raise ProtocolError("hianyzo mezo: st")
  return Status(parts[2], state, f)
