# OpenForge

**Open-source tools for industrial automation, embedded systems, and industrial interoperability.**

OpenForge is an open-source initiative to build accessible, modular, and vendor-neutral software for industrial communication, device monitoring, and diagnostics.

The long-term goal is to make it easier to connect, observe, and understand industrial devices across vendors and protocols using open standards and reusable components.

> **Current focus:** building the CANopen Network Explorer foundation, starting with heartbeat monitoring, a software network simulator, and Linux SocketCAN communication.

## Vision

Contribute to an open industrial technology ecosystem by developing practical tools that engineers, developers, researchers, and organizations can adopt, extend, and improve.

## Project principles

- **Vendor-neutral:** prioritize open standards and interoperable interfaces.
- **Modular:** keep protocol handlers, transport adapters, and core processing components separate.
- **Observable:** make network activity and device status easier to inspect.
- **Safety-conscious:** begin with read-only monitoring and diagnostics, not machine control.
- **Open and collaborative:** build reusable components and welcome technical contributions.

## Current capabilities

The repository currently contains the following implemented foundations:

- **CANopen node registry:** maintains observed node records, NMT states, and last-heartbeat timestamps.
- **Heartbeat monitoring:** determines whether observed nodes are online, offline, or in an unknown state using configurable timeouts.
- **Heartbeat parsing and processing:** parses standard CANopen heartbeat COB-IDs and state bytes, then updates the node registry.
- **Software CANopen simulation:** virtual nodes and a network simulator generate heartbeat traffic for repeatable development and testing.
- **Terminal dashboard:** displays simulated node status and heartbeat activity.
- **Extensible CAN frame processing:** routes frames through registered protocol handlers and reports processed, unsupported, or rejected frames.
- **Monitoring engine:** continuously receives CAN frames through `CANInterface`, processes them through `CANFrameProcessor`, and supports a managed background worker lifecycle.
- **Monitoring diagnostics:** keeps bounded frame, transport, and processing error history; evaluates CANopen heartbeat timeouts and records status transitions; and exposes cumulative frame statistics through immutable snapshots.
- **Linux SocketCAN adapter:** sends and receives Classical CAN frames through Linux CAN interfaces using the SocketCAN raw-socket API.
- **Integration testing:** exercises the SocketCAN adapter and an end-to-end CANopen heartbeat path using Linux's `vcan0` virtual CAN interface.

The monitoring engine is read-only: it does not automatically transmit CAN frames or control machinery.

### Implemented scope and validation

The current SocketCAN adapter supports Classical CAN standard (11-bit) and extended (29-bit) identifiers. The CAN frame data model can represent CAN FD payload lengths, but CAN FD transport is not implemented by the current SocketCAN adapter.

The latest local validation completed with **192 tests passing and 3 skipped**. The skipped tests are SocketCAN integration tests that require `vcan0`, which was unavailable in the local validation environment.

**Validation boundary:** `vcan0` exercises the Linux SocketCAN software interface. It is not a physical CAN controller, transceiver, bus, or CANopen device. Physical hardware validation has not yet been completed.

## Architecture

The current processing path is designed to keep transport and protocol handling separate:

```text
CANInterface
     |
     v
MonitoringEngine -----> CANFrameProcessor -> registered handler
     |                                           |
     |                                           v
     |                                     CANopenHandler
     |                                           |
     |                                           v
     |                                     HeartbeatProcessor
     |                                           |
     |                                           v
     |                                      NodeRegistry
     |                                           ^
     +-----------------> HeartbeatMonitor -------+
     |
     +-----------------> MonitoringStatisticsTracker
```

- **Transport adapters** provide frames from a CAN interface or the software virtual bus.
- **CANFrameProcessor** selects the registered protocol handler for each frame.
- **CANopenHandler** delegates recognized heartbeat frames to the CANopen heartbeat processor.
- **MonitoringEngine** owns continuous reception, worker startup and shutdown, error history, heartbeat timeout evaluation, and status transition history.
- **HeartbeatMonitor** evaluates node timeouts through `NodeRegistry`; the engine evaluates it periodically, including when no frames arrive.
- **MonitoringStatisticsTracker** maintains cumulative, thread-safe counters for received, processed, unsupported, rejected, invalid, and processing-error outcomes.
- **Core components** maintain node state and evaluate heartbeat timeouts. Monitoring remains read-only and does not automatically transmit CAN frames or control machinery.

This separation is intended to make it possible to add further protocol handlers and transport adapters without coupling them to the simulator.

