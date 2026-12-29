
import pytest

import struct

from core.network.can_frame import CANFrame
from core.network.can_frame_error import CANFrameError
from adapters.socketcan.socketcan_interface import (
    CAN_EFF_FLAG,
    CAN_RTR_FLAG,
    CAN_ERR_FLAG,
    CAN_FRAME_FORMAT,
    CAN_FRAME_SIZE,
)

from adapters.socketcan.socketcan_interface import SocketCANInterface


class FakeSocket:
    """Simulates a Linux CAN socket for unit testing."""

    def __init__(self):
        self.bound_interface = None
        self.blocking = True
        self.closed = False
        self.packet = None
        self.sent_packet = None
        self.bind_error = None
        self.close_error = None
        self.send_result = None

    def bind(self, address):
        if self.bind_error is not None:
            raise self.bind_error

        self.bound_interface = address

    def send(self, packet):
        self.sent_packet = packet

        if self.send_result is not None:
            return self.send_result

        return len(packet)

    def setblocking(self, flag):
        self.blocking = flag

    def recv(self, size):
        if self.packet is None:
            raise BlockingIOError()
        return self.packet

    def close(self):
        self.closed = True

        if self.close_error is not None:
            raise self.close_error

@pytest.fixture
def fake_socket(monkeypatch):
    fake = FakeSocket()

    def create_socket(*args):
        return fake

    monkeypatch.setattr(
        "adapters.socketcan.socketcan_interface.socket.socket",
        create_socket,
    )

    return fake


def test_default_interface():
    can = SocketCANInterface()

    assert can.interface == "vcan0"
    assert can.is_open is False


def test_custom_interface():
    can = SocketCANInterface("can0")

    assert can.interface == "can0"


def test_reject_empty_interface():
    with pytest.raises(ValueError):
        SocketCANInterface("")


def test_reject_whitespace_interface():
    with pytest.raises(ValueError):
        SocketCANInterface("   ")


def test_open_interface(fake_socket):
    can = SocketCANInterface()

    can.open()

    assert can.is_open is True
    assert fake_socket.bound_interface == ("vcan0",)
    assert fake_socket.blocking is False


def test_prevent_duplicate_open(fake_socket):
    can = SocketCANInterface()

    can.open()

    with pytest.raises(RuntimeError):
        can.open()


def test_close_interface(fake_socket):
    can = SocketCANInterface()

    can.open()
    can.close()

    assert can.is_open is False
    assert fake_socket.closed is True


def test_close_already_closed_interface():
    can = SocketCANInterface()

    can.close()

    assert can.is_open is False


def test_receive_without_open_interface():
    can = SocketCANInterface()

    with pytest.raises(RuntimeError):
        can.receive()


def test_send_without_open_interface():
    can = SocketCANInterface()

    with pytest.raises(RuntimeError):
        can.send(None)

def test_receive_standard_can_frame(fake_socket):
    fake_socket.packet = struct.pack(
        CAN_FRAME_FORMAT,
        0x123,
        4,
        bytes.fromhex("11223344").ljust(8, b"\x00"),
    )

    can = SocketCANInterface()
    can.open()

    frame = can.receive()

    assert frame.can_id == 0x123
    assert frame.data == bytes.fromhex("11223344")
    assert frame.is_extended is False
    assert frame.is_fd is False
    assert frame.interface == "vcan0"

    can.close()


def test_receive_extended_can_frame(fake_socket):
    extended_id = 0x12345678

    fake_socket.packet = struct.pack(
        CAN_FRAME_FORMAT,
        extended_id | CAN_EFF_FLAG,
        2,
        bytes.fromhex("AABB").ljust(8, b"\x00"),
    )

    can = SocketCANInterface()
    can.open()

    frame = can.receive()

    assert frame.can_id == extended_id
    assert frame.data == bytes.fromhex("AABB")
    assert frame.is_extended is True

    can.close()


def test_receive_returns_none_when_no_frame_available(fake_socket):
    can = SocketCANInterface()
    can.open()

    assert can.receive() is None

    can.close()


def test_reject_received_rtr_frame(fake_socket):
    fake_socket.packet = struct.pack(
        CAN_FRAME_FORMAT,
        0x123 | CAN_RTR_FLAG,
        0,
        bytes(8),
    )

    can = SocketCANInterface()
    can.open()

    with pytest.raises(CANFrameError, match="Remote transmission"):
        can.receive()

    can.close()


