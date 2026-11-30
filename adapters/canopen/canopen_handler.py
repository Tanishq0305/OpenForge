from adapters.canopen.heartbeat import (
    HEARTBEAT_COB_ID_BASE,
    MAX_NODE_ID,
    MIN_NODE_ID,
)
from adapters.canopen.message_handler import HeartbeatProcessor
from core.network.can_frame import CANFrame
from core.network.protocol_handler import CANProtocolHandler


class CANopenHandler(CANProtocolHandler):
    """Handles supported CANopen heartbeat frames."""

    def __init__(self, heartbeat_processor: HeartbeatProcessor):
        self._heartbeat_processor = heartbeat_processor

    def can_handle(self, frame: CANFrame) -> bool:
        if frame.is_extended or frame.is_fd:
            return False

        return (
            HEARTBEAT_COB_ID_BASE + MIN_NODE_ID
            <= frame.can_id
            <= HEARTBEAT_COB_ID_BASE + MAX_NODE_ID
        )

    def handle(self, frame: CANFrame):
        return self._heartbeat_processor.process(
            cob_id=frame.can_id,
            data=frame.data,
            received_at=frame.timestamp,
        )
