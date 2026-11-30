
import time
from datetime import datetime, timedelta, timezone

from core.network.node_registry import NodeRegistry, NMTState
from core.monitoring.heartbeat_monitor import (
    HeartbeatMonitor,
    HeartbeatStatus,
)
from adapters.canopen.canopen_handler import CANopenHandler
from adapters.canopen.message_handler import HeartbeatProcessor
from core.network.frame_processor import CANFrameProcessor
from simulator.canopen_node import VirtualCANopenNode
from simulator.network import CANopenNetworkSimulator
from simulator.dashboard import TerminalDashboard


def main():
    registry = NodeRegistry()
    monitor = HeartbeatMonitor(registry)

    heartbeat_processor = HeartbeatProcessor(registry)
    canopen_handler = CANopenHandler(heartbeat_processor)

    frame_processor = CANFrameProcessor()
    frame_processor.register_handler(canopen_handler)

    network = CANopenNetworkSimulator(frame_processor)
    dashboard = TerminalDashboard(registry, monitor)

    heartbeat_interval = timedelta(seconds=1)
    heartbeat_timeout = timedelta(seconds=3)

    # Create three virtual CANopen devices.
    node1 = VirtualCANopenNode(
        1, NMTState.OPERATIONAL, heartbeat_interval
    )

    node2 = VirtualCANopenNode(
        2, NMTState.PRE_OPERATIONAL, heartbeat_interval
    )

    node3 = VirtualCANopenNode(
        3, NMTState.OPERATIONAL, heartbeat_interval
    )

    for node in (node1, node2, node3):
        network.add_node(node)
        monitor.set_timeout(node.node_id, heartbeat_timeout)

    events = []
    previous_status = {}

    start_time = time.monotonic()
    last_render = 0.0

    # Simulation scenario.
    node3_stop_time = 5
    node3_resume_time = 11
    simulation_duration = 16

    print("Starting OpenForge CANopen Network Simulation...")

    try:
        node3_stopped = False
        node3_resumed = False
        while True:
            elapsed = time.monotonic() - start_time
            now = datetime.now(timezone.utc)

            # Track whether each transition has already occurred.
            # These variables are initialized before the while loop.
            if elapsed >= node3_stop_time and not node3_stopped:
               node3.stop()
               node3_stopped = True
               events.append(
                      f"[{elapsed:05.2f}s] Node 3 stopped sending heartbeats."
              )

            if elapsed >= node3_resume_time and not node3_resumed:
               node3.resume()
               node3_resumed = True
               events.append(
                     f"[{elapsed:05.2f}s] Node 3 resumed heartbeat transmission."
             )


            # Generate and process due heartbeat frames.
            frames = network.step(now)

            for frame in frames:
                events.append(
                    f"[{elapsed:05.2f}s] Heartbeat received: "
                    f"COB-ID 0x{frame.can_id:03X}, "
                    f"Data {frame.data.hex().upper()}"
                )

            # Detect changes in node availability.
            for node in (node1, node2, node3):
                status = monitor.get_status(node.node_id, now)
                previous = previous_status.get(
                    node.node_id,
                    HeartbeatStatus.UNKNOWN,
                )

                if status != previous:
                    if status == HeartbeatStatus.OFFLINE:
                        events.append(
                            f"[{elapsed:05.2f}s] ALERT: "
                            f"Node {node.node_id} is OFFLINE."
                        )

                    elif (
                        status == HeartbeatStatus.ONLINE
                        and previous == HeartbeatStatus.OFFLINE
                    ):
                        events.append(
                            f"[{elapsed:05.2f}s] RECOVERY: "
                            f"Node {node.node_id} is ONLINE again."
                        )

                    previous_status[node.node_id] = status

            # Refresh dashboard twice per second.
            if elapsed - last_render >= 0.5:
                dashboard.render(events, now)
                last_render = elapsed

            if elapsed >= simulation_duration:
                dashboard.render(events, now)
                print("\nSimulation completed.")
                break

            time.sleep(0.1)

    except KeyboardInterrupt:
        print("\nSimulation stopped by user.")


if __name__ == "__main__":
    main()