def test_reject_received_error_frame(fake_socket):
    fake_socket.packet = struct.pack(
        CAN_FRAME_FORMAT,
        CAN_ERR_FLAG | 0x123,
        0,
        bytes(8),
    )

    can = SocketCANInterface()
    can.open()

    with pytest.raises(CANFrameError, match="error frames"):
        can.receive()

    can.close()


def test_send_standard_can_frame(fake_socket):
    can = SocketCANInterface()
    can.open()

    frame = CANFrame(
        can_id=0x456,
        data=bytes.fromhex("AABBCCDD"),
    )

    can.send(frame)

    can_id, dlc, data = struct.unpack(
        CAN_FRAME_FORMAT,
        fake_socket.sent_packet,
    )

    assert can_id == 0x456
    assert dlc == 4
    assert data == bytes.fromhex("AABBCCDD00000000")
    assert len(fake_socket.sent_packet) == CAN_FRAME_SIZE

    can.close()


def test_send_extended_can_frame(fake_socket):
    extended_id = 0x12345678

    can = SocketCANInterface()
    can.open()

    frame = CANFrame(
        can_id=extended_id,
        data=b"\x11",
        is_extended=True,
    )

    can.send(frame)

    can_id, dlc, data = struct.unpack(
        CAN_FRAME_FORMAT,
        fake_socket.sent_packet,
    )

    assert can_id == extended_id | CAN_EFF_FLAG
    assert dlc == 1
    assert data == b"\x11" + bytes(7)

    can.close()


def test_reject_can_fd_transmission(fake_socket):
    can = SocketCANInterface()
    can.open()

    frame = CANFrame(
        can_id=0x123,
        data=bytes(12),
        is_fd=True,
    )

    with pytest.raises(ValueError, match="CAN FD"):
        can.send(frame)

    can.close()


def test_open_closes_socket_when_binding_fails(fake_socket):
    bind_error = OSError("Interface not found")
    fake_socket.bind_error = bind_error

    can = SocketCANInterface()

    with pytest.raises(OSError, match="Interface not found") as exception_info:
        can.open()

    assert exception_info.value is bind_error
    assert fake_socket.closed is True
    assert can.is_open is False


def test_open_preserves_setup_error_when_socket_close_fails(fake_socket):
    setup_error = OSError("Interface setup failed")
    cleanup_error = OSError("Socket close failed")
    fake_socket.bind_error = setup_error
    fake_socket.close_error = cleanup_error
    can = SocketCANInterface()

    with pytest.raises(OSError, match="Interface setup failed") as exception_info:
        can.open()

    assert exception_info.value is setup_error
    assert exception_info.value.__cause__ is cleanup_error
    assert fake_socket.closed is True
    assert can.is_open is False


def test_reject_invalid_received_frame_size(fake_socket):
    fake_socket.packet = b"\x01\x02\x03"

    can = SocketCANInterface()
    can.open()

    with pytest.raises(CANFrameError, match="frame size"):
        can.receive()

    can.close()


def test_reject_invalid_received_dlc(fake_socket):
    fake_socket.packet = struct.pack(
        CAN_FRAME_FORMAT,
        0x123,
        9,
        bytes(8),
    )

    can = SocketCANInterface()
    can.open()

    with pytest.raises(CANFrameError, match="payload length"):
        can.receive()

    can.close()


def test_send_rejects_invalid_frame_type(fake_socket):
    can = SocketCANInterface()
    can.open()

    with pytest.raises(TypeError, match="CANFrame"):
        can.send("not a CAN frame")

    can.close()


def test_send_rejects_incomplete_transmission(fake_socket):
    fake_socket.send_result = CAN_FRAME_SIZE - 1

    can = SocketCANInterface()
    can.open()

    frame = CANFrame(
        can_id=0x123,
        data=b"\x01",
    )

    with pytest.raises(OSError, match="Incomplete"):
        can.send(frame)

    can.close()

def test_reject_non_string_interface():
    with pytest.raises(TypeError, match="must be a string"):
        SocketCANInterface(123)


def test_reject_overlong_interface_name():
    with pytest.raises(ValueError, match="15 bytes"):
        SocketCANInterface("this_interface_is_too_long")
