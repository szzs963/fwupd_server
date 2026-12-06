"""CRC-32/MPEG-2, as computed by the devices (mysc mylib.c, ulMylibCalcCrc32()).

Polynomial 0x04C11DB7, not reflected, init 0xFFFFFFFF, no final XOR.
Check value: crc32_mpeg2(b"123456789") == 0x0376E6E7.  This is NOT
zlib.crc32 (that one is reflected and inverted).
See /media/wrkvol/Projects/satrax/MasterGoodProject/szzs_sw_rtum_io/docs/fw_mqtt.md, "data".
"""

POLY = 0x04C11DB7
INIT = 0xFFFFFFFF


def _make_table() -> tuple:
  table = []
  for i in range(256):
    c = i << 24
    for _ in range(8):
      c = ((c << 1) ^ POLY) if c & 0x80000000 else (c << 1)
    table.append(c & 0xFFFFFFFF)
  return tuple(table)


_TABLE = _make_table()


def crc32_mpeg2(data: bytes, crc: int = INIT) -> int:
  """Return the CRC of data; pass a previous result as crc to continue."""
  for b in data:
    crc = ((crc << 8) & 0xFFFFFFFF) ^ _TABLE[(crc >> 24) ^ b]
  return crc
