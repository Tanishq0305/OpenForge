
import pytest
from datetime import datetime, timedelta, timezone

from core.network.node_registry import NodeRegistry, NMTState
from core.monitoring.heartbeat_monitor import (
    HeartbeatMonitor,
    HeartbeatStatus,
)


@pytest.fixture
def monitor_setup():
    registry = NodeRegistry()
    monitor = HeartbeatMonitor(registry)

    timestamp = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)

    return registry, monitor, timestamp


def test_unknown_node(monitor_setup):
    _, monitor, now = monitor_setup

    assert monitor.get_status(1, now) == HeartbeatStatus.UNKNOWN


def test_node_without_timeout_is_unknown(monitor_setup):
    registry, monitor, now = monitor_setup

    registry.update_heartbeat(1, NMTState.OPERATIONAL, now)

    assert monitor.get_status(1, now) == HeartbeatStatus.UNKNOWN


def test_node_is_online_within_timeout(monitor_setup):
    registry, monitor, now = monitor_setup

    registry.update_heartbeat(1, NMTState.OPERATIONAL, now)
    monitor.set_timeout(1, timedelta(seconds=2))

    check_time = now + timedelta(seconds=1)

    assert monitor.get_status(1, check_time) == HeartbeatStatus.ONLINE


def test_node_is_offline_after_timeout(monitor_setup):
    registry, monitor, now = monitor_setup

    registry.update_heartbeat(1, NMTState.OPERATIONAL, now)
    monitor.set_timeout(1, timedelta(seconds=2))

    check_time = now + timedelta(seconds=3)

    assert monitor.get_status(1, check_time) == HeartbeatStatus.OFFLINE


def test_node_is_offline_at_exact_timeout(monitor_setup):
    registry, monitor, now = monitor_setup

    registry.update_heartbeat(1, NMTState.OPERATIONAL, now)
    monitor.set_timeout(1, timedelta(seconds=2))

    check_time = now + timedelta(seconds=2)

    assert monitor.get_status(1, check_time) == HeartbeatStatus.OFFLINE


def test_node_recovers_after_new_heartbeat(monitor_setup):
    registry, monitor, now = monitor_setup

    registry.update_heartbeat(1, NMTState.OPERATIONAL, now)
    monitor.set_timeout(1, timedelta(seconds=2))

    offline_time = now + timedelta(seconds=3)

    assert monitor.get_status(1, offline_time) == HeartbeatStatus.OFFLINE

    registry.update_heartbeat(
        1,
        NMTState.OPERATIONAL,
        offline_time,
    )

    assert monitor.get_status(1, offline_time) == HeartbeatStatus.ONLINE


def test_each_node_has_independent_timeout(monitor_setup):
    registry, monitor, now = monitor_setup

    registry.update_heartbeat(1, NMTState.OPERATIONAL, now)
    registry.update_heartbeat(2, NMTState.OPERATIONAL, now)

    monitor.set_timeout(1, timedelta(seconds=2))
    monitor.set_timeout(2, timedelta(seconds=5))

    check_time = now + timedelta(seconds=3)

    assert monitor.get_status(1, check_time) == HeartbeatStatus.OFFLINE
    assert monitor.get_status(2, check_time) == HeartbeatStatus.ONLINE


def test_zero_timeout_is_rejected(monitor_setup):
    _, monitor, _ = monitor_setup

    with pytest.raises(ValueError):
        monitor.set_timeout(1, timedelta(seconds=0))


def test_negative_timeout_is_rejected(monitor_setup):
    _, monitor, _ = monitor_setup

    with pytest.raises(ValueError):
        monitor.set_timeout(1, timedelta(seconds=-1))


def test_invalid_node_id_is_rejected(monitor_setup):
    _, monitor, _ = monitor_setup

    with pytest.raises(ValueError):
        monitor.set_timeout(128, timedelta(seconds=2))


def test_naive_current_timestamp_is_rejected(monitor_setup):
    registry, monitor, now = monitor_setup

    registry.update_heartbeat(1, NMTState.OPERATIONAL, now)
    monitor.set_timeout(1, timedelta(seconds=2))

    naive_time = datetime(2026, 11, 29, 12, 0)

    with pytest.raises(ValueError):
        monitor.get_status(1, naive_time)
