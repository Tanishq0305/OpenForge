from concurrent.futures import ThreadPoolExecutor
from collections import deque
from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
from queue import Queue
from threading import Event
from typing import Callable

import pytest

from core.monitoring.heartbeat_monitor import (
    HeartbeatMonitor,
    HeartbeatStatus,
    HeartbeatStatusChange,
)
from core.monitoring.monitoring_error import MonitoringErrorCategory
from core.monitoring.monitoring_engine import MonitoringEngine
from core.monitoring.monitoring_statistics import MonitoringStatistics
from core.network.can_frame import CANFrame
from core.network.can_frame_error import CANFrameError
from core.network.can_interface import CANInterface
from core.network.frame_processor import CANFrameProcessor
from core.network.node_registry import NMTState, NodeRegistry
from core.network.protocol_handler import CANProtocolHandler
from core.network.processing_result import ProcessingResult, ProcessingStatus


class FakeCANInterface(CANInterface):
    """CAN interface fake that returns a finite sequence of frames."""

    def __init__(
        self,
        frames: list[CANFrame | None | Exception],
        stop_event: Event,
        receive_error: Exception | None = None,
        receive_gate: Event | None = None,
        open_error: Exception | None = None,
        close_error: Exception | None = None,
        receive_callback: Callable[[int], None] | None = None,
    ):
        self._frames = deque(frames)
        self._stop_event = stop_event
        self._receive_gate = receive_gate
        self.receive_error = receive_error
        self.open_error = open_error
        self.close_error = close_error
        self.receive_callback = receive_callback
        self.receive_calls = 0
        self.sent_frames: list[CANFrame] = []
        self.open_calls = 0
        self.close_calls = 0
        self.is_open = False
        self.receive_started = Event()
        self.closed = Event()
        self.received_while_open: list[bool] = []

    def open(self) -> None:
        self.open_calls += 1
        self.is_open = True

        if self.open_error is not None:
            raise self.open_error

    def receive(self) -> CANFrame | None:
        self.receive_calls += 1
        self.receive_started.set()
        self.received_while_open.append(self.is_open)

        if self.receive_callback is not None:
            self.receive_callback(self.receive_calls)

        if self._receive_gate is not None:
            self._receive_gate.wait()

        if self.receive_error is not None:
            raise self.receive_error

        if not self._frames:
            self._stop_event.set()
            return None

        frame = self._frames.popleft()

        if isinstance(frame, Exception):
            raise frame

        return frame

    def send(self, frame: CANFrame) -> None:
        self.sent_frames.append(frame)

    def close(self) -> None:
        self.close_calls += 1
        self.is_open = False
        self.closed.set()

        if self.close_error is not None:
            raise self.close_error


class RecordingHandler(CANProtocolHandler):
    """Protocol handler that records the frames passed to the processor."""

    def __init__(self, stop_event: Event | None = None) -> None:
        self.frames: list[CANFrame] = []
        self._stop_event = stop_event

    def can_handle(self, frame: CANFrame) -> bool:
        return True

    def handle(self, frame: CANFrame) -> object:
        self.frames.append(frame)

        if self._stop_event is not None:
            self._stop_event.set()

        return None


class StopAfterWaitEvent(Event):
    """Event that records its wait timeout and then stops the receive loop."""

    def __init__(self) -> None:
        super().__init__()
        self.wait_timeouts: list[float | None] = []

    def wait(self, timeout: float | None = None) -> bool:
        self.wait_timeouts.append(timeout)
        self.set()
        return True


class FakeClock:
    def __init__(self, now: datetime):
        self.utc_now = now
        self.monotonic_now = 0.0

    def get_utc_now(self) -> datetime:
        return self.utc_now

    def get_monotonic(self) -> float:
        return self.monotonic_now

    def advance(self, seconds: float) -> None:
        self.monotonic_now += seconds
        self.utc_now += timedelta(seconds=seconds)


class AdvancingWaitEvent(Event):
    """Advance a fake clock by each wait instead of sleeping."""

    def __init__(self, clock: FakeClock, stop_after_waits: int):
        super().__init__()
        self.clock = clock
        self.stop_after_waits = stop_after_waits
        self.wait_timeouts: list[float | None] = []

    def wait(self, timeout: float | None = None) -> bool:
        self.wait_timeouts.append(timeout)

        if timeout is not None:
            self.clock.advance(timeout)

        if len(self.wait_timeouts) >= self.stop_after_waits:
            self.set()

        return self.is_set()


def create_engine(
    frames: list[CANFrame | None | Exception],
    stop_event: Event,
    idle_wait_seconds: float = 0.001,
    max_error_history: int = 1000,
    heartbeat_monitor: HeartbeatMonitor | None = None,
    timeout_check_interval_seconds: float = 0.1,
    utc_clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    monotonic_clock: Callable[[], float] = lambda: 0.0,
    receive_callback: Callable[[int], None] | None = None,
) -> tuple[MonitoringEngine, FakeCANInterface, RecordingHandler]:
    interface = FakeCANInterface(
        frames,
        stop_event,
        receive_callback=receive_callback,
    )
    handler = RecordingHandler()
    processor = CANFrameProcessor()
    processor.register_handler(handler)

    engine = MonitoringEngine(
        interface,
        processor,
        idle_wait_seconds=idle_wait_seconds,
        max_error_history=max_error_history,
        heartbeat_monitor=heartbeat_monitor,
        timeout_check_interval_seconds=timeout_check_interval_seconds,
        utc_clock=utc_clock,
        monotonic_clock=monotonic_clock,
    )

    return engine, interface, handler


