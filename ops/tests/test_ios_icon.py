"""Apple primary icon must be actual opaque 1024x1024 PNG."""
import binascii
import struct
import zlib
import pytest
from mobile.scripts.verify_ios_icon import verify

SIGNATURE = b'\x89PNG\r\n\x1a\n'


def chunk(name, body):
    return struct.pack('>I', len(body)) + name + body + struct.pack(
        '>I', binascii.crc32(name+body))


def create_png(width=1024, height=1024, color=2):
    channels = 4 if color == 6 else 3
    scanline = b'\0' + bytes(range(1,channels+1))*width
    raw = scanline * height
    head = struct.pack('>IIBBBBB',width,height,8,color,0,0,0)
    return (SIGNATURE + chunk(b'IHDR',head) +
            chunk(b'IDAT',zlib.compress(raw)) + chunk(b'IEND',b''))


def test_app_store_rgb_icon_is_accepted(tmp_path):
    image = tmp_path/'AppIcon-1024.png'
    image.write_bytes(create_png())
    verify(image)


def test_transparent_rgba_and_non_square_icons_are_rejected(tmp_path):
    image = tmp_path/'AppIcon-1024.png'
    image.write_bytes(create_png(color=6))
    with pytest.raises(ValueError, match='alpha'):
        verify(image)
    image.write_bytes(create_png(width=1023))
    with pytest.raises(ValueError,match='1024x1024'):
        verify(image)


def test_corrupt_icon_is_rejected(tmp_path):
    image = tmp_path/'AppIcon-1024.png'
    data=bytearray(create_png())
    data[29] ^= 1
    image.write_bytes(data)
    with pytest.raises(ValueError,match='checksum'):
        verify(image)
