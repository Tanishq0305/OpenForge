from dataclasses import dataclass
from enum import Enum

from core.network.can_frame import CANFrame


class ProcessingStatus(Enum):
    PROCESSED = "processed"
    UNSUPPORTED = "unsupported"
    REJECTED = "rejected"


@dataclass(frozen=True)
class ProcessingResult:
    frame: CANFrame
    status: ProcessingStatus
    handler: str | None = None
    message: str | None = None
    payload: object | None = None
