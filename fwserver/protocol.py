"""Messages of the firmware update protocol.

The protocol is owned by the device side: /media/wrkvol/Projects/fwupd/docs/protokoll.md
(version 2, fwupd D-010). Every message is text: space separated key=value pairs in a
fixed order, the first one is p=2; hex is lower case.
"""

import base64
import re
import struct
from dataclasses import dataclass

from .crc import crc32_mpeg2

VERSION = "2"
CHUNK_SIZES = (32, 64, 128, 256, 512, 1024)
CRC_HEAD = struct.Struct("<16sIH")  # md5, offset, length: the CRC covers these + data
WIN_BYTES_MAX = 64                  # longest req bitmap (fwupdWIN_BYTES upper limit)
REQ_FIELDS = ("p", "id", "md5", "chunk", "from", "miss")

MD5_RE = re.compile(r"[0-9a-f]{32}")
HEX_RE = re.compile(r"(?:[0-9a-f]{2})*")
DEC_RE = re.compile(r"0|[1-9][0-9]{0,8}")
CLIENT_ID_RE = re.compile(r"[A-Za-z0-9_.-]{1,64}")


class ProtocolError(Exception):
  """A received message is malformed."""


def topic(prefix: str, dev_type: str, name: str) -> str:
  return f"{prefix}/{dev_type}/{name}"


def status_topic(prefix: str, dev_type: str, client_id: str = "+") -> str:
  return f"{prefix}/{dev_type}/{client_id}/status"


def parse_kv(payload: bytes) -> dict:
  """Parse 'p=2 k1=v1 k2=v2' (insertion ordered); p must be the first field, = VERSION."""
  try:
    text = payload.decode("ascii")
  except UnicodeDecodeError as e:
    raise ProtocolError("nem ASCII szoveg") from e
  fields = {}
  for item in text.split(" "):
    key, sep, value = item.partition("=")
    if not sep or not key or not value:
      raise ProtocolError(f"hibas mezo: {item!r}")
    if key in fields:
      raise ProtocolError(f"ismetlodo mezo: {key}")
    fields[key] = value
  if next(iter(fields)) != "p":
    raise ProtocolError("az elso mezo nem p=")
  if fields["p"] != VERSION:
    raise ProtocolError(f"mas protokollvaltozat: p={fields['p']}")
  return fields


def n_chunks(length: int, chunk: int) -> int:
  return (length + chunk - 1) // chunk


def info_payload(version: str, md5: str, length: int, chunk: int, sig: str = "") -> bytes:
  text = f"p={VERSION} v={version} md5={md5} len={length} chunk={chunk}"
  if sig:
    text += f" sig={sig}"  # Ed25519 (DECISIONS.md D-005)
  return text.encode("ascii")


@dataclass(frozen=True)
class Request:
  client_id: str
  md5: str
  chunk: int
  first: int      # from=: index of the window's first chunk
  missing: bytes  # window bitmap, bit 0 of byte 0 = chunk 'first'

  def missing_indexes(self, count: int) -> list:
    """Indexes of the missing chunks below count (later bits are ignored)."""
    out = []
    for b in range(min(count - self.first, len(self.missing) * 8)):
      if self.missing[b >> 3] & (1 << (b & 7)):
        out.append(self.first + b)
    return out


def parse_req(payload: bytes) -> Request:
  f = parse_kv(payload)
  if tuple(f) != REQ_FIELDS:
    raise ProtocolError(f"a mezok nem ezek, ebben a sorrendben: {' '.join(REQ_FIELDS)}")
  client_id, md5, chunk, first, miss = f["id"], f["md5"], f["chunk"], f["from"], f["miss"]
  if not CLIENT_ID_RE.fullmatch(client_id):
    raise ProtocolError(f"hibas id: {client_id!r}")
  if not MD5_RE.fullmatch(md5):
    raise ProtocolError(f"hibas md5: {md5!r}")
  for name, value in (("chunk", chunk), ("from", first)):
    if not DEC_RE.fullmatch(value):
      raise ProtocolError(f"hibas {name}: {value!r}")
  if not HEX_RE.fullmatch(miss) or not 2 <= len(miss) <= 2 * WIN_BYTES_MAX:
    raise ProtocolError(f"hibas miss: 1..{WIN_BYTES_MAX} bajt kisbetus hexa kell")
  return Request(client_id, md5, int(chunk), int(first), bytes.fromhex(miss))


def data_payload(md5: str, index: int, chunk: int, data: bytes) -> bytes:
  """One data message: p=2 img= i= crc= d=<Base64>."""
  head = CRC_HEAD.pack(bytes.fromhex(md5), index * chunk, len(data))
  crc = crc32_mpeg2(data, crc32_mpeg2(head))
  d = base64.b64encode(data).decode("ascii")
  return f"p={VERSION} img={md5[:8]} i={index} crc={crc:08x} d={d}".encode("ascii")


def check_data(payload: bytes, md5: str, chunk: int, length: int) -> tuple:
  """Check a data message the way the device does; return (index, data).

  For the device simulators (tests, tools/fw_e2e.py); the server only sends.
  """
  f = parse_kv(payload)
  if tuple(f) != ("p", "img", "i", "crc", "d"):
    raise ProtocolError("a mezok nem: p img i crc d")
  if f["img"] != md5[:8]:
    raise ProtocolError("mas kep")
  if not DEC_RE.fullmatch(f["i"]) or int(f["i"]) >= n_chunks(length, chunk):
    raise ProtocolError(f"hibas i: {f['i']!r}")
  index = int(f["i"])
  try:
    data = base64.b64decode(f["d"], validate=True)
  except ValueError as e:
    raise ProtocolError("hibas Base64") from e
  if len(data) != min(chunk, length - index * chunk):
    raise ProtocolError("hibas hossz")
  head = CRC_HEAD.pack(bytes.fromhex(md5), index * chunk, len(data))
  if f["crc"] != f"{crc32_mpeg2(data, crc32_mpeg2(head)):08x}":
    raise ProtocolError("hibas crc")
  return index, data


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
  f.pop("p")
  state = f.pop("st", None)
  if not state:
    raise ProtocolError("hianyzo mezo: st")
  return Status(parts[2], state, f)
