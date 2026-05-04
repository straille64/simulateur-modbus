import struct
import pytest


class TestFloat32:
    # IEEE 754 for 1.0: bytes 0x3F 0x80 0x00 0x00 => A=0x3F, B=0x80, C=0x00, D=0x00
    def test_encode_big_endian(self):
        from data_manager import encode_float32
        w0, w1 = encode_float32(1.0, 'BIG')
        assert w0 == 0x3F80
        assert w1 == 0x0000

    def test_encode_little_endian(self):
        from data_manager import encode_float32
        w0, w1 = encode_float32(1.0, 'LITTLE')
        # DCBA: w0=DC=0x0000, w1=BA=0x803F
        assert w0 == 0x0000
        assert w1 == 0x803F

    def test_encode_byte_swap(self):
        from data_manager import encode_float32
        w0, w1 = encode_float32(1.0, 'BYTE_SWAP')
        # BADC: w0=BA=0x803F, w1=DC=0x0000
        assert w0 == 0x803F
        assert w1 == 0x0000

    def test_encode_word_swap(self):
        from data_manager import encode_float32
        w0, w1 = encode_float32(1.0, 'WORD_SWAP')
        # CDAB: w0=CD=0x0000, w1=AB=0x3F80
        assert w0 == 0x0000
        assert w1 == 0x3F80

    def test_roundtrip_big(self):
        from data_manager import encode_float32, decode_float32
        w0, w1 = encode_float32(3.14, 'BIG')
        assert abs(decode_float32(w0, w1, 'BIG') - 3.14) < 1e-5

    def test_roundtrip_little(self):
        from data_manager import encode_float32, decode_float32
        w0, w1 = encode_float32(3.14, 'LITTLE')
        assert abs(decode_float32(w0, w1, 'LITTLE') - 3.14) < 1e-5

    def test_roundtrip_byte_swap(self):
        from data_manager import encode_float32, decode_float32
        w0, w1 = encode_float32(3.14, 'BYTE_SWAP')
        assert abs(decode_float32(w0, w1, 'BYTE_SWAP') - 3.14) < 1e-5

    def test_roundtrip_word_swap(self):
        from data_manager import encode_float32, decode_float32
        w0, w1 = encode_float32(3.14, 'WORD_SWAP')
        assert abs(decode_float32(w0, w1, 'WORD_SWAP') - 3.14) < 1e-5


class TestInt32:
    def test_encode_decode_big(self):
        from data_manager import encode_int32, decode_int32
        w0, w1 = encode_int32(-123456, 'BIG')
        assert decode_int32(w0, w1, 'BIG') == -123456

    def test_encode_decode_little(self):
        from data_manager import encode_int32, decode_int32
        w0, w1 = encode_int32(-123456, 'LITTLE')
        assert decode_int32(w0, w1, 'LITTLE') == -123456

    def test_encode_decode_byte_swap(self):
        from data_manager import encode_int32, decode_int32
        w0, w1 = encode_int32(100000, 'BYTE_SWAP')
        assert decode_int32(w0, w1, 'BYTE_SWAP') == 100000

    def test_encode_decode_word_swap(self):
        from data_manager import encode_int32, decode_int32
        w0, w1 = encode_int32(100000, 'WORD_SWAP')
        assert decode_int32(w0, w1, 'WORD_SWAP') == 100000


class TestUInt32:
    def test_roundtrip_all_modes(self):
        from data_manager import encode_uint32, decode_uint32
        for mode in ('BIG', 'LITTLE', 'BYTE_SWAP', 'WORD_SWAP'):
            w0, w1 = encode_uint32(300000, mode)
            assert decode_uint32(w0, w1, mode) == 300000, f"Failed for {mode}"


class TestInt16:
    def test_negative(self):
        from data_manager import encode_int16, decode_int16
        assert encode_int16(-1) == 0xFFFF
        assert decode_int16(0xFFFF) == -1

    def test_positive(self):
        from data_manager import encode_int16, decode_int16
        assert encode_int16(32767) == 0x7FFF
        assert decode_int16(0x7FFF) == 32767


class TestUInt16:
    def test_max(self):
        from data_manager import encode_uint16, decode_uint16
        assert encode_uint16(65535) == 0xFFFF
        assert decode_uint16(0xFFFF) == 65535

    def test_zero(self):
        from data_manager import encode_uint16, decode_uint16
        assert encode_uint16(0) == 0
        assert decode_uint16(0) == 0

    def test_out_of_range_raises(self):
        from data_manager import encode_uint16
        with pytest.raises(ValueError):
            encode_uint16(65536)
        with pytest.raises(ValueError):
            encode_uint16(-1)
