
import socket
import struct
from datetime import datetime, timezone

from core.network.can_frame import CANFrame
from core.network.can_frame_error import CANFrameError
from core.network.can_interface import CANInterface


# Linux SocketCAN constants
CAN_RAW = 1

CAN_EFF_FLAG = 0x80000000
CAN_RTR_FLAG = 0x40000000
CAN_ERR_FLAG = 0x20000000

CAN_SFF_MASK = 0x000007FF
CAN_EFF_MASK = 0x1FFFFFFF

# Linux Classical CAN frame structure
CAN_FRAME_FORMAT = "=IB3x8s"
CAN_FRAME_SIZE = struct.calcsize(CAN_FRAME_FORMAT)


class SocketCANInterface(CANInterface):
    """Linux SocketCAN implementation of CANInterface."""
    def __init__(self, interface: str = "vcan0"):
        if not isinstance(interface, str):
            raise TypeError("Interface name must be a string.")

        if not interface.strip():
            raise ValueError("Interface name must be a non-empty string.")

        if len(interface.encode("utf-8")) > 15:
            raise ValueError("Interface name cannot exceed 15 bytes.")

        self._interface = interface
        self._socket: socket.socket | None = None

    @property
    def interface(self) -> str:
        return self._interface

    @property
    def is_open(self) -> bool:
        return self._socket is not None

    def open(self) -> None:
        if self._socket is not None:
            raise RuntimeError("CAN interface is already open.")

        can_socket = socket.socket(
            socket.PF_CAN,
            socket.SOCK_RAW,
            CAN_RAW,
        )

        try:
            can_socket.bind((self._interface,))
            can_socket.setblocking(False)
        except BaseException as setup_error:
            self._socket = None

            try:
                can_socket.close()
            except BaseException as cleanup_error:
                raise setup_error from cleanup_error

            raise

        self._socket = can_socket

    def receive(self) -> CANFrame | None:
        if self._socket is None:
            raise RuntimeError("CAN interface is not open.")

        try:
            packet = self._socket.recv(CAN_FRAME_SIZE)
        except BlockingIOError:
            return None

        if len(packet) != CAN_FRAME_SIZE:
            raise CANFrameError("Invalid Classical CAN frame size.")

        can_id_raw, dlc, data = struct.unpack(
            CAN_FRAME_FORMAT,
            packet,
        )

        if dlc > 8:
            raise CANFrameError("Invalid Classical CAN payload length.")

        if can_id_raw & CAN_ERR_FLAG:
            raise CANFrameError("CAN error frames are not supported.")

        if can_id_raw & CAN_RTR_FLAG:
            raise CANFrameError(
                "Remote transmission request frames are not supported."
            )

        is_extended = bool(can_id_raw & CAN_EFF_FLAG)

        if is_extended:
            can_id = can_id_raw & CAN_EFF_MASK
        else:
            can_id = can_id_raw & CAN_SFF_MASK

        payload = data[:dlc]

        return CANFrame(
            can_id=can_id,
            data=payload,
            is_extended=is_extended,
            is_fd=False,
            timestamp=datetime.now(timezone.utc),
            interface=self._interface,
        )

    def send(self, frame: CANFrame) -> None:
        if self._socket is None:
            raise RuntimeError("CAN interface is not open.")

        if not isinstance(frame, CANFrame):
            raise TypeError("Expected a CANFrame instance.")

        if frame.is_fd:
            raise ValueError("CAN FD transmission is not supported yet.")

        # Construct the Linux CAN identifier and flags.
        can_id = frame.can_id

        if frame.is_extended:
            can_id |= CAN_EFF_FLAG

        # Pad the payload to the fixed 8-byte Linux Classical CAN structure.
        padded_data = frame.data.ljust(8, b"\x00")

        packet = struct.pack(
            CAN_FRAME_FORMAT,
            can_id,
            len(frame.data),
            padded_data,
        )

        bytes_sent = self._socket.send(packet)

        if bytes_sent != CAN_FRAME_SIZE:
            raise OSError("Incomplete CAN frame transmission.")

    def close(self) -> None:
        if self._socket is None:
            return

        self._socket.close()
        self._socket = None
