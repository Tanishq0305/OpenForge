
import pytest
from datetime import datetime, timedelta, timezone

from adapters.canopen.canopen_handler import CANopenHandler
from core.network.frame_processor import CANFrameProcessor
from adapters.canopen.message_handler import HeartbeatProcessor
from core.network.node_registry import NodeRegistry, NMTState
from core.monitoring.heartbeat_monitor import (
    HeartbeatMonitor,
    HeartbeatStatus,
)
from simulator.canopen_node import VirtualCANopenNode
from simulator.network import CANopenNetworkSimulator


@pytest.fixture
def network_setup():
    registry = NodeRegistry()
    monitor = HeartbeatMonitor(registry)

    heartbeat_processor = HeartbeatProcessor(registry)
    canopen_handler = CANopenHandler(heartbeat_processor)

    processor = CANFrameProcessor()
    processor.register_handler(canopen_handler)

    network = CANopenNetworkSimulator(processor)

    start = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)

    return registry, monitor, network, start

def test_network_processes_node_heartbeat(network_setup):
    registry, _, network, now = network_setup

    network.add_node(VirtualCANopenNode(1))

    frames = network.step(now)

    assert len(frames) == 1
    assert frames[0].can_id == 0x701
    assert registry.get_node(1).state == NMTState.OPERATIONAL


def test_network_generates_heartbeat_at_interval(network_setup):
    _, _, network, now = network_setup

    network.add_node(
        VirtualCANopenNode(
            1,
            heartbeat_interval=timedelta(seconds=1),
        )
    )

    assert len(network.step(now)) == 1
    assert len(network.step(now + timedelta(milliseconds=500))) == 0
    assert len(network.step(now + timedelta(seconds=1))) == 1


def test_network_supports_multiple_nodes(network_setup):
    registry, _, network, now = network_setup

    network.add_node(VirtualCANopenNode(1))
    network.add_node(VirtualCANopenNode(2, NMTState.PRE_OPERATIONAL))
    network.add_node(VirtualCANopenNode(3, NMTState.STOPPED))

    frames = network.step(now)

    assert len(frames) == 3
    assert len(registry.get_all_nodes()) == 3
    assert registry.get_node(2).state == NMTState.PRE_OPERATIONAL
    assert registry.get_node(3).state == NMTState.STOPPED


def test_stopped_node_causes_heartbeat_timeout(network_setup):
    _, monitor, network, now = network_setup

    node = VirtualCANopenNode(
        1,
        heartbeat_interval=timedelta(seconds=1),
    )

    network.add_node(node)
    monitor.set_timeout(1, timedelta(seconds=2))

    network.step(now)

    assert monitor.get_status(1, now) == HeartbeatStatus.ONLINE

    node.stop()

    later = now + timedelta(seconds=3)
    network.step(later)

    assert monitor.get_status(1, later) == HeartbeatStatus.OFFLINE


def test_resumed_node_recovers(network_setup):
    _, monitor, network, now = network_setup

    node = VirtualCANopenNode(
        1,
        heartbeat_interval=timedelta(seconds=1),
    )

    network.add_node(node)
    monitor.set_timeout(1, timedelta(seconds=2))

    network.step(now)
    node.stop()

    offline_time = now + timedelta(seconds=3)
    network.step(offline_time)

    assert monitor.get_status(1, offline_time) == HeartbeatStatus.OFFLINE

    node.resume()

    recovery_time = offline_time + timedelta(seconds=1)
    network.step(recovery_time)

    assert monitor.get_status(1, recovery_time) == HeartbeatStatus.ONLINE


def test_duplicate_node_registration_is_rejected(network_setup):
    _, _, network, _ = network_setup

    network.add_node(VirtualCANopenNode(1))

    with pytest.raises(ValueError):
        network.add_node(VirtualCANopenNode(1))


def test_invalid_node_object_is_rejected(network_setup):
    _, _, network, _ = network_setup

    with pytest.raises(TypeError):
        network.add_node("not a CANopen node")


def test_naive_simulation_timestamp_is_rejected(network_setup):
    _, _, network, _ = network_setup

    naive_time = datetime(2026, 11, 29, 12, 0)

    with pytest.raises(ValueError):
        network.step(naive_time)
