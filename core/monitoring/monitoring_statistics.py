from dataclasses import dataclass
from threading import Lock


@dataclass(frozen=True)
class MonitoringStatistics:
    """Immutable snapshot of monitoring frame counters."""

    received_frames: int = 0
    processed_frames: int = 0
    unsupported_frames: int = 0
    rejected_frames: int = 0
    invalid_frames: int = 0
    processing_errors: int = 0

    def __post_init__(self) -> None:
        counters = (
            self.received_frames,
            self.processed_frames,
            self.unsupported_frames,
            self.rejected_frames,
            self.invalid_frames,
            self.processing_errors,
        )

        if any(
            not isinstance(counter, int) or isinstance(counter, bool)
            for counter in counters
        ):
            raise TypeError("Monitoring statistics counters must be integers.")

        if any(counter < 0 for counter in counters):
            raise ValueError("Monitoring statistics counters cannot be negative.")


class MonitoringStatisticsTracker:
    """Thread-safe tracker for monitoring statistics."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._counters = {
            "received_frames": 0,
            "processed_frames": 0,
            "unsupported_frames": 0,
            "rejected_frames": 0,
            "invalid_frames": 0,
            "processing_errors": 0,
        }

    def _increment(self, counter_name: str) -> None:
        with self._lock:
            self._counters[counter_name] += 1

    def record_received(self) -> None:
        """Record a received frame."""
        self._increment("received_frames")

    def record_processed(self) -> None:
        """Record a processed frame."""
        self._increment("processed_frames")

    def record_unsupported(self) -> None:
        """Record an unsupported frame."""
        self._increment("unsupported_frames")

    def record_rejected(self) -> None:
        """Record a rejected frame."""
        self._increment("rejected_frames")

    def record_invalid(self) -> None:
        """Record an invalid frame."""
        self._increment("invalid_frames")

    def record_processing_error(self) -> None:
        """Record a frame processing error."""
        self._increment("processing_errors")

    def get_snapshot(self) -> MonitoringStatistics:
        """Return an immutable snapshot of the current counters."""
        with self._lock:
            return MonitoringStatistics(**self._counters)
