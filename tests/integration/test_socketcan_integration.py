import socket
import time
import pytest

from adapters.canopen.message_handler import HeartbeatProcessor
from adapters.canopen.canopen_handler import CANopenHandler
from core.network.frame_processor import CANFrameProcessor
from core.network.node_registry import NodeRegistry, NMTState
from core.network.processing_result import ProcessingStatus

from core.network.can_frame import CANFrame
from adapters.socketcan.socketcan_interface import SocketCANInterface


pytestmark = pytest.mark.skipif(
    not __import__("os").path.exists("/sys/class/net/vcan0"),
    reason="vcan0 interface is not available",
)


def receive_frame(interface, timeout=1.0):
    """Wait for a CAN frame without blocking indefinitely."""
    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:
        frame = interface.receive()

        if frame is not None:
            return frame

        time.sleep(0.001)

    return None


def test_socketcan_standard_frame_transmission():
    sender = SocketCANInterface("vcan0")
    receiver = SocketCANInterface("vcan0")

    try:
        sender.open()
        receiver.open()

        expected = CANFrame(
            can_id=0x123,
            data=bytes.fromhex("1122334455667788"),
        )

        sender.send(expected)
        received = receive_frame(receiver)

        assert received is not None
        assert received.can_id == expected.can_id
        assert received.data == expected.data
        assert received.is_extended is False
        assert received.interface == "vcan0"

    finally:
        sender.close()
        receiver.close()


def test_socketcan_extended_frame_transmission():
    sender = SocketCANInterface("vcan0")
    receiver = SocketCANInterface("vcan0")

    try:
        sender.open()
        receiver.open()

        expected = CANFrame(
            can_id=0x1234567,
            data=bytes.fromhex("AABBCCDD"),
            is_extended=True,
        )

        sender.send(expected)
        received = receive_frame(receiver)

        assert received is not None
        assert received.can_id == expected.can_id
        assert received.data == expected.data
        assert received.is_extended is True
        assert received.interface == "vcan0"

    finally:
        sender.close()
        receiver.close()

def test_socketcan_canopen_heartbeat_end_to_end():
    sender = SocketCANInterface("vcan0")
    receiver = SocketCANInterface("vcan0")

    registry = NodeRegistry()
    heartbeat_processor = HeartbeatProcessor(registry)
    canopen_handler = CANopenHandler(heartbeat_processor)

    frame_processor = CANFrameProcessor()
    frame_processor.register_handler(canopen_handler)

    try:
        sender.open()
        receiver.open()

        # Node 1 heartbeat: 0x701 is its heartbeat COB-ID.
        # 0x05 represents the OPERATIONAL state.
        heartbeat = CANFrame(
            can_id=0x701,
            data=bytes([0x05]),
        )

        sender.send(heartbeat)

        received = receive_frame(receiver)
        assert received is not None

        result = frame_processor.process(received)

        assert result.status == ProcessingStatus.PROCESSED
        assert result.handler == "CANopenHandler"

        node = registry.get_node(1)

        assert node is not None
        assert node.state == NMTState.OPERATIONAL
        assert node.last_heartbeat is not None

    finally:
        sender.close()
        receiver.close()