## Development milestones

| Milestone | Scope | Status |
|---|---|---|
| 1 | CANopen node registry | Completed |
| 2 | Heartbeat monitoring | Completed |
| 3 | Heartbeat parser, processor, virtual nodes, and network simulator | Completed |
| 4 | Terminal dashboard and runnable demo | Completed |
| 5 | Extensible CAN frame-processing architecture | Completed |
| 6 | Linux SocketCAN adapter and integration tests | Completed |
| 7.1 | Monitoring statistics tracker | Completed |
| 7.2 | Continuous receive loop | Completed |
| 7.3 | Monitoring engine worker lifecycle | Completed |
| 7.4 | Transport and processing error handling | Completed |
| 7.5 | CANopen heartbeat timeout evaluation | Completed |
| 7.6 | Monitoring statistics integration | Completed |

## Technology

### Currently used

- Python 3.12
- Linux and WSL2 development environment
- Linux SocketCAN and `vcan`
- CANopen heartbeat protocol
- Git and GitHub
- pytest

### Planned or under consideration

- FastAPI backend
- C/C++ components where they provide a clear systems-level benefit
- React and TypeScript graphical interface
- SQLite persistence and historical monitoring
- Additional industrial protocol adapters, including Modbus and OPC UA
- CMake and CTest for future native components

Technology choices may evolve as the architecture develops. Planned technologies are not necessarily implemented in the current codebase.

## Repository structure

```text
openforge/
├── adapters/
│   ├── canopen/
│   └── socketcan/
├── backend/
│   └── app/
├── core/
│   ├── network/
│   └── monitoring/
├── simulator/
├── examples/
├── tests/
│   └── integration/
├── docs/
├── .gitignore
├── LICENSE
├── README.md
└── pytest.ini
```

## Getting started

OpenForge is currently developed and tested on Linux. The development environment used for the current milestone is Ubuntu 24.04 under WSL2.

### 1. Clone the repository

```bash
git clone https://github.com/Tanishq0305/OpenForge.git
cd OpenForge
```

### 2. Create and activate a virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install the test dependency

```bash
python -m pip install pytest
```

### 4. Run the software simulation demo

```bash
python -m simulator.run_demo
```

### 5. Run the test suite

```bash
pytest -v
```

The SocketCAN integration tests use `vcan0`. On a Linux environment with the required kernel support and permissions, the interface can be created with:

```bash
sudo modprobe vcan
sudo ip link add dev vcan0 type vcan
sudo ip link set up vcan0
```

If `vcan0` is unavailable, the integration tests are skipped by their availability check; the remaining unit tests can still run.

## Roadmap

Milestones 7.1–7.6 are complete, covering the statistics tracker, continuous receive loop, worker lifecycle, structured error handling, heartbeat timeout evaluation, and statistics integration.

The next areas of development include:

1. **Network observability:** add traffic rates, observed identifiers, and further network activity statistics.
2. **CANopen functionality:** expand beyond heartbeat observation toward node discovery, Object Dictionary inspection, and SDO read operations.
3. **Application layer:** introduce persistence, an API, and an initial graphical monitoring interface when the core workflow is stable.
4. **Protocol expansion:** investigate additional industrial protocols such as Modbus and OPC UA.
5. **Intelligent diagnostics:** explore rule-based diagnostics and, later, AI-assisted explanations and anomaly detection. Any AI functionality is intended to be advisory, not a machine-control mechanism.

## Limitations and safety

- The current CANopen implementation focuses on heartbeat messages; it is not a complete CANopen stack.
- The SocketCAN adapter currently supports Classical CAN only. CAN FD transport, RTR frames, and CAN error-frame handling are not implemented in this adapter.
- Current SocketCAN integration validation uses Linux `vcan0`; no physical CAN hardware or real CANopen device has been validated yet.
- Object Dictionary browsing, SDO transactions, NMT command handling, PDO processing, persistence, and a graphical frontend are not implemented yet.
- OpenForge is an early-stage development project and is not a safety-rated system. Do not use it to control machinery or as a substitute for certified industrial safety systems.

## Contributing

Contributions, suggestions, bug reports, and technical discussions are welcome.

If you are interested in industrial communication, embedded systems, Linux networking, protocol implementation, testing, or developer tooling, feel free to explore the repository and open an issue to discuss an idea or improvement.

Please keep contributions modular, tested, documented, and aligned with the project's vendor-neutral and safety-conscious principles.

## License

OpenForge is licensed under the [Apache License 2.0](LICENSE).
