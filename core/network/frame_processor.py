from core.network.can_frame import CANFrame
from core.network.processing_result import (
    ProcessingResult,
    ProcessingStatus,
)
from core.network.protocol_handler import CANProtocolHandler


class CANFrameProcessor:
    """Routes CAN frames to registered protocol handlers."""

    def __init__(self):
        self._handlers: list[CANProtocolHandler] = []

    def register_handler(self, handler: CANProtocolHandler) -> None:
        if not isinstance(handler, CANProtocolHandler):
            raise TypeError("Handler must implement CANProtocolHandler.")

        if handler in self._handlers:
            raise ValueError("Handler is already registered.")

        self._handlers.append(handler)

    def process(self, frame: CANFrame) -> ProcessingResult:
        if not isinstance(frame, CANFrame):
            raise TypeError("Expected a CANFrame instance.")

        matching_handlers = [
            handler
            for handler in self._handlers
            if handler.can_handle(frame)
        ]

        if not matching_handlers:
            return ProcessingResult(
                frame=frame,
                status=ProcessingStatus.UNSUPPORTED,
                message="No registered handler supports this frame.",
            )

        if len(matching_handlers) > 1:
            return ProcessingResult(
                frame=frame,
                status=ProcessingStatus.REJECTED,
                message="Multiple handlers claim this frame.",
            )

        handler = matching_handlers[0]

        try:
            payload = handler.handle(frame)
        except (TypeError, ValueError) as error:
            return ProcessingResult(
                frame=frame,
                status=ProcessingStatus.REJECTED,
                handler=type(handler).__name__,
                message=str(error),
            )

        return ProcessingResult(
            frame=frame,
            status=ProcessingStatus.PROCESSED,
            handler=type(handler).__name__,
            payload=payload,
        )
