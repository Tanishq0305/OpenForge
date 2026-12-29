
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum

from core.network.node_registry import NodeRegistry


class HeartbeatStatus(Enum):
    UNKNOWN = "unknown"
    ONLINE = "online"
    OFFLINE = "offline"


@dataclass(frozen=True)
class HeartbeatStatusChange:
    """Immutable record of an observed heartbeat status transition."""

    node_id: int
    previous_status: HeartbeatStatus
    current_status: HeartbeatStatus
    timestamp: datetime

    def __post_init__(self) -> None:
        if not isinstance(self.timestamp, datetime):
            raise TypeError("Timestamp must be a datetime value.")

        if self.timestamp.tzinfo is None or self.timestamp.utcoffset() is None:
            raise ValueError("Timestamp must be timezone-aware.")

        object.__setattr__(
            self,
            "timestamp",
            self.timestamp.astimezone(timezone.utc),
        )


class HeartbeatMonitor:
    """Checks whether CANopen nodes are within their heartbeat timeout."""

    def __init__(self, registry: NodeRegistry):
        self._registry = registry
        self._timeouts: dict[int, timedelta] = {}

    @staticmethod
    def _validate_node_id(node_id: int) -> None:
        if not isinstance(node_id, int) or isinstance(node_id, bool):
            raise TypeError("Node ID must be an integer.")

        if not 1 <= node_id <= 127:
            raise ValueError("CANopen Node ID must be between 1 and 127.")

    def set_timeout(self, node_id: int, timeout: timedelta) -> None:
        """Configure the heartbeat consumer timeout for a node."""
        self._validate_node_id(node_id)

        if not isinstance(timeout, timedelta):
            raise TypeError("Timeout must be a datetime.timedelta value.")

        if timeout <= timedelta(0):
            raise ValueError("Heartbeat timeout must be greater than zero.")

        self._timeouts[node_id] = timeout

    def get_status(
        self,
        node_id: int,
        now: datetime | None = None,
    ) -> HeartbeatStatus:
        """Return the current heartbeat status of a node."""
        self._validate_node_id(node_id)

        node = self._registry.get_node(node_id)

        if node is None or node.last_heartbeat is None:
            return HeartbeatStatus.UNKNOWN

        timeout = self._timeouts.get(node_id)

        if timeout is None:
            return HeartbeatStatus.UNKNOWN

        if now is None:
            now = datetime.now(timezone.utc)

        if now.tzinfo is None:
            raise ValueError("Current timestamp must include a timezone.")

        elapsed = now - node.last_heartbeat

        if elapsed >= timeout:
            return HeartbeatStatus.OFFLINE

        return HeartbeatStatus.ONLINE

    def get_all_statuses(
        self,
        now: datetime | None = None,
    ) -> dict[int, HeartbeatStatus]:
        """Return the current status for each tracked node."""
        if now is None:
            now = datetime.now(timezone.utc)

        nodes = self._registry.get_all_nodes()

        return {
            node.node_id: self.get_status(node.node_id, now=now)
            for node in nodes
        }