def test_received_frame_is_passed_to_processor():
    stop_event = Event()
    frame = CANFrame(can_id=0x123, data=b"\x01")
    engine, interface, handler = create_engine([frame], stop_event)

    engine.run(stop_event)

    assert handler.frames == [frame]
    assert interface.sent_frames == []


def test_multiple_frames_are_processed_in_receive_order():
    stop_event = Event()
    frames = [
        CANFrame(can_id=0x123, data=b"\x01"),
        CANFrame(can_id=0x124, data=b"\x02"),
        CANFrame(can_id=0x125, data=b"\x03"),
    ]
    engine, interface, handler = create_engine(frames, stop_event)

    engine.run(stop_event)

    assert handler.frames == frames
    assert interface.sent_frames == []


def test_set_stop_event_does_not_trigger_another_receive():
    stop_event = Event()
    frames = [
        CANFrame(can_id=0x123, data=b"\x01"),
        CANFrame(can_id=0x124, data=b"\x02"),
    ]
    interface = FakeCANInterface(frames, stop_event)
    handler = RecordingHandler(stop_event)
    processor = CANFrameProcessor()
    processor.register_handler(handler)
    engine = MonitoringEngine(interface, processor)

    engine.run(stop_event)

    assert interface.receive_calls == 1
    assert handler.frames == [frames[0]]
    assert interface.sent_frames == []


def test_none_waits_for_configured_interval_and_stops_cleanly():
    stop_event = StopAfterWaitEvent()
    idle_wait_seconds = 0.025
    engine, interface, handler = create_engine(
        [None],
        stop_event,
        idle_wait_seconds=idle_wait_seconds,
    )

    engine.run(stop_event)

    assert stop_event.wait_timeouts == [idle_wait_seconds]
    assert interface.receive_calls == 1
    assert handler.frames == []
    assert interface.sent_frames == []


def test_receive_exception_propagates_from_run():
    stop_event = Event()
    receive_error = RuntimeError("receive failed")
    interface = FakeCANInterface([], stop_event, receive_error=receive_error)
    handler = RecordingHandler()
    processor = CANFrameProcessor()
    processor.register_handler(handler)
    engine = MonitoringEngine(interface, processor)

    with pytest.raises(RuntimeError) as exception_info:
        engine.run(stop_event)

    assert exception_info.value is receive_error
    assert len(engine.errors) == 1
    assert engine.errors[0].category == MonitoringErrorCategory.TRANSPORT
    assert engine.errors[0].exception is receive_error
    assert engine.statistics == MonitoringStatistics()


def test_processor_exception_propagates_from_run():
    class FailingFrameProcessor(CANFrameProcessor):
        def process(self, frame: CANFrame):
            raise RuntimeError("processing failed")

    stop_event = Event()
    frame = CANFrame(can_id=0x123, data=b"\x01")
    interface = FakeCANInterface([frame], stop_event)
    engine = MonitoringEngine(interface, FailingFrameProcessor())

    with pytest.raises(RuntimeError, match="processing failed"):
        engine.run(stop_event)

    assert engine.errors[0].category == MonitoringErrorCategory.PROCESSING
    assert engine.statistics == MonitoringStatistics(
        received_frames=1,
        processing_errors=1,
    )


def test_can_frame_error_is_recorded_and_monitoring_continues():
    stop_event = Event()
    frame_error = CANFrameError("invalid CAN frame")
    frame = CANFrame(can_id=0x123, data=b"\x01")
    engine, interface, handler = create_engine([frame_error, frame], stop_event)

    engine.run(stop_event)

    assert handler.frames == [frame]
    assert interface.receive_calls == 3
    assert len(engine.errors) == 1
    assert engine.errors[0].category == MonitoringErrorCategory.FRAME
    assert engine.errors[0].message == "invalid CAN frame"
    assert engine.errors[0].exception is frame_error
    assert engine.errors[0].timestamp.utcoffset().total_seconds() == 0
    assert engine.statistics == MonitoringStatistics(
        received_frames=1,
        processed_frames=1,
        invalid_frames=1,
    )


def test_multiple_can_frame_errors_are_recorded_independently():
    stop_event = Event()
    first_error = CANFrameError("first invalid frame")
    second_error = CANFrameError("second invalid frame")
    engine, _, _ = create_engine([first_error, second_error], stop_event)

    engine.run(stop_event)

    errors = engine.errors
    assert len(errors) == 2
    assert errors[0].category == MonitoringErrorCategory.FRAME
    assert errors[0].exception is first_error
    assert errors[1].category == MonitoringErrorCategory.FRAME
    assert errors[1].exception is second_error


def test_configured_error_history_keeps_newest_entries_in_order():
    stop_event = Event()
    frame_errors = [CANFrameError(f"frame error {index}") for index in range(5)]
    engine, _, _ = create_engine(
        frame_errors,
        stop_event,
        max_error_history=3,
    )

    engine.run(stop_event)

    errors = engine.errors
    assert len(errors) == 3
    assert [error.exception for error in errors] == frame_errors[-3:]
    assert [error.message for error in errors] == [
        "frame error 2",
        "frame error 3",
        "frame error 4",
    ]


def test_default_error_history_limit_is_one_thousand():
    stop_event = Event()
    frame_errors = [
        CANFrameError(f"frame error {index}")
        for index in range(1005)
    ]
    engine, _, _ = create_engine(frame_errors, stop_event)

    engine.run(stop_event)

    errors = engine.errors
    assert len(errors) == 1000
    assert [error.exception for error in errors] == frame_errors[-1000:]
    assert [error.message for error in (errors[0], errors[-1])] == [
        "frame error 5",
        "frame error 1004",
    ]


