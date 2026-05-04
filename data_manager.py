import struct

# Endianness constants — describe how 4 bytes A,B,C,D of a 32-bit value
# map onto two 16-bit Modbus registers [word0, word1].
# BIG (ABCD):       word0=AB  word1=CD
# LITTLE (DCBA):    word0=DC  word1=BA
# BYTE_SWAP (BADC): word0=BA  word1=DC
# WORD_SWAP (CDAB): word0=CD  word1=AB

def _split_32(packed_bytes: bytes, endianness: str) -> tuple[int, int]:
    """Convert 4 packed bytes (big-endian order A,B,C,D) to two 16-bit words."""
    A, B, C, D = packed_bytes
    if endianness == 'BIG':
        return (A << 8) | B, (C << 8) | D
    if endianness == 'LITTLE':
        return (D << 8) | C, (B << 8) | A
    if endianness == 'BYTE_SWAP':
        return (B << 8) | A, (D << 8) | C
    if endianness == 'WORD_SWAP':
        return (C << 8) | D, (A << 8) | B
    raise ValueError(f"Unknown endianness: {endianness!r}")


def _merge_32(word0: int, word1: int, endianness: str) -> bytes:
    """Reconstruct 4 bytes (A,B,C,D) from two 16-bit words."""
    if endianness == 'BIG':
        A = (word0 >> 8) & 0xFF
        B = word0 & 0xFF
        C = (word1 >> 8) & 0xFF
        D = word1 & 0xFF
    elif endianness == 'LITTLE':
        D = (word0 >> 8) & 0xFF
        C = word0 & 0xFF
        B = (word1 >> 8) & 0xFF
        A = word1 & 0xFF
    elif endianness == 'BYTE_SWAP':
        B = (word0 >> 8) & 0xFF
        A = word0 & 0xFF
        D = (word1 >> 8) & 0xFF
        C = word1 & 0xFF
    elif endianness == 'WORD_SWAP':
        C = (word0 >> 8) & 0xFF
        D = word0 & 0xFF
        A = (word1 >> 8) & 0xFF
        B = word1 & 0xFF
    else:
        raise ValueError(f"Unknown endianness: {endianness!r}")
    return bytes([A, B, C, D])


# ── Float32 ──────────────────────────────────────────────────────────────────

def encode_float32(value: float, endianness: str) -> tuple[int, int]:
    """Encode a float32 value into two 16-bit Modbus registers using the specified endianness."""
    return _split_32(struct.pack('>f', value), endianness)

def decode_float32(word0: int, word1: int, endianness: str) -> float:
    """Decode two 16-bit Modbus registers into a float32 value using the specified endianness."""
    return struct.unpack('>f', _merge_32(word0, word1, endianness))[0]


# ── Int32 (signed) ────────────────────────────────────────────────────────────

def encode_int32(value: int, endianness: str) -> tuple[int, int]:
    """Encode a signed 32-bit integer into two 16-bit Modbus registers."""
    return _split_32(struct.pack('>i', value), endianness)

def decode_int32(word0: int, word1: int, endianness: str) -> int:
    """Decode two 16-bit Modbus registers into a signed 32-bit integer."""
    return struct.unpack('>i', _merge_32(word0, word1, endianness))[0]


# ── UInt32 (unsigned) ─────────────────────────────────────────────────────────

def encode_uint32(value: int, endianness: str) -> tuple[int, int]:
    """Encode an unsigned 32-bit integer into two 16-bit Modbus registers."""
    return _split_32(struct.pack('>I', value), endianness)

def decode_uint32(word0: int, word1: int, endianness: str) -> int:
    """Decode two 16-bit Modbus registers into an unsigned 32-bit integer."""
    return struct.unpack('>I', _merge_32(word0, word1, endianness))[0]


# ── Int16 (signed) ────────────────────────────────────────────────────────────

def encode_int16(value: int) -> int:
    """Encode a signed 16-bit integer into an unsigned 16-bit Modbus register value."""
    return struct.unpack('>H', struct.pack('>h', value))[0]

def decode_int16(word: int) -> int:
    """Decode an unsigned 16-bit Modbus register value into a signed 16-bit integer."""
    return struct.unpack('>h', struct.pack('>H', word & 0xFFFF))[0]


# ── UInt16 (unsigned) ─────────────────────────────────────────────────────────

def encode_uint16(value: int) -> int:
    """Encode an unsigned 16-bit integer into a Modbus register value.

    Raises ValueError if value is outside the valid UInt16 range [0, 65535].
    """
    if not (0 <= value <= 65535):
        raise ValueError(f"UInt16 value out of range: {value}")
    return value & 0xFFFF

def decode_uint16(word: int) -> int:
    """Decode a Modbus register value into an unsigned 16-bit integer (identity, masked to 16 bits)."""
    return word & 0xFFFF
