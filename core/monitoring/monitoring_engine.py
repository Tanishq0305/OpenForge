import math
from collections import deque
from datetime import datetime, timezone
from threading import Event, Lock, Thread, current_thread
from time import monotonic
from typing import Callable

from core.monitoring.heartbeat_monitor import (
    HeartbeatMonitor,
    HeartbeatStatus,
    HeartbeatStatusChange,
)
from core.monitoring.monitoring_error import (
    MonitoringError,
    MonitoringErrorCategory,
)
from core.monitoring.monitoring_statistics import (
    MonitoringStatistics,
    MonitoringStatisticsTracker,
)
from core.network.can_frame import CANFrame
from core.network.can_frame_error import CANFrameError
from core.network.can_interface import CANInterface
from core.network.frame_processor import CANFrameProcessor
from core.network.processing_result import ProcessingResult, ProcessingStatus


_STATUS_CHANGE_HISTORY_CAPACITY = 1000


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class MonitoringEngine:
    """Receive CAN frames synchronously or through a managed worker thread.

    Lifecycle methods and status access are thread-safe. ``run`` remains a
    synchronous receive loop; callers should not invoke it concurrently with
    the managed worker started by ``start``. For a started worker, ``open`` is
    called on the caller thread and ``receive``/``close`` run on the worker
    thread. CANInterface implementations must support this thread handoff;
    these methods are not called concurrently by the engine. If opening fails,
    ``start`` calls ``close`` on the caller thread to clean up partial
    acquisition. After a worker starts, it owns interface closure, including
    when receive or processing fails. External registry modifications and
    heartbeat timeout configuration should be completed before the worker
    starts. Heartbeat updates produced by the engine's CANopen frame processor
    occur sequentially on the monitoring worker alongside timeout evaluation.
    """

    def __init__(
        self,
        can_interface: CANInterface,
        frame_processor: CANFrameProcessor,
        idle_wait_seconds: float = 0.001,
        max_error_history: int = 1000,
        heartbeat_monitor: HeartbeatMonitor | None = None,
        timeout_check_interval_seconds: float = 0.1,
        utc_clock: Callable[[], datetime] = _utc_now,
        monotonic_clock: Callable[[], float] = monotonic,
    ) -> None:
        if not isinstance(can_interface, CANInterface):
            raise TypeError("Expected a CANInterface instance.")

        if not isinstance(frame_processor, CANFrameProcessor):
            raise TypeError("Expected a CANFrameProcessor instance.")

        if isinstance(idle_wait_seconds, bool) or not isinstance(
            idle_wait_seconds,
            (int, float),
        ):
            raise TypeError("Idle wait must be a number of seconds.")

        if not math.isfinite(idle_wait_seconds) or idle_wait_seconds < 0:
            raise ValueError("Idle wait must be a finite, non-negative value.")

        if not isinstance(max_error_history, int) or isinstance(
            max_error_history,
            bool,
        ):
            raise TypeError("Maximum error history must be an integer.")

        if max_error_history <= 0:
            raise ValueError("Maximum error history must be greater than zero.")

        if heartbeat_monitor is not None and not isinstance(
            heartbeat_monitor,
            HeartbeatMonitor,
        ):
            raise TypeError("Expected a HeartbeatMonitor instance or None.")

        if isinstance(timeout_check_interval_seconds, bool) or not isinstance(
            timeout_check_interval_seconds,
            (int, float),
        ):
            raise TypeError("Timeout check interval must be a number of seconds.")

        if (
            not math.isfinite(timeout_check_interval_seconds)
            or timeout_check_interval_seconds <= 0
        ):
            raise ValueError(
                "Timeout check interval must be a finite, positive value."
            )

        if not callable(utc_clock):
            raise TypeError("UTC clock must be callable.")

        if not callable(monotonic_clock):
            raise TypeError("Monotonic clock must be callable.")

        self._can_interface = can_interface
        self._frame_processor = frame_processor
        self._idle_wait_seconds = idle_wait_seconds
        self._heartbeat_monitor = heartbeat_monitor
        self._timeout_check_interval_seconds = timeout_check_interval_seconds
        self._utc_clock = utc_clock
        self._monotonic_clock = monotonic_clock
        self._last_monotonic_time: int | float | None = None
        self._statistics = MonitoringStatisticsTracker()
        self._lifecycle_lock = Lock()
        self._worker: Thread | None = None
        self._stop_event: Event | None = None
        self._worker_exception: Exception | None = None
        self._errors: deque[MonitoringError] = deque(maxlen=max_error_history)
        self._previous_statuses: dict[int, HeartbeatStatus] = {}
        self._status_changes: deque[HeartbeatStatusChange] = deque(
            maxlen=_STATUS_CHANGE_HISTORY_CAPACITY
        )

    def run(self, stop_event: Event) -> None:
        """Synchronously receive and process until ``stop_event`` is set."""
        if not isinstance(stop_event, Event):
            raise TypeError("Expected a threading.Event instance.")

        with self._lifecycle_lock:
            if (
                self._worker is not None
                and self._worker.is_alive()
                and current_thread() is not self._worker
            ):
                raise RuntimeError(
                    "Cannot run synchronously while the worker is active."
                )

        next_timeout_check = (
            self._get_monotonic_time()
            if self._heartbeat_monitor is not None
            else None
        )

        while not stop_event.is_set():
            if (
                self._heartbeat_monitor is not None
                and next_timeout_check is not None
            ):
                current_monotonic_time = self._get_monotonic_time()

                if current_monotonic_time >= next_timeout_check:
                    now = self._get_utc_now()
                    self._evaluate_heartbeat_statuses(now)
                    next_timeout_check = (
                        self._get_monotonic_time()
                        + self._timeout_check_interval_seconds
                    )

            try:
                frame = self._can_interface.receive()
            except CANFrameError as error:
                self._statistics.record_invalid()
                self._record_error(MonitoringErrorCategory.FRAME, error)
                continue
            except Exception as error:
                self._record_error(MonitoringErrorCategory.TRANSPORT, error)
                raise

            if frame is None:
                wait_seconds = self._idle_wait_seconds

                if next_timeout_check is not None:
                    remaining = max(
                        0.0,
                        next_timeout_check - self._get_monotonic_time(),
                    )
                    wait_seconds = min(wait_seconds, remaining)

                stop_event.wait(wait_seconds)
                continue

            if not isinstance(frame, CANFrame):
                error = TypeError(
                    "CANInterface.receive() must return a CANFrame or None."
                )
                self._record_error(MonitoringErrorCategory.TRANSPORT, error)
                raise error

            self._statistics.record_received()

            try:
                result = self._frame_processor.process(frame)

                if not isinstance(result, ProcessingResult):
                    raise TypeError(
                        "CANFrameProcessor.process() must return a "
                        "ProcessingResult."
                    )

                if not isinstance(result.status, ProcessingStatus):
                    raise TypeError(
                        "ProcessingResult.status must be a recognized "
                        "ProcessingStatus."
                    )

                if result.status is ProcessingStatus.PROCESSED:
                    self._statistics.record_processed()
                elif result.status is ProcessingStatus.UNSUPPORTED:
                    self._statistics.record_unsupported()
                elif result.status is ProcessingStatus.REJECTED:
                    self._statistics.record_rejected()
                else:
                    raise ValueError(
                        "CANFrameProcessor returned an unsupported "
                        "ProcessingStatus."
                    )
            except Exception as error:
                self._statistics.record_processing_error()
                self._record_error(MonitoringErrorCategory.PROCESSING, error)
                raise

    def start(self) -> None:
        """Open the interface and start the background receive worker."""
        with self._lifecycle_lock:
            if self._worker is not None and self._worker.is_alive():
                raise RuntimeError("Monitoring engine is already running.")

            self._worker_exception = None
            try:
                self._can_interface.open()
            except BaseException as open_error:
                try:
                    self._can_interface.close()
                except BaseException as cleanup_error:
                    raise open_error from cleanup_error
                raise

            self._errors.clear()
            stop_event = Event()
            worker = Thread(
                target=self._run_worker,
                args=(stop_event,),
                name="OpenForgeMonitoringEngine",
            )
            self._stop_event = stop_event
            self._worker = worker

            try:
                worker.start()
            except BaseException as start_error:
                self._worker = None
                self._stop_event = None

                try:
                    self._can_interface.close()
                except BaseException as cleanup_error:
                    raise start_error from cleanup_error

                raise

    def stop(self, timeout: float = 5.0) -> None:
        """Request worker shutdown and wait up to ``timeout`` seconds.

        Stopping an inactive engine is a no-op. A timeout raises
        ``TimeoutError`` and leaves interface closure to the worker after it
        eventually exits.
        """
        self._validate_timeout(timeout)

        with self._lifecycle_lock:
            worker = self._worker
            stop_event = self._stop_event

            if worker is None or not worker.is_alive():
                return

            if current_thread() is worker:
                raise RuntimeError("The monitoring worker cannot stop itself.")

            if stop_event is None:
                raise RuntimeError("Monitoring worker has no stop event.")

            stop_event.set()

        worker.join(timeout)

        if worker.is_alive():
            raise TimeoutError(
                f"Monitoring engine did not stop within {timeout} seconds."
            )

    @staticmethod
    def _validate_timeout(timeout: float) -> None:
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
            raise TypeError("Timeout must be a number of seconds.")

        if not math.isfinite(timeout) or timeout < 0:
            raise ValueError("Timeout must be a finite, non-negative value.")

    def _run_worker(self, stop_event: Event) -> None:
        try:
            self.run(stop_event)
        except Exception as error:
            with self._lifecycle_lock:
                self._worker_exception = error
        finally:
            try:
                self._can_interface.close()
            except Exception as error:
                self._record_error(MonitoringErrorCategory.TRANSPORT, error)
                with self._lifecycle_lock:
                    if self._worker_exception is None:
                        self._worker_exception = error

    def _record_error(
        self,
        category: MonitoringErrorCategory,
        exception: Exception,
    ) -> None:
        message = str(exception) or type(exception).__name__
        error = MonitoringError(
            category=category,
            message=message,
            exception=exception,
            timestamp=datetime.now(timezone.utc),
        )

        with self._lifecycle_lock:
            self._errors.append(error)

    def _get_utc_now(self) -> datetime:
        now = self._utc_clock()

        if not isinstance(now, datetime):
            raise TypeError("UTC clock must return a datetime value.")

        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("UTC clock must return a timezone-aware value.")

        return now.astimezone(timezone.utc)

    def _get_monotonic_time(self) -> float:
        """Return a validated, non-decreasing monotonic clock sample."""
        value = self._monotonic_clock()

        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TypeError("Monotonic clock must return a numeric value.")

        try:
            is_finite = math.isfinite(value)
        except OverflowError as error:
            raise ValueError(
                "Monotonic clock must return a finite value."
            ) from error

        if not is_finite:
            raise ValueError("Monotonic clock must return a finite value.")

        previous_value = self._last_monotonic_time
        if previous_value is not None and value < previous_value:
            raise ValueError(
                "Monotonic clock moved backwards: "
                f"{value} is earlier than {previous_value}."
            )

        self._last_monotonic_time = value
        return value

    def _evaluate_heartbeat_statuses(self, now: datetime) -> None:
        if self._heartbeat_monitor is None:
            return

        statuses = self._heartbeat_monitor.get_all_statuses(now=now)

        for node_id in tuple(self._previous_statuses):
            if node_id not in statuses:
                del self._previous_statuses[node_id]

        reportable_transitions = {
            (HeartbeatStatus.UNKNOWN, HeartbeatStatus.OFFLINE),
            (HeartbeatStatus.ONLINE, HeartbeatStatus.OFFLINE),
            (HeartbeatStatus.OFFLINE, HeartbeatStatus.ONLINE),
        }

        for node_id, current_status in statuses.items():
            previous_status = self._previous_statuses.get(
                node_id,
                HeartbeatStatus.UNKNOWN,
            )

            if (previous_status, current_status) in reportable_transitions:
                status_change = HeartbeatStatusChange(
                    node_id=node_id,
                    previous_status=previous_status,
                    current_status=current_status,
                    timestamp=now,
                )

                with self._lifecycle_lock:
                    self._status_changes.append(status_change)

            self._previous_statuses[node_id] = current_status

    @property
    def is_running(self) -> bool:
        """Whether the managed worker thread is currently alive."""
        with self._lifecycle_lock:
            return self._worker is not None and self._worker.is_alive()

    @property
    def worker_exception(self) -> Exception | None:
        """Return the latest unexpected worker exception, if any."""
        with self._lifecycle_lock:
            return self._worker_exception

    @property
    def errors(self) -> tuple[MonitoringError, ...]:
        """Return an immutable, thread-safe snapshot of recorded errors."""
        with self._lifecycle_lock:
            return tuple(self._errors)

    @property
    def status_changes(self) -> tuple[HeartbeatStatusChange, ...]:
        """Return an immutable snapshot of heartbeat status transitions."""
        with self._lifecycle_lock:
            return tuple(self._status_changes)

    @property
    def statistics(self) -> MonitoringStatistics:
        """Return an immutable snapshot of lifetime monitoring statistics."""
        return self._statistics.get_snapshot()
