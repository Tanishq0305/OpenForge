from datetime import datetime, timezone

import pytest

from adapters.canopen.canopen_handler import CANopenHandler
from adapters.canopen.message_handler import HeartbeatProcessor
from core.network.can_frame import CANFrame
from core.network.frame_processor import CANFrameProcessor
from core.network.node_registry import NodeRegistry, NMTState
from core.network.processing_result import ProcessingStatus


@pytest.fixture
def setup_processor():
    registry = NodeRegistry()
    heartbeat_processor = HeartbeatProcessor(registry)
    canopen_handler = CANopenHandler(heartbeat_processor)

    processor = CANFrameProcessor()
    processor.register_handler(canopen_handler)

    return processor, registry, canopen_handler


def test_process_valid_heartbeat(setup_processor):
    processor, registry, _ = setup_processor

    timestamp = datetime.now(timezone.utc)

    frame = CANFrame(
        can_id=0x701,
        data=b"\x05",
        timestamp=timestamp,
    )

    result = processor.process(frame)

    assert result.status == ProcessingStatus.PROCESSED
    assert result.handler == "CANopenHandler"
    assert result.payload.node_id == 1

    node = registry.get_node(1)

    assert node is not None
    assert node.state == NMTState.OPERATIONAL
    assert node.last_heartbeat == timestamp


def test_unsupported_frame(setup_processor):
    processor, registry, _ = setup_processor

    frame = CANFrame(
        can_id=0x123,
        data=b"\x01",
    )

    result = processor.process(frame)

    assert result.status == ProcessingStatus.UNSUPPORTED
    assert registry.get_all_nodes() == []


def test_invalid_heartbeat_frame(setup_processor):
    processor, registry, _ = setup_processor

    frame = CANFrame(
        can_id=0x701,
        data=b"\x99",
    )

    result = processor.process(frame)

    assert result.status == ProcessingStatus.REJECTED
    assert result.handler == "CANopenHandler"
    assert "Unknown CANopen heartbeat state" in result.message
    assert registry.get_all_nodes() == []


def test_duplicate_handler_registration(setup_processor):
    processor, _, handler = setup_processor

    with pytest.raises(ValueError):
        processor.register_handler(handler)
