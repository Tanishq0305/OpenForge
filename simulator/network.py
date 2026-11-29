
from datetime import datetime, timezone

from adapters.canopen.message_handler import HeartbeatProcessor
from simulator.canopen_node import VirtualCANopenNode, VirtualCANFrame


class CANopenNetworkSimulator:
    """Coordinates virtual CANopen nodes and their heartbeat messages."""

    def __init__(self, processor: HeartbeatProcessor):
        self._processor = processor
        self._nodes: dict[int, VirtualCANopenNode] = {}
        self._last_sent: dict[int, datetime] = {}

    def add_node(self, node: VirtualCANopenNode) -> None:
        if not isinstance(node, VirtualCANopenNode):
            raise TypeError("Expected a VirtualCANopenNode instance.")

        if node.node_id in self._nodes:
            raise ValueError(f"Node {node.node_id} is already registered.")

        self._nodes[node.node_id] = node

    def get_node(self, node_id: int) -> VirtualCANopenNode | None:
        return self._nodes.get(node_id)

    def step(self, now: datetime | None = None) -> list[VirtualCANFrame]:
        """Generate and process all heartbeats due at the given time."""

        if now is None:
            now = datetime.now(timezone.utc)

        if now.tzinfo is None:
            raise ValueError("Simulation timestamp must include a timezone.")

        generated_frames = []

        for node_id, node in self._nodes.items():
            if not node.enabled:
                continue

            last_sent = self._last_sent.get(node_id)

            if last_sent is not None:
                elapsed = now - last_sent

                if elapsed < node.heartbeat_interval:
                    continue

            frame = node.generate_heartbeat()

            self._processor.process(
                cob_id=frame.cob_id,
                data=frame.data,
                received_at=now,
            )

            self._last_sent[node_id] = now
            generated_frames.append(frame)

        return generated_frames