@pytest.mark.parametrize(
    "status",
    [ProcessingStatus.REJECTED, ProcessingStatus.UNSUPPORTED],
)
def test_rejected_and_unsupported_results_are_not_errors(status):
    class ResultProcessor(CANFrameProcessor):
        def process(self, frame: CANFrame) -> ProcessingResult:
            return ProcessingResult(frame=frame, status=status)

    stop_event = Event()
    frame = CANFrame(can_id=0x123, data=b"\x01")
    engine = MonitoringEngine(
        FakeCANInterface([frame], stop_event),
        ResultProcessor(),
    )

    engine.run(stop_event)

    assert engine.errors == ()
    expected_statistics = MonitoringStatistics(
        received_frames=1,
        unsupported_frames=int(status is ProcessingStatus.UNSUPPORTED),
        rejected_frames=int(status is ProcessingStatus.REJECTED),
    )
    assert engine.statistics == expected_statistics


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (
            ProcessingStatus.PROCESSED,
            MonitoringStatistics(received_frames=1, processed_frames=1),
        ),
        (
            ProcessingStatus.UNSUPPORTED,
            MonitoringStatistics(received_frames=1, unsupported_frames=1),
        ),
        (
            ProcessingStatus.REJECTED,
            MonitoringStatistics(received_frames=1, rejected_frames=1),
        ),
    ],
)
def test_processing_status_increments_only_its_counter(status, expected):
    class ResultProcessor(CANFrameProcessor):
        def process(self, frame: CANFrame) -> ProcessingResult:
            return ProcessingResult(frame=frame, status=status)

    stop_event = Event()
    frame = CANFrame(can_id=0x123, data=b"\x01")
    engine = MonitoringEngine(
        FakeCANInterface([frame], stop_event),
        ResultProcessor(),
    )

    engine.run(stop_event)

    assert engine.statistics == expected


def test_multiple_frames_accumulate_statistics():
    class SequenceResultProcessor(CANFrameProcessor):
        def __init__(self):
            self.statuses = iter(
                [
                    ProcessingStatus.PROCESSED,
                    ProcessingStatus.UNSUPPORTED,
                    ProcessingStatus.REJECTED,
                ]
            )

        def process(self, frame: CANFrame) -> ProcessingResult:
            return ProcessingResult(frame=frame, status=next(self.statuses))

    stop_event = Event()
    frames = [
        CANFrame(can_id=0x123 + index, data=bytes([index]))
        for index in range(3)
    ]
    engine = MonitoringEngine(
        FakeCANInterface(frames, stop_event),
        SequenceResultProcessor(),
    )

    engine.run(stop_event)

    assert engine.statistics == MonitoringStatistics(
        received_frames=3,
        processed_frames=1,
        unsupported_frames=1,
        rejected_frames=1,
    )


@pytest.mark.parametrize("handler_error", [TypeError, ValueError])
def test_handler_type_and_value_errors_count_as_rejected(handler_error):
    class RejectingHandler(CANProtocolHandler):
        def can_handle(self, frame: CANFrame) -> bool:
            return True

        def handle(self, frame: CANFrame) -> object:
            raise handler_error("rejected payload")

    stop_event = Event()
    frame = CANFrame(can_id=0x123, data=b"\x01")
    processor = CANFrameProcessor()
    processor.register_handler(RejectingHandler())
    engine = MonitoringEngine(FakeCANInterface([frame], stop_event), processor)

    engine.run(stop_event)

    assert engine.statistics == MonitoringStatistics(
        received_frames=1,
        rejected_frames=1,
    )
    assert engine.errors == ()


@pytest.mark.parametrize(
    "processor_result",
    [
        None,
        "invalid result",
    ],
)
def test_invalid_processor_result_is_counted_and_recorded(processor_result):
    class InvalidResultProcessor(CANFrameProcessor):
        def process(self, frame: CANFrame):
            return processor_result

    stop_event = Event()
    frame = CANFrame(can_id=0x123, data=b"\x01")
    engine = MonitoringEngine(
        FakeCANInterface([frame], stop_event),
        InvalidResultProcessor(),
    )

    with pytest.raises(TypeError, match="must return a ProcessingResult"):
        engine.run(stop_event)

    assert engine.statistics == MonitoringStatistics(
        received_frames=1,
        processing_errors=1,
    )
    assert len(engine.errors) == 1
    assert engine.errors[0].category == MonitoringErrorCategory.PROCESSING
    assert engine.errors[0].exception is not None


def test_processing_result_with_unrecognized_status_is_a_processing_error():
    class InvalidStatusProcessor(CANFrameProcessor):
        def process(self, frame: CANFrame) -> ProcessingResult:
            return ProcessingResult(frame=frame, status="unknown")

    stop_event = Event()
    frame = CANFrame(can_id=0x123, data=b"\x01")
    engine = MonitoringEngine(
        FakeCANInterface([frame], stop_event),
        InvalidStatusProcessor(),
    )

    with pytest.raises(TypeError, match="recognized ProcessingStatus"):
        engine.run(stop_event)

    assert engine.statistics == MonitoringStatistics(
        received_frames=1,
        processing_errors=1,
    )
    assert len(engine.errors) == 1
    assert engine.errors[0].category == MonitoringErrorCategory.PROCESSING


def test_none_receive_does_not_change_statistics():
    stop_event = StopAfterWaitEvent()
    engine, _, _ = create_engine([None], stop_event)

    engine.run(stop_event)

    assert engine.statistics == MonitoringStatistics()


