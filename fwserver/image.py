"""Firmware image checks shared by tools/fw_pack.py and the server.

The rules follow the mysc bootloader (mysc src/bootloader.c,
prvulPatternSearch() and the MD5 part of main()) and
/media/wrkvol/Projects/satrax/MasterGoodProject/szzs_sw_rtum_io/docs/fw_mqtt.md:

- The program info table (32 bytes, little endian) is the first run of
  four 0x55 bytes in the first 0x200 bytes of the image; the whole table
  must lie within those 0x200 bytes and end with 0xaaaaaaaa.  A table at
  offset 0 is not found by the bootloader, so it is rejected here too.
- The image id is a standard MD5 over image[0:prg_length] with the
  16-byte MD5 field of the table replaced by zeros.  The table stores the
  same 16 bytes in reverse order.  It is NOT the md5sum of the file.
"""

import hashlib
import struct
from dataclasses import dataclass

SEARCH_LENGTH = 0x200
TABLE_SIZE = 32
TABLE_START = b"\x55\x55\x55\x55"
TABLE_END = 0xAAAAAAAA
MD5_OFFSET = 12  # offset of the MD5 field inside the table
MD5_SIZE = 16


class ImageError(Exception):
  """The image is not a valid firmware image."""


@dataclass(frozen=True)
class ImageInfo:
  table_offset: int   # offset of the program info table in the image
  field_length: int   # size of the application flash field
  prg_length: int     # length of the program (= length of the image)
  md5: str            # image id, lower-case hex


def find_table(data: bytes) -> int:
  """Return the table offset the way the bootloader finds it."""
  idx = data.find(TABLE_START, 0, SEARCH_LENGTH)
  if idx <= 0:
    raise ImageError("nincs programinformacios tabla az elso 0x200 bajtban")
  if idx + TABLE_SIZE > SEARCH_LENGTH or idx + TABLE_SIZE > len(data):
    raise ImageError(f"a tabla (0x{idx:x}) kilog a keresett tartomanybol")
  (end,) = struct.unpack_from("<I", data, idx + TABLE_SIZE - 4)
  if end != TABLE_END:
    raise ImageError(f"a tabla (0x{idx:x}) vegjele hibas: 0x{end:08x}")
  return idx


def image_id(data: bytes, table_offset: int, prg_length: int) -> bytes:
  """MD5 over the program with the table's MD5 field zeroed."""
  h = hashlib.md5()
  md5_start = table_offset + MD5_OFFSET
  h.update(data[:md5_start])
  h.update(bytes(MD5_SIZE))
  h.update(data[md5_start + MD5_SIZE:prg_length])
  return h.digest()


def check_image(data: bytes, max_length: int) -> ImageInfo:
  """Validate an application image and return its parameters.

  Raises ImageError if the bootloader would not accept the image, or if
  it does not fit into max_length bytes (the AppStore of the device).
  """
  idx = find_table(data)
  _, field_length, prg_length = struct.unpack_from("<III", data, idx)
  if prg_length != len(data):
    raise ImageError(
      f"a tablabeli programhossz ({prg_length}) nem egyezik a fajl "
      f"hosszaval ({len(data)})")
  if prg_length > field_length:
    raise ImageError(
      f"a programhossz ({prg_length}) nagyobb a mezohossznal "
      f"({field_length})")
  if prg_length > max_length:
    raise ImageError(
      f"a kep ({prg_length} B) nagyobb a megengedettnel ({max_length} B)")
  stored = data[idx + MD5_OFFSET:idx + MD5_OFFSET + MD5_SIZE][::-1]
  computed = image_id(data, idx, prg_length)
  if stored != computed:
    raise ImageError(
      f"a tablabeli MD5 ({stored.hex()}) nem egyezik a szamolttal "
      f"({computed.hex()}); nem a binprepare utani app-kep?")
  return ImageInfo(idx, field_length, prg_length, computed.hex())


def make_test_image(length: int = 4096, seed: int = 0, table_at: int = 0x188,
                    field: int = 0x3C000, prg: int | None = None,
                    md5_ok: bool = True) -> tuple:
  """Synthetic application image with a filled program info table.

  For tests and trials only (tools/fw_e2e.py): no real firmware, no secrets.
  Returns (image bytes, image id).
  """
  data = bytearray((i * 7 + 3 + seed) & 0xFF for i in range(length))
  # keep 0x55 runs out of the area before the table
  for i in range(min(table_at, len(data))):
    if data[i] == 0x55:
      data[i] = 0x54
  struct.pack_into("<III", data, table_at, 0x55555555, field,
                   length if prg is None else prg)
  data[table_at + MD5_OFFSET:table_at + MD5_OFFSET + MD5_SIZE] = bytes(MD5_SIZE)
  struct.pack_into("<I", data, table_at + TABLE_SIZE - 4, TABLE_END)
  digest = hashlib.md5(data).digest()
  if not md5_ok:
    digest = bytes(MD5_SIZE)
  data[table_at + MD5_OFFSET:table_at + MD5_OFFSET + MD5_SIZE] = digest[::-1]
  return bytes(data), digest.hex()

