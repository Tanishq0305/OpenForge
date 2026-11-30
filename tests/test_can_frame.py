import pytest
from datetime import datetime, timezone

from core.network.can_frame import CANFrame


def test_create_classical_can_frame():
    frame = CANFrame(can_id=0x701, data=b"\x05")

    assert frame.can_id == 0x701
    assert frame.data == b"\x05"
    assert frame.is_fd is False
    assert frame.is_extended is False


def test_create_extended_can_frame():
    frame = CANFrame(
        can_id=0x1ABCDE,
        data=b"\x01",
        is_extended=True
    )

    assert frame.can_id == 0x1ABCDE
    assert frame.is_extended is True


def test_create_can_fd_frame():
    frame = CANFrame(
        can_id=0x701,
        data=bytes(64),
        is_fd=True
    )

    assert len(frame.data) == 64
    assert frame.is_fd is True


def test_reject_invalid_standard_can_id():
    with pytest.raises(ValueError):
        CANFrame(can_id=0x800, data=b"\x01")


def test_reject_invalid_extended_can_id():
    with pytest.raises(ValueError):
        CANFrame(
            can_id=0x20000000,
            data=b"\x01",
            is_extended=True
        )


def test_reject_classical_can_payload_over_8_bytes():
    with pytest.raises(ValueError):
        CANFrame(can_id=0x701, data=bytes(9))


def test_reject_invalid_can_fd_payload_length():
    with pytest.raises(ValueError):
        CANFrame(can_id=0x701, data=bytes(9), is_fd=True)


def test_reject_non_bytes_payload():
    with pytest.raises(TypeError):
        CANFrame(can_id=0x701, data=[1, 2, 3])


def test_reject_naive_timestamp():
    with pytest.raises(ValueError):
        CANFrame(
            can_id=0x701,
            data=b"\x05",
            timestamp=datetime.now()
        )


def test_reject_empty_interface_name():
    with pytest.raises(ValueError):
        CANFrame(
            can_id=0x701,
            data=b"\x05",
            interface=" "
        )


def test_frame_is_immutable():
    frame = CANFrame(can_id=0x701, data=b"\x05")

    with pytest.raises(AttributeError):
        frame.can_id = 0x702


def test_accept_valid_can_fd_payload_lengths():
    valid_lengths = [0, 1, 2, 3, 4, 5, 6, 7, 8,
                     12, 16, 20, 24, 32, 48, 64]

    for length in valid_lengths:
        frame = CANFrame(
            can_id=0x701,
            data=bytes(length),
            is_fd=True
        )

        assert len(frame.data) == length