def test_statistics_snapshots_are_immutable_and_detached():
    stop_event = Event()
    frame = CANFrame(can_id=0x123, data=b"\x01")
    engine, _, _ = create_engine([frame], stop_event)

    before = engine.statistics
    engine.run(stop_event)
    after = engine.statistics

    assert before == MonitoringStatistics()
    assert after == MonitoringStatistics(
        received_frames=1,
        processed_frames=1,
    )
    with pytest.raises(FrozenInstanceError):
        after.received_frames = 10


def test_concurrent_statistics_snapshot_reads_are_safe():
    stop_event = Event()
    frame_count = 4
    frames = [
        CANFrame(can_id=0x123 + index, data=b"\x01")
        for index in range(frame_count)
    ]
    process_gates: Queue[Event] = Queue()

    class GatedProcessor(CANFrameProcessor):
        def process(self, frame: CANFrame) -> ProcessingResult:
            gate = Event()
            process_gates.put(gate)
            if not gate.wait(timeout=2):
                raise TimeoutError("Snapshot reader did not release processor.")
            return ProcessingResult(
                frame=frame,
                status=ProcessingStatus.PROCESSED,
            )

    interface = FakeCANInterface(frames, stop_event)
    engine = MonitoringEngine(interface, GatedProcessor())

    def read_snapshots():
        snapshots = []
        for _ in range(frame_count):
            gate = process_gates.get(timeout=2)
            snapshots.append(engine.statistics)
            gate.set()
        return snapshots

    engine.start()
    try:
        with ThreadPoolExecutor(max_workers=1) as executor:
            snapshots = executor.submit(read_snapshots).result(timeout=5)
        engine.stop()
    finally:
        if engine.is_running:
            engine.stop()

    assert len(snapshots) == frame_count
    for index, snapshot in enumerate(snapshots, start=1):
        assert snapshot == MonitoringStatistics(
            received_frames=index,
            processed_frames=index - 1,
        )
        with pytest.raises(FrozenInstanceError):
            snapshot.received_frames = -1
    assert engine.statistics == MonitoringStatistics(
        received_frames=frame_count,
        processed_frames=frame_count,
    )


def test_managed_worker_records_invalid_processor_result_and_closes():
    class InvalidStatusProcessor(CANFrameProcessor):
        def process(self, frame: CANFrame) -> ProcessingResult:
            return ProcessingResult(frame=frame, status="unknown")

    stop_event = Event()
    frame = CANFrame(can_id=0x123, data=b"\x01")
    interface = FakeCANInterface([frame], stop_event)
    engine = MonitoringEngine(interface, InvalidStatusProcessor())

    engine.start()
    assert interface.closed.wait(timeout=1)
    engine.stop()

    assert not engine.is_running
    assert isinstance(engine.worker_exception, TypeError)
    assert str(engine.worker_exception) == (
        "ProcessingResult.status must be a recognized ProcessingStatus."
    )
    assert engine.statistics == MonitoringStatistics(
        received_frames=1,
        processing_errors=1,
    )
    assert len(engine.errors) == 1
    assert engine.errors[0].category == MonitoringErrorCategory.PROCESSING
    assert engine.errors[0].exception is engine.worker_exception
    assert engine.errors[0].message == str(engine.worker_exception)
    assert interface.close_calls == 1
    assert interface.sent_frames == []


def test_statistics_persist_across_managed_restart_while_errors_reset():
    first_frame_received = Event()
    second_frame_processed = Event()
    second_frame = CANFrame(can_id=0x124, data=b"\x02")
    stop_event = Event()
    interface = FakeCANInterface(
        [CANFrameError("invalid first-session frame")],
        stop_event,
        receive_callback=lambda call: first_frame_received.set(),
    )

    class SignallingProcessor(CANFrameProcessor):
        def process(self, frame: CANFrame) -> ProcessingResult:
            second_frame_processed.set()
            return ProcessingResult(
                frame=frame,
                status=ProcessingStatus.PROCESSED,
            )

    engine = MonitoringEngine(interface, SignallingProcessor())

    engine.start()
    assert first_frame_received.wait(timeout=1)
    engine.stop()
    assert engine.statistics.invalid_frames == 1
    assert len(engine.errors) == 1

    interface._frames.append(second_frame)
    interface.receive_callback = None
    second_frame_processed.clear()
    engine.start()
    assert second_frame_processed.wait(timeout=1)
    engine.stop()

    assert engine.statistics == MonitoringStatistics(
        received_frames=1,
        processed_frames=1,
        invalid_frames=1,
    )
    assert engine.errors == ()


def test_timeout_evaluation_runs_without_incoming_frames():
    base_time = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    clock = FakeClock(base_time)
    registry = NodeRegistry()
    registry.update_heartbeat(1, NMTState.OPERATIONAL, base_time)
    monitor = HeartbeatMonitor(registry)
    monitor.set_timeout(1, timedelta(seconds=0.08))

    class CountingHeartbeatMonitor(HeartbeatMonitor):
        def __init__(self, source: HeartbeatMonitor):
            self._source = source
            self.evaluation_times: list[datetime] = []

        def get_all_statuses(self, now=None):
            self.evaluation_times.append(now)
            return self._source.get_all_statuses(now)

    counting_monitor = CountingHeartbeatMonitor(monitor)
    stop_event = AdvancingWaitEvent(clock, stop_after_waits=5)
    interface = FakeCANInterface([], Event())
    engine = MonitoringEngine(
        interface,
        CANFrameProcessor(),
        idle_wait_seconds=0.03,
        heartbeat_monitor=counting_monitor,
        timeout_check_interval_seconds=0.1,
        utc_clock=clock.get_utc_now,
        monotonic_clock=clock.get_monotonic,
    )

    engine.run(stop_event)

    assert len(counting_monitor.evaluation_times) == 2
    assert interface.receive_calls == 5
    assert engine.status_changes[0].previous_status == HeartbeatStatus.ONLINE
    assert engine.status_changes[0].current_status == HeartbeatStatus.OFFLINE
    assert stop_event.wait_timeouts == pytest.approx(
        [0.03, 0.03, 0.03, 0.01, 0.03]
    )


