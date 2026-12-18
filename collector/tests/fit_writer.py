"""Writes small FIT files for tests, so no real watch file (with a real route) is needed.

Only what the tests use: a definition before each change of message layout, little-endian,
the header and file CRCs as the FIT protocol has them.
"""

from __future__ import annotations

import struct
from datetime import UTC, datetime

FIT_EPOCH = datetime(1989, 12, 31, tzinfo=UTC)
CRC_TABLE = (0x0000, 0xCC01, 0xD801, 0x1400, 0xF001, 0x3C00, 0x2800, 0xE401,
             0xA001, 0x6C00, 0x7800, 0xB401, 0x5000, 0x9C01, 0x8801, 0x4400)
# Base types: (FIT number, struct format).
TYPES = {"enum": (0x00, "B"), "sint8": (0x01, "b"), "uint8": (0x02, "B"),
         "sint16": (0x83, "h"), "uint16": (0x84, "H"), "sint32": (0x85, "i"),
         "uint32": (0x86, "I"), "uint32z": (0x8C, "I")}
MESSAGES = {"file_id": 0, "session": 18, "lap": 19, "record": 20}


def crc(data: bytes, value: int = 0) -> int:
    for byte in data:
        for nibble in (byte & 0xF, byte >> 4):
            tmp = CRC_TABLE[value & 0xF]
            value = ((value >> 4) & 0x0FFF) ^ tmp ^ CRC_TABLE[nibble]
    return value


def fit_time(at: datetime) -> int:
    return round((at - FIT_EPOCH).total_seconds())


def semicircles(degrees: float) -> int:
    return round(degrees * 2**31 / 180)


def build(messages: list[tuple[str, list[tuple[int, str, object]]]]) -> bytes:
    """A FIT file of `messages`: (name, [(field number, base type or "string:N", value)]).
    "uint32/1" declares a uint32 one byte long, the wrong size some watches write."""
    body, layout = b"", None
    for name, fields in messages:
        this = (name, tuple((num, kind) for num, kind, _ in fields))
        if this != layout:
            defs = b""
            for num, kind, _ in fields:
                if kind.startswith("string:"):
                    defs += bytes([num, int(kind[7:]), 0x07])
                elif "/" in kind:
                    defs += bytes([num, int(kind.split("/")[1]), TYPES[kind.split("/")[0]][0]])
                else:
                    base, fmt = TYPES[kind]
                    defs += bytes([num, struct.calcsize(fmt), base])
            body += bytes([0x40, 0, 0]) + struct.pack("<HB", MESSAGES[name], len(fields)) + defs
            layout = this
        body += b"\x00"
        for _, kind, value in fields:
            if kind.startswith("string:"):
                body += str(value).encode().ljust(int(kind[7:]), b"\x00")
            elif "/" in kind:
                body += bytes([value])
            else:
                body += struct.pack("<" + TYPES[kind][1], value)
    header = struct.pack("<BBHI4s", 14, 0x20, 2132, len(body), b".FIT")
    header += struct.pack("<H", crc(header))
    data = header + body
    return data + struct.pack("<H", crc(data))
