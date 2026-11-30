from datetime import datetime, timedelta

from core.network.can_frame import CANFrame
from core.network.node_registry import NMTState


HEARTBEAT_COB_ID_BASE = 0x700

HEARTBEAT_STATE_BYTES = {
    NMTState.STOPPED: 0x04,
    NMTState.OPERATIONAL: 0x05,
    NMTState.PRE_OPERATIONAL: 0x7F,
}


class VirtualCANopenNode:
    """Simulates a CANopen node that produces heartbeat frames."""

    def __init__(
        self,
        node_id: int,
        state: NMTState = NMTState.OPERATIONAL,
        heartbeat_interval: timedelta = timedelta(seconds=1),
    ):
        if not isinstance(node_id, int) or isinstance(node_id, bool):
            raise TypeError("Node ID must be an integer.")

        if not 1 <= node_id <= 127:
            raise ValueError("Node ID must be between 1 and 127.")

        if state not in HEARTBEAT_STATE_BYTES:
            raise ValueError("Invalid NMT state for a virtual node.")

        if not isinstance(heartbeat_interval, timedelta):
            raise TypeError("Heartbeat interval must be a timedelta.")

        if heartbeat_interval <= timedelta(0):
            raise ValueError("Heartbeat interval must be greater than zero.")

        self.node_id = node_id
        self.state = state
        self.heartbeat_interval = heartbeat_interval
        self.enabled = True

    @property
    def cob_id(self) -> int:
        return HEARTBEAT_COB_ID_BASE + self.node_id

    def generate_heartbeat(
        self,
        timestamp: datetime | None = None,
    ) -> CANFrame:
        """Generate one standard Classical CAN heartbeat frame."""

        if not self.enabled:
            raise RuntimeError("This virtual node is disabled.")

        state_byte = HEARTBEAT_STATE_BYTES[self.state]

        return CANFrame(
            can_id=self.cob_id,
            data=bytes([state_byte]),
            is_extended=False,
            is_fd=False,
            timestamp=timestamp,
            interface="virtual",
        )

    def set_state(self, state: NMTState) -> None:
        if state not in HEARTBEAT_STATE_BYTES:
            raise ValueError("Invalid NMT state for a virtual node.")

        self.state = state

    def stop(self) -> None:
        """Stop producing heartbeat frames."""
        self.enabled = False

    def resume(self) -> None:
        """Resume producing heartbeat frames."""
        self.enabled = True