def test_timeout_evaluation_continues_during_continuous_frame_traffic():
    base_time = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    clock = FakeClock(base_time)
    registry = NodeRegistry()
    registry.update_heartbeat(1, NMTState.OPERATIONAL, base_time)
    monitor = HeartbeatMonitor(registry)
    monitor.set_timeout(1, timedelta(seconds=0.5))
    stop_event = Event()

    def advance_for_receive(receive_count: int) -> None:
        clock.advance(0.5)

        if receive_count == 2:
            stop_event.set()

    frames = [
        CANFrame(can_id=0x123, data=b"\x01"),
        CANFrame(can_id=0x124, data=b"\x02"),
    ]
    engine, interface, handler = create_engine(
        frames,
        stop_event,
        idle_wait_seconds=0,
        heartbeat_monitor=monitor,
        timeout_check_interval_seconds=0.5,
        utc_clock=clock.get_utc_now,
        monotonic_clock=clock.get_monotonic,
        receive_callback=advance_for_receive,
    )

    engine.run(stop_event)

    assert handler.frames == frames
    assert interface.receive_calls == 2
    assert len(engine.status_changes) == 1
    assert engine.status_changes[0].current_status == HeartbeatStatus.OFFLINE


def test_unknown_to_offline_is_reported_once():
    base_time = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    clock = FakeClock(base_time)
    registry = NodeRegistry()
    registry.update_heartbeat(
        1,
        NMTState.OPERATIONAL,
        base_time - timedelta(seconds=5),
    )
    monitor = HeartbeatMonitor(registry)
    monitor.set_timeout(1, timedelta(seconds=1))
    stop_event = Event()

    def advance_for_receive(receive_count: int) -> None:
        clock.advance(0.1)

        if receive_count == 4:
            stop_event.set()

    engine, _, _ = create_engine(
        [None, None, None, None],
        stop_event,
        idle_wait_seconds=0,
        heartbeat_monitor=monitor,
        timeout_check_interval_seconds=0.1,
        utc_clock=clock.get_utc_now,
        monotonic_clock=clock.get_monotonic,
        receive_callback=advance_for_receive,
    )

    engine.run(stop_event)

    assert len(engine.status_changes) == 1
    assert engine.status_changes[0].previous_status == HeartbeatStatus.UNKNOWN
    assert engine.status_changes[0].current_status == HeartbeatStatus.OFFLINE


def test_offline_recovery_and_later_offline_are_reported_once_each():
    base_time = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    clock = FakeClock(base_time)
    registry = NodeRegistry()
    registry.update_heartbeat(1, NMTState.OPERATIONAL, base_time)
    monitor = HeartbeatMonitor(registry)
    monitor.set_timeout(1, timedelta(seconds=1))
    stop_event = Event()

    def advance_for_receive(receive_count: int) -> None:
        clock.advance(1.0)

        if receive_count == 2:
            registry.update_heartbeat(
                1,
                NMTState.OPERATIONAL,
                received_at=clock.utc_now,
            )
        elif receive_count == 4:
            stop_event.set()

    engine, _, _ = create_engine(
        [None, None, None, None],
        stop_event,
        idle_wait_seconds=0,
        heartbeat_monitor=monitor,
        timeout_check_interval_seconds=1.0,
        utc_clock=clock.get_utc_now,
        monotonic_clock=clock.get_monotonic,
        receive_callback=advance_for_receive,
    )

    engine.run(stop_event)

    changes = engine.status_changes
    assert [
        (change.previous_status, change.current_status)
        for change in changes
    ] == [
        (HeartbeatStatus.ONLINE, HeartbeatStatus.OFFLINE),
        (HeartbeatStatus.OFFLINE, HeartbeatStatus.ONLINE),
        (HeartbeatStatus.ONLINE, HeartbeatStatus.OFFLINE),
    ]


def test_removed_node_is_no_longer_tracked_by_engine():
    base_time = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    clock = FakeClock(base_time)
    registry = NodeRegistry()
    registry.update_heartbeat(
        1,
        NMTState.OPERATIONAL,
        base_time - timedelta(seconds=5),
    )
    monitor = HeartbeatMonitor(registry)
    monitor.set_timeout(1, timedelta(seconds=1))
    stop_event = Event()

    def advance_for_receive(receive_count: int) -> None:
        clock.advance(1.0)

        if receive_count == 1:
            registry.remove_node(1)
        elif receive_count == 2:
            registry.update_heartbeat(
                1,
                NMTState.OPERATIONAL,
                received_at=clock.utc_now - timedelta(seconds=5),
            )
        elif receive_count == 3:
            stop_event.set()

    engine, _, _ = create_engine(
        [None, None, None],
        stop_event,
        idle_wait_seconds=0,
        heartbeat_monitor=monitor,
        timeout_check_interval_seconds=1.0,
        utc_clock=clock.get_utc_now,
        monotonic_clock=clock.get_monotonic,
        receive_callback=advance_for_receive,
    )

    engine.run(stop_event)

    assert len(engine.status_changes) == 2
    assert all(
        change.previous_status == HeartbeatStatus.UNKNOWN
        and change.current_status == HeartbeatStatus.OFFLINE
        for change in engine.status_changes
    )


