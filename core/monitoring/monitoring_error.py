from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum


class MonitoringErrorCategory(Enum):
    FRAME = "frame"
    TRANSPORT = "transport"
    PROCESSING = "processing"


@dataclass(frozen=True)
class MonitoringError:
    """Immutable record of an error observed by the monitoring engine."""

    category: MonitoringErrorCategory
    message: str
    exception: Exception
    timestamp: datetime

    def __post_init__(self) -> None:
        if not isinstance(self.category, MonitoringErrorCategory):
            raise TypeError("Category must be a MonitoringErrorCategory value.")

        if not isinstance(self.message, str):
            raise TypeError("Message must be a string.")

        if not isinstance(self.exception, Exception):
            raise TypeError("Exception must be an Exception instance.")

        if not isinstance(self.timestamp, datetime):
            raise TypeError("Timestamp must be a datetime value.")

        if self.timestamp.tzinfo is None or self.timestamp.utcoffset() is None:
            raise ValueError("Timestamp must be timezone-aware.")

        object.__setattr__(
            self,
            "timestamp",
            self.timestamp.astimezone(timezone.utc),
        )
