
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum


class NMTState(Enum):
    UNKNOWN = "unknown"
    BOOT_UP = "boot-up"
    OPERATIONAL = "operational"
    PRE_OPERATIONAL = "pre-operational"
    STOPPED = "stopped"


@dataclass
class NodeRecord:
    node_id: int
    state: NMTState = NMTState.UNKNOWN
    last_heartbeat: datetime | None = None


class NodeRegistry:
    """Maintains records of CANopen nodes observed on the network."""

    def __init__(self):
        self._nodes: dict[int, NodeRecord] = {}

    @staticmethod
    def _validate_node_id(node_id: int) -> None:
        if not isinstance(node_id, int) or isinstance(node_id, bool):
            raise TypeError("Node ID must be an integer.")

        if not 1 <= node_id <= 127:
            raise ValueError("CANopen Node ID must be between 1 and 127.")

    def update_heartbeat(
        self,
        node_id: int,
        state: NMTState,
        received_at: datetime | None = None,
    ) -> NodeRecord:
        self._validate_node_id(node_id)

        if not isinstance(state, NMTState):
            raise TypeError("State must be an NMTState value.")

        if received_at is None:
            received_at = datetime.now(timezone.utc)

        if received_at.tzinfo is None:
            raise ValueError("Heartbeat timestamp must include a timezone.")

        node = self._nodes.get(node_id)

        if node is None:
            node = NodeRecord(node_id=node_id)
            self._nodes[node_id] = node

        node.state = state
        node.last_heartbeat = received_at

        return node

    def get_node(self, node_id: int) -> NodeRecord | None:
        self._validate_node_id(node_id)
        return self._nodes.get(node_id)

    def get_all_nodes(self) -> list[NodeRecord]:
        return list(self._nodes.values())

    def remove_node(self, node_id: int) -> bool:
        self._validate_node_id(node_id)
        return self._nodes.pop(node_id, None) is not None