def test_status_change_history_is_bounded_and_chronological():
    class SequenceHeartbeatMonitor(HeartbeatMonitor):
        def __init__(self, statuses):
            super().__init__(NodeRegistry())
            self._statuses = iter(statuses)

        def get_all_statuses(self, now=None):
            return {1: next(self._statuses)}

    statuses = [
        HeartbeatStatus.OFFLINE if index % 2 == 0 else HeartbeatStatus.ONLINE
        for index in range(1005)
    ]
    monitor = SequenceHeartbeatMonitor(statuses)
    engine = MonitoringEngine(
        FakeCANInterface([], Event()),
        CANFrameProcessor(),
        heartbeat_monitor=monitor,
    )
    now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)

    for _ in statuses:
        engine._evaluate_heartbeat_statuses(now)

    changes = engine.status_changes
    assert len(changes) == 1000
    assert changes[0].previous_status == statuses[4]
    assert changes[0].current_status == statuses[5]
    assert changes[-1].previous_status == statuses[-2]
    assert changes[-1].current_status == statuses[-1]
    assert isinstance(changes, tuple)
    assert isinstance(changes[0], HeartbeatStatusChange)
    with pytest.raises(FrozenInstanceError):
        changes[0].current_status = HeartbeatStatus.UNKNOWN


def test_only_reportable_status_transitions_are_recorded():
    class SequenceHeartbeatMonitor(HeartbeatMonitor):
        def __init__(self, statuses):
            super().__init__(NodeRegistry())
            self._statuses = iter(statuses)

        def get_all_statuses(self, now=None):
            return {1: next(self._statuses)}

    statuses = [
        HeartbeatStatus.UNKNOWN,
        HeartbeatStatus.ONLINE,
        HeartbeatStatus.ONLINE,
        HeartbeatStatus.UNKNOWN,
        HeartbeatStatus.OFFLINE,
        HeartbeatStatus.OFFLINE,
        HeartbeatStatus.ONLINE,
        HeartbeatStatus.UNKNOWN,
        HeartbeatStatus.OFFLINE,
    ]
    engine = MonitoringEngine(
        FakeCANInterface([], Event()),
        CANFrameProcessor(),
        heartbeat_monitor=SequenceHeartbeatMonitor(statuses),
    )
    now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)

    for _ in statuses:
        engine._evaluate_heartbeat_statuses(now)

    assert [
        (change.previous_status, change.current_status)
        for change in engine.status_changes
    ] == [
        (HeartbeatStatus.UNKNOWN, HeartbeatStatus.OFFLINE),
        (HeartbeatStatus.OFFLINE, HeartbeatStatus.ONLINE),
        (HeartbeatStatus.UNKNOWN, HeartbeatStatus.OFFLINE),
    ]


def test_no_heartbeat_monitor_preserves_receive_loop_behaviour():
    def unexpected_clock_call():
        raise AssertionError("Clock should not be called without a monitor.")

    stop_event = Event()
    frame = CANFrame(can_id=0x123, data=b"\x01")
    engine, interface, handler = create_engine(
        [frame],
        stop_event,
        utc_clock=unexpected_clock_call,
        monotonic_clock=unexpected_clock_call,
    )

    engine.run(stop_event)

    assert handler.frames == [frame]
    assert interface.receive_calls == 2
    assert engine.status_changes == ()


class SequenceMonotonicClock:
    def __init__(self, values):
        self.values = iter(values)
        self.calls = 0

    def __call__(self):
        self.calls += 1
        return next(self.values)


@pytest.mark.parametrize(
    "invalid_value,error_type",
    [
        (float("nan"), ValueError),
        (float("inf"), ValueError),
        (-float("inf"), ValueError),
        ("not a clock value", TypeError),
        (True, TypeError),
        (False, TypeError),
    ],
)
def test_invalid_monotonic_clock_values_raise_without_receiving(
    invalid_value,
    error_type,
):
    stop_event = Event()
    monitor = HeartbeatMonitor(NodeRegistry())
    clock = SequenceMonotonicClock([invalid_value])
    engine, interface, _ = create_engine(
        [],
        stop_event,
        heartbeat_monitor=monitor,
        monotonic_clock=clock,
    )

    with pytest.raises(error_type, match="Monotonic clock"):
        engine.run(stop_event)

    assert clock.calls == 1
    assert interface.receive_calls == 0


@pytest.mark.parametrize(
    "clock_values,invalid_sample_index",
    [
        ([0.0, float("nan")], 2),
        ([0.0, 0.0, float("inf")], 3),
        ([0.0, 0.0, 0.0, -float("inf")], 4),
    ],
)
def test_invalid_monotonic_values_at_loop_sampling_sites_raise(
    clock_values,
    invalid_sample_index,
):
    stop_event = Event()
    monitor = HeartbeatMonitor(NodeRegistry())
    clock = SequenceMonotonicClock(clock_values)
    engine, interface, _ = create_engine(
        [],
        stop_event,
        heartbeat_monitor=monitor,
        monotonic_clock=clock,
    )

    with pytest.raises(ValueError, match="Monotonic clock"):
        engine.run(stop_event)

    assert clock.calls == invalid_sample_index
    assert interface.receive_calls <= 1


def test_backward_monotonic_clock_movement_raises_clearly():
    stop_event = Event()
    monitor = HeartbeatMonitor(NodeRegistry())
    clock = SequenceMonotonicClock([1.0, 0.9])
    engine, interface, _ = create_engine(
        [],
        stop_event,
        heartbeat_monitor=monitor,
        monotonic_clock=clock,
    )

    with pytest.raises(ValueError, match="moved backwards"):
        engine.run(stop_event)

    assert clock.calls == 2
    assert interface.receive_calls == 0


