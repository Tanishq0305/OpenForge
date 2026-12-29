from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError

import pytest

from core.monitoring.monitoring_statistics import (
    MonitoringStatistics,
    MonitoringStatisticsTracker,
)


def test_initial_counters_are_zero():
    statistics = MonitoringStatisticsTracker().get_snapshot()

    assert statistics == MonitoringStatistics()
    assert statistics.received_frames == 0
    assert statistics.processed_frames == 0
    assert statistics.unsupported_frames == 0
    assert statistics.rejected_frames == 0
    assert statistics.invalid_frames == 0
    assert statistics.processing_errors == 0


@pytest.mark.parametrize(
    ("method_name", "counter_name"),
    [
        ("record_received", "received_frames"),
        ("record_processed", "processed_frames"),
        ("record_unsupported", "unsupported_frames"),
        ("record_rejected", "rejected_frames"),
        ("record_invalid", "invalid_frames"),
        ("record_processing_error", "processing_errors"),
    ],
)
def test_each_update_increments_only_its_counter(method_name, counter_name):
    tracker = MonitoringStatisticsTracker()

    getattr(tracker, method_name)()

    expected = {
        "received_frames": 0,
        "processed_frames": 0,
        "unsupported_frames": 0,
        "rejected_frames": 0,
        "invalid_frames": 0,
        "processing_errors": 0,
    }
    expected[counter_name] = 1

    assert tracker.get_snapshot() == MonitoringStatistics(**expected)


def test_multiple_updates_accumulate_correctly():
    tracker = MonitoringStatisticsTracker()

    tracker.record_received()
    tracker.record_received()
    tracker.record_processed()
    tracker.record_unsupported()
    tracker.record_unsupported()
    tracker.record_unsupported()
    tracker.record_rejected()
    tracker.record_invalid()
    tracker.record_invalid()
    tracker.record_processing_error()

    assert tracker.get_snapshot() == MonitoringStatistics(
        received_frames=2,
        processed_frames=1,
        unsupported_frames=3,
        rejected_frames=1,
        invalid_frames=2,
        processing_errors=1,
    )


def test_returned_snapshot_is_immutable():
    snapshot = MonitoringStatisticsTracker().get_snapshot()

    with pytest.raises(FrozenInstanceError):
        snapshot.received_frames = 1


def test_earlier_snapshot_is_unchanged_after_updates():
    tracker = MonitoringStatisticsTracker()
    earlier_snapshot = tracker.get_snapshot()

    tracker.record_received()
    tracker.record_processed()

    assert earlier_snapshot == MonitoringStatistics()
    assert tracker.get_snapshot() == MonitoringStatistics(
        received_frames=1,
        processed_frames=1,
    )


def test_concurrent_updates_do_not_lose_increments():
    tracker = MonitoringStatisticsTracker()
    updates_per_counter = 1000

    update_methods = (
        tracker.record_received,
        tracker.record_processed,
        tracker.record_unsupported,
        tracker.record_rejected,
        tracker.record_invalid,
        tracker.record_processing_error,
    )

    with ThreadPoolExecutor(max_workers=len(update_methods)) as executor:
        futures = [
            executor.submit(
                lambda method=method: [
                    method() for _ in range(updates_per_counter)
                ]
            )
            for method in update_methods
        ]

        for future in futures:
            future.result()

    assert tracker.get_snapshot() == MonitoringStatistics(
        received_frames=updates_per_counter,
        processed_frames=updates_per_counter,
        unsupported_frames=updates_per_counter,
        rejected_frames=updates_per_counter,
        invalid_frames=updates_per_counter,
        processing_errors=updates_per_counter,
    )


def test_concurrent_updates_to_same_counter_do_not_lose_increments():
    tracker = MonitoringStatisticsTracker()
    worker_count = 8
    updates_per_worker = 1000

    def record_received_repeatedly():
        for _ in range(updates_per_worker):
            tracker.record_received()

    with ThreadPoolExecutor(max_workers=worker_count) as executor:
        futures = [
            executor.submit(record_received_repeatedly)
            for _ in range(worker_count)
        ]

        for future in futures:
            future.result()

    assert tracker.get_snapshot().received_frames == (
        worker_count * updates_per_worker
    )


def test_negative_counter_values_are_rejected():
    with pytest.raises(ValueError, match="cannot be negative"):
        MonitoringStatistics(received_frames=-1)


def test_counter_values_are_not_mutable_through_snapshot():
    tracker = MonitoringStatisticsTracker()
    tracker.record_received()
    snapshot = tracker.get_snapshot()

    with pytest.raises(FrozenInstanceError):
        snapshot.received_frames = -1

    assert tracker.get_snapshot().received_frames == 1
