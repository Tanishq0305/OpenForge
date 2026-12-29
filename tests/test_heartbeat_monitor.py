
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


def test_get_all_statuses_returns_multiple_tracked_nodes(monitor_setup):
    registry, monitor, now = monitor_setup
    registry.update_heartbeat(1, NMTState.OPERATIONAL, now)
    registry.update_heartbeat(
        2,
        NMTState.PRE_OPERATIONAL,
        now - timedelta(seconds=5),
    )
    registry.update_heartbeat(3, NMTState.STOPPED, now)
    monitor.set_timeout(1, timedelta(seconds=2))
    monitor.set_timeout(2, timedelta(seconds=2))

    assert monitor.get_all_statuses(now) == {
        1: HeartbeatStatus.ONLINE,
        2: HeartbeatStatus.OFFLINE,
        3: HeartbeatStatus.UNKNOWN,
    }


def test_get_all_statuses_returns_empty_dictionary_for_empty_registry():
    monitor = HeartbeatMonitor(NodeRegistry())

    assert monitor.get_all_statuses() == {}


def test_get_all_statuses_passes_same_timestamp_to_every_node(
    monitor_setup,
    monkeypatch,
):
    registry, monitor, now = monitor_setup
    registry.update_heartbeat(1, NMTState.OPERATIONAL, now)
    registry.update_heartbeat(2, NMTState.PRE_OPERATIONAL, now)
    supplied_timestamps = []
    original_get_status = monitor.get_status

    def recording_get_status(node_id, now=None):
        supplied_timestamps.append(now)
        return original_get_status(node_id, now)

    monkeypatch.setattr(monitor, "get_status", recording_get_status)

    monitor.get_all_statuses(now)

    assert supplied_timestamps == [now, now]
    assert all(timestamp is now for timestamp in supplied_timestamps)


def test_get_all_statuses_samples_current_time_once_for_all_nodes(
    monitor_setup,
    monkeypatch,
):
    registry, monitor, now = monitor_setup
    registry.update_heartbeat(1, NMTState.OPERATIONAL, now)
    registry.update_heartbeat(2, NMTState.PRE_OPERATIONAL, now)
    sampled_times = []

    class RecordingDateTime:
        @staticmethod
        def now(tz=None):
            sampled_times.append(tz)
            return now

    monkeypatch.setattr(
        "core.monitoring.heartbeat_monitor.datetime",
        RecordingDateTime,
    )
    supplied_timestamps = []
    original_get_status = monitor.get_status

    def recording_get_status(node_id, now=None):
        supplied_timestamps.append(now)
        return original_get_status(node_id, now)

    monkeypatch.setattr(monitor, "get_status", recording_get_status)

    monitor.get_all_statuses()

    assert sampled_times == [timezone.utc]
    assert supplied_timestamps == [now, now]
    assert all(timestamp is now for timestamp in supplied_timestamps)
