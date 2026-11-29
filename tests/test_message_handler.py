
from datetime import datetime, timezone

from adapters.canopen.message_handler import HeartbeatProcessor
from core.network.node_registry import NodeRegistry, NMTState


def test_processor_updates_node_registry():
    registry = NodeRegistry()
    processor = HeartbeatProcessor(registry)

    timestamp = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)

    processor.process(
        cob_id=0x701,
        data=bytes([0x05]),
        received_at=timestamp,
    )

    node = registry.get_node(1)

    assert node is not None
    assert node.node_id == 1
    assert node.state == NMTState.OPERATIONAL
    assert node.last_heartbeat == timestamp


def test_processor_handles_bootup_message():
    registry = NodeRegistry()
    processor = HeartbeatProcessor(registry)

    processor.process(0x702, bytes([0x00]))

    node = registry.get_node(2)

    assert node is not None
    assert node.state == NMTState.BOOT_UP
    assert node.last_heartbeat is not None


def test_processor_updates_existing_node():
    registry = NodeRegistry()
    processor = HeartbeatProcessor(registry)

    processor.process(0x701, bytes([0x7F]))
    processor.process(0x701, bytes([0x05]))

    assert len(registry.get_all_nodes()) == 1
    assert registry.get_node(1).state == NMTState.OPERATIONAL
