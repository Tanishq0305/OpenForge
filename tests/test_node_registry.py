
import pytest
from datetime import datetime, timezone

from core.network.node_registry import NodeRegistry, NMTState


def test_register_new_node():
    registry = NodeRegistry()

    node = registry.update_heartbeat(1, NMTState.OPERATIONAL)

    assert node.node_id == 1
    assert node.state == NMTState.OPERATIONAL
    assert node.last_heartbeat is not None


def test_update_existing_node():
    registry = NodeRegistry()

    registry.update_heartbeat(1, NMTState.PRE_OPERATIONAL)
    node = registry.update_heartbeat(1, NMTState.OPERATIONAL)

    assert len(registry.get_all_nodes()) == 1
    assert node.state == NMTState.OPERATIONAL


def test_get_unknown_node():
    registry = NodeRegistry()

    assert registry.get_node(10) is None


def test_invalid_node_id():
    registry = NodeRegistry()

    with pytest.raises(ValueError):
        registry.update_heartbeat(128, NMTState.OPERATIONAL)


def test_node_id_zero_is_invalid():
    registry = NodeRegistry()

    with pytest.raises(ValueError):
        registry.update_heartbeat(0, NMTState.OPERATIONAL)


def test_boolean_node_id_is_invalid():
    registry = NodeRegistry()

    with pytest.raises(TypeError):
        registry.update_heartbeat(True, NMTState.OPERATIONAL)


def test_remove_node():
    registry = NodeRegistry()

    registry.update_heartbeat(5, NMTState.OPERATIONAL)

    assert registry.remove_node(5) is True
    assert registry.get_node(5) is None
    assert registry.remove_node(5) is False


def test_custom_heartbeat_timestamp():
    registry = NodeRegistry()
    timestamp = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)

    node = registry.update_heartbeat(
        2, NMTState.OPERATIONAL, received_at=timestamp
    )

    assert node.last_heartbeat == timestamp


def test_timezone_naive_timestamp_is_rejected():
    registry = NodeRegistry()
    timestamp = datetime(2026, 11, 29, 12, 0)

    with pytest.raises(ValueError):
        registry.update_heartbeat(
            2, NMTState.OPERATIONAL, received_at=timestamp
        )
