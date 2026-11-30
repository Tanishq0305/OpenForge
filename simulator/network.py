
from datetime import datetime, timezone

from core.network.can_frame import CANFrame
from core.network.frame_processor import CANFrameProcessor
from simulator.canopen_node import VirtualCANopenNode
from simulator.virtual_can_bus import VirtualCANBus


class CANopenNetworkSimulator:
    """Coordinates virtual CANopen nodes and their heartbeat messages."""

    def __init__(
        self,
        processor: CANFrameProcessor,
        bus: VirtualCANBus | None = None,
    ):
        self._processor = processor
        self._bus = bus if bus is not None else VirtualCANBus()

        self._nodes: dict[int, VirtualCANopenNode] = {}
        self._last_sent: dict[int, datetime] = {}

        self._processing_results = []

    def add_node(self, node: VirtualCANopenNode) -> None:
        if not isinstance(node, VirtualCANopenNode):
            raise TypeError("Expected a VirtualCANopenNode instance.")

        if node.node_id in self._nodes:
            raise ValueError(f"Node {node.node_id} is already registered.")

        self._nodes[node.node_id] = node

    def get_node(self, node_id: int) -> VirtualCANopenNode | None:
        return self._nodes.get(node_id)

    def step(self, now: datetime | None = None) -> list[CANFrame]:
        """Generate and process all heartbeats due at the given time."""

        if now is None:
            now = datetime.now(timezone.utc)

        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("Simulation timestamp must include a timezone.")

        generated_frames: list[CANFrame] = []

        for node_id, node in self._nodes.items():
            if not node.enabled:
                continue

            last_sent = self._last_sent.get(node_id)

            if last_sent is not None:
                elapsed = now - last_sent

                if elapsed < node.heartbeat_interval:
                    continue

            frame = node.generate_heartbeat(timestamp=now)

            self._bus.publish(frame)
            self._last_sent[node_id] = now
            generated_frames.append(frame)

        while True:
            received_frame = self._bus.receive()

            if received_frame is None:
                break

            result = self._processor.process(received_frame)
            self._processing_results.append(result)

        return generated_frames

    def get_processing_results(self):
        """Return the results of frames processed during simulation."""
        return list(self._processing_results)
