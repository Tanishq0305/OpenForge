
from datetime import datetime

from adapters.canopen.heartbeat import HeartbeatParser, HeartbeatMessage
from core.network.node_registry import NodeRegistry


class HeartbeatProcessor:
    """Processes CANopen heartbeat frames and updates the node registry."""

    def __init__(self, registry: NodeRegistry):
        self._registry = registry

    def process(
        self,
        cob_id: int,
        data: bytes,
        received_at: datetime | None = None,
    ) -> HeartbeatMessage:
        message = HeartbeatParser.parse(cob_id, data)

        self._registry.update_heartbeat(
            node_id=message.node_id,
            state=message.state,
            received_at=received_at,
        )

        return message
