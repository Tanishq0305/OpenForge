from abc import ABC, abstractmethod

from core.network.can_frame import CANFrame


class CANProtocolHandler(ABC):
    """Base contract for industrial communication protocol handlers."""

    @abstractmethod
    def can_handle(self, frame: CANFrame) -> bool:
        """Return True if this handler recognizes the frame."""
        pass

    @abstractmethod
    def handle(self, frame: CANFrame) -> object:
        """Process a frame supported by this handler."""
        pass