def test_valid_monotonic_clock_values_continue_timeout_evaluation():
    base_time = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    clock = FakeClock(base_time)
    stop_event = AdvancingWaitEvent(clock, stop_after_waits=2)
    monitor = HeartbeatMonitor(NodeRegistry())
    monotonic_samples = SequenceMonotonicClock([0.0, 0.0, 0.0, 0.1, 0.1, 0.1])
    engine, _, _ = create_engine(
        [],
        stop_event,
        heartbeat_monitor=monitor,
        monotonic_clock=monotonic_samples,
        utc_clock=clock.get_utc_now,
    )

    engine.run(stop_event)

    assert monotonic_samples.calls >= 4


@pytest.mark.parametrize(
    "interval",
    [True, False, "0.1", None],
)
def test_timeout_check_interval_rejects_non_numeric_values(interval):
    with pytest.raises(TypeError):
        MonitoringEngine(
            FakeCANInterface([], Event()),
            CANFrameProcessor(),
            timeout_check_interval_seconds=interval,
        )


@pytest.mark.parametrize(
    "interval",
    [0, -0.1, float("nan"), float("inf"), -float("inf")],
)
def test_timeout_check_interval_rejects_non_positive_or_non_finite_values(
    interval,
):
    with pytest.raises(ValueError):
        MonitoringEngine(
            FakeCANInterface([], Event()),
            CANFrameProcessor(),
            timeout_check_interval_seconds=interval,
        )


def test_idle_wait_defaults_to_one_millisecond():
    stop_event = StopAfterWaitEvent()
    engine, _, _ = create_engine([None], stop_event)

    engine.run(stop_event)

    assert stop_event.wait_timeouts == [0.001]


def test_start_opens_interface_before_worker_receives_and_stop_closes_once():
    stop_event = Event()
    interface = FakeCANInterface([], stop_event)
    engine = MonitoringEngine(interface, CANFrameProcessor())

    engine.start()

    try:
        assert interface.receive_started.wait(timeout=1)
        assert engine.is_running
        assert interface.open_calls == 1
        assert interface.received_while_open
        assert all(interface.received_while_open)

        engine.stop()

        assert not engine.is_running
        assert interface.close_calls == 1
        assert interface.sent_frames == []
    finally:
        if engine.is_running:
            engine.stop()


def test_worker_receive_failure_is_closed_and_observable():
    stop_event = Event()
    receive_error = RuntimeError("worker receive failed")
    interface = FakeCANInterface(
        [],
        stop_event,
        receive_error=receive_error,
    )
    engine = MonitoringEngine(interface, CANFrameProcessor())

    engine.start()

    try:
        assert interface.closed.wait(timeout=1)
        engine.stop()

        assert not engine.is_running
        assert engine.worker_exception is receive_error
        assert len(engine.errors) == 1
        assert engine.errors[0].category == MonitoringErrorCategory.TRANSPORT
        assert engine.errors[0].exception is receive_error
        assert interface.close_calls == 1
        assert interface.sent_frames == []
    finally:
        if engine.is_running:
            engine.stop()


def test_worker_processing_failure_is_closed_and_observable():
    class FailingFrameProcessor(CANFrameProcessor):
        def process(self, frame: CANFrame):
            raise RuntimeError("worker processing failed")

    stop_event = Event()
    frame = CANFrame(can_id=0x123, data=b"\x01")
    interface = FakeCANInterface([frame], stop_event)
    engine = MonitoringEngine(interface, FailingFrameProcessor())

    engine.start()

    try:
        assert interface.closed.wait(timeout=1)
        engine.stop()

        assert engine.worker_exception is not None
        assert str(engine.worker_exception) == "worker processing failed"
        assert len(engine.errors) == 1
        assert engine.errors[0].category == MonitoringErrorCategory.PROCESSING
        assert engine.errors[0].exception is engine.worker_exception
        assert interface.close_calls == 1
        assert interface.sent_frames == []
    finally:
        if engine.is_running:
            engine.stop()


def test_worker_close_failure_is_recorded_and_exposed():
    stop_event = Event()
    close_error = OSError("worker interface close failed")
    interface = FakeCANInterface([], stop_event, close_error=close_error)
    engine = MonitoringEngine(interface, CANFrameProcessor())

    engine.start()

    try:
        assert interface.receive_started.wait(timeout=1)
        engine.stop()

        assert engine.worker_exception is close_error
        assert len(engine.errors) == 1
        assert engine.errors[0].category == MonitoringErrorCategory.TRANSPORT
        assert engine.errors[0].exception is close_error
        assert interface.close_calls == 1
    finally:
        if engine.is_running:
            engine.stop()


def test_close_failure_does_not_replace_earlier_worker_exception():
    stop_event = Event()
    receive_error = OSError("worker receive failed")
    close_error = OSError("worker close failed")
    interface = FakeCANInterface(
        [],
        stop_event,
        receive_error=receive_error,
        close_error=close_error,
    )
    engine = MonitoringEngine(interface, CANFrameProcessor())

    engine.start()

    try:
        assert interface.closed.wait(timeout=1)
        engine.stop()

        assert engine.worker_exception is receive_error
        assert len(engine.errors) == 2
        assert engine.errors[0].category == MonitoringErrorCategory.TRANSPORT
        assert engine.errors[0].exception is receive_error
        assert engine.errors[1].category == MonitoringErrorCategory.TRANSPORT
        assert engine.errors[1].exception is close_error
    finally:
        if engine.is_running:
            engine.stop()


