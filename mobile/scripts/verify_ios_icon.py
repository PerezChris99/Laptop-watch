"""Reject missing, malformed or incorrectly sized iPhone app icons.

Standard-library only: Xcode/Apple can independently validate and compile
generated artwork. Source artwork lives at docs/images/app_icon.jpg.
"""
from __future__ import annotations
from pathlib import Path
import binascii
import struct
import sys

PNG = b'\x89PNG\r\n\x1a\n'


def verify(path: Path) -> None:
    with path.open('rb') as f:
        header = f.read(33)
    if len(header) != 33 or not header.startswith(PNG):
        raise ValueError('iOS app icon is not PNG')
    size = struct.unpack('>I', header[8:12])[0]
    if size != 13 or header[12:16] != b'IHDR':
        raise ValueError('iOS app icon lacks a valid PNG IHDR')
    width, height, depth, color, compression, filter_type, interlace = struct.unpack(
        '>IIBBBBB', header[16:29])
    if (width, height, depth, compression, filter_type, interlace) != (1024,1024,8,0,0,0):
        raise ValueError('iOS icon must be 1024x1024, 8-bit, non-interlaced PNG')
    if color != 2:
        raise ValueError('iOS primary icon must be opaque RGB without alpha channel')
    expected_crc = struct.unpack('>I', header[29:33])[0]
    if binascii.crc32(header[12:29]) != expected_crc:
        raise ValueError('PNG app icon IHDR checksum invalid')
    if path.stat().st_size < 1024:
        raise ValueError('Suspiciously small app icon')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('Usage: python3 verify_ios_icon.py PATH')
    verify(Path(sys.argv[1]))
    print('Valid 1024px PNG icon structure')
