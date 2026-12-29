from abc import ABC, abstractmethod

from core.network.can_frame import CANFrame


class CANInterface(ABC):
    """Common interface for CAN communication adapters.

    When used by ``MonitoringEngine.start()``, implementations must support
    ``open()`` running on the caller thread followed by ``receive()`` and
    ``close()`` on the worker thread. The engine does not call these methods
    concurrently; implementations must support this cross-thread handoff.
    """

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
