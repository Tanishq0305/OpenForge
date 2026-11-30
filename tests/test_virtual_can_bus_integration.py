
from datetime import datetime, timezone

from adapters.canopen.canopen_handler import CANopenHandler
from core.network.frame_processor import CANFrameProcessor
from adapters.canopen.message_handler import HeartbeatProcessor
from core.network.can_frame import CANFrame
from core.network.node_registry import NodeRegistry, NMTState
from simulator.canopen_node import VirtualCANopenNode
from simulator.network import CANopenNetworkSimulator
from simulator.virtual_can_bus import VirtualCANBus


def create_processor(registry):
    heartbeat_processor = HeartbeatProcessor(registry)
    canopen_handler = CANopenHandler(heartbeat_processor)

    processor = CANFrameProcessor()
    processor.register_handler(canopen_handler)

    return processor

class RecordingVirtualCANBus(VirtualCANBus):
    """Virtual bus that records published frames for testing."""

    def __init__(self):
        super().__init__()
        self.published_frames = []

    def publish(self, frame):
        self.published_frames.append(frame)
        super().publish(frame)


def test_simulator_accepts_custom_virtual_bus():
    registry = NodeRegistry()
    processor = create_processor(registry)
    bus = RecordingVirtualCANBus()

    network = CANopenNetworkSimulator(processor, bus)

    network.add_node(VirtualCANopenNode(1))
    network.step(datetime.now(timezone.utc))

    assert len(bus.published_frames) == 1
    assert registry.get_node(1).state == NMTState.OPERATIONAL


def test_simulator_routes_generated_frames_through_bus():
    registry = NodeRegistry()
    processor = create_processor(registry)
    bus = RecordingVirtualCANBus()

    network = CANopenNetworkSimulator(processor, bus)
    network.add_node(VirtualCANopenNode(1))

    frames = network.step(datetime.now(timezone.utc))

    assert len(frames) == 1
    assert bus.published_frames == frames
    assert registry.get_node(1) is not None


def test_simulator_processes_frames_published_on_bus():
    registry = NodeRegistry()
    processor = create_processor(registry)
    bus = VirtualCANBus()

    network = CANopenNetworkSimulator(processor, bus)

    frame = CANFrame(
        can_id=0x702,
        data=b"\x7F",
        timestamp=datetime.now(timezone.utc),
        interface="test",
    )

    bus.publish(frame)
    network.step()

    assert bus.pending_frames == 0
    assert registry.get_node(2) is not None
    assert registry.get_node(2).state == NMTState.PRE_OPERATIONAL


def test_simulator_creates_default_virtual_bus():
    registry = NodeRegistry()
    processor = create_processor(registry)

    network = CANopenNetworkSimulator(processor)
    network.add_node(VirtualCANopenNode(1))

    frames = network.step(datetime.now(timezone.utc))

    assert len(frames) == 1
    assert registry.get_node(1).state == NMTState.OPERATIONAL
