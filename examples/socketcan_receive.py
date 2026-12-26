
import socket
import struct
from datetime import datetime, timezone

from core.network.can_frame import CANFrame


CAN_RAW = 1
CAN_EFF_FLAG = 0x80000000
CAN_EFF_MASK = 0x1FFFFFFF
CAN_SFF_MASK = 0x000007FF

# Linux Classical CAN frame structure:
# uint32_t can_id
# uint8_t  can_dlc
# uint8_t  padding[3]
# uint8_t  data[8]
CAN_FRAME_FORMAT = "=IB3x8s"
CAN_FRAME_SIZE = struct.calcsize(CAN_FRAME_FORMAT)


def main():
    interface = "vcan0"

    # Create a raw CAN socket
    can_socket = socket.socket(
        socket.PF_CAN,
        socket.SOCK_RAW,
        CAN_RAW,
    )

    # Bind socket to the virtual CAN interface
    can_socket.bind((interface,))

    print(f"Listening on {interface}...")
    print("Press Ctrl+C to stop.\n")

    try:
        while True:
            packet = can_socket.recv(CAN_FRAME_SIZE)

            if len(packet) != CAN_FRAME_SIZE:
                print("Received an invalid Classical CAN frame.")
                continue

            can_id_raw, dlc, data = struct.unpack(
                CAN_FRAME_FORMAT,
                packet,
            )

            if dlc > 8:
                print("Invalid Classical CAN payload length.")
                continue

            # Extract standard or extended CAN identifier
            is_extended = bool(can_id_raw & CAN_EFF_FLAG)

            if is_extended:
                can_id = can_id_raw & CAN_EFF_MASK
            else:
                can_id = can_id_raw & CAN_SFF_MASK

            payload = data[:dlc]

            # Convert Linux CAN frame into OpenForge CANFrame
            frame = CANFrame(
                can_id=can_id,
                data=payload,
                is_extended=is_extended,
                is_fd=False,
                timestamp=datetime.now(timezone.utc),
                interface=interface,
            )

            print("Received OpenForge CANFrame")
            print(f"  Interface : {frame.interface}")
            print(f"  CAN ID    : 0x{frame.can_id:X}")
            print(f"  Extended  : {frame.is_extended}")
            print(f"  DLC       : {len(frame.data)}")
            print(f"  Payload   : {frame.data.hex(' ').upper()}")
            print(f"  Timestamp : {frame.timestamp.isoformat()}")
            print("-" * 45)

    except KeyboardInterrupt:
        print("\nStopping CAN receiver.")

    finally:
        can_socket.close()


if __name__ == "__main__":
    main()
