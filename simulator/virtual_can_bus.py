
from collections import deque

from core.network.can_frame import CANFrame


class VirtualCANBus:
    """In-memory CAN bus used for software network simulation."""

    def __init__(self):
        self._receive_queue: deque[CANFrame] = deque()

    def publish(self, frame: CANFrame) -> None:
        """Publish a CAN frame onto the virtual bus."""

        if not isinstance(frame, CANFrame):
            raise TypeError("Expected a CANFrame instance.")

        self._receive_queue.append(frame)

    def receive(self) -> CANFrame | None:
        """Retrieve the next available frame from the bus."""

        if not self._receive_queue:
            return None

        return self._receive_queue.popleft()

    @property
    def pending_frames(self) -> int:
        """Return the number of frames waiting to be received."""

        return len(self._receive_queue)