def test_error_snapshot_and_entries_are_immutable():
    stop_event = Event()
    frame_error = CANFrameError("invalid CAN frame")
    engine, _, _ = create_engine([frame_error], stop_event)

    engine.run(stop_event)
    errors = engine.errors

    assert isinstance(errors, tuple)
    with pytest.raises(AttributeError):
        errors.append(errors[0])
    with pytest.raises(FrozenInstanceError):
        errors[0].message = "changed"


def test_worker_start_failure_preserves_error_when_interface_close_fails(
    monkeypatch,
):
    class FailingThread:
        def __init__(self, target, args, name):
            self.target = target
            self.args = args
            self.name = name

        def start(self):
            raise start_error

        def is_alive(self):
            return False

    start_error = RuntimeError("thread start failed")
    cleanup_error = OSError("interface close failed")
    stop_event = Event()
    interface = FakeCANInterface([], stop_event, close_error=cleanup_error)
    engine = MonitoringEngine(interface, CANFrameProcessor())
    monkeypatch.setattr(
        "core.monitoring.monitoring_engine.Thread",
        FailingThread,
    )

    with pytest.raises(RuntimeError, match="thread start failed") as exception_info:
        engine.start()

    assert exception_info.value is start_error
    assert exception_info.value.__cause__ is cleanup_error
    assert interface.open_calls == 1
    assert interface.close_calls == 1
    assert not interface.is_open
    assert engine._worker is None
    assert engine._stop_event is None
    assert not engine.is_running


def test_open_failure_closes_partially_acquired_interface():
    stop_event = Event()
    open_error = RuntimeError("interface open failed")
    interface = FakeCANInterface([], stop_event, open_error=open_error)
    engine = MonitoringEngine(interface, CANFrameProcessor())

    with pytest.raises(RuntimeError) as exception_info:
        engine.start()

    assert exception_info.value is open_error
    assert interface.open_calls == 1
    assert interface.close_calls == 1
    assert not interface.is_open
    assert interface.receive_calls == 0
    assert not engine.is_running


def test_open_failure_remains_primary_when_cleanup_also_fails():
    stop_event = Event()
    open_error = RuntimeError("interface open failed")
    cleanup_error = OSError("interface cleanup failed")
    interface = FakeCANInterface(
        [],
        stop_event,
        open_error=open_error,
        close_error=cleanup_error,
    )
    engine = MonitoringEngine(interface, CANFrameProcessor())

    with pytest.raises(RuntimeError) as exception_info:
        engine.start()

    assert exception_info.value is open_error
    assert exception_info.value.__cause__ is cleanup_error
    assert interface.close_calls == 1
    assert interface.receive_calls == 0


def test_duplicate_start_is_rejected():
    stop_event = Event()
    interface = FakeCANInterface([], stop_event)
    engine = MonitoringEngine(interface, CANFrameProcessor())

    engine.start()

    try:
        assert interface.receive_started.wait(timeout=1)

        with pytest.raises(RuntimeError, match="already running"):
            engine.start()

        assert interface.open_calls == 1
    finally:
        engine.stop()

    assert interface.close_calls == 1


def test_engine_can_restart_and_clears_worker_exception():
    stop_event = Event()
    receive_error = RuntimeError("first worker failed")
    interface = FakeCANInterface([], stop_event, receive_error=receive_error)
    engine = MonitoringEngine(interface, CANFrameProcessor())

    engine.start()

    try:
        assert interface.closed.wait(timeout=1)
        engine.stop()
        assert engine.worker_exception is receive_error
        assert len(engine.errors) == 1
        assert engine.errors[0].exception is receive_error

        interface.receive_error = None
        interface.receive_started.clear()
        interface.closed.clear()

        engine.start()
        assert engine.worker_exception is None
        assert engine.errors == ()
        assert interface.receive_started.wait(timeout=1)
        engine.stop()

        assert not engine.is_running
        assert interface.open_calls == 2
        assert interface.close_calls == 2
        assert interface.sent_frames == []
    finally:
        if engine.is_running:
            engine.stop()


def test_stopping_inactive_engine_is_a_no_op():
    stop_event = Event()
    interface = FakeCANInterface([], stop_event)
    engine = MonitoringEngine(interface, CANFrameProcessor())

    engine.stop()

    assert not engine.is_running
    assert interface.open_calls == 0
    assert interface.close_calls == 0


@pytest.mark.parametrize("timeout", [True, False, "1", None])
def test_stop_rejects_non_numeric_and_boolean_timeouts(timeout):
    stop_event = Event()
    engine, _, _ = create_engine([], stop_event)

    with pytest.raises(TypeError):
        engine.stop(timeout=timeout)


@pytest.mark.parametrize("timeout", [-1, float("nan"), float("inf"), -float("inf")])
def test_stop_rejects_negative_and_non_finite_timeouts(timeout):
    stop_event = Event()
    engine, _, _ = create_engine([], stop_event)

    with pytest.raises(ValueError):
        engine.stop(timeout=timeout)


def test_stop_timeout_does_not_close_interface_while_worker_is_using_it():
    stop_event = Event()
    receive_gate = Event()
    interface = FakeCANInterface([], stop_event, receive_gate=receive_gate)
    engine = MonitoringEngine(interface, CANFrameProcessor())

    engine.start()

    try:
        assert interface.receive_started.wait(timeout=1)

        with pytest.raises(TimeoutError, match="did not stop"):
            engine.stop(timeout=0)

        assert engine.is_running
        assert interface.close_calls == 0

        receive_gate.set()
        engine.stop(timeout=1)

        assert not engine.is_running
        assert interface.close_calls == 1
        assert interface.sent_frames == []
    finally:
        receive_gate.set()
        if engine.is_running:
            engine.stop(timeout=1)
