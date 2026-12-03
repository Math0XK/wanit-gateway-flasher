"""Images flash synthétiques pour les tests : en-tête ESP, table de partitions, otadata, slots."""

from __future__ import annotations

import struct
import zlib

from wanit_flasher import partitions

CHIP_ID_ESP32C6 = 13

NVS = ("nvs", 0x01, 0x02, 0x9000, 0x5000)
OTADATA = ("otadata", 0x01, 0x00, 0xE000, 0x2000)
OTA_0 = ("ota_0", 0x00, 0x10, 0x10000, 0x40000)
OTA_1 = ("ota_1", 0x00, 0x11, 0x50000, 0x40000)
LAYOUT = (NVS, OTADATA, OTA_0, OTA_1)
FLASH_SIZE = 0x90000


def table(entries=LAYOUT, end=True) -> bytes:
    out = b""
    for label, ptype, subtype, offset, size in entries:
        out += partitions.PARTITION_MAGIC + bytes([ptype, subtype]) + struct.pack("<II", offset, size)
        out += label.encode().ljust(16, b"\x00") + b"\x00" * 4
    if end:
        out += b"\xeb\xeb" + b"\xff" * 30
    return out.ljust(partitions.PARTITION_TABLE_SIZE, b"\xff")


def app(version: str | None = "v2.1.0", elf_sha: bytes = b"\x11" * 32, size: int = 0x2000) -> bytes:
    """Image applicative : en-tête, 1 segment, esp_app_desc_t, chaîne de version."""
    image = bytearray(size)
    image[0] = partitions.IMAGE_MAGIC
    image[1] = 1
    struct.pack_into("<H", image, 12, CHIP_ID_ESP32C6)
    struct.pack_into("<II", image, 24, 0x3C000000, size - 32)  # adresse, taille du 1er segment
    desc = partitions.APP_DESC_OFFSET
    struct.pack_into("<I", image, desc, partitions.APP_DESC_MAGIC)
    image[desc + 112:desc + 112 + 8] = b"v5.4.1\x00\x00"  # version d'ESP-IDF, à ne pas confondre
    image[desc + 144:desc + 176] = elf_sha
    if version:
        marker = b"fw_version\x00" + version.encode() + b"\x00"
        pos = desc + partitions.APP_DESC_SIZE + 0x100
        image[pos:pos + len(marker)] = marker
    return bytes(image)


def otadata_entry(seq: int, state: int = partitions.OTA_STATE_VALID) -> bytes:
    crc = zlib.crc32(struct.pack("<I", seq), 0xFFFFFFFF)
    return struct.pack("<I", seq) + b"\xff" * 20 + struct.pack("<II", state, crc)


def flash(slots: dict[str, bytes] | None = None, otadata: bytes | None = None, nvs: bytes | None = None,
          entries=LAYOUT, size: int = FLASH_SIZE) -> bytes:
    """Flash complète : bootloader factice en 0x0, table en 0x8000, puis le contenu demandé."""
    data = bytearray(b"\xff" * size)
    data[0] = partitions.IMAGE_MAGIC
    data[1] = 3
    struct.pack_into("<H", data, 12, CHIP_ID_ESP32C6)
    t = table(entries)
    data[partitions.PARTITION_TABLE_OFFSET:partitions.PARTITION_TABLE_OFFSET + len(t)] = t
    by_label = {e[0]: e for e in entries}
    for label, content in (slots or {}).items():
        offset = by_label[label][3]
        data[offset:offset + len(content)] = content
    if otadata is not None:
        offset = by_label["otadata"][3]
        data[offset:offset + len(otadata)] = otadata
    if nvs is not None:
        offset = by_label["nvs"][3]
        data[offset:offset + len(nvs)] = nvs
    return bytes(data)


def reader(data: bytes):
    return lambda offset, length: data[offset:offset + length]
