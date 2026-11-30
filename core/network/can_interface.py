from abc import ABC, abstractmethod

from core.network.can_frame import CANFrame


class CANInterface(ABC):
    """Common interface for CAN communication adapters."""

    @abstractmethod
    def open(self) -> None:
        """Initialize the CAN interface."""
        pass

    @abstractmethod
    def receive(self) -> CANFrame | None:
        """Receive a CAN frame, or return None if unavailable."""
        pass

    @abstractmethod
    def send(self, frame: CANFrame) -> None:
        """Transmit a CAN frame."""
        pass

    @abstractmethod
    def close(self) -> None:
        """Release CAN interface resources."""
        pass
