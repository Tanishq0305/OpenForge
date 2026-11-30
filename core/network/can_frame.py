from dataclasses import dataclass
from datetime import datetime, timezone


CAN_STANDARD_ID_MAX = 0x7FF
CAN_EXTENDED_ID_MAX = 0x1FFFFFFF

CAN_CLASSIC_MAX_DLC = 8
CAN_FD_MAX_DLC = 64

CAN_FD_VALID_LENGTHS = {
    0, 1, 2, 3, 4, 5, 6, 7, 8,
    12, 16, 20, 24, 32, 48, 64
}


@dataclass(frozen=True)
class CANFrame:
    """Represents a vendor-neutral CAN or CAN FD frame."""

    can_id: int
    data: bytes
    is_extended: bool = False
    is_fd: bool = False
    timestamp: datetime | None = None
    interface: str | None = None

    def __post_init__(self):

        if not isinstance(self.can_id, int) or isinstance(self.can_id, bool):
            raise TypeError("CAN ID must be an integer.")

        if not isinstance(self.data, bytes):
            raise TypeError("CAN payload must be bytes.")

        if not isinstance(self.is_extended, bool):
            raise TypeError("is_extended must be a boolean.")

        if not isinstance(self.is_fd, bool):
            raise TypeError("is_fd must be a boolean.")

        max_id = (
            CAN_EXTENDED_ID_MAX
            if self.is_extended
            else CAN_STANDARD_ID_MAX
        )

        if not 0 <= self.can_id <= max_id:
            raise ValueError("CAN ID is outside the permitted range.")

        payload_length = len(self.data)

        if self.is_fd:
            if payload_length not in CAN_FD_VALID_LENGTHS:
                raise ValueError("Invalid CAN FD payload length.")
        else:
            if payload_length > CAN_CLASSIC_MAX_DLC:
                raise ValueError(
                    "Classical CAN payload cannot exceed 8 bytes."
                )

        if self.timestamp is None:
            object.__setattr__(
                self,
                "timestamp",
                datetime.now(timezone.utc)
            )

        elif (
            not isinstance(self.timestamp, datetime)
            or self.timestamp.tzinfo is None
            or self.timestamp.utcoffset() is None
        ):
            raise ValueError("Timestamp must be timezone-aware.")

        if self.interface is not None:
            if not isinstance(self.interface, str) or not self.interface.strip():
                raise ValueError("Interface must be a non-empty string.")
