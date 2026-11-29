
# OpenForge

**Open-source tools for industrial automation, embedded systems, and industrial interoperability.**

OpenForge is an open-source initiative focused on building accessible, modular, and vendor-neutral software tools for industrial automation and embedded systems.

The project aims to make industrial communication, device monitoring, and diagnostics more accessible through reusable software components and open standards.

## Vision

To contribute to an open industrial technology ecosystem by developing practical tools that developers, engineers, researchers, and organizations can adopt, extend, and improve.

## Objectives

- Develop vendor-neutral industrial communication tools.
- Improve accessibility of industrial device monitoring and diagnostics.
- Build modular and reusable software components.
- Promote open standards and interoperability.
- Encourage collaboration among developers and engineers.

## First Milestone: CANopen Network Explorer

The initial development milestone is a CANopen Network Explorer: a read-only monitoring and diagnostics tool for CANopen networks.

### Planned capabilities

- CAN interface selection.
- CAN traffic monitoring.
- CANopen node observation and discovery.
- Heartbeat monitoring.
- Object Dictionary browsing.
- SDO read operations.
- Device status and diagnostics.

The initial release will focus on monitoring and diagnostics. Machine-control functionality is outside the scope of the first milestone.

## Technology Direction

| Component | Planned technology |
|---|---|
| Core development | Python, C, C++ |
| Backend | Python, FastAPI |
| Industrial communication | Linux SocketCAN, CANopen |
| Frontend | React, TypeScript |
| Data storage | SQLite |
| Testing | pytest, CTest |
| Build system | CMake |

Technology choices may evolve as the project develops.

## Project Structure

```text
openforge/
├── adapters/
│   └── canopen/
├── backend/
├── core/
├── docs/
├── examples/
├── simulator/
└── tests/
```

## Development Roadmap

1. Establish the development environment and repository.
2. Build a CANopen simulation environment.
3. Implement CAN traffic monitoring.
4. Add CANopen node observation and heartbeat monitoring.
5. Develop Object Dictionary inspection.
6. Add SDO read operations and diagnostics.
7. Build an initial user interface and documentation.

## Project Principles

- Open source and community driven.
- Vendor-neutral design.
- Modular architecture.
- Interoperability through open standards.
- Safety-conscious development.
- Practical engineering and documentation.

## Current Status

**Early development — environment and repository setup completed.**

The first implementation milestone is under planning. Features listed above are proposed capabilities, not yet implemented.

## Contributions

Contributions, suggestions, bug reports, and technical discussions will be welcome as the project matures.

## License

License selection and dependency compatibility review are pending.

