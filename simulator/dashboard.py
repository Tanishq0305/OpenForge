
from datetime import datetime, timezone

from core.network.node_registry import NodeRegistry
from core.monitoring.heartbeat_monitor import (
    HeartbeatMonitor,
    HeartbeatStatus,
)


class TerminalDashboard:
    """Displays CANopen network information in the terminal."""

    GREEN = "\033[92m"
    RED = "\033[91m"
    YELLOW = "\033[93m"
    CYAN = "\033[96m"
    RESET = "\033[0m"

    def __init__(
        self,
        registry: NodeRegistry,
        monitor: HeartbeatMonitor,
    ):
        self._registry = registry
        self._monitor = monitor

    def render(
        self,
        events: list[str] | None = None,
        now: datetime | None = None,
    ) -> None:

        if now is None:
            now = datetime.now(timezone.utc)

        if now.tzinfo is None:
            raise ValueError("Dashboard timestamp must include a timezone.")

        nodes = self._registry.get_all_nodes()

        online_count = sum(
            self._monitor.get_status(node.node_id, now)
            == HeartbeatStatus.ONLINE
            for node in nodes
        )

        offline_count = sum(
            self._monitor.get_status(node.node_id, now)
            == HeartbeatStatus.OFFLINE
            for node in nodes
        )

        print("\033[2J\033[H", end="")

        print(f"{self.CYAN}{'=' * 68}{self.RESET}")
        print(f"{self.CYAN}              OPENFORGE NETWORK MONITOR{self.RESET}")
        print(f"{self.CYAN}{'=' * 68}{self.RESET}")

        print(f"Time: {now.astimezone().strftime('%Y-%m-%d %H:%M:%S')}")
        print("Network: SOFTWARE SIMULATION")
        print()

        print(f"Total nodes : {len(nodes)}")
        print(f"{self.GREEN}Online      : {online_count}{self.RESET}")
        print(f"{self.RED}Offline     : {offline_count}{self.RESET}")

        print()
        print("-" * 68)
        print(
            f"{'NODE ID':<10}"
            f"{'NMT STATE':<22}"
            f"{'LAST HEARTBEAT':<22}"
            f"{'STATUS':<14}"
        )
        print("-" * 68)

        for node in sorted(nodes, key=lambda item: item.node_id):
            status = self._monitor.get_status(node.node_id, now)

            if status == HeartbeatStatus.ONLINE:
                status_text = f"{self.GREEN}ONLINE{self.RESET}"
            elif status == HeartbeatStatus.OFFLINE:
                status_text = f"{self.RED}OFFLINE{self.RESET}"
            else:
                status_text = f"{self.YELLOW}UNKNOWN{self.RESET}"

            if node.last_heartbeat is None:
                heartbeat_age = "Never"
            else:
                age = (now - node.last_heartbeat).total_seconds()
                heartbeat_age = f"{age:.2f} sec ago"

            print(
                f"{node.node_id:<10}"
                f"{node.state.value:<22}"
                f"{heartbeat_age:<22}"
                f"{status_text}"
            )

        print("-" * 68)
        print(f"\n{self.CYAN}RECENT NETWORK EVENTS{self.RESET}")

        if not events:
            print("No network events recorded.")

        else:
            for event in events[-8:]:
                print(f"  {event}")

        print()
        print("Press Ctrl+C to stop the simulation.")
