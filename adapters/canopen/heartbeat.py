
from dataclasses import dataclass

from core.network.node_registry import NMTState


HEARTBEAT_COB_ID_BASE = 0x700
MIN_NODE_ID = 1
MAX_NODE_ID = 127


@dataclass(frozen=True)
class HeartbeatMessage:
    node_id: int
    state: NMTState
    cob_id: int


class HeartbeatParser:
    """Parses standard CANopen heartbeat frames."""

    STATE_MAP = {
        0x00: NMTState.BOOT_UP,
        0x04: NMTState.STOPPED,
        0x05: NMTState.OPERATIONAL,
        0x7F: NMTState.PRE_OPERATIONAL,
    }

    @staticmethod
    def parse(cob_id: int, data: bytes) -> HeartbeatMessage:
        if not isinstance(cob_id, int) or isinstance(cob_id, bool):
            raise TypeError("COB-ID must be an integer.")

        if not HEARTBEAT_COB_ID_BASE + MIN_NODE_ID <= cob_id <= (
            HEARTBEAT_COB_ID_BASE + MAX_NODE_ID
        ):
            raise ValueError("Invalid CANopen heartbeat COB-ID.")

        if not isinstance(data, bytes):
            raise TypeError("Heartbeat data must be bytes.")

        if len(data) != 1:
            raise ValueError("Heartbeat frame must contain exactly 1 data byte.")

        node_id = cob_id - HEARTBEAT_COB_ID_BASE
        state_value = data[0]

        if state_value not in HeartbeatParser.STATE_MAP:
            raise ValueError(
                f"Unknown CANopen heartbeat state: 0x{state_value:02X}"
            )

        return HeartbeatMessage(
            node_id=node_id,
            state=HeartbeatParser.STATE_MAP[state_value],
            cob_id=cob_id,
        )
